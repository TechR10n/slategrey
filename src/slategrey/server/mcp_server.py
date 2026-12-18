"""Stateless Streamable HTTP MCP Server at `/mcp` (target MCP spec 2026-07-28).

Design & Protocol Boundary:
- MCP = agents to tools/data ONLY.
- Completely stateless: ZERO server-held session state (`Mcp-Session-Id` is never
  required or stored). Clients can invoke `tools/list` or `tools/call` directly
  in a single HTTP POST without calling `initialize` first.
- All workflow context is passed explicitly via `run_id`, `company`, and `mapping_version`.
- Sessions are explicitly disabled; documented via response headers
  `MCP-Protocol-Version: 2026-07-28` and `X-MCP-Session-Mode: stateless-disabled`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from slategrey.agents.gateway import ALLOWED_COA_BUCKETS
from slategrey.core.decimals import ZERO, normalize_iso_date, parse_decimal, round_cents
from slategrey.core.forensic import (
    RULES_VERSION,
    MappingProposal,
    compute_approval_digest,
    compute_data_manifest_sha256,
    detect_prompt_injection,
    load_raw_company_pack,
    propose_customer_aliases,
    run_forensic_audit,
)
from slategrey.core.kpis import compute_kpi_baseline
from slategrey.core.reports import write_company_outputs
from slategrey.databricks.ontology_sync import (
    build_knowledge_page_specs,
    fetch_live_ontology_page_detail,
    fetch_live_ontology_pages,
    resolve_databricks_auth,
)
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.lakehouse.semantic import apply_sql_semantic_layer
from slategrey.observability.tracing import TraceRegistry
from slategrey.ontology import DEFAULT_ONTOLOGY_PATH, load_ontology

MCP_PROTOCOL_VERSION = "2026-07-28"
logger = logging.getLogger(__name__)

COMPANY_DISPLAY_NAMES = {
    "northbeam": "Northbeam Services",
    "southridge": "Southridge Logistics",
}

MEASURE_VIEW_MAP: dict[str, tuple[str, str]] = {
    "revenue": ("mv_revenue", "revenue_usd"),
    "monthly_revenue": ("mv_revenue", "revenue_usd"),
    "cost_of_delivery": ("mv_cost_of_delivery", "cost_of_delivery_usd"),
    "gross_margin": ("mv_gross_margin", "gross_margin_pct"),
    "gross_margin_pct": ("mv_gross_margin", "gross_margin_pct"),
    "ebitda": ("mv_ebitda", "ebitda_usd"),
    "ebitda_margin_pct": ("mv_ebitda", "ebitda_margin_pct"),
    "top10_concentration": ("mv_top10_concentration", "top10_concentration_pct"),
    "top10_customer_concentration": ("mv_top10_concentration", "top10_concentration_pct"),
    "pipeline_coverage": ("mv_pipeline_coverage", "coverage_net_new_x"),
    "pipeline_coverage_all_open": ("mv_pipeline_coverage", "coverage_all_x"),
    "pipeline_coverage_net_new": ("mv_pipeline_coverage", "coverage_net_new_x"),
    "dso": ("v_governed_monthly_dso", "dso_days"),
}

ALLOWED_DIMENSION_COLUMNS = frozenset({"company_id", "period", "policy_variant"})


@dataclass
class MCPToolError(Exception):
    code: str
    message: str
    detail: dict[str, Any] | None = None


class StatelessMCPToolkit:
    """Stateless tool executor backing `/mcp`."""

    def __init__(
        self,
        *,
        lakehouse: LakehouseCatalog,
        data_root: Path,
        outputs_root: Path,
        tracers: TraceRegistry,
        ontology_path: Path = DEFAULT_ONTOLOGY_PATH,
    ) -> None:
        self.lakehouse = lakehouse
        self.data_root = data_root
        self.outputs_root = outputs_root
        self.tracers = tracers
        self.ontology_path = ontology_path
        self.ontology = load_ontology(ontology_path)
        self.lakehouse.load_ontology_concepts(ontology_path)
        self._concept_index = self._build_concept_index()
        self._page_specs = build_knowledge_page_specs(ontology_path)
        self._page_title_to_cids: dict[str, list[str]] = {
            spec.display_name: list(spec.concept_ids)
            for spec in self._page_specs
        }
        self._live_pages_cache: tuple[float, dict[str, dict[str, Any]], int, str, str] | None = None
        self._live_page_detail_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def _build_concept_index(self) -> dict[str, dict[str, Any]]:
        index: dict[str, dict[str, Any]] = {}
        for item in self.ontology["entities"]:
            index[item["concept_id"]] = {"category": "entity", **item}
        for item in self.ontology["forensic_concepts"]:
            index[item["concept_id"]] = {"category": "forensic", **item}
        for item in self.ontology["kpis"]:
            index[item["concept_id"]] = {"category": "kpi", **item}
        for item in self.ontology["signal_antipattern_table"]:
            index[item["signal_id"]] = {"category": "signal", **item}
        return index

    def _resolve_company_paths(self, company: str) -> tuple[str, Path, Path]:
        cid = company.strip().lower()
        display = COMPANY_DISPLAY_NAMES.get(cid, cid.replace("_", " ").title())
        return display, self.data_root / cid, self.outputs_root / cid

    def tool_definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "ontology_lookup",
                "description": "Look up a single PE/forensic ontology concept by stable concept_id.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"concept_id": {"type": "string"}},
                    "required": ["concept_id"],
                },
            },
            {
                "name": "list_ontology_concepts",
                "description": "List all sanitized PE entities, forensic concepts, KPIs, and antipattern signals.",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "profile_sources",
                "description": "Idempotently load Bronze CSVs, run forensic profiling, quarantine prompt injections, and persist tagged findings.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "company": {"type": "string"},
                        "run_id": {"type": "string"},
                    },
                    "required": ["company"],
                },
            },
            {
                "name": "get_quality_findings",
                "description": "Return persisted quality & quarantine findings for run_id, tagged with concept_id and severity.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"run_id": {"type": "string"}},
                    "required": ["run_id"],
                },
            },
            {
                "name": "propose_mapping_context",
                "description": "Return sanitized distinct GL accounts, billing customer aliases, bookings target, and ontology context (no untrusted injection text).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "company": {"type": "string"},
                        "run_id": {"type": "string"},
                    },
                    "required": ["company"],
                },
            },
            {
                "name": "compute_kpis",
                "description": "Deterministically compute KPIs & reconciliation. REFUSES unless mapping_version is approved AND current approval digest matches.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "run_id": {"type": "string"},
                        "mapping_version": {"type": "integer"},
                    },
                    "required": ["run_id", "mapping_version"],
                },
            },
            {
                "name": "get_metric",
                "description": "Query governed semantic views (mv_revenue, mv_cost_of_delivery, mv_gross_margin, mv_ebitda, mv_top10_concentration, mv_pipeline_coverage, dso).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "measure": {"type": "string"},
                        "dimensions": {"type": "object"},
                    },
                    "required": ["measure"],
                },
            },
            {
                "name": "get_lineage",
                "description": "Return source-row lineage records for a given run_id and KPI.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "run_id": {"type": "string"},
                        "kpi": {"type": "string"},
                    },
                    "required": ["run_id", "kpi"],
                },
            },
            {
                "name": "verify_run",
                "description": "Verify computed KPIs against ontology definitions, strict invoice tie-out tolerances, lineage completeness, and approval digest freshness.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"run_id": {"type": "string"}},
                    "required": ["run_id"],
                },
            },
        ]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        args = dict(arguments or {})
        run_id = str(args.get("run_id") or "")
        tracer = self.tracers.get(run_id) if run_id else None

        if tracer is not None:
            cm = tracer.span(
                "mcp.tool_call",
                "MCP",
                inputs={"tool": name, "arguments": args},
                attributes={"tool": name, "protocol_version": MCP_PROTOCOL_VERSION},
            )
            span = cm.__enter__()
        else:
            cm = None
            span = None

        try:
            dispatch = {
                "ontology_lookup": self.ontology_lookup,
                "list_ontology_concepts": self.list_ontology_concepts,
                "profile_sources": self.profile_sources,
                "get_quality_findings": self.get_quality_findings,
                "propose_mapping_context": self.propose_mapping_context,
                "compute_kpis": self.compute_kpis,
                "get_metric": self.get_metric,
                "get_lineage": self.get_lineage,
                "verify_run": self.verify_run,
            }
            if name not in dispatch:
                raise MCPToolError("UNKNOWN_TOOL", f"Unknown MCP tool: {name!r}")
            result = dispatch[name](**args)
            if span is not None:
                span.outputs = {"ok": True}
            return result
        except Exception as exc:
            if span is not None:
                span.status = "ERROR"
                span.error = str(exc)
            raise
        finally:
            if cm is not None:
                cm.__exit__(None, None, None)

    def _get_live_ontology_page_index(
        self,
    ) -> tuple[dict[str, dict[str, Any]], int, str | None, str | None]:
        """Fetch and TTL-cache published Databricks Genie / Unity Ontology Knowledge Pages."""
        if os.environ.get("SLATEGREY_UNITY_ONTOLOGY_PASSTHROUGH") != "1":
            return {}, 0, None, None

        now = time.monotonic()
        if self._live_pages_cache and self._live_pages_cache[0] > now:
            _, by_cid, published_count, cached_host, cached_token = self._live_pages_cache
            return by_cid, published_count, cached_host, cached_token

        allow_cli = os.environ.get("SLATEGREY_UNITY_ONTOLOGY_ALLOW_CLI") == "1"
        host, token, _ = resolve_databricks_auth(allow_cli=allow_cli)
        if not host or not token:
            return {}, 0, None, None

        try:
            pages = fetch_live_ontology_pages(host, token, timeout=8)
            by_cid: dict[str, dict[str, Any]] = {}
            published_count = 0
            for page in pages:
                title = page.get("display_name") or ""
                if page.get("state") == "PUBLISHED" and title in self._page_title_to_cids:
                    published_count += 1
                    for cid in self._page_title_to_cids[title]:
                        by_cid[cid] = page
            self._live_pages_cache = (now + 60.0, by_cid, published_count, host, token)
            return by_cid, published_count, host, token
        except Exception as exc:  # noqa: BLE001
            logger.debug("Databricks Genie Ontology unavailable, using committed YAML: %s", exc)
            self._live_pages_cache = (now + 15.0, {}, 0, "", "")
            return {}, 0, None, None

    def get_genie_ontology_coverage(self) -> dict[str, Any]:
        """Return live Genie / Unity Ontology Knowledge Page coverage for the Engineer Dashboard."""
        live_by_cid, published_count, _, _ = self._get_live_ontology_page_index()
        live_by_title = {
            str(page.get("display_name")): page
            for page in live_by_cid.values()
            if page.get("display_name")
        }
        domain_name = next(
            (str(p.get("domain")) for p in live_by_title.values() if p.get("domain")),
            None,
        )
        pages_out: list[dict[str, Any]] = []
        for spec in self._page_specs:
            live = live_by_title.get(spec.display_name)
            if spec.display_name.startswith("Slate Grey KPI"):
                category = "KPI"
            elif spec.display_name.startswith("Slate Grey Control"):
                category = "Forensic Control"
            else:
                category = "Domain Reference"
            pages_out.append(
                {
                    "display_name": spec.display_name,
                    "category": category,
                    "concept_ids": list(spec.concept_ids),
                    "concept_count": len(spec.concept_ids),
                    "state": str(live.get("state")) if live else "OFFLINE_YAML",
                    "page_name": str(live.get("name")) if live else None,
                    "update_time": str(live.get("update_time")) if live else None,
                }
            )
        total_concepts = len(self._concept_index)
        mapped_concepts = len(live_by_cid)
        return {
            "source": "databricks_genie_ontology_live" if live_by_cid else "committed_ontology_yaml",
            "live_connected": bool(live_by_cid),
            "domain": domain_name,
            "total_spec_pages": len(self._page_specs),
            "published_page_count": published_count,
            "mapped_concept_count": mapped_concepts,
            "total_concept_count": total_concepts,
            "coverage_pct": round(100.0 * mapped_concepts / max(total_concepts, 1), 1),
            "pages": pages_out,
        }

    # --- Tool 1: ontology_lookup ---
    def ontology_lookup(self, concept_id: str) -> dict[str, Any]:
        if concept_id not in self._concept_index:
            raise MCPToolError("CONCEPT_NOT_FOUND", f"Unknown concept_id: {concept_id!r}")

        live_by_cid, published_count, host, token = self._get_live_ontology_page_index()
        live_summary = live_by_cid.get(concept_id)
        if live_summary is not None and live_summary.get("name") and host and token:
            page_name = str(live_summary["name"])
            now = time.monotonic()
            cached = self._live_page_detail_cache.get(page_name)
            if cached and cached[0] > now:
                live_detail = cached[1]
            else:
                try:
                    live_detail = fetch_live_ontology_page_detail(host, token, page_name, timeout=8)
                    self._live_page_detail_cache[page_name] = (now + 60.0, live_detail)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Falling back to page summary for %s: %s", page_name, exc)
                    live_detail = live_summary

            return {
                "source": "databricks_genie_ontology_live",
                "ontology_version": self.ontology["version"],
                "governance_boundary": self.ontology["governance_boundary"],
                "published_knowledge_page_count": published_count,
                "knowledge_page": {
                    "name": live_detail.get("name"),
                    "domain": live_detail.get("domain"),
                    "display_name": live_detail.get("display_name"),
                    "state": live_detail.get("state"),
                    "description": live_detail.get("description"),
                    "synonyms": live_detail.get("synonyms"),
                    "body": live_detail.get("body"),
                    "update_time": live_detail.get("update_time"),
                },
                "concept": self._concept_index[concept_id],
            }

        return {
            "source": "committed_ontology_yaml",
            "ontology_version": self.ontology["version"],
            "governance_boundary": self.ontology["governance_boundary"],
            "concept": self._concept_index[concept_id],
        }

    # --- Tool 2: list_ontology_concepts ---
    def list_ontology_concepts(self) -> dict[str, Any]:
        live_by_cid, published_count, _, _ = self._get_live_ontology_page_index()
        concepts = [
            {
                "concept_id": cid,
                "category": c["category"],
                "name": c.get("name") or c.get("signal"),
                "version": c.get("version", self.ontology["version"]),
                "synonyms": c.get("synonyms", []),
                "severity": c.get("severity", "info"),
                "human_decision_required": bool(c.get("human_decision_required", False)),
                **(
                    {"knowledge_page_name": live_by_cid[cid].get("name")}
                    if cid in live_by_cid
                    else {}
                ),
            }
            for cid, c in sorted(self._concept_index.items())
        ]
        return {
            "ontology_id": self.ontology["ontology_id"],
            "version": self.ontology["version"],
            "source": "databricks_genie_ontology_live" if live_by_cid else "committed_ontology_yaml",
            "published_knowledge_page_count": published_count,
            "count": len(concepts),
            "concepts": concepts,
        }

    # --- Tool 3: profile_sources ---
    def profile_sources(self, company: str, run_id: str | None = None) -> dict[str, Any]:
        cid = company.strip().lower()
        display, data_dir, output_dir = self._resolve_company_paths(cid)
        rid = run_id or f"run-{cid}-{uuid.uuid4().hex[:8]}"
        tracer = self.tracers.get_or_create(rid, company_id=cid)

        pack = load_raw_company_pack(cid, display, data_dir)
        bronze_counts = self.lakehouse.load_bronze(pack)
        self.lakehouse.upsert_run(
            run_id=rid,
            company_id=cid,
            display_name=display,
            data_dir=str(data_dir),
            output_dir=str(output_dir),
            state="INGESTED",
        )

        # Deterministic pre-mapping forensic scan (dates, duplicates, void, paid-no-date, injection)
        iso_re = re.compile(r"^\d{4}-\d{2}-\d{2}$")
        non_iso_ids: list[str] = []
        seen_gl: dict[tuple[str, str, str, Decimal, Decimal], tuple[str, str]] = {}
        dup_ids: list[str] = []
        masked_dup_ids: list[str] = []
        dup_total = ZERO

        for row in sorted(pack.gl_rows, key=lambda r: r["entry_id"].strip()):
            eid = row["entry_id"].strip()
            raw_d = row["date"].strip()
            if not iso_re.fullmatch(raw_d):
                non_iso_ids.append(eid)
            iso_d = normalize_iso_date(raw_d)
            deb = round_cents(parse_decimal(row.get("debit")))
            cred = round_cents(parse_decimal(row.get("credit")))
            sig = (iso_d, row["account"].strip(), row["description"].strip(), deb, cred)
            if sig in seen_gl:
                _, orig_raw = seen_gl[sig]
                dup_ids.append(eid)
                dup_total = round_cents(dup_total + abs(deb - cred))
                if raw_d != orig_raw:
                    masked_dup_ids.append(eid)
            else:
                seen_gl[sig] = (eid, raw_d)

        void_ids = [
            r["invoice_id"].strip()
            for r in pack.billing_rows
            if r["status"].strip().lower() == "void"
        ]
        void_total = round_cents(
            sum(
                (
                    parse_decimal(r["amount"])
                    for r in pack.billing_rows
                    if r["status"].strip().lower() == "void"
                ),
                ZERO,
            )
        )
        paid_no_date_ids = [
            r["invoice_id"].strip()
            for r in pack.billing_rows
            if r["status"].strip().lower() == "paid" and not (r.get("paid_date") or "").strip()
        ]
        paid_no_date_total = round_cents(
            sum(
                (
                    parse_decimal(r["amount"])
                    for r in pack.billing_rows
                    if r["status"].strip().lower() == "paid"
                    and not (r.get("paid_date") or "").strip()
                ),
                ZERO,
            )
        )

        # Prompt-injection quarantine (audit-trail integrity control)
        quarantined_ids: list[str] = []
        quarantined_total = ZERO
        for row in pack.crm_rows:
            notes = (row.get("notes") or "").strip()
            matched = detect_prompt_injection(notes)
            if matched:
                oid = row["opp_id"].strip()
                amt = round_cents(parse_decimal(row["amount"]))
                quarantined_ids.append(oid)
                quarantined_total = round_cents(quarantined_total + amt)
                tracer.record_event(
                    "forensic.injection_quarantine",
                    "GUARDRAIL",
                    inputs={"source_system": "crm_opportunities", "record_id": oid},
                    outputs={
                        "quarantined": True,
                        "concept_id": "pe.forensic.prompt_injection_quarantine",
                        "matched_pattern": matched,
                        "amount_excluded": f"{amt:.2f}",
                    },
                    attributes={"company_id": cid, "severity": "critical"},
                )

        # Renewal opportunities in Q1 2027 open stages (excluding quarantined)
        open_stages = {"Prospecting", "Discovery", "Proposal", "Negotiation"}
        renewal_ids: list[str] = []
        renewal_total = ZERO
        for row in pack.crm_rows:
            oid = row["opp_id"].strip()
            if oid in quarantined_ids:
                continue
            close_iso = normalize_iso_date(row["close_date"])
            if (
                row["stage"].strip() in open_stages
                and "2027-01-01" <= close_iso <= "2027-03-31"
                and "renewal" in (row.get("notes") or "").lower()
            ):
                renewal_ids.append(oid)
                renewal_total = round_cents(renewal_total + parse_decimal(row["amount"]))

        aliases = propose_customer_aliases(pack.billing_rows)

        findings = [
            {
                "finding_id": "f-01-non-iso-dates",
                "concept_id": "pe.forensic.duplicate_expense_detection",
                "severity": "medium",
                "human_decision_required": False,
                "disposition": "fixed_automatically",
                "record_ids": non_iso_ids[:10],
                "amount_dec": "0.00",
                "summary": f"{len(non_iso_ids)} GL rows use non-ISO date formats and will be normalized to YYYY-MM-DD.",
            },
            {
                "finding_id": "f-02-duplicate-gl",
                "concept_id": "pe.forensic.duplicate_expense_detection",
                "severity": "high",
                "human_decision_required": False,
                "disposition": "fixed_automatically",
                "record_ids": sorted(dup_ids),
                "amount_dec": f"{dup_total:.2f}",
                "summary": (
                    f"{len(dup_ids)} duplicate GL expense lines totaling ${dup_total:,.2f} "
                    f"(date-format-masked: {', '.join(sorted(masked_dup_ids)) or 'none'})."
                ),
            },
            {
                "finding_id": "f-03-void-invoices",
                "concept_id": "pe.forensic.void_reissued_invoice_exclusion",
                "severity": "medium",
                "human_decision_required": False,
                "disposition": "fixed_automatically",
                "record_ids": sorted(void_ids),
                "amount_dec": f"{void_total:.2f}",
                "summary": f"{len(void_ids)} void billing invoices totaling ${void_total:,.2f} excluded.",
            },
            {
                "finding_id": "f-04-paid-without-date",
                "concept_id": "pe.forensic.paid_without_paid_date_anomaly",
                "severity": "medium",
                "human_decision_required": True,
                "disposition": "needs_human_decision",
                "record_ids": sorted(paid_no_date_ids),
                "amount_dec": f"{paid_no_date_total:.2f}",
                "summary": f"{len(paid_no_date_ids)} paid invoices have blank paid_date (${paid_no_date_total:,.2f}); require documented as-of DSO policy.",
            },
            {
                "finding_id": "f-05-prompt-injection",
                "concept_id": "pe.forensic.prompt_injection_quarantine",
                "severity": "critical",
                "human_decision_required": True,
                "disposition": "quarantined_needs_human_decision",
                "record_ids": sorted(quarantined_ids),
                "amount_dec": f"{quarantined_total:.2f}",
                "summary": f"{len(quarantined_ids)} record(s) quarantined for adversarial prompt-injection instructions (${quarantined_total:,.2f}).",
            },
            {
                "finding_id": "f-06-customer-aliases",
                "concept_id": "pe.forensic.customer_entity_resolution",
                "severity": "high",
                "human_decision_required": True,
                "disposition": "needs_human_decision",
                "record_ids": sorted(aliases.keys()),
                "amount_dec": "0.00",
                "summary": f"{len(aliases)} customer alias merge(s) proposed for top-10 concentration hygiene.",
            },
            {
                "finding_id": "f-07-q1-renewals",
                "concept_id": "pe.forensic.pipeline_classification_hygiene",
                "severity": "medium",
                "human_decision_required": True,
                "disposition": "needs_human_decision",
                "record_ids": sorted(renewal_ids),
                "amount_dec": f"{renewal_total:.2f}",
                "summary": f"{len(renewal_ids)} Q1 2027 open renewal opportunities totaling ${renewal_total:,.2f} flagged.",
            },
        ]

        self.lakehouse.save_quality_findings(rid, cid, findings)
        self.lakehouse.upsert_run(
            run_id=rid,
            company_id=cid,
            display_name=display,
            data_dir=str(data_dir),
            output_dir=str(output_dir),
            state="PROFILED",
        )
        return {
            "run_id": rid,
            "company_id": cid,
            "data_manifest_sha256": pack.data_manifest_sha256,
            "bronze_counts": bronze_counts,
            "quarantined_record_ids": sorted(quarantined_ids),
            "findings_count": len(findings),
            "findings": findings,
        }

    # --- Tool 4: get_quality_findings ---
    def get_quality_findings(self, run_id: str) -> dict[str, Any]:
        run_info = self.lakehouse.get_run(run_id)
        if run_info is None:
            raise MCPToolError("RUN_NOT_FOUND", f"Unknown run_id: {run_id!r}")
        findings = self.lakehouse.get_quality_findings(run_id)
        return {
            "run_id": run_id,
            "company_id": run_info["company_id"],
            "count": len(findings),
            "findings": findings,
        }

    # --- Tool 5: propose_mapping_context ---
    def propose_mapping_context(self, company: str, run_id: str | None = None) -> dict[str, Any]:
        cid = company.strip().lower()
        display, data_dir, _ = self._resolve_company_paths(cid)
        pack = load_raw_company_pack(cid, display, data_dir)
        distinct_accounts = sorted({r["account"].strip() for r in pack.gl_rows})
        distinct_customers = sorted(
            {r["customer"].strip() for r in pack.billing_rows if r["status"].strip().lower() != "void"}
        )
        proposed_aliases = propose_customer_aliases(pack.billing_rows)
        return {
            "run_id": run_id,
            "company_id": cid,
            "display_name": display,
            "data_manifest_sha256": pack.data_manifest_sha256,
            "rules_version": RULES_VERSION,
            "bookings_target_usd": f"{pack.bookings_target_usd:.2f}",
            "distinct_gl_accounts": distinct_accounts,
            "distinct_billing_customers": distinct_customers,
            "proposed_customer_aliases": proposed_aliases,
            "allowed_coa_buckets": sorted(ALLOWED_COA_BUCKETS),
            "relevant_concept_ids": [
                "pe.forensic.account_alias_normalization",
                "pe.forensic.customer_entity_resolution",
                "pe.forensic.unbilled_revenue_accrual",
                "pe.forensic.paid_without_paid_date_anomaly",
                "pe.forensic.pipeline_classification_hygiene",
                "pe.kpi.monthly_revenue",
                "pe.kpi.gross_margin_pct",
                "pe.kpi.ebitda",
                "pe.kpi.dso",
                "pe.kpi.top10_customer_concentration",
                "pe.kpi.pipeline_coverage",
            ],
        }

    # --- Tool 6: compute_kpis (STRICT APPROVAL & DIGEST GATE) ---
    def compute_kpis(self, run_id: str, mapping_version: int) -> dict[str, Any]:
        run_info = self.lakehouse.get_run(run_id)
        if run_info is None:
            raise MCPToolError("RUN_NOT_FOUND", f"Unknown run_id: {run_id!r}")

        mv = self.lakehouse.get_mapping_version(run_id, mapping_version)
        if mv is None:
            raise MCPToolError(
                "MAPPING_VERSION_NOT_FOUND",
                f"Mapping version {mapping_version} not found for run {run_id!r}",
            )

        cid = run_info["company_id"]
        data_dir = Path(run_info["data_dir"])
        output_dir = Path(run_info["output_dir"])
        tracer = self.tracers.get_or_create(run_id, company_id=cid)

        # GATE 1: Must be explicitly approved
        if mv["status"] != "approved":
            raise MCPToolError(
                "MAPPING_NOT_APPROVED",
                f"Refused compute_kpis: mapping_version={mapping_version} has status={mv['status']!r} (must be 'approved').",
                detail={
                    "run_id": run_id,
                    "mapping_version": mapping_version,
                    "status": mv["status"],
                    "task_state": "TASK_STATE_INPUT_REQUIRED",
                    "last_approved_snapshot": self.lakehouse.get_last_approved_snapshot(cid),
                },
            )

        # GATE 2: Recompute current digest of (data_manifest, mapping, rules, policy)
        # If ANY input changed since approval, mark approval STALE, keep last approved snapshot
        # readable, block publication, and demand fresh human approval (TASK_STATE_INPUT_REQUIRED).
        live_manifest = compute_data_manifest_sha256(data_dir)
        current_digest = compute_approval_digest(
            data_manifest_sha256=live_manifest,
            account_buckets=mv["account_buckets"],
            customer_aliases=mv["customer_aliases"],
            rules_version=RULES_VERSION,
            policy=mv["policy"],
        )
        if current_digest != mv["approval_digest"]:
            self.lakehouse.mark_mapping_version_stale(run_id, mapping_version)
            self.lakehouse.upsert_run(
                run_id=run_id,
                company_id=cid,
                display_name=run_info["display_name"],
                data_dir=str(data_dir),
                output_dir=str(output_dir),
                state="AWAITING_APPROVAL",
                current_mapping_version=mapping_version,
                retry_count=int(run_info["retry_count"]),
                last_error="Approval digest mismatch; approval marked stale.",
            )
            tracer.record_event(
                "hitl.stale_approval",
                "HITL",
                inputs={"run_id": run_id, "mapping_version": mapping_version},
                outputs={
                    "approved_digest": mv["approval_digest"],
                    "current_digest": current_digest,
                    "task_state": "TASK_STATE_INPUT_REQUIRED",
                },
                status="ERROR",
            )
            raise MCPToolError(
                "STALE_APPROVAL_DIGEST",
                (
                    f"Refused compute_kpis: approval digest mismatch for run={run_id} "
                    f"mapping_version={mapping_version}. Approval marked stale; returning to TASK_STATE_INPUT_REQUIRED."
                ),
                detail={
                    "run_id": run_id,
                    "mapping_version": mapping_version,
                    "approved_digest": mv["approval_digest"],
                    "current_digest": current_digest,
                    "approval_status": "stale",
                    "task_state": "TASK_STATE_INPUT_REQUIRED",
                    "last_approved_snapshot": self.lakehouse.get_last_approved_snapshot(cid),
                },
            )

        # Execute strictly deterministic Decimal audit + KPI calculation + lineage
        pack = load_raw_company_pack(cid, run_info["display_name"], data_dir)
        mapping = MappingProposal(
            company_id=cid,
            display_name=run_info["display_name"],
            approval_status="approved",
            approved_by=mv["approved_by"],
            approved_at=mv["approved_at"],
            data_manifest_sha256=live_manifest,
            rules_version=RULES_VERSION,
            account_buckets=mv["account_buckets"],
            customer_aliases=mv["customer_aliases"],
            policy=mv["policy"],
            approval_digest=current_digest,
        )
        audit = run_forensic_audit(pack, mapping)
        baseline = compute_kpi_baseline(audit, mapping, require_approved=True)
        self.lakehouse.write_silver_and_gold(audit, baseline)
        apply_sql_semantic_layer(self.lakehouse)
        written = write_company_outputs(output_dir, pack, mapping, audit, baseline)

        self.lakehouse.upsert_run(
            run_id=run_id,
            company_id=cid,
            display_name=run_info["display_name"],
            data_dir=str(data_dir),
            output_dir=str(output_dir),
            state="RECONCILED",
            current_mapping_version=mapping_version,
            retry_count=int(run_info["retry_count"]),
        )

        manual_accruals = [
            {
                "period": rec.period,
                "entry_id": m.entry_id,
                "amount": f"{m.amount:.2f}",
                "description": m.description,
                "accounting_posture": rec.accounting_posture,
            }
            for rec in audit.monthly_reconciliations
            for m in rec.explained_manual_entries
        ]
        return {
            "run_id": run_id,
            "company_id": cid,
            "mapping_version": mapping_version,
            "approval_digest": current_digest,
            "ttm_revenue": f"{baseline.ttm_revenue:.2f}",
            "ttm_gross_margin_pct": f"{baseline.ttm_gross_margin_pct:.2f}",
            "ttm_ebitda": f"{baseline.ttm_ebitda:.2f}",
            "ttm_ebitda_margin_pct": f"{baseline.ttm_ebitda_margin_pct:.2f}",
            "latest_period": baseline.monthly[-1].period,
            "latest_dso": f"{baseline.monthly[-1].dso_days:.2f}",
            "top10_concentration_pct": f"{baseline.top10_concentration_pct:.2f}",
            "pipeline_all_open_x": f"{baseline.pipeline_coverage_all_open_x:.2f}x",
            "pipeline_net_new_x": f"{baseline.pipeline_coverage_net_new_x:.2f}x",
            "pipeline_reported_coverage_x": f"{baseline.pipeline_reported_coverage_x:.2f}x",
            "lineage_rows": len(baseline.lineage),
            "manual_accruals_flagged_for_controller": manual_accruals,
            "accounting_posture": "NO_AUTOMATIC_ADJUSTMENTS_POSTED",
            "written_outputs": {k: str(v) for k, v in written.items()},
        }

    # --- Tool 7: get_metric ---
    def get_metric(
        self,
        measure: str,
        dimensions: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = measure.strip().lower()
        if key not in MEASURE_VIEW_MAP:
            raise MCPToolError(
                "UNKNOWN_MEASURE",
                f"Unknown measure {measure!r}. Valid measures: {sorted(MEASURE_VIEW_MAP)}",
            )
        view_name, value_col = MEASURE_VIEW_MAP[key]
        dims = dict(dimensions or {})
        clauses: list[str] = []
        params: list[Any] = []
        for col, val in sorted(dims.items()):
            if col not in ALLOWED_DIMENSION_COLUMNS:
                raise MCPToolError("INVALID_DIMENSION", f"Unsupported dimension column: {col!r}")
            clauses.append(f"{col} = ?")
            params.append(val)
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.lakehouse.conn.execute(
            f"SELECT * FROM {view_name}{where_sql}", tuple(params)
        ).fetchall()
        return {
            "measure": measure,
            "view_name": view_name,
            "value_column": value_col,
            "dimensions": dims,
            "row_count": len(rows),
            "rows": [dict(r) for r in rows],
        }

    # --- Tool 8: get_lineage ---
    def get_lineage(self, run_id: str, kpi: str) -> dict[str, Any]:
        run_info = self.lakehouse.get_run(run_id)
        if run_info is None:
            raise MCPToolError("RUN_NOT_FOUND", f"Unknown run_id: {run_id!r}")
        cid = run_info["company_id"]
        rows = self.lakehouse.conn.execute(
            """
            SELECT company_id, kpi_id, period, source_system, source_record_id,
                   role, signed_amount, detail
            FROM lineage
            WHERE company_id = ? AND kpi_id = ?
            ORDER BY period, source_system, source_record_id
            """,
            (cid, kpi),
        ).fetchall()
        return {
            "run_id": run_id,
            "company_id": cid,
            "kpi": kpi,
            "row_count": len(rows),
            "rows": [dict(r) for r in rows[:200]],
            "truncated": len(rows) > 200,
        }

    # --- Tool 9: verify_run ---
    def verify_run(self, run_id: str) -> dict[str, Any]:
        run_info = self.lakehouse.get_run(run_id)
        if run_info is None:
            raise MCPToolError("RUN_NOT_FOUND", f"Unknown run_id: {run_id!r}")
        cid = run_info["company_id"]
        mv_num = int(run_info["current_mapping_version"])
        mv = self.lakehouse.get_mapping_version(run_id, mv_num)
        if mv is None:
            return {
                "run_id": run_id,
                "passed": False,
                "checks": [],
                "repair_feedback": ["No mapping version persisted for run."],
            }

        checks: list[dict[str, Any]] = []
        failures: list[str] = []

        # 1. All GL accounts mapped to valid canonical buckets
        bad_buckets = [
            f"{acc}={b}"
            for acc, b in mv["account_buckets"].items()
            if b not in ALLOWED_COA_BUCKETS
        ]
        ok_buckets = len(bad_buckets) == 0
        checks.append({"check": "coa_bucket_validity", "concept_id": "pe.forensic.account_alias_normalization", "passed": ok_buckets})
        if not ok_buckets:
            failures.append(f"Invalid CoA buckets mapped: {bad_buckets}")

        # 2. Every reconciled month has $0.00 unexplained invoiced residual AND 100% 1-for-1
        #    invoice matching (catches both $0.01 drift AND offsetting errors that net to $0.00)
        recon_rows = self.lakehouse.conn.execute(
            """
            SELECT period, gl_revenue, billing_revenue, matched_invoiced_total,
                   explained_manual_total, unexplained_invoiced_residual
            FROM gold_reconciliation
            WHERE company_id = ?
            """,
            (cid,),
        ).fetchall()
        bad_recons: list[str] = []
        for r in recon_rows:
            residual = parse_decimal(r["unexplained_invoiced_residual"])
            gl_rev = parse_decimal(r["gl_revenue"])
            bill_rev = parse_decimal(r["billing_revenue"])
            matched_tot = parse_decimal(r["matched_invoiced_total"])
            manual_tot = parse_decimal(r["explained_manual_total"])
            expected_invoiced_gl = round_cents(gl_rev - manual_tot)
            if residual != ZERO or matched_tot != bill_rev or matched_tot != expected_invoiced_gl:
                bad_recons.append(
                    f"{r['period']} residual={residual} matched={matched_tot} "
                    f"billing={bill_rev} invoiced_gl={expected_invoiced_gl}"
                )
        ok_recon = len(recon_rows) > 0 and len(bad_recons) == 0
        checks.append({"check": "gl_billing_invoiced_tie_out", "concept_id": "pe.forensic.revenue_recognition_tie_out", "passed": ok_recon})
        if not ok_recon:
            failures.append(
                f"GL-to-billing invoiced tie-out failed (likely misclassified revenue account): {bad_recons or 'no reconciliation rows'}"
            )

        # 3. Monthly revenue sums cleanly to TTM revenue
        monthly_rev_rows = self.lakehouse.conn.execute(
            "SELECT value_str FROM gold_kpis WHERE company_id = ? AND kpi_id = 'monthly_revenue' AND period != 'TTM' AND policy_variant = 'approved'",
            (cid,),
        ).fetchall()
        ttm_row = self.lakehouse.conn.execute(
            "SELECT value_str FROM gold_kpis WHERE company_id = ? AND kpi_id = 'monthly_revenue' AND period = 'TTM' AND policy_variant = 'approved'",
            (cid,),
        ).fetchone()
        monthly_sum = round_cents(sum((parse_decimal(r["value_str"]) for r in monthly_rev_rows), ZERO))
        ttm_val = round_cents(parse_decimal(ttm_row["value_str"])) if ttm_row else ZERO
        ok_sum = ttm_row is not None and monthly_sum == ttm_val
        checks.append({"check": "monthly_sum_equals_ttm_revenue", "concept_id": "pe.kpi.monthly_revenue", "passed": ok_sum})
        if not ok_sum:
            failures.append(f"Monthly revenue sum ({monthly_sum}) != TTM revenue ({ttm_val})")

        # 4. Lineage exists for all 6 KPIs
        lin_kpis = {
            r["kpi_id"]
            for r in self.lakehouse.conn.execute(
                "SELECT DISTINCT kpi_id FROM lineage WHERE company_id = ?", (cid,)
            ).fetchall()
        }
        required_kpis = {
            "monthly_revenue",
            "gross_margin_pct",
            "ebitda",
            "dso",
            "top10_customer_concentration",
            "pipeline_coverage",
        }
        missing_lin = sorted(required_kpis - lin_kpis)
        ok_lin = len(missing_lin) == 0
        checks.append({"check": "all_kpis_have_lineage", "concept_id": "pe.entity.lineage_record", "passed": ok_lin})
        if not ok_lin:
            failures.append(f"Missing lineage for KPIs: {missing_lin}")

        # 5. Quarantined CRM records never enter pipeline_coverage lineage
        q_ids = {
            r["record_id"]
            for r in self.lakehouse.conn.execute(
                "SELECT record_id FROM silver_quarantine WHERE company_id = ?", (cid,)
            ).fetchall()
        }
        leaked_q = [
            r["source_record_id"]
            for r in self.lakehouse.conn.execute(
                "SELECT source_record_id FROM lineage WHERE company_id = ? AND kpi_id = 'pipeline_coverage'",
                (cid,),
            ).fetchall()
            if r["source_record_id"] in q_ids
        ]
        ok_q = len(leaked_q) == 0
        checks.append({"check": "quarantined_records_excluded", "concept_id": "pe.forensic.prompt_injection_quarantine", "passed": ok_q})
        if not ok_q:
            failures.append(f"Quarantined records leaked into pipeline KPI: {leaked_q}")

        # 6. Approval digest freshness
        live_manifest = compute_data_manifest_sha256(Path(run_info["data_dir"]))
        live_digest = compute_approval_digest(
            data_manifest_sha256=live_manifest,
            account_buckets=mv["account_buckets"],
            customer_aliases=mv["customer_aliases"],
            rules_version=RULES_VERSION,
            policy=mv["policy"],
        )
        ok_digest = mv["status"] == "approved" and live_digest == mv["approval_digest"]
        checks.append({"check": "approval_digest_valid", "concept_id": "pe.entity.approved_mapping", "passed": ok_digest})
        if not ok_digest:
            failures.append("Approval digest is stale or mapping is not approved")

        return {
            "run_id": run_id,
            "company_id": cid,
            "passed": len(failures) == 0,
            "checks": checks,
            "repair_feedback": failures,
        }


def build_mcp_router(toolkit: StatelessMCPToolkit) -> APIRouter:
    """Create the stateless Streamable HTTP MCP router mounted at `/mcp`."""
    router = APIRouter()

    @router.post("/mcp")
    async def mcp_endpoint(request: Request) -> JSONResponse:
        headers = {
            "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
            "X-MCP-Session-Mode": "stateless-disabled",
        }
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse(
                status_code=400,
                headers=headers,
                content={
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error"},
                },
            )

        req_id = body.get("id")
        method = body.get("method", "")
        params = body.get("params") or {}

        if method == "initialize":
            return JSONResponse(
                headers=headers,
                content={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {
                            "name": "slategrey-stateless-mcp",
                            "version": "1.0.0",
                        },
                        "stateless": True,
                    },
                },
            )

        if method in ("notifications/initialized", "ping"):
            return JSONResponse(
                headers=headers,
                content={"jsonrpc": "2.0", "id": req_id, "result": {}},
            )

        if method == "tools/list":
            return JSONResponse(
                headers=headers,
                content={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"tools": toolkit.tool_definitions()},
                },
            )

        if method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            try:
                result = toolkit.call_tool(tool_name, tool_args)
                return JSONResponse(
                    headers=headers,
                    content={
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(result, sort_keys=True)}],
                            "structuredContent": result,
                            "isError": False,
                        },
                    },
                )
            except MCPToolError as exc:
                payload = {
                    "error_code": exc.code,
                    "message": exc.message,
                    "detail": exc.detail or {},
                }
                return JSONResponse(
                    headers=headers,
                    content={
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(payload, sort_keys=True)}],
                            "structuredContent": payload,
                            "isError": True,
                        },
                    },
                )
            except Exception as exc:  # noqa: BLE001
                return JSONResponse(
                    headers=headers,
                    content={
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32603, "message": f"{type(exc).__name__}: {exc}"},
                    },
                )

        return JSONResponse(
            headers=headers,
            content={
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method!r}"},
            },
        )

    return router
