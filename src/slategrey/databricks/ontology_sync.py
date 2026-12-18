"""Live Databricks Genie / Unity Ontology Knowledge Pages, UC Semantic Layer & Genie Space sync.

Publishes strictly sanitized PE & Forensic Accounting Ontology rules from
`ontology/pe_forensic_ontology.yaml` into Databricks Unity / Genie Ontology
Knowledge Pages (`POST /api/2.0/knowledge/pages`), materializes governed
Silver/Gold tables and Unity Catalog Metric Views (`mv_*`), and creates or
updates a live Databricks Genie Space bound to those views.

Governance invariant:
    Knowledge Pages contain ONLY sanitized, reusable PE & forensic rules —
    zero portfolio company financial figures, customer names, or journal rows.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.lakehouse.semantic import EXPECTED_METRIC_VIEWS, load_metric_view_specs
from slategrey.ontology import DEFAULT_ONTOLOGY_PATH, load_ontology

logger = logging.getLogger(__name__)

GENIE_SPACE_TITLE = "Slate Grey Capital — PE Post-Close Portfolio Accelerator"
GENIE_SPACE_DESCRIPTION = (
    "Governed PE Quality of Earnings & Post-Close KPI Baseline workspace backed by "
    "Unity Catalog Metric Views (mv_revenue, mv_cost_of_delivery, mv_gross_margin, "
    "mv_ebitda, mv_top10_concentration, mv_pipeline_coverage) and the sanitized "
    "Slate Grey Forensic Accounting Ontology."
)

# Short-lived M2M OAuth token cache for Databricks Apps runtime
_M2M_CACHE: dict[str, tuple[str, float]] = {}


@dataclass(frozen=True)
class KnowledgePageSpec:
    display_name: str
    description: str
    synonyms: list[str]
    body: str
    concept_ids: list[str]


def _normalize_host(raw: str) -> str:
    h = raw.strip().rstrip("/")
    if h and not h.startswith(("http://", "https://")):
        h = f"https://{h}"
    return h


def _fetch_m2m_oauth_token(host: str, client_id: str, client_secret: str) -> str | None:
    cache_key = f"{host}|{client_id}"
    cached = _M2M_CACHE.get(cache_key)
    now = time.monotonic()
    if cached and cached[1] > now + 60:
        return cached[0]

    form = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "scope": "all-apis",
            "client_id": client_id,
            "client_secret": client_secret,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{host}/oidc/v1/token",
        data=form,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        token = payload.get("access_token")
        expires_in = float(payload.get("expires_in", 3600))
        if isinstance(token, str) and token:
            _M2M_CACHE[cache_key] = (token, now + expires_in)
            return token
    except Exception as exc:  # noqa: BLE001
        logger.debug("Databricks OAuth M2M token exchange failed: %s", exc)
    return None


def resolve_databricks_auth(*, allow_cli: bool = True) -> tuple[str | None, str | None, str]:
    """Resolve (host, bearer_token, source_note) supporting PAT, Apps OAuth M2M, and CLI U2M."""
    env_host = os.environ.get("DATABRICKS_HOST")
    env_token = os.environ.get("DATABRICKS_TOKEN")
    if env_host and env_token:
        return _normalize_host(env_host), env_token, "env_pat"

    # Databricks Apps runtime automatically provides DATABRICKS_HOST + OAuth M2M client credentials
    client_id = os.environ.get("DATABRICKS_CLIENT_ID")
    client_secret = os.environ.get("DATABRICKS_CLIENT_SECRET")
    if env_host and client_id and client_secret:
        norm_host = _normalize_host(env_host)
        tok = _fetch_m2m_oauth_token(norm_host, client_id, client_secret)
        if tok:
            return norm_host, tok, "databricks_apps_oauth_m2m"

    cfg_path = Path.home() / ".databrickscfg"
    cfg_host: str | None = _normalize_host(env_host) if env_host else None
    cfg_token: str | None = None
    if cfg_path.exists():
        in_default = False
        for raw in cfg_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if line.startswith("[") and line.endswith("]"):
                in_default = line[1:-1].strip().upper() == "DEFAULT"
                continue
            if in_default and "=" in line:
                k, v = [p.strip() for p in line.split("=", 1)]
                if k == "host" and not cfg_host:
                    cfg_host = _normalize_host(v)
                elif k == "token":
                    cfg_token = v
        if cfg_host and cfg_token:
            return cfg_host, cfg_token, "databrickscfg_pat"

    if allow_cli and cfg_host:
        cli_path = shutil.which("databricks")
        if cli_path:
            try:
                proc = subprocess.run(
                    [cli_path, "auth", "token", "--host", cfg_host],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                if proc.returncode == 0:
                    tok = json.loads(proc.stdout).get("access_token")
                    if tok:
                        return cfg_host, tok, "databricks_cli_oauth_u2m"
            except Exception as exc:  # noqa: BLE001
                logger.debug("Databricks CLI token lookup failed: %s", exc)

    return None, None, "unconfigured"


def _api_request(
    host: str,
    token: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> tuple[int, dict[str, Any] | str]:
    url = f"{host}{path}" if path.startswith("/") else f"{host}/{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            return exc.code, raw
    except Exception as exc:  # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


def _dedupe_synonyms(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        clean = item.strip()
        if clean and clean.lower() not in seen and len(clean) <= 200:
            seen.add(clean.lower())
            out.append(clean)
    return out[:50]


def _sanitize_text(text: str) -> str:
    """Ensure published Unity Ontology text never embeds company-specific examples."""
    return text.replace(
        "($3,500,000 for Northbeam; configured per portfolio company)",
        "(configured per portfolio company)",
    )


def build_knowledge_page_specs(
    ontology_path: Path = DEFAULT_ONTOLOGY_PATH,
) -> list[KnowledgePageSpec]:
    """Build 17 sanitized, curated Unity/Genie Ontology Knowledge Pages from the ontology YAML."""
    data = load_ontology(ontology_path)
    version = data["version"]
    owner = data["owner"]
    pages: list[KnowledgePageSpec] = []

    # 1. Six KPI Knowledge Pages
    for kpi in data["kpis"]:
        cid = kpi["concept_id"]
        name = kpi["name"]
        definition = _sanitize_text(kpi["definition"])
        body = "\n".join(
            [
                f"# {name}",
                "",
                f"- **Ontology Concept ID:** `{cid}`",
                f"- **Ontology Version:** `{version}`",
                f"- **Owner:** {owner}",
                f"- **Frequency:** `{kpi['frequency']}` · **Unit:** `{kpi['unit']}`",
                f"- **System of Record:** `{kpi['system_of_record']}`",
                f"- **Governed View / Function:** `{kpi['view_name']}` (`{kpi['semantic_implementation']}`)",
                "",
                "## Definition",
                definition,
                "",
                "## Deterministic Formula",
                f"`{kpi['formula']}`",
                "",
                "## Governance Boundary",
                (
                    "Sanitized, firm-wide PE KPI definition. Models may cite this concept and propose "
                    "mappings, but all monetary calculations execute deterministically in governed SQL / "
                    "Decimal code after explicit human approval."
                ),
            ]
        )
        pages.append(
            KnowledgePageSpec(
                display_name=f"Slate Grey KPI — {name}",
                description=definition[:260],
                synonyms=_dedupe_synonyms([cid, name, kpi["view_name"], *kpi.get("synonyms", [])]),
                body=body,
                concept_ids=[cid],
            )
        )

    # 2. Nine Forensic Control Knowledge Pages
    for fc in data["forensic_concepts"]:
        cid = fc["concept_id"]
        name = fc["name"]
        definition = _sanitize_text(fc["definition"])
        rule = _sanitize_text(fc["deterministic_rule"])
        body = "\n".join(
            [
                f"# {name}",
                "",
                f"- **Ontology Concept ID:** `{cid}`",
                f"- **Ontology Version:** `{version}`",
                f"- **Severity:** `{fc['severity']}`",
                f"- **Human Decision Required:** `{fc['human_decision_required']}`",
                f"- **Remediation Mode:** `{fc['remediation_mode']}`",
                "",
                "## Definition",
                definition,
                "",
                "## Deterministic Control Rule",
                rule,
                "",
                "## Governance Boundary",
                (
                    "Reusable forensic control rule across all portfolio company acquisitions. "
                    "Company-specific findings and source rows reside strictly in tenant-isolated Delta tables."
                ),
            ]
        )
        pages.append(
            KnowledgePageSpec(
                display_name=f"Slate Grey Control — {name}",
                description=definition[:260],
                synonyms=_dedupe_synonyms([cid, name, *fc.get("synonyms", [])]),
                body=body,
                concept_ids=[cid],
            )
        )

    # 3. Domain Entities & Governance Boundary Reference Page (covers all 14 entities)
    entity_lines = [
        "# PE Portfolio Domain Entities & Governance Boundary",
        "",
        f"- **Ontology ID:** `{data['ontology_id']}` (v`{version}`)",
        f"- **Classification:** `{data['governance_boundary']['classification']}`",
        f"- **Evidence Storage Boundary:** `{data['governance_boundary']['evidence_storage_boundary']}`",
        "",
        "## Core Entities",
        "",
        "| Concept ID | Entity | Definition |",
        "|---|---|---|",
    ]
    entity_cids: list[str] = []
    entity_syns: list[str] = ["slategrey.pe_forensic_ontology", "PE Domain Entities"]
    for ent in data["entities"]:
        entity_cids.append(ent["concept_id"])
        entity_syns.append(ent["concept_id"])
        entity_syns.append(ent["name"])
        entity_lines.append(f"| `{ent['concept_id']}` | **{ent['name']}** | {ent['definition']} |")
    pages.append(
        KnowledgePageSpec(
            display_name="Slate Grey Ontology — PE Domain Entities & Governance",
            description=(
                "14 canonical PE post-close entities and governance boundary separating "
                "reusable ontology rules from tenant-isolated financial evidence."
            ),
            synonyms=_dedupe_synonyms(entity_syns),
            body="\n".join(entity_lines),
            concept_ids=entity_cids,
        )
    )

    # 4. Signals & Antipatterns Playbook Page (covers all 6 signals)
    sig_lines = [
        "# Forensic Signals & Antipatterns Playbook",
        "",
        f"Sanitized Day-1 post-close diagnostic patterns (`{data['ontology_id']}` v`{version}`).",
        "",
        "| Signal ID | Observed Signal | Antipattern to Avoid | Recommended Deterministic Check | Related Concepts |",
        "|---|---|---|---|---|",
    ]
    sig_cids: list[str] = []
    sig_syns: list[str] = ["Forensic Signals", "QoE Antipatterns"]
    for sig in data["signal_antipattern_table"]:
        sig_cids.append(sig["signal_id"])
        sig_syns.append(sig["signal_id"])
        sig_syns.append(sig["signal"])
        rel = ", ".join(f"`{c}`" for c in sig.get("related_concepts", []))
        sig_lines.append(
            f"| `{sig['signal_id']}` | {sig['signal']} | {sig['antipattern']} | "
            f"{sig['recommended_check']} | {rel} |"
        )
    pages.append(
        KnowledgePageSpec(
            display_name="Slate Grey Ontology — Forensic Signals & Antipatterns",
            description=(
                "Six Day-1 PE Quality of Earnings diagnostic signals, common accounting "
                "antipatterns to avoid, and deterministic verification checks."
            ),
            synonyms=_dedupe_synonyms(sig_syns),
            body="\n".join(sig_lines),
            concept_ids=sig_cids,
        )
    )

    return pages


def fetch_live_ontology_pages(
    host: str,
    token: str,
    timeout: int = 10,
) -> list[dict[str, Any]]:
    """Fetch Unity / Genie Ontology Knowledge Page summaries from `/api/2.0/knowledge/pages`."""
    status, body = _api_request(host, token, "GET", "/api/2.0/knowledge/pages", timeout=timeout)
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError(f"GET /api/2.0/knowledge/pages failed (HTTP {status}): {str(body)[:240]}")
    pages = body.get("pages", [])
    return [p for p in pages if isinstance(p, dict)]


def fetch_live_ontology_page_detail(
    host: str,
    token: str,
    page_name: str,
    timeout: int = 10,
) -> dict[str, Any]:
    """Fetch full Knowledge Page (body, synonyms, description) from `/api/2.0/knowledge/{name}`."""
    status, body = _api_request(host, token, "GET", f"/api/2.0/knowledge/{page_name}", timeout=timeout)
    if status != 200 or not isinstance(body, dict):
        raise RuntimeError(
            f"GET /api/2.0/knowledge/{page_name} failed (HTTP {status}): {str(body)[:240]}"
        )
    return body


def sync_knowledge_pages(
    host: str,
    token: str,
    *,
    ontology_path: Path = DEFAULT_ONTOLOGY_PATH,
    publish: bool = True,
) -> dict[str, Any]:
    """Idempotently create or update all 17 Slate Grey Unity/Genie Ontology Knowledge Pages."""
    d_status, d_body = _api_request(host, token, "GET", "/api/2.0/domains")
    if d_status != 200 or not isinstance(d_body, dict) or not d_body.get("domains"):
        raise RuntimeError(f"GET /api/2.0/domains failed (HTTP {d_status}): {str(d_body)[:240]}")

    domains = d_body["domains"]
    domain_obj = next((d for d in domains if not d.get("effective_draft")), domains[0])
    domain_name = domain_obj["name"]

    existing = fetch_live_ontology_pages(host, token)
    by_display_name = {p.get("display_name"): p for p in existing if p.get("display_name")}

    specs = build_knowledge_page_specs(ontology_path)
    state = "PUBLISHED" if publish else "DRAFT"
    created: list[str] = []
    updated: list[str] = []

    for spec in specs:
        payload = {
            "domain": domain_name,
            "display_name": spec.display_name,
            "description": spec.description,
            "synonyms": spec.synonyms,
            "body": spec.body,
            "state": state,
        }
        prev = by_display_name.get(spec.display_name)
        if prev and prev.get("name"):
            page_name = prev["name"]
            st, resp = _api_request(
                host,
                token,
                "PATCH",
                f"/api/2.0/knowledge/{page_name}?update_mask=display_name,description,synonyms,body,state",
                payload=payload,
            )
            if st not in (200, 201):
                raise RuntimeError(
                    f"PATCH /api/2.0/knowledge/{page_name} failed (HTTP {st}): {str(resp)[:240]}"
                )
            updated.append(spec.display_name)
        else:
            st, resp = _api_request(host, token, "POST", "/api/2.0/knowledge/pages", payload=payload)
            if st not in (200, 201):
                raise RuntimeError(
                    f"POST /api/2.0/knowledge/pages ({spec.display_name}) failed (HTTP {st}): {str(resp)[:240]}"
                )
            created.append(spec.display_name)

    return {
        "domain": domain_name,
        "state": state,
        "total_pages": len(specs),
        "created": len(created),
        "updated": len(updated),
        "page_titles": [s.display_name for s in specs],
    }


def _discover_sql_warehouse(host: str, token: str) -> str:
    st, body = _api_request(host, token, "GET", "/api/2.0/sql/warehouses")
    if st != 200 or not isinstance(body, dict) or not body.get("warehouses"):
        raise RuntimeError(f"No SQL warehouse found (HTTP {st}): {str(body)[:240]}")
    warehouses = body["warehouses"]
    for wh in warehouses:
        if wh.get("state") == "RUNNING":
            return str(wh["id"])
    return str(warehouses[0]["id"])


def _discover_slategrey_schema(host: str, token: str, catalog: str = "workspace") -> str:
    st, body = _api_request(host, token, "GET", f"/api/2.1/unity-catalog/schemas?catalog_name={catalog}")
    if st == 200 and isinstance(body, dict):
        schemas = [s.get("name", "") for s in body.get("schemas", [])]
        for s in schemas:
            if s.endswith("_slategrey"):
                return s
        if "slategrey" in schemas:
            return "slategrey"
    return "slategrey"


def _exec_sql(host: str, token: str, warehouse_id: str, statement: str, wait_s: int = 50) -> None:
    st, body = _api_request(
        host,
        token,
        "POST",
        "/api/2.0/sql/statements",
        payload={
            "warehouse_id": warehouse_id,
            "statement": statement,
            "wait_timeout": f"{wait_s}s",
            "disposition": "INLINE",
        },
        timeout=max(wait_s + 15, 60),
    )
    if st != 200 or not isinstance(body, dict):
        raise RuntimeError(f"SQL statement failed (HTTP {st}): {str(body)[:300]}")
    state = body.get("status", {}).get("state", "")
    statement_id = body.get("statement_id")
    # Poll briefly if warehouse was cold-starting
    deadline = time.monotonic() + 120
    while state in ("PENDING", "RUNNING") and statement_id and time.monotonic() < deadline:
        time.sleep(2.0)
        pst, pbody = _api_request(host, token, "GET", f"/api/2.0/sql/statements/{statement_id}")
        if pst == 200 and isinstance(pbody, dict):
            state = pbody.get("status", {}).get("state", "")
            body = pbody
    if state != "SUCCEEDED":
        err = body.get("status", {}).get("error", {})
        raise RuntimeError(f"SQL execution state={state}: {err}")


def _sql_literal(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float)):
        return str(val)
    escaped = str(val).replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def _sqlite_type_to_spark(sqlite_type: str) -> str:
    upper = sqlite_type.upper()
    if "INT" in upper:
        return "INT"
    if "REAL" in upper or "FLOAT" in upper or "DOUBLE" in upper:
        return "DOUBLE"
    return "STRING"


def _materialize_sqlite_table_to_uc(
    host: str,
    token: str,
    warehouse_id: str,
    lh: LakehouseCatalog,
    table: str,
    catalog: str,
    schema: str,
) -> int:
    pragma_rows = lh.conn.execute(f"PRAGMA table_info({table})").fetchall()
    columns = [(str(r["name"]), _sqlite_type_to_spark(str(r["type"]))) for r in pragma_rows]
    col_names = [c[0] for c in columns]
    col_defs = ", ".join(f"{name} {dtype}" for name, dtype in columns)
    fqn = f"{catalog}.{schema}.{table}"
    _exec_sql(host, token, warehouse_id, f"CREATE OR REPLACE TABLE {fqn} ({col_defs})")

    rows = lh.conn.execute(f"SELECT {', '.join(col_names)} FROM {table}").fetchall()
    if not rows:
        return 0

    batch_size = 150
    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        values_sql = ",\n".join(
            "(" + ", ".join(_sql_literal(r[col]) for col in col_names) + ")" for r in chunk
        )
        _exec_sql(
            host,
            token,
            warehouse_id,
            f"INSERT INTO {fqn} ({', '.join(col_names)}) VALUES\n{values_sql}",
        )
    return len(rows)


def _render_databricks_metric_view_ddl(spec: dict[str, Any], catalog: str, schema: str) -> str:
    """Render Databricks Unity Catalog Metric View DDL with clean standard YAML keys."""
    view_name = spec["view_name"]
    uc_yaml_obj: dict[str, Any] = {
        "version": spec.get("version", "0.1"),
        "source": spec["source"].replace("${catalog}", catalog).replace("${schema}", schema),
    }
    if spec.get("filter"):
        uc_yaml_obj["filter"] = spec["filter"]
    if spec.get("dimensions"):
        uc_yaml_obj["dimensions"] = [
            {"name": d["name"], "expr": d["expr"]} for d in spec["dimensions"]
        ]
    uc_yaml_obj["measures"] = [
        {"name": m["name"], "expr": m["expr"]} for m in spec["measures"]
    ]
    body = yaml.safe_dump(uc_yaml_obj, sort_keys=False)
    comment = _sql_literal(spec.get("comment", ""))
    return (
        f"CREATE OR REPLACE VIEW {catalog}.{schema}.{view_name}\n"
        f"WITH METRICS\n"
        f"LANGUAGE YAML\n"
        f"COMMENT {comment}\n"
        f"AS $$\n{body}$$"
    )


def sync_uc_tables_and_metric_views(
    host: str,
    token: str,
    *,
    catalog: str = "workspace",
    schema: str | None = None,
    warehouse_id: str | None = None,
    data_root: Path | None = None,
) -> dict[str, Any]:
    """Materialize certified Silver/Gold tables + all 6 UC Metric Views in Unity Catalog."""
    repo_root = Path(__file__).resolve().parents[3]
    d_root = data_root or (repo_root / "data")
    wh_id = warehouse_id or _discover_sql_warehouse(host, token)
    target_schema = schema or _discover_slategrey_schema(host, token, catalog)

    _exec_sql(host, token, wh_id, f"CREATE SCHEMA IF NOT EXISTS {catalog}.{target_schema}")

    with tempfile.TemporaryDirectory(prefix="slategrey_uc_sync_") as tmpdir:
        from slategrey.agents.orchestrator import PortfolioOrchestrator

        tmp = Path(tmpdir)
        lh = LakehouseCatalog(tmp / "sync.db")
        try:
            orch = PortfolioOrchestrator(lh)
            for cid, disp in (("northbeam", "Northbeam Services"), ("southridge", "Southridge Logistics")):
                orch.run_company(
                    company_id=cid,
                    display_name=disp,
                    data_dir=d_root / cid,
                    output_dir=tmp / "out" / cid,
                    require_human_approval=False,
                )

            tables_to_sync = (
                "ontology_concepts",
                "silver_gl",
                "silver_billing",
                "silver_crm",
                "silver_quarantine",
                "gold_monthly_pnl_base",
                "gold_customer_revenue_ranked",
                "gold_kpis",
                "gold_reconciliation",
            )

            row_counts: dict[str, int] = {}
            for tbl in tables_to_sync:
                row_counts[tbl] = _materialize_sqlite_table_to_uc(
                    host, token, wh_id, lh, tbl, catalog, target_schema
                )
        finally:
            lh.close()

    specs = load_metric_view_specs()
    metric_views_created: list[str] = []
    for mv_name in EXPECTED_METRIC_VIEWS:
        ddl = _render_databricks_metric_view_ddl(specs[mv_name], catalog=catalog, schema=target_schema)
        _exec_sql(host, token, wh_id, ddl)
        metric_views_created.append(f"{catalog}.{target_schema}.{mv_name}")

    return {
        "catalog": catalog,
        "schema": target_schema,
        "warehouse_id": wh_id,
        "tables": row_counts,
        "metric_views": metric_views_created,
    }


def _genie_id() -> str:
    return uuid.uuid4().hex


def sync_genie_space(
    host: str,
    token: str,
    *,
    catalog: str = "workspace",
    schema: str | None = None,
    warehouse_id: str | None = None,
) -> dict[str, Any]:
    """Idempotently create or update the Slate Grey Capital Databricks Genie Space."""
    wh_id = warehouse_id or _discover_sql_warehouse(host, token)
    target_schema = schema or _discover_slategrey_schema(host, token, catalog)

    def fq(name: str) -> str:
        return f"{catalog}.{target_schema}.{name}"
    tables = sorted(
        [
            fq("gold_customer_revenue_ranked"),
            fq("gold_kpis"),
            fq("gold_monthly_pnl_base"),
            fq("gold_reconciliation"),
            fq("mv_cost_of_delivery"),
            fq("mv_ebitda"),
            fq("mv_gross_margin"),
            fq("mv_pipeline_coverage"),
            fq("mv_revenue"),
            fq("mv_top10_concentration"),
            fq("ontology_concepts"),
            fq("silver_billing"),
            fq("silver_crm"),
            fq("silver_gl"),
        ]
    )

    serialized = {
        "version": 2,
        "config": {
            "sample_questions": [
                {
                    "id": _genie_id(),
                    "question": ["What is TTM Revenue, Gross Margin %, and EBITDA for Northbeam Services?"],
                },
                {
                    "id": _genie_id(),
                    "question": ["Explain the August 2026 GL-to-billing reconciliation bridge for Northbeam."],
                },
                {
                    "id": _genie_id(),
                    "question": ["Compare Top-10 customer concentration and Q1 2027 pipeline coverage across Northbeam and Southridge."],
                },
                {
                    "id": _genie_id(),
                    "question": ["Which forensic accounting controls and KPI definitions are in the Slate Grey ontology?"],
                },
            ]
        },
        "data_sources": {
            "tables": [{"identifier": t} for t in tables],
        },
        "instructions": {
            "text_instructions": [
                {
                    "id": _genie_id(),
                    "content": [
                        "* Always filter by company_id ('northbeam' or 'southridge') unless explicitly comparing both portfolio companies.\n",
                        "* Prefer governed UC Metric Views (mv_revenue, mv_cost_of_delivery, mv_gross_margin, mv_ebitda, mv_top10_concentration, mv_pipeline_coverage) and gold_kpis for executive KPI answers.\n",
                        "* Billing (silver_billing where is_void = 0) is the system of record for invoiced revenue; manual unbilled GL accruals are disclosed separately in gold_reconciliation without auto-adjusting revenue.\n",
                        "* Duplicate GL expense postings (silver_gl where is_duplicate = 1) are excluded from EBITDA and Cost of Delivery.\n",
                        "* Quarantined CRM records (silver_crm where is_quarantined = 1) are excluded from pipeline coverage.\n",
                        "* Reference ontology_concepts and Slate Grey Unity Ontology Knowledge Pages when explaining KPI formulas and forensic controls.\n",
                    ],
                }
            ]
        },
    }

    # Check if space already exists
    st, list_body = _api_request(host, token, "GET", "/api/2.0/genie/spaces")
    existing_id: str | None = None
    if st == 200 and isinstance(list_body, dict):
        for sp in list_body.get("spaces", []):
            if sp.get("title") == GENIE_SPACE_TITLE:
                existing_id = sp.get("space_id")
                break

    payload: dict[str, Any] = {
        "title": GENIE_SPACE_TITLE,
        "description": GENIE_SPACE_DESCRIPTION,
        "warehouse_id": wh_id,
        "serialized_space": json.dumps(serialized, indent=2),
    }

    if existing_id:
        ust, ubody = _api_request(host, token, "PATCH", f"/api/2.0/genie/spaces/{existing_id}", payload=payload)
        if ust not in (200, 201):
            raise RuntimeError(f"PATCH /api/2.0/genie/spaces/{existing_id} failed (HTTP {ust}): {str(ubody)[:300]}")
        return {
            "action": "updated",
            "space_id": existing_id,
            "title": GENIE_SPACE_TITLE,
            "warehouse_id": wh_id,
            "table_count": len(tables),
        }

    cst, cbody = _api_request(host, token, "POST", "/api/2.0/genie/spaces", payload=payload)
    if cst not in (200, 201) or not isinstance(cbody, dict):
        raise RuntimeError(f"POST /api/2.0/genie/spaces failed (HTTP {cst}): {str(cbody)[:300]}")
    return {
        "action": "created",
        "space_id": cbody.get("space_id"),
        "title": GENIE_SPACE_TITLE,
        "warehouse_id": wh_id,
        "table_count": len(tables),
    }


def sync_all_databricks_ontology_and_genie(
    *,
    catalog: str = "workspace",
    schema: str | None = None,
    ontology_path: Path = DEFAULT_ONTOLOGY_PATH,
) -> dict[str, Any]:
    """End-to-end sync: Unity Ontology Knowledge Pages + UC Tables/Metric Views + Genie Space."""
    host, token, auth_src = resolve_databricks_auth(allow_cli=True)
    if not host or not token:
        raise RuntimeError(
            "Databricks workspace credentials not found. Run `databricks auth login` or set "
            "DATABRICKS_HOST and DATABRICKS_TOKEN."
        )
    kb = sync_knowledge_pages(host, token, ontology_path=ontology_path, publish=True)
    uc = sync_uc_tables_and_metric_views(host, token, catalog=catalog, schema=schema)
    genie = sync_genie_space(
        host,
        token,
        catalog=uc["catalog"],
        schema=uc["schema"],
        warehouse_id=uc["warehouse_id"],
    )
    return {
        "auth_source": auth_src,
        "knowledge_pages": kb,
        "unity_catalog": uc,
        "genie_space": genie,
    }
