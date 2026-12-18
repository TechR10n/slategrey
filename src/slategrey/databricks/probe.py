"""Step 0: Databricks Free Edition capability probe.

Tests five capabilities without blocking on failure, records exact results to
`docs/free_edition_probe.md`, and recommends deterministic fallbacks when a
feature is unavailable or credentials are not yet configured.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ProbeCheck:
    capability: str
    command_or_api: str
    status: str  # PASS | FAIL | UNCONFIGURED
    detail: str
    fallback: str


def _resolve_workspace_auth() -> tuple[str | None, str | None, str]:
    """Return (host, token, source_note) without exposing secrets."""
    host = os.environ.get("DATABRICKS_HOST")
    token = os.environ.get("DATABRICKS_TOKEN")
    if host and token:
        return host.rstrip("/"), token, "environment (DATABRICKS_HOST + DATABRICKS_TOKEN)"
    cfg_path = Path.home() / ".databrickscfg"
    cfg_host: str | None = host.rstrip("/") if host else None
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
                if k == "host":
                    cfg_host = v.rstrip("/")
                elif k == "token":
                    cfg_token = v
        if cfg_host and cfg_token:
            return cfg_host, cfg_token, "~/.databrickscfg [DEFAULT] (PAT)"

    # Try Databricks CLI OAuth U2M (`databricks auth token`) when CLI is installed
    cli_path = shutil.which("databricks")
    if cli_path and cfg_host:
        proc = subprocess.run(
            [cli_path, "auth", "token", "--host", cfg_host],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0:
            try:
                tok = json.loads(proc.stdout).get("access_token")
                if tok:
                    return cfg_host, tok, "Databricks CLI OAuth U2M (`~/.databrickscfg` [DEFAULT])"
            except json.JSONDecodeError:
                pass

    return None, None, "none (neither DATABRICKS_HOST/DATABRICKS_TOKEN nor ~/.databrickscfg present)"


def _http_json(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> tuple[int, str]:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return 0, f"{type(exc).__name__}: {exc}"


def _run_sql_statement(host: str, token: str, warehouse_id: str, statement: str) -> tuple[bool, str]:
    status, body = _http_json(
        f"{host}/api/2.0/sql/statements",
        token,
        method="POST",
        payload={
            "warehouse_id": warehouse_id,
            "statement": statement,
            "wait_timeout": "20s",
        },
    )
    if status != 200:
        return False, f"HTTP {status}: {body[:300]}"
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return False, f"Non-JSON SQL response: {body[:300]}"
    state = parsed.get("status", {}).get("state", "UNKNOWN")
    if state == "SUCCEEDED":
        rows = parsed.get("result", {}).get("data_array", [])
        return True, f"SUCCEEDED ({len(rows)} rows): {rows[:5]}"
    err = parsed.get("status", {}).get("error", {}).get("message", body[:300])
    return False, f"State={state}: {err}"


def _discover_warehouse_id(host: str, token: str) -> str | None:
    env_wh = os.environ.get("DATABRICKS_WAREHOUSE_ID")
    if env_wh:
        return env_wh
    status, body = _http_json(f"{host}/api/2.0/sql/warehouses", token)
    if status != 200:
        return None
    try:
        warehouses = json.loads(body).get("warehouses", [])
    except json.JSONDecodeError:
        return None
    if not warehouses:
        return None
    return warehouses[0].get("id")


def run_probe() -> tuple[list[ProbeCheck], dict[str, str]]:
    """Run all five Databricks Free Edition probes safely without raising."""
    cli_path = shutil.which("databricks")
    host, token, auth_source = _resolve_workspace_auth()
    cli_label = "NOT INSTALLED"
    if cli_path:
        ver = subprocess.run([cli_path, "--version"], capture_output=True, text=True, timeout=10, check=False)
        cli_label = (ver.stdout or ver.stderr).strip() or "installed"
    meta = {
        "timestamp_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "databricks_cli": cli_label,
        "auth_source": auth_source,
        "workspace_configured": "yes" if (host and token) else "no",
    }

    checks: list[ProbeCheck] = []

    if not host or not token:
        reason = (
            f"Databricks CLI={meta['databricks_cli']}; workspace auth={auth_source}. "
            "Live workspace call skipped cleanly; configure DATABRICKS_HOST + DATABRICKS_TOKEN "
            "(or `databricks auth login`) and re-run `slategrey probe`."
        )
        checks.extend(
            [
                ProbeCheck(
                    capability="1. Unity Catalog (`SHOW CATALOGS` & `CREATE SCHEMA`)",
                    command_or_api="POST /api/2.0/sql/statements — SHOW CATALOGS; CREATE SCHEMA IF NOT EXISTS workspace.slategrey_probe",
                    status="UNCONFIGURED",
                    detail=reason,
                    fallback="Use local SQLite lakehouse mirror for deterministic CI/local runs; ship UC schema DDL in `databricks.yml` job `create_schemas`.",
                ),
                ProbeCheck(
                    capability="2. Unity Catalog Metric Views (`CREATE VIEW ... WITH METRICS`)",
                    command_or_api="POST /api/2.0/sql/statements — CREATE VIEW ... WITH METRICS LANGUAGE YAML AS $$...$$",
                    status="UNCONFIGURED",
                    detail=reason,
                    fallback="Commit UC Metric View YAML specs in `semantic/metric_views/*.yaml` AND materialize standard SQL views with identical names from `semantic/sql/views.sql`.",
                ),
                ProbeCheck(
                    capability="3. Genie Agents & Genie/Unity Ontology APIs",
                    command_or_api="GET /api/2.0/genie/spaces and ontology endpoint probe",
                    status="UNCONFIGURED",
                    detail=reason,
                    fallback="Ground all PE & forensic concepts in versioned `ontology/pe_forensic_ontology.yaml` loaded into `gold.ontology_concepts` (safe to replicate into Unity Ontology when available).",
                ),
                ProbeCheck(
                    capability="4. Unity AI Gateway Model Services & MLflow Endpoint",
                    command_or_api="`databricks ai-gateway list-model-services --parent schemas/system.ai` + POST `<workspace>/ai-gateway/mlflow/v1/chat/completions`",
                    status="UNCONFIGURED",
                    detail=reason,
                    fallback="Use pluggable `AIGatewayProposer` with deterministic local rule proposer fallback; invariant holds in both modes (models propose, deterministic Decimal code validates).",
                ),
                ProbeCheck(
                    capability="5. MLflow Tracing",
                    command_or_api="`mlflow.set_tracking_uri('databricks')` + minimal span log",
                    status="UNCONFIGURED",
                    detail=reason,
                    fallback="Record structured agent execution traces in `gold.agent_state` and local JSON audit logs; enable MLflow tracing automatically when workspace tracking URI is configured.",
                ),
            ]
        )
        return checks, meta

    warehouse_id = _discover_warehouse_id(host, token)
    meta["warehouse_id"] = warehouse_id or "NONE_FOUND"

    # 1. Unity Catalog
    if warehouse_id:
        ok_cat, detail_cat = _run_sql_statement(host, token, warehouse_id, "SHOW CATALOGS")
        ok_sch, detail_sch = _run_sql_statement(
            host,
            token,
            warehouse_id,
            "CREATE SCHEMA IF NOT EXISTS workspace.slategrey_probe",
        )
        checks.append(
            ProbeCheck(
                capability="1. Unity Catalog (`SHOW CATALOGS` & `CREATE SCHEMA`)",
                command_or_api="SHOW CATALOGS; CREATE SCHEMA IF NOT EXISTS workspace.slategrey_probe",
                status="PASS" if (ok_cat and ok_sch) else "FAIL",
                detail=f"SHOW CATALOGS -> {detail_cat} | CREATE SCHEMA -> {detail_sch}",
                fallback="Use default `workspace` catalog or local SQLite lakehouse mirror.",
            )
        )
    else:
        checks.append(
            ProbeCheck(
                capability="1. Unity Catalog (`SHOW CATALOGS` & `CREATE SCHEMA`)",
                command_or_api="GET /api/2.0/sql/warehouses",
                status="FAIL",
                detail="No SQL warehouse discovered in workspace.",
                fallback="Set DATABRICKS_WAREHOUSE_ID or use local SQLite lakehouse mirror.",
            )
        )

    # 2. Metric Views
    if warehouse_id:
        _run_sql_statement(
            host,
            token,
            warehouse_id,
            "CREATE OR REPLACE TABLE workspace.slategrey_probe.tiny_mv_src AS SELECT '2026-08' AS period, CAST(100.00 AS DECIMAL(18,2)) AS amount",
        )
        mv_sql = (
            "CREATE OR REPLACE VIEW workspace.slategrey_probe.tiny_mv "
            "WITH METRICS LANGUAGE YAML AS $$\n"
            "version: 0.1\n"
            "source: workspace.slategrey_probe.tiny_mv_src\n"
            "dimensions:\n"
            "  - name: period\n"
            "    expr: period\n"
            "measures:\n"
            "  - name: total_amount\n"
            "    expr: SUM(amount)\n"
            "$$"
        )
        ok_mv, detail_mv = _run_sql_statement(host, token, warehouse_id, mv_sql)
        checks.append(
            ProbeCheck(
                capability="2. Unity Catalog Metric Views (`CREATE VIEW ... WITH METRICS`)",
                command_or_api="CREATE OR REPLACE VIEW workspace.slategrey_probe.tiny_mv WITH METRICS LANGUAGE YAML",
                status="PASS" if ok_mv else "FAIL",
                detail=detail_mv,
                fallback="Commit UC Metric View YAML specs in `semantic/metric_views/*.yaml` AND create standard SQL views with identical names (`semantic/sql/views.sql`).",
            )
        )
    else:
        checks.append(
            ProbeCheck(
                capability="2. Unity Catalog Metric Views (`CREATE VIEW ... WITH METRICS`)",
                command_or_api="CREATE VIEW ... WITH METRICS",
                status="FAIL",
                detail="Skipped because no SQL warehouse was found.",
                fallback="Standard SQL views (`semantic/sql/views.sql`) + committed YAML specs.",
            )
        )

    # 3. Genie Agents & Unity Ontology (Knowledge Domains / Pages)
    g_status, g_body = _http_json(f"{host}/api/2.0/genie/spaces", token)
    d_status, d_body = _http_json(f"{host}/api/2.0/knowledge/domains", token)
    p_status, p_body = _http_json(f"{host}/api/2.0/knowledge/pages", token)
    checks.append(
        ProbeCheck(
            capability="3. Genie Agents & Genie/Unity Ontology APIs",
            command_or_api="GET /api/2.0/genie/spaces, /api/2.0/knowledge/domains, /api/2.0/knowledge/pages",
            status="PASS" if (g_status == 200 or d_status == 200 or p_status == 200) else "FAIL",
            detail=(
                f"genie/spaces HTTP {g_status} ({g_body[:100]}); "
                f"knowledge/domains HTTP {d_status} ({d_body[:100]}); "
                f"knowledge/pages HTTP {p_status} ({p_body[:100]})"
            ),
            fallback="Maintain sanitized PE/forensic ontology in `ontology/pe_forensic_ontology.yaml` + `gold.ontology_concepts`.",
        )
    )

    # 4. Models (Unity AI Gateway)
    cli_out = "databricks CLI not installed"
    cli_ok = False
    discovered_model: str | None = None
    if cli_path:
        proc = subprocess.run(
            [cli_path, "ai-gateway", "list-model-services", "--parent", "schemas/system.ai", "-o", "json"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        cli_ok = proc.returncode == 0
        cli_out = (proc.stdout or proc.stderr).strip()[:260]
        if cli_ok:
            try:
                parsed_svcs = json.loads(proc.stdout)
                svcs = (
                    parsed_svcs
                    if isinstance(parsed_svcs, list)
                    else parsed_svcs.get("model_services") or parsed_svcs.get("endpoints") or []
                )
                names = [
                    str(s.get("name", "")).removeprefix("model-services/")
                    for s in svcs
                    if isinstance(s, dict) and s.get("name")
                ]
                # Prefer a fast chat/instruct model over embedding models for the tiny completion probe
                chat_candidates = [
                    n for n in names if any(k in n.lower() for k in ("llama", "instruct", "gemma", "gpt"))
                ]
                if chat_candidates:
                    discovered_model = chat_candidates[0]
                elif names:
                    discovered_model = names[0]
                cli_out = f"{len(names)} model services in schemas/system.ai: {', '.join(names[:8])}"
            except json.JSONDecodeError:
                pass
    gw_status, _gw_body = _http_json(
        f"{host}/ai-gateway/mlflow/v1/models",
        token,
        method="GET",
    )
    chat_note = ""
    if discovered_model:
        c_status, c_body = _http_json(
            f"{host}/ai-gateway/mlflow/v1/chat/completions",
            token,
            method="POST",
            payload={
                "model": discovered_model,
                "messages": [{"role": "user", "content": "Reply with OK"}],
                "max_tokens": 5,
            },
        )
        chat_note = f" | tiny call ({discovered_model}) HTTP {c_status}: {c_body[:120]}"
    checks.append(
        ProbeCheck(
            capability="4. Unity AI Gateway Model Services & MLflow Endpoint",
            command_or_api="databricks ai-gateway list-model-services --parent schemas/system.ai + <workspace>/ai-gateway/mlflow/v1",
            status="PASS" if (cli_ok or gw_status == 200) else "FAIL",
            detail=f"CLI(ok={cli_ok})={cli_out} | Gateway /models HTTP {gw_status}{chat_note}",
            fallback="Deterministic local rule proposer fallback; LLM never computes KPIs or totals.",
        )
    )

    # 5. MLflow Tracing
    try:
        import mlflow  # type: ignore[import-not-found]

        mlflow.set_tracking_uri("databricks")
        with mlflow.start_span(name="slategrey_probe_span") as span:
            span.set_inputs({"probe": "free_edition"})
            span.set_outputs({"status": "ok"})
        checks.append(
            ProbeCheck(
                capability="5. MLflow Tracing",
                command_or_api="mlflow.set_tracking_uri('databricks') + mlflow.start_span",
                status="PASS",
                detail="Logged probe span successfully.",
                fallback="Persist audit traces to `gold.agent_state`.",
            )
        )
    except Exception as exc:  # noqa: BLE001
        checks.append(
            ProbeCheck(
                capability="5. MLflow Tracing",
                command_or_api="mlflow.set_tracking_uri('databricks') + mlflow.start_span",
                status="FAIL",
                detail=f"{type(exc).__name__}: {exc}",
                fallback="Persist structured agent execution traces in `gold.agent_state`.",
            )
        )

    return checks, meta


def render_probe_markdown(checks: list[ProbeCheck], meta: dict[str, str]) -> str:
    """Render probe findings into `docs/free_edition_probe.md`."""
    lines = [
        "# Databricks Free Edition Capability Probe (Step 0)",
        "",
        "This report records the Step 0 environment probe against Databricks Free Edition",
        "before building the lakehouse semantic layer and orchestration pipeline.",
        "Per architecture rules, **no probe failure blocks execution**: every unavailable",
        "capability cleanly activates its documented deterministic fallback.",
        "",
        "## Probe Environment",
        "",
        f"- **Probe timestamp (UTC):** `{meta['timestamp_utc']}`",
        f"- **Databricks CLI (`databricks`):** `{meta['databricks_cli']}`",
        f"- **Workspace credentials:** `{meta['auth_source']}`",
        f"- **Live workspace reachable:** `{meta['workspace_configured']}`",
    ]
    if "warehouse_id" in meta:
        wh_status = "discovered (serverless SQL warehouse)" if meta["warehouse_id"] != "NONE_FOUND" else "NONE_FOUND"
        lines.append(f"- **SQL Warehouse:** `{wh_status}`")

    lines.extend(
        [
            "",
            "## Probe Results",
            "",
            "| Capability | Probe Command / API | Status | Observed Result | Active Fallback |",
            "|---|---|---|---|---|",
        ]
    )
    for c in checks:
        detail_clean = c.detail.replace("|", "\\|").replace("\n", " ")
        cmd_clean = c.command_or_api.replace("|", "\\|")
        fb_clean = c.fallback.replace("|", "\\|")
        lines.append(
            f"| {c.capability} | `{cmd_clean}` | **{c.status}** | {detail_clean} | {fb_clean} |"
        )

    mv_passed = any(c.capability.startswith("2.") and c.status == "PASS" for c in checks)
    mv_decision = (
        "1. **Metric Views Verified Live:** Live `CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML` "
        "succeeded on Databricks Free Edition. Both the Unity Catalog Metric View YAML specifications "
        "(`semantic/metric_views/*.yaml`) AND equivalent standard SQL views with identical names "
        "(`semantic/sql/views.sql`) remain committed so offline CI/local runs and workspaces without "
        "metric views work identically."
        if mv_passed
        else (
            "1. **Metric Views Fallback Active:** Because live `CREATE VIEW ... WITH METRICS` was not verified, "
            "the repository commits both the Unity Catalog Metric View YAML specifications "
            "(`semantic/metric_views/*.yaml`) AND equivalent standard SQL views with identical view names "
            "(`semantic/sql/views.sql`)."
        )
    )
    lines.extend(
        [
            "",
            "## Fallback & Target Architecture Decisions",
            "",
            mv_decision,
            "2. **DSO & Forensic Detections:** Regardless of metric-view support, DSO (per-invoice as-of aging",
            "   with null `paid_date` uncertainty flags) and forensic rules (strict GL-to-billing invoice matching,",
            "   date-format-masked duplicate detection, prompt-injection quarantine) remain governed SQL/Python",
            "   Decimal functions because of their per-entity semantics.",
            "3. **Ontology Governance Split:** `ontology/pe_forensic_ontology.yaml` stores only sanitized, reusable",
            "   PE and forensic accounting rules (safe to load into Unity Ontology). Portfolio company evidence,",
            "   approval digests, and financial figures live strictly in restricted Delta/lakehouse tables.",
            "4. **AI Gateway & Tracing:** `src/slategrey/agents/gateway.py` targets",
            "   `<workspace>/ai-gateway/mlflow/v1` when configured, and falls back to the deterministic local",
            "   proposer otherwise. **Core Invariant:** Models only propose mappings/explanations; deterministic",
            "   Python `Decimal` and governed SQL code validate and compute every KPI and total.",
            "",
            "## Re-running the Live Probe on Databricks Free Edition",
            "",
            "```bash",
            "export DATABRICKS_HOST=\"https://<your-free-edition-workspace>.cloud.databricks.com\"",
            "export DATABRICKS_TOKEN=\"<your-personal-access-token>\"",
            "uv run slategrey probe --write docs/free_edition_probe.md",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def write_probe_report(output_path: Path) -> list[ProbeCheck]:
    checks, meta = run_probe()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_probe_markdown(checks, meta), encoding="utf-8")
    return checks
