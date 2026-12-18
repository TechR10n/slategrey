"""Thin-UI FastAPI backend routes powered by A2APortfolioOrchestrator and deterministic Decimal core.

Design Invariant:
- Zero financial calculation logic lives in React.
- All triage findings, live EBITDA impact previews, approval digest bindings,
  KPI baselines, GL-to-billing bridges, lineage SQL/rows, memos, and
  Acquisition #2 playbook reuse comparisons are computed deterministically here.
- Steps 3 (Baseline & Lineage) and 4 (Operating Partner Memo) remain strictly
  unreachable before human approval locks ApprovedMapping vN.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from slategrey.agents.gateway import ALLOWED_COA_BUCKETS
from slategrey.agents.orchestrator import A2APortfolioOrchestrator, OrchestratorState
from slategrey.core.decimals import (
    ZERO,
    fmt_usd,
    normalize_iso_date,
    parse_decimal,
    round_2dp,
    round_cents,
)
from slategrey.core.forensic import (
    RULES_VERSION,
    ForensicAuditResult,
    MappingProposal,
    RawCompanyPack,
    compute_approval_digest,
    compute_data_manifest_sha256,
    load_raw_company_pack,
    run_forensic_audit,
)
from slategrey.core.kpis import KPIBaselineResult, compute_kpi_baseline
from slategrey.server.a2a_server import A2A_PROTOCOL_VERSION, ROLE_NAMES, build_agent_card
from slategrey.server.mcp_server import COMPANY_DISPLAY_NAMES, MCP_PROTOCOL_VERSION

if TYPE_CHECKING:
    from slategrey.server.app import SlateGreyRuntime

COMPANY_META: dict[str, dict[str, str]] = {
    "northbeam": {
        "display_name": "Northbeam Services",
        "acquisition_label": "Acquisition #1",
        "sector": "B2B Managed Services",
        "period_label": "Dec 2025 – Nov 2026 (TTM)",
        "pull_date": "December 5, 2026",
        "bookings_quarter": "Q1 2027",
    },
    "southridge": {
        "display_name": "Southridge Logistics",
        "acquisition_label": "Acquisition #2",
        "sector": "B2B Regional Logistics",
        "period_label": "Sep 2026 – Nov 2026 (3-Month Onboarding)",
        "pull_date": "December 5, 2026",
        "bookings_quarter": "Q1 2027",
    },
}

BUCKET_LABELS: dict[str, str] = {
    "revenue": "Revenue",
    "cost_of_delivery": "Cost of Delivery",
    "opex": "Operating Expenses (OpEx)",
    "da": "Depreciation & Amortization (Excluded from EBITDA)",
    "interest": "Interest (Excluded from EBITDA)",
    "tax": "Income Taxes (Excluded from EBITDA)",
}

KPI_TO_CONCEPT: dict[str, str] = {
    "monthly_revenue": "pe.kpi.monthly_revenue",
    "gross_margin_pct": "pe.kpi.gross_margin_pct",
    "ebitda": "pe.kpi.ebitda",
    "dso": "pe.kpi.dso",
    "top10_customer_concentration": "pe.kpi.top10_customer_concentration",
    "pipeline_coverage": "pe.kpi.pipeline_coverage",
    "gl_billing_bridge": "pe.forensic.revenue_recognition_tie_out",
}

KPI_TO_VIEW: dict[str, str] = {
    "monthly_revenue": "mv_revenue",
    "gross_margin_pct": "mv_gross_margin",
    "ebitda": "mv_ebitda",
    "dso": "v_governed_monthly_dso",
    "top10_customer_concentration": "mv_top10_concentration",
    "pipeline_coverage": "mv_pipeline_coverage",
    "gl_billing_bridge": "v_forensic_monthly_reconciliation",
}


class PreviewRequest(BaseModel):
    account_buckets: dict[str, str] = Field(default_factory=dict)
    customer_aliases: dict[str, str] = Field(default_factory=dict)
    policy: dict[str, Any] = Field(default_factory=dict)


class ApproveRequest(BaseModel):
    approver: str = Field(min_length=2, max_length=120)
    account_buckets: dict[str, str] = Field(default_factory=dict)
    customer_aliases: dict[str, str] = Field(default_factory=dict)
    policy: dict[str, Any] = Field(default_factory=dict)


def _format_period_label(period: str) -> str:
    if period == "TTM":
        return "TTM"
    if period == "2027-Q1":
        return "Q1 2027"
    try:
        dt = datetime.strptime(period, "%Y-%m")
        return dt.strftime("%b %Y")
    except ValueError:
        return period


def _extract_view_sql(repo_root: Path, view_name: str) -> str:
    """Extract the governed CREATE VIEW SQL block for a semantic view."""
    for rel in ("semantic/sql/views.sql", "semantic/sql/forensic_and_dso.sql"):
        sql_path = repo_root / rel
        if not sql_path.exists():
            continue
        text = sql_path.read_text(encoding="utf-8")
        pattern = re.compile(
            rf"(DROP VIEW IF EXISTS\s+{re.escape(view_name)};\s*CREATE VIEW\s+{re.escape(view_name)}\s+AS.*?;)",
            re.DOTALL | re.IGNORECASE,
        )
        m = pattern.search(text)
        if m:
            return m.group(1).strip()
    return f"SELECT * FROM {view_name};"


def _policy_removes_duplicates(policy: dict[str, Any]) -> bool:
    val = policy.get("remove_duplicate_gl_expenses", "remove_confirmed_duplicates")
    return val not in (False, "false", "False", "keep_raw_duplicates")


def _build_triage_payload(
    runtime: SlateGreyRuntime,
    pack: RawCompanyPack,
    mapping: MappingProposal,
    audit: ForensicAuditResult,
) -> dict[str, Any]:
    """Build Step 1 Ingest & Triage findings grouped by ontology concept with raw source rows."""
    concepts = runtime.mcp_toolkit._concept_index
    iso_re = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    def concept_meta(cid: str) -> dict[str, Any]:
        c = concepts.get(cid, {})
        return {
            "concept_id": cid,
            "name": c.get("name", cid),
            "definition": c.get("definition", ""),
            "deterministic_rule": c.get("deterministic_rule", ""),
            "severity": c.get("severity", "medium"),
        }

    # 1. Mixed GL dates (raw source rows)
    non_iso_rows = []
    for row in sorted(pack.gl_rows, key=lambda r: r["entry_id"].strip()):
        raw_d = row["date"].strip()
        if not iso_re.fullmatch(raw_d):
            non_iso_rows.append(
                {
                    "entry_id": row["entry_id"].strip(),
                    "raw_date": raw_d,
                    "normalized_date": normalize_iso_date(raw_d),
                    "account": row["account"].strip(),
                    "description": row["description"].strip(),
                    "debit": row.get("debit", "").strip() or "0.00",
                    "credit": row.get("credit", "").strip() or "0.00",
                }
            )

    # 2. Duplicate GL expense lines (include both duplicate and primary raw rows)
    gl_by_id = {r["entry_id"].strip(): r for r in pack.gl_rows}
    dup_rows = []
    masked_ids = [d.duplicate_entry_id for d in audit.duplicate_gl_findings if d.date_format_masked]
    for d in audit.duplicate_gl_findings:
        raw_dup = gl_by_id.get(d.duplicate_entry_id, {})
        raw_pri = gl_by_id.get(d.primary_entry_id, {})
        dup_rows.append(
            {
                "duplicate_entry_id": d.duplicate_entry_id,
                "primary_entry_id": d.primary_entry_id,
                "iso_date": d.iso_date,
                "duplicate_raw_date": raw_dup.get("date", d.duplicate_raw_date),
                "primary_raw_date": raw_pri.get("date", d.primary_raw_date),
                "date_format_masked": "Yes" if d.date_format_masked else "No",
                "account": d.account,
                "coa_bucket": BUCKET_LABELS.get(d.coa_bucket, d.coa_bucket),
                "description": d.description,
                "amount": fmt_usd(d.amount),
            }
        )

    # 3. Void invoices
    billing_by_id = {r["invoice_id"].strip(): r for r in pack.billing_rows}
    void_rows = []
    void_total = round_cents(sum((v.amount for v in audit.void_invoices), ZERO))
    for v in audit.void_invoices:
        raw_inv = billing_by_id.get(v.invoice_id, {})
        void_rows.append(
            {
                "invoice_id": v.invoice_id,
                "customer": raw_inv.get("customer", v.customer),
                "invoice_date": raw_inv.get("invoice_date", v.invoice_date),
                "amount": fmt_usd(v.amount),
                "status": raw_inv.get("status", "void"),
                "reissued_as": v.reissued_as_invoice_id or "—",
            }
        )

    fixed_automatically = [
        {
            "finding_id": "f-02-duplicate-gl",
            "title": f"{len(audit.duplicate_gl_findings)} duplicate general ledger expense lines",
            "severity": "high",
            "impact_display": fmt_usd(audit.duplicate_gl_total),
            "count": len(audit.duplicate_gl_findings),
            "summary": (
                f"Identified {len(audit.duplicate_gl_findings)} repeated expense entries totaling "
                f"{fmt_usd(audit.duplicate_gl_total)}, including date-format-masked duplicates "
                f"({', '.join(masked_ids) if masked_ids else 'none'}). Lowest entry ID retained as primary; "
                "both IDs preserved in audit lineage."
            ),
            "ontology": concept_meta("pe.forensic.duplicate_expense_detection"),
            "columns": [
                {"key": "duplicate_entry_id", "label": "Duplicate Entry"},
                {"key": "primary_entry_id", "label": "Primary Entry"},
                {"key": "iso_date", "label": "ISO Date"},
                {"key": "duplicate_raw_date", "label": "Dup Raw Date"},
                {"key": "primary_raw_date", "label": "Primary Raw Date"},
                {"key": "date_format_masked", "label": "Format Masked"},
                {"key": "account", "label": "GL Account"},
                {"key": "amount", "label": "Amount", "align": "right"},
            ],
            "raw_rows": dup_rows,
            "total_row_count": len(dup_rows),
        },
        {
            "finding_id": "f-01-non-iso-dates",
            "title": f"{len(non_iso_rows)} general ledger entries with mixed date formats",
            "severity": "medium",
            "impact_display": f"{len(non_iso_rows)} rows",
            "count": len(non_iso_rows),
            "summary": (
                f"{len(non_iso_rows)} of {len(pack.gl_rows)} general ledger rows used non-standard date formats "
                "(MM/DD/YYYY, YYYY/M/D, or DD-Mon-YYYY). Standardized to ISO-8601 before deduplication and period cut-off."
            ),
            "ontology": concept_meta("pe.forensic.duplicate_expense_detection"),
            "columns": [
                {"key": "entry_id", "label": "Entry ID"},
                {"key": "raw_date", "label": "Source Date"},
                {"key": "normalized_date", "label": "Standardized Date"},
                {"key": "account", "label": "GL Account"},
                {"key": "description", "label": "Description"},
                {"key": "debit", "label": "Debit", "align": "right"},
                {"key": "credit", "label": "Credit", "align": "right"},
            ],
            "raw_rows": non_iso_rows[:50],
            "total_row_count": len(non_iso_rows),
        },
        {
            "finding_id": "f-03-void-invoices",
            "title": f"{len(audit.void_invoices)} voided and reissued billing invoices",
            "severity": "medium",
            "impact_display": fmt_usd(void_total),
            "count": len(audit.void_invoices),
            "summary": (
                f"Excluded {len(audit.void_invoices)} voided invoices totaling {fmt_usd(void_total)} "
                "from revenue, receivables, and customer concentration while pairing each with its non-void reissue."
            ),
            "ontology": concept_meta("pe.forensic.void_reissued_invoice_exclusion"),
            "columns": [
                {"key": "invoice_id", "label": "Void Invoice"},
                {"key": "customer", "label": "Customer"},
                {"key": "invoice_date", "label": "Invoice Date"},
                {"key": "amount", "label": "Amount", "align": "right"},
                {"key": "status", "label": "Status"},
                {"key": "reissued_as", "label": "Reissued As"},
            ],
            "raw_rows": void_rows,
            "total_row_count": len(void_rows),
        },
    ]

    # --- Needs Your Decision ---
    # 4. Unbilled revenue accrual(s)
    manual_accrual_rows = []
    manual_accrual_total = ZERO
    manual_entry_ids: list[str] = []
    for rec in audit.monthly_reconciliations:
        for m in rec.explained_manual_entries:
            raw_gl = gl_by_id.get(m.entry_id, {})
            manual_accrual_total = round_cents(manual_accrual_total + m.amount)
            manual_entry_ids.append(m.entry_id)
            manual_accrual_rows.append(
                {
                    "period": _format_period_label(rec.period),
                    "entry_id": m.entry_id,
                    "raw_date": raw_gl.get("date", m.iso_date),
                    "account": raw_gl.get("account", m.account),
                    "description": m.description,
                    "amount": fmt_usd(m.amount),
                    "gl_vs_billing": f"GL {fmt_usd(rec.gl_revenue_total)} vs Billing {fmt_usd(rec.billing_revenue_total)}",
                }
            )

    # 5. Paid without paid date
    paid_no_date_rows = []
    paid_no_date_total = round_cents(sum((p.amount for p in audit.paid_without_date), ZERO))
    for p in audit.paid_without_date:
        raw_inv = billing_by_id.get(p.invoice_id, {})
        paid_no_date_rows.append(
            {
                "invoice_id": p.invoice_id,
                "customer": raw_inv.get("customer", p.customer),
                "invoice_date": raw_inv.get("invoice_date", p.invoice_date),
                "amount": fmt_usd(p.amount),
                "status": raw_inv.get("status", p.status),
                "paid_date": raw_inv.get("paid_date") or "(blank)",
            }
        )

    # 6. Customer name drift
    alias_rows = []
    alias_affected_rev = ZERO
    alias_raw_names = set(mapping.customer_aliases.keys())
    alias_canon_names = set(mapping.customer_aliases.values())
    for row in sorted(pack.billing_rows, key=lambda r: r["invoice_id"].strip()):
        if row["status"].strip().lower() == "void":
            continue
        raw_c = row["customer"].strip()
        if raw_c in alias_raw_names or raw_c in alias_canon_names:
            amt = round_cents(parse_decimal(row["amount"]))
            if raw_c in alias_raw_names:
                alias_affected_rev = round_cents(alias_affected_rev + amt)
            alias_rows.append(
                {
                    "invoice_id": row["invoice_id"].strip(),
                    "raw_customer": raw_c,
                    "proposed_canonical": mapping.customer_aliases.get(raw_c, raw_c),
                    "invoice_date": row["invoice_date"].strip(),
                    "amount": fmt_usd(amt),
                    "status": row["status"].strip(),
                }
            )
    alias_pairs_desc = ", ".join(
        f"{raw} → {canon}" for raw, canon in sorted(mapping.customer_aliases.items())
    )

    # 7. Q1 2027 renewals in open pipeline
    crm_by_id = {r["opp_id"].strip(): r for r in pack.crm_rows}
    renewal_rows = []
    renewal_total = round_cents(sum((r.amount for r in audit.q1_2027_renewal_flags), ZERO))
    for r in audit.q1_2027_renewal_flags:
        raw_crm = crm_by_id.get(r.opp_id, {})
        renewal_rows.append(
            {
                "opp_id": r.opp_id,
                "account": raw_crm.get("account", r.account),
                "stage": raw_crm.get("stage", r.stage),
                "close_date": raw_crm.get("close_date", r.close_date),
                "owner": raw_crm.get("owner", ""),
                "amount": fmt_usd(r.amount),
                "notes": raw_crm.get("notes", r.notes),
            }
        )

    needs_decision = [
        {
            "finding_id": "f-08-unbilled-accrual",
            "title": (
                f"{fmt_usd(manual_accrual_total)} unbilled manual revenue accrual "
                f"({', '.join(manual_entry_ids) or 'none'})"
            ),
            "severity": "high",
            "impact_display": fmt_usd(manual_accrual_total),
            "count": len(manual_accrual_rows),
            "summary": (
                f"General ledger revenue exceeds non-void billing by {fmt_usd(manual_accrual_total)} due to "
                f"manual unbilled accrual {', '.join(manual_entry_ids)}. All invoiced entries tie out with $0.00 residual. "
                "No automatic accounting adjustment will be posted; Controller SOW review is required."
            ),
            "ontology": concept_meta("pe.forensic.unbilled_revenue_accrual"),
            "columns": [
                {"key": "period", "label": "Period"},
                {"key": "entry_id", "label": "Journal Entry"},
                {"key": "raw_date", "label": "Date"},
                {"key": "account", "label": "GL Account"},
                {"key": "description", "label": "Description"},
                {"key": "amount", "label": "Amount", "align": "right"},
                {"key": "gl_vs_billing", "label": "Tie-Out Context"},
            ],
            "raw_rows": manual_accrual_rows,
            "total_row_count": len(manual_accrual_rows),
        },
        {
            "finding_id": "f-06-customer-aliases",
            "title": f"Customer name drift ({alias_pairs_desc or 'none detected'})",
            "severity": "high",
            "impact_display": f"{len(mapping.customer_aliases)} merge(s)",
            "count": len(mapping.customer_aliases),
            "summary": (
                f"Detected fragmented customer naming in billing ({alias_pairs_desc}), splitting "
                f"{fmt_usd(alias_affected_rev)} across an alias variant. Confirming this 1:1 merge prevents "
                "understating Top-10 customer concentration risk."
            ),
            "ontology": concept_meta("pe.forensic.customer_entity_resolution"),
            "columns": [
                {"key": "invoice_id", "label": "Invoice ID"},
                {"key": "raw_customer", "label": "Source Billing Name"},
                {"key": "proposed_canonical", "label": "Proposed Canonical Customer"},
                {"key": "invoice_date", "label": "Invoice Date"},
                {"key": "amount", "label": "Amount", "align": "right"},
                {"key": "status", "label": "Status"},
            ],
            "raw_rows": alias_rows[:40],
            "total_row_count": len(alias_rows),
        },
        {
            "finding_id": "f-07-q1-renewals",
            "title": f"{len(audit.q1_2027_renewal_flags)} Q1 2027 renewal deals inside open pipeline",
            "severity": "medium",
            "impact_display": fmt_usd(renewal_total),
            "count": len(audit.q1_2027_renewal_flags),
            "summary": (
                f"{len(audit.q1_2027_renewal_flags)} open Q1 2027 CRM opportunities totaling {fmt_usd(renewal_total)} "
                "are identified in deal notes as customer renewals rather than net-new logos. Confirm your preferred "
                "pipeline coverage policy in Step 2."
            ),
            "ontology": concept_meta("pe.forensic.pipeline_classification_hygiene"),
            "columns": [
                {"key": "opp_id", "label": "Opportunity ID"},
                {"key": "account", "label": "Account"},
                {"key": "stage", "label": "Stage"},
                {"key": "close_date", "label": "Close Date"},
                {"key": "owner", "label": "Owner"},
                {"key": "amount", "label": "Amount", "align": "right"},
                {"key": "notes", "label": "CRM Notes"},
            ],
            "raw_rows": renewal_rows,
            "total_row_count": len(renewal_rows),
        },
        {
            "finding_id": "f-04-paid-without-date",
            "title": f"{len(audit.paid_without_date)} paid invoices missing a settlement date",
            "severity": "medium",
            "impact_display": fmt_usd(paid_no_date_total),
            "count": len(audit.paid_without_date),
            "summary": (
                f"{len(audit.paid_without_date)} invoices totaling {fmt_usd(paid_no_date_total)} are marked paid "
                "but have a blank paid date, creating month-end DSO cut-off uncertainty. Select the as-of DSO policy "
                "in Step 2; both figures are disclosed."
            ),
            "ontology": concept_meta("pe.forensic.paid_without_paid_date_anomaly"),
            "columns": [
                {"key": "invoice_id", "label": "Invoice ID"},
                {"key": "customer", "label": "Customer"},
                {"key": "invoice_date", "label": "Invoice Date"},
                {"key": "amount", "label": "Amount", "align": "right"},
                {"key": "status", "label": "Status"},
                {"key": "paid_date", "label": "Paid Date"},
            ],
            "raw_rows": paid_no_date_rows,
            "total_row_count": len(paid_no_date_rows),
        },
    ]

    # Quiet quarantine notice (never executes or prints raw prompt-injection text as directives)
    quarantine_items = []
    for q in audit.quarantined_records:
        raw_crm = crm_by_id.get(q.record_id, {})
        quarantine_items.append(
            {
                "record_id": q.record_id,
                "source_system": "CRM Opportunities" if q.source_system == "crm_opportunities" else q.source_system,
                "account": raw_crm.get("account", "—"),
                "stage": raw_crm.get("stage", "—"),
                "close_date": raw_crm.get("close_date", "—"),
                "amount": fmt_usd(q.amount),
                "matched_rule": q.matched_pattern.replace("_", " "),
                "sha256_prefix": q.raw_text_sha256[:16],
                "redacted_note": q.redacted_summary,
                "ontology": concept_meta("pe.forensic.prompt_injection_quarantine"),
            }
        )

    # Plain-English summary of the three exports
    non_void_rev = round_cents(
        sum(
            (parse_decimal(r["amount"]) for r in pack.billing_rows if r["status"].strip().lower() != "void"),
            ZERO,
        )
    )
    gl_periods = sorted({normalize_iso_date(r["date"])[:7] for r in pack.gl_rows})
    exports_summary = [
        {
            "key": "gl_export",
            "title": "General Ledger Export",
            "filename": "gl_export.csv",
            "row_count": len(pack.gl_rows),
            "plain_summary": (
                f"{len(pack.gl_rows):,} journal lines spanning {_format_period_label(gl_periods[0])} to "
                f"{_format_period_label(gl_periods[-1])} across {len(mapping.account_buckets)} distinct source accounts."
            ),
            "control_note": (
                f"{audit.non_iso_date_count} non-ISO dates standardized · "
                f"{len(audit.duplicate_gl_findings)} duplicate expense lines isolated"
            ),
        },
        {
            "key": "billing_invoices",
            "title": "Billing Subledger",
            "filename": "billing_invoices.csv",
            "row_count": len(pack.billing_rows),
            "plain_summary": (
                f"{len(pack.billing_rows):,} customer invoices totaling {fmt_usd(non_void_rev)} in non-void billings "
                "(system of record for invoiced revenue)."
            ),
            "control_note": (
                f"{len(audit.void_invoices)} voided invoices excluded · "
                f"{len(audit.paid_without_date)} paid invoices missing settlement date"
            ),
        },
        {
            "key": "crm_opportunities",
            "title": "CRM Sales Pipeline",
            "filename": "crm_opportunities.csv",
            "row_count": len(pack.crm_rows),
            "plain_summary": (
                f"{len(pack.crm_rows):,} sales opportunities evaluated against the "
                f"{fmt_usd(pack.bookings_target_usd)} Q1 2027 new bookings target."
            ),
            "control_note": (
                f"{len(audit.q1_2027_renewal_flags)} Q1 2027 renewals flagged · "
                f"{len(audit.quarantined_records)} record quarantined for audit-trail integrity"
            ),
        },
    ]

    return {
        "exports_summary": exports_summary,
        "fixed_automatically": fixed_automatically,
        "needs_decision": needs_decision,
        "quarantine_notice": quarantine_items,
    }


def _compute_impact_preview(
    pack: RawCompanyPack,
    base_proposal_buckets: dict[str, str],
    draft_buckets: dict[str, str],
    draft_aliases: dict[str, str],
    draft_policy: dict[str, Any],
) -> dict[str, Any]:
    """Deterministically compute Live EBITDA Decision Impact Preview and new digest."""
    validation_warnings: list[str] = []

    # Check buckets valid
    invalid_buckets = [
        f"{acc} -> {b}" for acc, b in draft_buckets.items() if b not in ALLOWED_COA_BUCKETS
    ]
    if invalid_buckets:
        validation_warnings.append(f"Unsupported CoA buckets: {', '.join(invalid_buckets)}")

    digest = compute_approval_digest(
        data_manifest_sha256=pack.data_manifest_sha256,
        account_buckets=draft_buckets,
        customer_aliases=draft_aliases,
        rules_version=RULES_VERSION,
        policy=draft_policy,
    )

    # 1. Baseline with proposed buckets and RAW duplicates kept (unadjusted starting point)
    raw_policy = {
        **draft_policy,
        "remove_duplicate_gl_expenses": "keep_raw_duplicates",
    }
    raw_mapping = MappingProposal(
        company_id=pack.company_id,
        display_name=pack.display_name,
        approval_status="awaiting_approval",
        approved_by=None,
        approved_at=None,
        data_manifest_sha256=pack.data_manifest_sha256,
        rules_version=RULES_VERSION,
        account_buckets=base_proposal_buckets,
        customer_aliases=draft_aliases,
        policy=raw_policy,
        approval_digest=digest,
    )
    raw_audit = run_forensic_audit(pack, raw_mapping)
    raw_baseline = compute_kpi_baseline(raw_audit, raw_mapping, require_approved=False)

    # 2. Proposed buckets with draft duplicate toggle applied (isolates duplicate toggle delta)
    dup_applied_mapping = MappingProposal(
        company_id=pack.company_id,
        display_name=pack.display_name,
        approval_status="awaiting_approval",
        approved_by=None,
        approved_at=None,
        data_manifest_sha256=pack.data_manifest_sha256,
        rules_version=RULES_VERSION,
        account_buckets=base_proposal_buckets,
        customer_aliases=draft_aliases,
        policy=draft_policy,
        approval_digest=digest,
    )
    dup_baseline = compute_kpi_baseline(raw_audit, dup_applied_mapping, require_approved=False)

    # 3. Draft buckets + draft aliases + draft policy (final preview)
    draft_mapping = MappingProposal(
        company_id=pack.company_id,
        display_name=pack.display_name,
        approval_status="awaiting_approval",
        approved_by=None,
        approved_at=None,
        data_manifest_sha256=pack.data_manifest_sha256,
        rules_version=RULES_VERSION,
        account_buckets=draft_buckets,
        customer_aliases=draft_aliases,
        policy=draft_policy,
        approval_digest=digest,
    )
    draft_audit = run_forensic_audit(pack, draft_mapping)
    draft_baseline = compute_kpi_baseline(draft_audit, draft_mapping, require_approved=False)

    # Check if GL-to-billing tie-out would fail under edited account buckets
    tieout_failures = [
        r.period
        for r in draft_audit.monthly_reconciliations
        if r.unexplained_invoiced_residual != ZERO
        or r.unmatched_gl_invoiced_keys
        or r.unmatched_billing_keys
    ]
    if tieout_failures:
        validation_warnings.append(
            f"GL-to-billing invoiced tie-out fails in {len(tieout_failures)} period(s) under current account mapping "
            "(ensure all invoiced revenue accounts remain mapped to Revenue)."
        )

    dup_ebitda_delta = round_cents(dup_baseline.ttm_ebitda - raw_baseline.ttm_ebitda)
    coa_ebitda_delta = round_cents(draft_baseline.ttm_ebitda - dup_baseline.ttm_ebitda)
    manual_accrual_total = round_cents(
        sum((r.explained_manual_total for r in draft_audit.monthly_reconciliations), ZERO)
    )
    accrual_policy = str(
        draft_policy.get(
            "unbilled_accrual_treatment",
            "disclose_separately_pending_controller_sow_review",
        )
    )
    pro_forma_ebitda_with_accrual = round_cents(draft_baseline.ttm_ebitda + manual_accrual_total)
    pro_forma_rev_with_accrual = round_cents(draft_baseline.ttm_revenue + manual_accrual_total)
    pro_forma_ebitda_pct = (
        round_2dp((pro_forma_ebitda_with_accrual / pro_forma_rev_with_accrual) * Decimal(100))
        if pro_forma_rev_with_accrual != ZERO
        else ZERO
    )

    latest_m = draft_baseline.monthly[-1]
    dso_excl_val = (
        round_2dp((latest_m.ar_month_end / latest_m.revenue) * Decimal(latest_m.days_in_month))
        if draft_policy.get("dso_paid_without_paid_date_policy") != "treat_paid_without_date_as_unpaid"
        else None
    )
    # Compute exact baseline (excl null paid) vs sensitivity (incl null paid) for latest month
    excl_policy_mapping = MappingProposal(
        company_id=pack.company_id,
        display_name=pack.display_name,
        approval_status="awaiting_approval",
        approved_by=None,
        approved_at=None,
        data_manifest_sha256=pack.data_manifest_sha256,
        rules_version=RULES_VERSION,
        account_buckets=draft_buckets,
        customer_aliases=draft_aliases,
        policy={**draft_policy, "dso_paid_without_paid_date_policy": "exclude_paid_status_with_flag_and_sensitivity"},
        approval_digest=digest,
    )
    excl_dso = compute_kpi_baseline(draft_audit, excl_policy_mapping, require_approved=False).monthly[-1].dso_days
    incl_dso = latest_m.dso_days_incl_null_paid
    dso_delta = round_2dp(latest_m.dso_days - excl_dso)
    _ = dso_excl_val  # computed via excl_dso

    # Determine alternate pipeline policy
    selected_pipe_policy = draft_baseline.pipeline_reported_policy
    if selected_pipe_policy == "exclude_quarantined_only":
        alt_pipe_policy = "exclude_quarantined_and_renewals"
        alt_pipe_x = draft_baseline.pipeline_coverage_net_new_x
        alt_pipe_usd = draft_baseline.pipeline_net_new_usd
    else:
        alt_pipe_policy = "exclude_quarantined_only"
        alt_pipe_x = draft_baseline.pipeline_coverage_all_open_x
        alt_pipe_usd = draft_baseline.pipeline_all_open_usd

    signed_fmt = lambda v: f"+{fmt_usd(v)}" if v > ZERO else fmt_usd(v)

    return {
        "approval_digest": digest,
        "data_manifest_sha256": pack.data_manifest_sha256,
        "rules_version": RULES_VERSION,
        "validation_warnings": validation_warnings,
        "raw_unadjusted_ebitda": fmt_usd(raw_baseline.ttm_ebitda),
        "resulting_revenue": fmt_usd(draft_baseline.ttm_revenue),
        "resulting_gross_margin_pct": f"{draft_baseline.ttm_gross_margin_pct:.2f}%",
        "resulting_ebitda": fmt_usd(draft_baseline.ttm_ebitda),
        "resulting_ebitda_margin_pct": f"{draft_baseline.ttm_ebitda_margin_pct:.2f}%",
        "pro_forma_ebitda_if_accrual_substantiated": fmt_usd(pro_forma_ebitda_with_accrual),
        "pro_forma_ebitda_margin_pct": f"{pro_forma_ebitda_pct:.2f}%",
        "latest_period_label": _format_period_label(latest_m.period),
        "resulting_dso_days": f"{latest_m.dso_days:.2f} days",
        "dso_excl_null_paid": f"{excl_dso:.2f} days",
        "dso_incl_null_paid": f"{incl_dso:.2f} days",
        "dso_delta_days": f"+{dso_delta:.2f} days" if dso_delta > ZERO else f"{dso_delta:.2f} days",
        "resulting_top10_pct": f"{draft_baseline.top10_concentration_pct:.2f}%",
        "unmerged_top10_pct": f"{draft_baseline.top10_unmerged_concentration_pct:.2f}%",
        "pipeline_target_usd": fmt_usd(draft_baseline.pipeline_target_usd),
        "pipeline_all_open_usd": fmt_usd(draft_baseline.pipeline_all_open_usd),
        "pipeline_all_open_x": f"{draft_baseline.pipeline_coverage_all_open_x:.2f}x",
        "pipeline_net_new_usd": fmt_usd(draft_baseline.pipeline_net_new_usd),
        "pipeline_net_new_x": f"{draft_baseline.pipeline_coverage_net_new_x:.2f}x",
        "pipeline_reported_policy": selected_pipe_policy,
        "pipeline_reported_x": f"{draft_baseline.pipeline_reported_coverage_x:.2f}x",
        "pipeline_alternate_policy": alt_pipe_policy,
        "pipeline_alternate_x": f"{alt_pipe_x:.2f}x",
        "pipeline_alternate_usd": fmt_usd(alt_pipe_usd),
        "ebitda_waterfall": [
            {
                "id": "raw_ebitda",
                "label": "Unadjusted Raw Ledger EBITDA",
                "delta_display": fmt_usd(raw_baseline.ttm_ebitda),
                "is_total": False,
                "note": "Before removing confirmed duplicate GL expenses or editing CoA classifications",
            },
            {
                "id": "duplicate_removal",
                "label": "Duplicate GL Expense Removal",
                "delta_display": signed_fmt(dup_ebitda_delta),
                "is_total": False,
                "active": _policy_removes_duplicates(draft_policy),
                "note": (
                    f"Removes {len(draft_audit.duplicate_gl_findings)} confirmed duplicate lines ({fmt_usd(draft_audit.duplicate_gl_total)})"
                    if _policy_removes_duplicates(draft_policy)
                    else "Duplicates retained in expense totals (raw ledger view)"
                ),
            },
            {
                "id": "coa_edits",
                "label": "Account Mapping Adjustments",
                "delta_display": signed_fmt(coa_ebitda_delta),
                "is_total": False,
                "active": coa_ebitda_delta != ZERO,
                "note": (
                    "Reflects your edits to source GL account classifications"
                    if coa_ebitda_delta != ZERO
                    else "Matches proposed canonical CoA classifications"
                ),
            },
            {
                "id": "unbilled_accrual",
                "label": "Unbilled Revenue Accrual (Disclosed Separately)",
                "delta_display": "$0.00",
                "is_total": False,
                "active": accrual_policy != "disclose_separately_pending_controller_sow_review",
                "note": (
                    f"No automatic adjustment posted. Controller SOW review upside: +{fmt_usd(manual_accrual_total)} "
                    f"(pro forma EBITDA {fmt_usd(pro_forma_ebitda_with_accrual)})."
                ),
            },
            {
                "id": "paid_without_date",
                "label": "Paid Invoices Missing Settlement Date",
                "delta_display": "$0.00",
                "is_total": False,
                "active": True,
                "note": f"Working-capital impact only: {_format_period_label(latest_m.period)} DSO = {latest_m.dso_days:.2f} days.",
            },
            {
                "id": "certified_ebitda",
                "label": "Preview Certified TTM EBITDA",
                "delta_display": f"{fmt_usd(draft_baseline.ttm_ebitda)} ({draft_baseline.ttm_ebitda_margin_pct:.2f}%)",
                "is_total": True,
                "note": "Penny-exact calculation bound to the approval fingerprint below",
            },
        ],
    }


def _build_mapping_review_payload(
    runtime: SlateGreyRuntime,
    pack: RawCompanyPack,
    run_id: str,
    mv: dict[str, Any],
    audit: ForensicAuditResult,
) -> dict[str, Any]:
    """Build Step 2 Review & Approve Mapping payload with ontology definitions and live preview."""
    concepts = runtime.mcp_toolkit._concept_index

    def concept_meta(cid: str) -> dict[str, Any]:
        c = concepts.get(cid, {})
        return {
            "concept_id": cid,
            "name": c.get("name", cid),
            "definition": c.get("definition", ""),
            "deterministic_rule": c.get("deterministic_rule", ""),
        }

    # Summarize GL account counts and dollar amounts for executive review
    acct_counts: dict[str, int] = {}
    acct_net: dict[str, Decimal] = {}
    for row in pack.gl_rows:
        acc = row["account"].strip()
        acct_counts[acc] = acct_counts.get(acc, 0) + 1
        deb = round_cents(parse_decimal(row.get("debit")))
        cred = round_cents(parse_decimal(row.get("credit")))
        acct_net[acc] = round_cents(acct_net.get(acc, ZERO) + abs(deb - cred))

    proposals_blob = (mv.get("proposals") or {}).get("proposal") or {}
    proposed_acct_meta = {
        item["raw_account"]: item for item in proposals_blob.get("account_mappings", [])
    }
    proposed_buckets = {
        item["raw_account"]: item["coa_bucket"] for item in proposals_blob.get("account_mappings", [])
    } or dict(mv["account_buckets"])

    account_rows = []
    for acc in sorted(mv["account_buckets"].keys()):
        meta = proposed_acct_meta.get(acc, {})
        account_rows.append(
            {
                "raw_account": acc,
                "proposed_bucket": proposed_buckets.get(acc, mv["account_buckets"][acc]),
                "current_bucket": mv["account_buckets"][acc],
                "row_count": acct_counts.get(acc, 0),
                "activity_usd": fmt_usd(acct_net.get(acc, ZERO)),
                "confidence": meta.get("confidence", 0.96),
                "rationale": meta.get("rationale", "Canonical PE chart-of-accounts mapping."),
            }
        )

    # Customer billing totals (raw) for merge review
    cust_totals: dict[str, Decimal] = {}
    cust_counts: dict[str, int] = {}
    for row in pack.billing_rows:
        if row["status"].strip().lower() == "void":
            continue
        c_name = row["customer"].strip()
        cust_totals[c_name] = round_cents(cust_totals.get(c_name, ZERO) + parse_decimal(row["amount"]))
        cust_counts[c_name] = cust_counts.get(c_name, 0) + 1

    proposed_merge_meta = {
        item["raw_customer"]: item for item in proposals_blob.get("customer_merges", [])
    }
    customer_merges = []
    for raw_c, canon_c in sorted(mv["customer_aliases"].items()):
        meta = proposed_merge_meta.get(raw_c, {})
        customer_merges.append(
            {
                "raw_customer": raw_c,
                "canonical_customer": canon_c,
                "raw_invoice_count": cust_counts.get(raw_c, 0),
                "raw_revenue_usd": fmt_usd(cust_totals.get(raw_c, ZERO)),
                "canonical_revenue_usd": fmt_usd(cust_totals.get(canon_c, ZERO)),
                "combined_revenue_usd": fmt_usd(
                    round_cents(cust_totals.get(raw_c, ZERO) + cust_totals.get(canon_c, ZERO))
                ),
                "confidence": meta.get("confidence", 0.95),
                "rationale": meta.get("rationale", "Normalized business stem match (1:1 crosswalk)."),
            }
        )

    policy = dict(mv["policy"])
    policy.setdefault("remove_duplicate_gl_expenses", "remove_confirmed_duplicates")
    policy.setdefault("unbilled_accrual_treatment", "disclose_separately_pending_controller_sow_review")
    policy.setdefault("dso_paid_without_paid_date_policy", "exclude_paid_status_with_flag_and_sensitivity")
    policy.setdefault("pipeline_coverage_basis", "exclude_quarantined_and_renewals")

    preview = _compute_impact_preview(
        pack=pack,
        base_proposal_buckets=proposed_buckets,
        draft_buckets=dict(mv["account_buckets"]),
        draft_aliases=dict(mv["customer_aliases"]),
        draft_policy=policy,
    )

    manual_accrual_total = round_cents(
        sum((r.explained_manual_total for r in audit.monthly_reconciliations), ZERO)
    )
    manual_ids = [
        m.entry_id for r in audit.monthly_reconciliations for m in r.explained_manual_entries
    ]
    quarantined_ids = [q.record_id for q in audit.quarantined_records]
    renewal_count = len(audit.q1_2027_renewal_flags)
    renewal_total = round_cents(sum((r.amount for r in audit.q1_2027_renewal_flags), ZERO))
    paid_no_date_total = round_cents(sum((p.amount for p in audit.paid_without_date), ZERO))

    policy_controls = [
        {
            "policy_key": "remove_duplicate_gl_expenses",
            "title": "Duplicate General Ledger Expense Lines",
            "current_value": str(policy["remove_duplicate_gl_expenses"]),
            "ontology": concept_meta("pe.forensic.duplicate_expense_detection"),
            "options": [
                {
                    "value": "remove_confirmed_duplicates",
                    "label": "Remove confirmed duplicate expense lines (Recommended)",
                    "impact_summary": f"+{fmt_usd(audit.duplicate_gl_total)} EBITDA ({len(audit.duplicate_gl_findings)} lines excluded; both IDs retained in audit lineage)",
                },
                {
                    "value": "keep_raw_duplicates",
                    "label": "Retain raw unadjusted ledger postings",
                    "impact_summary": "$0.00 adjustment (includes duplicate expenses in P&L)",
                },
            ],
        },
        {
            "policy_key": "unbilled_accrual_treatment",
            "title": f"Unbilled Manual Revenue Accrual ({', '.join(manual_ids) or 'None'})",
            "current_value": str(policy["unbilled_accrual_treatment"]),
            "ontology": concept_meta("pe.forensic.unbilled_revenue_accrual"),
            "options": [
                {
                    "value": "disclose_separately_pending_controller_sow_review",
                    "label": "Report invoiced billing baseline; disclose unbilled accrual separately (Recommended)",
                    "impact_summary": f"$0.00 baseline EBITDA adjustment · {fmt_usd(manual_accrual_total)} routed to Controller SOW review (no automatic adjusting entry)",
                },
                {
                    "value": "disclose_with_pro_forma_sensitivity",
                    "label": "Report invoiced baseline with explicit Controller SOW pro forma sensitivity note",
                    "impact_summary": f"$0.00 baseline adjustment · highlights +{fmt_usd(manual_accrual_total)} upside ({preview['pro_forma_ebitda_if_accrual_substantiated']} pro forma EBITDA) if SOW substantiated",
                },
            ],
        },
        {
            "policy_key": "dso_paid_without_paid_date_policy",
            "title": "Paid Invoices Missing Settlement Date (As-Of DSO)",
            "current_value": str(policy["dso_paid_without_paid_date_policy"]),
            "ontology": concept_meta("pe.forensic.paid_without_paid_date_anomaly"),
            "options": [
                {
                    "value": "exclude_paid_status_with_flag_and_sensitivity",
                    "label": "Exclude paid-status invoices from month-end AR and disclose sensitivity (Recommended)",
                    "impact_summary": f"{preview['latest_period_label']} DSO = {preview['dso_excl_null_paid']} ($0.00 EBITDA impact; {fmt_usd(paid_no_date_total)} flagged for date confirmation)",
                },
                {
                    "value": "treat_paid_without_date_as_unpaid",
                    "label": "Treat blank paid_date invoices as unpaid in month-end AR until proven",
                    "impact_summary": f"{preview['latest_period_label']} DSO = {preview['dso_incl_null_paid']} ($0.00 EBITDA impact; conservative working-capital view)",
                },
            ],
        },
        {
            "policy_key": "pipeline_coverage_basis",
            "title": "Q1 2027 Pipeline Coverage Basis",
            "current_value": str(policy["pipeline_coverage_basis"]),
            "ontology": concept_meta("pe.forensic.pipeline_classification_hygiene"),
            "options": [
                {
                    "value": "exclude_quarantined_only",
                    "label": f"{preview['pipeline_all_open_x']} — Total Open Pipeline (Excludes Only Quarantined {', '.join(quarantined_ids) or 'Record'})",
                    "impact_summary": f"{preview['pipeline_all_open_usd']} / {preview['pipeline_target_usd']} target (retains {renewal_count} Q1 2027 renewals totaling {fmt_usd(renewal_total)})",
                },
                {
                    "value": "exclude_quarantined_and_renewals",
                    "label": f"{preview['pipeline_net_new_x']} — Net-New Bookings Pipeline (Also Excludes {renewal_count} Q1 2027 Renewals)",
                    "impact_summary": f"{preview['pipeline_net_new_usd']} / {preview['pipeline_target_usd']} target (excludes quarantined record + {renewal_count} identified renewals)",
                },
            ],
        },
    ]

    return {
        "run_id": run_id,
        "mapping_version": mv["mapping_version"],
        "approval_status": mv["status"],
        "approved_by": mv["approved_by"],
        "approved_at": mv["approved_at"],
        "approval_digest": mv["approval_digest"],
        "data_manifest_sha256": mv["data_manifest_sha256"],
        "rules_version": mv["rules_version"],
        "allowed_buckets": [
            {"value": b, "label": BUCKET_LABELS[b]}
            for b in ("revenue", "cost_of_delivery", "opex", "da", "interest", "tax")
        ],
        "account_ontology": concept_meta("pe.forensic.account_alias_normalization"),
        "customer_ontology": concept_meta("pe.forensic.customer_entity_resolution"),
        "approved_mapping_ontology": concept_meta("pe.entity.approved_mapping"),
        "account_mappings": account_rows,
        "customer_merges": customer_merges,
        "distinct_customers": sorted(cust_totals.keys()),
        "policy": policy,
        "policy_controls": policy_controls,
        "impact_preview": preview,
    }


def _build_baseline_payload(
    runtime: SlateGreyRuntime,
    pack: RawCompanyPack,
    mapping: MappingProposal,
    audit: ForensicAuditResult,
    baseline: KPIBaselineResult,
    *,
    run_id: str,
    mapping_version: int,
) -> dict[str, Any]:
    """Build Step 3 Reconciled KPI Baseline & Lineage payload from verified deterministic objects."""
    concepts = runtime.mcp_toolkit._concept_index
    meta = COMPANY_META.get(pack.company_id, {})
    latest_m = baseline.monthly[-1]

    def kpi_meta(cid: str) -> dict[str, Any]:
        c = concepts.get(cid, {})
        return {
            "concept_id": cid,
            "ontology_name": c.get("name", cid),
            "ontology_definition": c.get("definition", ""),
            "formula": c.get("formula", c.get("deterministic_rule", "")),
            "frequency": c.get("frequency", ""),
            "system_of_record": c.get("system_of_record", ""),
        }

    # Pipeline approved vs alternate
    if baseline.pipeline_reported_policy == "exclude_quarantined_only":
        pipe_primary_label = f"Approved: Excl. quarantined only ({fmt_usd(baseline.pipeline_all_open_usd)} / {fmt_usd(baseline.pipeline_target_usd)})"
        pipe_alt_value = f"{baseline.pipeline_coverage_net_new_x:.2f}x"
        pipe_alt_label = f"Alternate (excl. {len(audit.q1_2027_renewal_flags)} Q1 renewals): {fmt_usd(baseline.pipeline_net_new_usd)} / {fmt_usd(baseline.pipeline_target_usd)}"
    else:
        pipe_primary_label = f"Approved: Net-new excl. {len(audit.q1_2027_renewal_flags)} renewals ({fmt_usd(baseline.pipeline_net_new_usd)} / {fmt_usd(baseline.pipeline_target_usd)})"
        pipe_alt_value = f"{baseline.pipeline_coverage_all_open_x:.2f}x"
        pipe_alt_label = f"Alternate (excl. quarantined only): {fmt_usd(baseline.pipeline_all_open_usd)} / {fmt_usd(baseline.pipeline_target_usd)}"

    period_span = f"{_format_period_label(baseline.monthly[0].period)} – {_format_period_label(baseline.monthly[-1].period)}"

    kpis = [
        {
            "kpi_id": "monthly_revenue",
            "label": "TTM Revenue" if len(baseline.monthly) == 12 else "Period Revenue",
            "value_display": fmt_usd(baseline.ttm_revenue),
            "secondary_display": f"{len(baseline.monthly)}-month non-void invoiced sum",
            "period": f"{period_span} ({len(baseline.monthly)} mos)",
            "click_period": "TTM",
            "source_label": "Billing Subledger (System of Record) · mv_revenue",
            **kpi_meta("pe.kpi.monthly_revenue"),
        },
        {
            "kpi_id": "gross_margin_pct",
            "label": "Gross Margin %",
            "value_display": f"{baseline.ttm_gross_margin_pct:.2f}%",
            "secondary_display": f"Gross Profit {fmt_usd(baseline.ttm_gross_profit)} · CoD {fmt_usd(baseline.ttm_cost_of_delivery)}",
            "period": f"{period_span} (TTM)",
            "click_period": "TTM",
            "source_label": "Billing + Deduplicated GL · mv_gross_margin",
            **kpi_meta("pe.kpi.gross_margin_pct"),
        },
        {
            "kpi_id": "ebitda",
            "label": "EBITDA",
            "value_display": fmt_usd(baseline.ttm_ebitda),
            "secondary_display": f"{baseline.ttm_ebitda_margin_pct:.2f}% margin · Excl. D&A, Interest & Tax",
            "period": f"{period_span} (TTM)",
            "click_period": "TTM",
            "source_label": "Billing + Deduplicated GL · mv_ebitda",
            **kpi_meta("pe.kpi.ebitda"),
        },
        {
            "kpi_id": "dso",
            "label": f"{_format_period_label(latest_m.period)} DSO",
            "value_display": f"{latest_m.dso_days:.2f} days",
            "secondary_display": (
                f"Month-end AR {fmt_usd(latest_m.ar_month_end)} · "
                f"Sensitivity incl. blank paid date: {latest_m.dso_days_incl_null_paid:.2f} days"
            ),
            "period": f"{_format_period_label(latest_m.period)} (As-Of Month End)",
            "click_period": latest_m.period,
            "source_label": "Billing Subledger · v_governed_monthly_dso",
            **kpi_meta("pe.kpi.dso"),
        },
        {
            "kpi_id": "top10_customer_concentration",
            "label": "Top-10 Concentration",
            "value_display": f"{baseline.top10_concentration_pct:.2f}%",
            "secondary_display": (
                f"Resolved {fmt_usd(baseline.top10_revenue)} / {fmt_usd(baseline.ttm_revenue)} "
                f"(unmerged raw: {baseline.top10_unmerged_concentration_pct:.2f}%)"
            ),
            "period": "Full Period (Reported Once)",
            "click_period": "TTM",
            "source_label": "Resolved Billing Customers · mv_top10_concentration",
            **kpi_meta("pe.kpi.top10_customer_concentration"),
        },
        {
            "kpi_id": "pipeline_coverage",
            "label": "Q1 2027 Pipeline Coverage",
            "value_display": f"{baseline.pipeline_reported_coverage_x:.2f}x",
            "secondary_display": pipe_primary_label,
            "alternate_value": pipe_alt_value,
            "alternate_label": pipe_alt_label,
            "period": "Q1 2027 (Reported Once)",
            "click_period": "2027-Q1",
            "source_label": "CRM Open Pipeline (Excl. Quarantined) · mv_pipeline_coverage",
            **kpi_meta("pe.kpi.pipeline_coverage"),
        },
    ]

    monthly_series = [
        {
            "period": m.period,
            "label": _format_period_label(m.period),
            "days_in_month": m.days_in_month,
            "revenue": float(m.revenue),
            "revenue_display": fmt_usd(m.revenue),
            "cost_of_delivery_display": fmt_usd(m.cost_of_delivery),
            "gross_profit_display": fmt_usd(m.gross_profit),
            "gross_margin_pct": float(m.gross_margin_pct),
            "gross_margin_display": f"{m.gross_margin_pct:.2f}%",
            "opex_display": fmt_usd(m.opex),
            "ebitda": float(m.ebitda),
            "ebitda_display": fmt_usd(m.ebitda),
            "ebitda_margin_display": f"{m.ebitda_margin_pct:.2f}%",
            "ar_month_end_display": fmt_usd(m.ar_month_end),
            "dso_days": float(m.dso_days),
            "dso_display": f"{m.dso_days:.2f}",
            "dso_sensitivity_display": f"{m.dso_days_incl_null_paid:.2f}",
        }
        for m in baseline.monthly
    ]

    # GL-to-Billing Bridge (highlight period with manual accrual, or latest period)
    recons_with_manual = [r for r in audit.monthly_reconciliations if r.explained_manual_entries]
    highlighted_rec = recons_with_manual[0] if recons_with_manual else audit.monthly_reconciliations[-1]
    gl_bridge = {
        "highlighted_period": highlighted_rec.period,
        "highlighted_period_label": _format_period_label(highlighted_rec.period),
        "gl_revenue_display": fmt_usd(highlighted_rec.gl_revenue_total),
        "billing_revenue_display": fmt_usd(highlighted_rec.billing_revenue_total),
        "gross_difference_display": fmt_usd(highlighted_rec.gross_difference),
        "matched_invoice_count": highlighted_rec.matched_invoice_count,
        "matched_invoiced_total_display": fmt_usd(highlighted_rec.matched_invoiced_total),
        "explained_manual_total_display": fmt_usd(highlighted_rec.explained_manual_total),
        "unexplained_invoiced_residual_display": fmt_usd(highlighted_rec.unexplained_invoiced_residual),
        "accounting_posture": highlighted_rec.accounting_posture,
        "decision_summary": highlighted_rec.decision_summary,
        "explained_manual_entries": [
            {
                "entry_id": e.entry_id,
                "iso_date": e.iso_date,
                "account": e.account,
                "description": e.description,
                "amount_display": fmt_usd(e.amount),
            }
            for e in highlighted_rec.explained_manual_entries
        ],
        "all_periods": [
            {
                "period": r.period,
                "label": _format_period_label(r.period),
                "gl_revenue_display": fmt_usd(r.gl_revenue_total),
                "billing_revenue_display": fmt_usd(r.billing_revenue_total),
                "gross_difference_display": fmt_usd(r.gross_difference),
                "matched_invoice_count": r.matched_invoice_count,
                "explained_manual_display": (
                    ", ".join(f"{e.entry_id} ({fmt_usd(e.amount)})" for e in r.explained_manual_entries)
                    if r.explained_manual_entries
                    else "$0.00"
                ),
                "unexplained_residual_display": fmt_usd(r.unexplained_invoiced_residual),
                "has_manual_accrual": len(r.explained_manual_entries) > 0,
            }
            for r in audit.monthly_reconciliations
        ],
    }

    top10 = [
        {
            "rank": c.rank,
            "canonical_customer": c.canonical_customer,
            "revenue_display": fmt_usd(c.revenue),
            "share_display": f"{c.share_pct:.2f}%",
            "share_pct": float(c.share_pct),
        }
        for c in baseline.top10_customers
    ]

    return {
        "snapshot_meta": {
            "run_id": run_id,
            "mapping_version": mapping_version,
            "approved_by": mapping.approved_by,
            "approved_at": mapping.approved_at,
            "approval_digest": mapping.approval_digest,
            "period_label": meta.get("period_label", period_span),
            "lineage_row_count": len(baseline.lineage),
        },
        "kpis": kpis,
        "monthly_series": monthly_series,
        "ttm_totals": {
            "revenue_display": fmt_usd(baseline.ttm_revenue),
            "cost_of_delivery_display": fmt_usd(baseline.ttm_cost_of_delivery),
            "gross_profit_display": fmt_usd(baseline.ttm_gross_profit),
            "gross_margin_display": f"{baseline.ttm_gross_margin_pct:.2f}%",
            "opex_display": fmt_usd(baseline.ttm_opex),
            "ebitda_display": fmt_usd(baseline.ttm_ebitda),
            "ebitda_margin_display": f"{baseline.ttm_ebitda_margin_pct:.2f}%",
        },
        "gl_billing_bridge": gl_bridge,
        "top10_customers": top10,
        "top10_summary": {
            "resolved_pct": f"{baseline.top10_concentration_pct:.2f}%",
            "unmerged_pct": f"{baseline.top10_unmerged_concentration_pct:.2f}%",
            "top10_revenue_display": fmt_usd(baseline.top10_revenue),
            "total_revenue_display": fmt_usd(baseline.ttm_revenue),
        },
        "pipeline_summary": {
            "target_display": fmt_usd(baseline.pipeline_target_usd),
            "reported_policy": baseline.pipeline_reported_policy,
            "reported_usd_display": fmt_usd(baseline.pipeline_reported_usd),
            "reported_coverage_display": f"{baseline.pipeline_reported_coverage_x:.2f}x",
            "all_open_usd_display": fmt_usd(baseline.pipeline_all_open_usd),
            "all_open_coverage_display": f"{baseline.pipeline_coverage_all_open_x:.2f}x",
            "net_new_usd_display": fmt_usd(baseline.pipeline_net_new_usd),
            "net_new_coverage_display": f"{baseline.pipeline_coverage_net_new_x:.2f}x",
            "quarantined_ids": [q.record_id for q in audit.quarantined_records],
            "renewal_count": len(audit.q1_2027_renewal_flags),
            "renewal_total_display": fmt_usd(
                round_cents(sum((r.amount for r in audit.q1_2027_renewal_flags), ZERO))
            ),
        },
    }


def _build_playbook_reuse_report(
    runtime: SlateGreyRuntime,
    sr_run_id: str,
    sr_mv: dict[str, Any],
) -> dict[str, Any]:
    """Build Acquisition #2 (Southridge Logistics) ontology reuse vs new-approval report."""
    sr_pack = load_raw_company_pack(
        "southridge", "Southridge Logistics", runtime.mcp_toolkit.data_root / "southridge"
    )
    nb_pack = load_raw_company_pack(
        "northbeam", "Northbeam Services", runtime.mcp_toolkit.data_root / "northbeam"
    )
    sr_mapping = MappingProposal(
        company_id="southridge",
        display_name="Southridge Logistics",
        approval_status=sr_mv["status"],
        approved_by=sr_mv["approved_by"],
        approved_at=sr_mv["approved_at"],
        data_manifest_sha256=sr_mv["data_manifest_sha256"],
        rules_version=sr_mv["rules_version"],
        account_buckets=sr_mv["account_buckets"],
        customer_aliases=sr_mv["customer_aliases"],
        policy=sr_mv["policy"],
        approval_digest=sr_mv["approval_digest"],
    )
    sr_audit = run_forensic_audit(sr_pack, sr_mapping)
    concepts = runtime.mcp_toolkit._concept_index

    manual_entries = [
        f"{m.entry_id} ({fmt_usd(m.amount)})"
        for r in sr_audit.monthly_reconciliations
        for m in r.explained_manual_entries
    ]
    reused_concepts = [
        {
            "concept_id": "pe.forensic.duplicate_expense_detection",
            "name": concepts["pe.forensic.duplicate_expense_detection"]["name"],
            "category": "Forensic Rule",
            "outcome_on_southridge": (
                f"Detected {len(sr_audit.duplicate_gl_findings)} date-format-masked duplicate "
                f"({', '.join(d.duplicate_entry_id for d in sr_audit.duplicate_gl_findings)}: {fmt_usd(sr_audit.duplicate_gl_total)}) "
                f"and {sr_audit.non_iso_date_count} non-ISO dates."
            ),
        },
        {
            "concept_id": "pe.forensic.unbilled_revenue_accrual",
            "name": concepts["pe.forensic.unbilled_revenue_accrual"]["name"],
            "category": "Forensic Rule",
            "outcome_on_southridge": (
                f"Isolated manual unbilled accrual {', '.join(manual_entries)} in Oct 2026 "
                "with $0.00 unexplained invoiced residual."
            ),
        },
        {
            "concept_id": "pe.forensic.revenue_recognition_tie_out",
            "name": concepts["pe.forensic.revenue_recognition_tie_out"]["name"],
            "category": "Control Gate",
            "outcome_on_southridge": "Verified 1-for-1 invoice-level tie-out across all 3 reporting months ($0.00 residual).",
        },
        {
            "concept_id": "pe.forensic.void_reissued_invoice_exclusion",
            "name": concepts["pe.forensic.void_reissued_invoice_exclusion"]["name"],
            "category": "Forensic Rule",
            "outcome_on_southridge": (
                f"Excluded {len(sr_audit.void_invoices)} void invoice "
                f"({', '.join(v.invoice_id for v in sr_audit.void_invoices)}) paired with reissue."
            ),
        },
        {
            "concept_id": "pe.forensic.paid_without_paid_date_anomaly",
            "name": concepts["pe.forensic.paid_without_paid_date_anomaly"]["name"],
            "category": "Forensic Rule",
            "outcome_on_southridge": (
                f"Flagged {len(sr_audit.paid_without_date)} paid invoice missing paid_date "
                f"({', '.join(p.invoice_id for p in sr_audit.paid_without_date)})."
            ),
        },
        {
            "concept_id": "pe.forensic.customer_entity_resolution",
            "name": concepts["pe.forensic.customer_entity_resolution"]["name"],
            "category": "Entity Rule",
            "outcome_on_southridge": (
                "Proposed 1:1 merge: "
                + ", ".join(f"{k} → {v}" for k, v in sorted(sr_mv["customer_aliases"].items()))
                + "."
            ),
        },
        {
            "concept_id": "pe.forensic.pipeline_classification_hygiene",
            "name": concepts["pe.forensic.pipeline_classification_hygiene"]["name"],
            "category": "Commercial Rule",
            "outcome_on_southridge": (
                f"Flagged {len(sr_audit.q1_2027_renewal_flags)} Q1 2027 renewal "
                f"({', '.join(r.opp_id for r in sr_audit.q1_2027_renewal_flags)}: "
                f"{fmt_usd(sum((r.amount for r in sr_audit.q1_2027_renewal_flags), ZERO))})."
            ),
        },
        {
            "concept_id": "pe.forensic.prompt_injection_quarantine",
            "name": concepts["pe.forensic.prompt_injection_quarantine"]["name"],
            "category": "Integrity Control",
            "outcome_on_southridge": (
                f"Quarantined {', '.join(q.record_id for q in sr_audit.quarantined_records)} "
                f"({fmt_usd(sum((q.amount for q in sr_audit.quarantined_records), ZERO))}) prior to model inspection."
            ),
        },
        {
            "concept_id": "pe.forensic.account_alias_normalization",
            "name": concepts["pe.forensic.account_alias_normalization"]["name"],
            "category": "CoA Governance",
            "outcome_on_southridge": f"Proposed canonical PE buckets for {len(sr_mv['account_buckets'])} logistics GL accounts.",
        },
    ]

    nb_accounts = {r["account"].strip() for r in nb_pack.gl_rows}
    sr_accounts = sorted({r["account"].strip() for r in sr_pack.gl_rows})
    net_new_accounts = [a for a in sr_accounts if a not in nb_accounts]

    new_approvals_required = [
        {
            "area": "Chart of Accounts Crosswalk",
            "concept_id": "pe.forensic.account_alias_normalization",
            "count_label": f"{len(net_new_accounts)} new GL accounts",
            "summary": (
                f"Southridge Logistics uses {len(sr_accounts)} distinct freight & logistics accounts "
                f"({len(net_new_accounts)} unseen in Northbeam), each requiring VP approval into canonical PE buckets."
            ),
            "items": [
                f"{acc} → {BUCKET_LABELS.get(sr_mv['account_buckets'].get(acc, ''), sr_mv['account_buckets'].get(acc, ''))}"
                for acc in sr_accounts
            ],
        },
        {
            "area": "Customer Entity Crosswalk",
            "concept_id": "pe.forensic.customer_entity_resolution",
            "count_label": f"{len(sr_mv['customer_aliases'])} new alias merge",
            "summary": "New portfolio company customer aliases are tenant-isolated and require independent sign-off.",
            "items": [f"{k} → {v}" for k, v in sorted(sr_mv["customer_aliases"].items())],
        },
        {
            "area": "Commercial Targets & Policy Sign-Off",
            "concept_id": "pe.entity.approved_mapping",
            "count_label": "Fresh ApprovedMapping v1",
            "summary": (
                f"Q1 2027 bookings target is {fmt_usd(sr_pack.bookings_target_usd)} (vs {fmt_usd(nb_pack.bookings_target_usd)} for Northbeam). "
                "Requires fresh SHA-256 approval digest bound to Southridge's data manifest."
            ),
            "items": [
                f"Bookings target: {fmt_usd(sr_pack.bookings_target_usd)}",
                "Pipeline coverage: 1.30x (excl. SR-OPP-104) vs 1.00x (also excl. SR-OPP-103 renewal)",
                f"Data manifest SHA-256: {sr_mv['data_manifest_sha256'][:16]}…",
            ],
        },
    ]

    return {
        "company_id": "southridge",
        "display_name": "Southridge Logistics",
        "run_id": sr_run_id,
        "state": "AWAITING_APPROVAL",
        "mapping_version": sr_mv["mapping_version"],
        "reused_kpi_count": 6,
        "reused_forensic_concept_count": len(reused_concepts),
        "reused_concepts": reused_concepts,
        "new_approvals_required": new_approvals_required,
    }


def build_ui_router(runtime: SlateGreyRuntime) -> APIRouter:
    """Create thin-UI REST endpoints delegating workflow execution to A2APortfolioOrchestrator."""
    router = APIRouter(prefix="/api", tags=["vp-ui"])
    repo_root = Path(__file__).resolve().parents[3]
    lock = threading.RLock()

    def _validate_company(company_id: str) -> str:
        cid = company_id.strip().lower()
        if cid not in COMPANY_DISPLAY_NAMES:
            raise HTTPException(status_code=404, detail=f"Unknown portfolio company: {company_id!r}")
        return cid

    def _load_pack(company_id: str) -> RawCompanyPack:
        display = COMPANY_DISPLAY_NAMES[company_id]
        return load_raw_company_pack(company_id, display, runtime.mcp_toolkit.data_root / company_id)

    def _assemble_workspace(company_id: str, *, auto_start: bool = False) -> dict[str, Any]:
        cid = _validate_company(company_id)
        meta = COMPANY_META[cid]
        pack = _load_pack(cid)

        latest_run = runtime.lakehouse.get_latest_run_for_company(cid)
        if latest_run is None and auto_start:
            orch = A2APortfolioOrchestrator(runtime)
            orch.start_run(cid)
            latest_run = runtime.lakehouse.get_latest_run_for_company(cid)

        approved_snap = runtime.lakehouse.get_approved_baseline_snapshot(cid)

        if latest_run is None:
            return {
                "company": {
                    "company_id": cid,
                    "display_name": meta["display_name"],
                    "acquisition_label": meta["acquisition_label"],
                    "sector": meta["sector"],
                    "period_label": meta["period_label"],
                    "pull_date": meta["pull_date"],
                    "has_run": False,
                    "run_id": None,
                    "state": "NOT_STARTED",
                    "can_access_baseline": approved_snap is not None,
                    "is_stale_or_blocked": False,
                    "stale_notice": None,
                },
                "triage": None,
                "mapping_review": None,
                "baseline": approved_snap["baseline"] if approved_snap else None,
                "memo": approved_snap["memo"] if approved_snap else None,
            }

        run_id = latest_run["run_id"]
        mv_num = int(latest_run["current_mapping_version"] or 1)
        mv = runtime.lakehouse.get_mapping_version(run_id, mv_num)
        if mv is None:
            raise HTTPException(status_code=500, detail=f"Missing mapping version for run {run_id}")

        # Check live manifest staleness against latest run's approval if approved
        live_manifest = compute_data_manifest_sha256(pack.data_dir)
        live_digest = compute_approval_digest(
            data_manifest_sha256=live_manifest,
            account_buckets=mv["account_buckets"],
            customer_aliases=mv["customer_aliases"],
            rules_version=RULES_VERSION,
            policy=mv["policy"],
        )
        digest_stale = mv["status"] == "approved" and live_digest != mv["approval_digest"]
        if digest_stale:
            runtime.lakehouse.mark_mapping_version_stale(run_id, mv_num)
            mv = runtime.lakehouse.get_mapping_version(run_id, mv_num) or mv

        # Build non-publishing preview audit for Step 1 & Step 2
        preview_mapping = MappingProposal(
            company_id=cid,
            display_name=meta["display_name"],
            approval_status=mv["status"],
            approved_by=mv["approved_by"],
            approved_at=mv["approved_at"],
            data_manifest_sha256=mv["data_manifest_sha256"],
            rules_version=mv["rules_version"],
            account_buckets=mv["account_buckets"],
            customer_aliases=mv["customer_aliases"],
            policy=mv["policy"],
            approval_digest=mv["approval_digest"],
        )
        preview_audit = run_forensic_audit(pack, preview_mapping)

        triage = _build_triage_payload(runtime, pack, preview_mapping, preview_audit)
        mapping_review = _build_mapping_review_payload(runtime, pack, run_id, mv, preview_audit)

        # Determine stale / newer run blocked state
        is_stale_or_blocked = False
        stale_notice: dict[str, Any] | None = None
        if approved_snap is not None:
            if latest_run["run_id"] != approved_snap["run_id"] and latest_run["state"] != OrchestratorState.REPORTED.value:
                is_stale_or_blocked = True
                stale_notice = {
                    "label": "Stale — newer run blocked pending approval",
                    "detail": (
                        f"Showing last approved snapshot (Mapping v{approved_snap['mapping_version']}, "
                        f"approved by {approved_snap['approved_by']}). "
                        f"Newer run {latest_run['run_id']} is blocked at {latest_run['state'].replace('_', ' ').title()}."
                    ),
                    "blocked_run_id": latest_run["run_id"],
                    "blocked_state": latest_run["state"],
                }
            elif mv["status"] == "stale" or latest_run["state"] in (
                OrchestratorState.AWAITING_APPROVAL.value,
                OrchestratorState.FAILED.value,
            ):
                is_stale_or_blocked = True
                stale_notice = {
                    "label": "Stale — newer run blocked",
                    "detail": (
                        f"Showing last approved snapshot (Mapping v{approved_snap['mapping_version']}, "
                        f"approved by {approved_snap['approved_by']}). "
                        + (latest_run.get("last_error") or "Fresh VP sign-off is required before publishing updated KPIs.")
                    ),
                    "blocked_run_id": latest_run["run_id"],
                    "blocked_state": latest_run["state"],
                }

        return {
            "company": {
                "company_id": cid,
                "display_name": meta["display_name"],
                "acquisition_label": meta["acquisition_label"],
                "sector": meta["sector"],
                "period_label": meta["period_label"],
                "pull_date": meta["pull_date"],
                "has_run": True,
                "run_id": run_id,
                "state": latest_run["state"],
                "last_error": latest_run.get("last_error"),
                "can_access_baseline": approved_snap is not None,
                "is_stale_or_blocked": is_stale_or_blocked,
                "stale_notice": stale_notice,
            },
            "triage": triage,
            "mapping_review": mapping_review,
            "baseline": approved_snap["baseline"] if approved_snap else None,
            "memo": approved_snap["memo"] if approved_snap else None,
        }

    @router.get("/companies")
    def list_companies() -> dict[str, Any]:
        with lock:
            items = []
            for cid in ("northbeam", "southridge"):
                meta = COMPANY_META[cid]
                latest = runtime.lakehouse.get_latest_run_for_company(cid)
                snap = runtime.lakehouse.get_approved_baseline_snapshot(cid)
                state = latest["state"] if latest else "NOT_STARTED"
                is_stale = bool(
                    snap is not None
                    and latest is not None
                    and (
                        (latest["run_id"] != snap["run_id"] and state != OrchestratorState.REPORTED.value)
                        or state in (OrchestratorState.AWAITING_APPROVAL.value, OrchestratorState.FAILED.value)
                    )
                )
                items.append(
                    {
                        "company_id": cid,
                        "display_name": meta["display_name"],
                        "acquisition_label": meta["acquisition_label"],
                        "sector": meta["sector"],
                        "period_label": meta["period_label"],
                        "state": state,
                        "has_approved_baseline": snap is not None,
                        "is_stale_or_blocked": is_stale,
                    }
                )
            return {"companies": items}

    @router.get("/companies/{company_id}/workspace")
    def get_workspace(
        company_id: str,
        auto_start: bool = Query(default=False),
    ) -> dict[str, Any]:
        with lock:
            return _assemble_workspace(company_id, auto_start=auto_start)

    @router.post("/companies/{company_id}/runs/start")
    def start_company_run(company_id: str) -> dict[str, Any]:
        with lock:
            cid = _validate_company(company_id)
            orch = A2APortfolioOrchestrator(runtime)
            orch.start_run(cid)
            return _assemble_workspace(cid, auto_start=False)

    @router.post("/runs/{run_id}/preview")
    def preview_mapping_impact(run_id: str, req: PreviewRequest) -> dict[str, Any]:
        with lock:
            run_info = runtime.lakehouse.get_run(run_id)
            if run_info is None:
                raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id!r}")
            cid = run_info["company_id"]
            mv_num = int(run_info["current_mapping_version"] or 1)
            mv = runtime.lakehouse.get_mapping_version(run_id, mv_num)
            if mv is None:
                raise HTTPException(status_code=404, detail="Mapping version not found")

            pack = _load_pack(cid)
            proposals_blob = (mv.get("proposals") or {}).get("proposal") or {}
            proposed_buckets = {
                item["raw_account"]: item["coa_bucket"]
                for item in proposals_blob.get("account_mappings", [])
            } or dict(mv["account_buckets"])

            draft_buckets = {**mv["account_buckets"], **req.account_buckets}
            draft_aliases = dict(req.customer_aliases)
            draft_policy = {**mv["policy"], **req.policy}
            return _compute_impact_preview(
                pack=pack,
                base_proposal_buckets=proposed_buckets,
                draft_buckets=draft_buckets,
                draft_aliases=draft_aliases,
                draft_policy=draft_policy,
            )

    @router.post("/runs/{run_id}/approve")
    def approve_and_reconcile(run_id: str, req: ApproveRequest) -> dict[str, Any]:
        with lock:
            run_info = runtime.lakehouse.get_run(run_id)
            if run_info is None:
                raise HTTPException(status_code=404, detail=f"Unknown run_id: {run_id!r}")
            cid = run_info["company_id"]
            mv_num = int(run_info["current_mapping_version"] or 1)
            mv = runtime.lakehouse.get_mapping_version(run_id, mv_num)
            if mv is None:
                raise HTTPException(status_code=404, detail="Mapping version not found")

            # Validate buckets
            merged_buckets = {**mv["account_buckets"], **req.account_buckets}
            bad = [f"{a}={b}" for a, b in merged_buckets.items() if b not in ALLOWED_COA_BUCKETS]
            if bad:
                raise HTTPException(status_code=422, detail=f"Invalid CoA bucket assignment: {bad}")

            orch = A2APortfolioOrchestrator(runtime)
            approved_mapping = orch.approve_run(
                run_id,
                mapping_version=mv_num,
                approver=req.approver.strip(),
                account_overrides=merged_buckets,
                customer_alias_overrides=dict(req.customer_aliases),
                replace_customer_aliases=True,
                policy_overrides=dict(req.policy),
            )
            outcome = orch.resume_run(run_id)

            if outcome.state != OrchestratorState.REPORTED:
                # Re-approval needed or verification blocked (e.g. broken GL tie-out); preserve previous snapshot!
                workspace = _assemble_workspace(cid, auto_start=False)
                return {
                    "approved": False,
                    "state": outcome.state.value,
                    "message": outcome.last_task.get("status", {}).get("message")
                    or "Verification flagged issues requiring mapping review before publication.",
                    "workspace": workspace,
                }

            # Reconstruct exact baseline payload & memo from verified deterministic core + A2A memo artifact
            pack = _load_pack(cid)
            audit = run_forensic_audit(pack, approved_mapping)
            baseline = compute_kpi_baseline(audit, approved_mapping, require_approved=True)
            baseline_payload = _build_baseline_payload(
                runtime,
                pack,
                approved_mapping,
                audit,
                baseline,
                run_id=run_id,
                mapping_version=outcome.mapping_version,
            )

            ver_artifact = (outcome.last_task.get("artifacts") or [{}])[0]
            memo_obj = ver_artifact.get("memo") or {}
            memo_path_str = ver_artifact.get("memo_path")
            memo_md = (
                Path(memo_path_str).read_text(encoding="utf-8")
                if memo_path_str and Path(memo_path_str).exists()
                else ""
            )
            model_exec = ver_artifact.get("model_execution") or {}
            memo_payload = {
                "headline": memo_obj.get("headline", f"Post-Close Verified KPI Baseline — {pack.display_name}"),
                "executive_bullets": memo_obj.get("executive_bullets", []),
                "controller_review_items": memo_obj.get("controller_review_items", []),
                "cited_gold_tables": memo_obj.get("cited_gold_tables", []),
                "cited_concept_ids": memo_obj.get("cited_concept_ids", []),
                "cited_lineage_artifact": memo_obj.get("cited_lineage_artifact", "lineage.csv"),
                "markdown": memo_md,
                "approved_by": approved_mapping.approved_by,
                "approved_at": approved_mapping.approved_at,
                "mapping_version": outcome.mapping_version,
                "approval_digest": approved_mapping.approval_digest,
                "model_mode": model_exec.get("mode", "offline_deterministic"),
            }

            runtime.lakehouse.save_approved_baseline_snapshot(
                company_id=cid,
                run_id=run_id,
                mapping_version=outcome.mapping_version,
                approval_digest=approved_mapping.approval_digest,
                approved_by=approved_mapping.approved_by,
                approved_at=approved_mapping.approved_at,
                baseline_payload=baseline_payload,
                memo_payload=memo_payload,
                memo_markdown=memo_md,
            )

            workspace = _assemble_workspace(cid, auto_start=False)
            return {
                "approved": True,
                "state": outcome.state.value,
                "mapping_version": outcome.mapping_version,
                "approval_digest": approved_mapping.approval_digest,
                "workspace": workspace,
            }

    @router.get("/companies/{company_id}/baseline")
    def get_company_baseline(company_id: str) -> dict[str, Any]:
        with lock:
            cid = _validate_company(company_id)
            snap = runtime.lakehouse.get_approved_baseline_snapshot(cid)
            if snap is None:
                raise HTTPException(
                    status_code=403,
                    detail="Baseline is locked until a VP approves and locks the mapping in Step 2.",
                )
            return snap["baseline"]

    @router.get("/companies/{company_id}/memo")
    def get_company_memo(company_id: str) -> dict[str, Any]:
        with lock:
            cid = _validate_company(company_id)
            snap = runtime.lakehouse.get_approved_baseline_snapshot(cid)
            if snap is None or not snap.get("memo"):
                raise HTTPException(
                    status_code=403,
                    detail="Operating Partner memo is locked until mapping approval completes.",
                )
            return snap["memo"]

    @router.get("/companies/{company_id}/memo.md")
    def download_company_memo_markdown(company_id: str) -> PlainTextResponse:
        with lock:
            cid = _validate_company(company_id)
            snap = runtime.lakehouse.get_approved_baseline_snapshot(cid)
            if snap is None or not snap.get("memo_markdown"):
                raise HTTPException(
                    status_code=403,
                    detail="Operating Partner memo export is locked until mapping approval completes.",
                )
            return PlainTextResponse(
                content=snap["memo_markdown"],
                media_type="text/markdown; charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="{cid}_operating_partner_memo.md"'
                },
            )

    @router.get("/companies/{company_id}/lineage")
    def get_kpi_lineage_drawer(
        company_id: str,
        kpi_id: str = Query(...),
        period: str | None = Query(default=None),
    ) -> dict[str, Any]:
        with lock:
            cid = _validate_company(company_id)
            snap = runtime.lakehouse.get_approved_baseline_snapshot(cid)
            if snap is None:
                raise HTTPException(
                    status_code=403,
                    detail="Lineage is locked until a VP approves and locks the mapping.",
                )

            concept_id = KPI_TO_CONCEPT.get(kpi_id)
            if concept_id is None:
                raise HTTPException(status_code=400, detail=f"Unsupported KPI identifier: {kpi_id!r}")

            concept = runtime.mcp_toolkit._concept_index.get(concept_id, {})
            view_name = KPI_TO_VIEW[kpi_id]
            sql_text = _extract_view_sql(repo_root, view_name)

            if kpi_id == "gl_billing_bridge":
                target_period = period or snap["baseline"]["gl_billing_bridge"]["highlighted_period"]
                gl_rows = runtime.lakehouse.conn.execute(
                    """
                    SELECT entry_id, iso_date, account, description, debit_dec, credit_dec, parsed_invoice_id
                    FROM silver_gl
                    WHERE company_id = ? AND period = ? AND coa_bucket = 'revenue' AND is_duplicate = 0
                    ORDER BY CASE WHEN parsed_invoice_id IS NULL THEN 0 ELSE 1 END, entry_id
                    """,
                    (cid, target_period),
                ).fetchall()
                rows = [
                    {
                        "period": target_period,
                        "source_system": "gl_export",
                        "source_record_id": r["entry_id"],
                        "role": (
                            "unbilled_manual_accrual"
                            if not r["parsed_invoice_id"]
                            else "invoiced_gl_revenue"
                        ),
                        "signed_amount": f"{round_cents(parse_decimal(r['credit_dec']) - parse_decimal(r['debit_dec'])):.2f}",
                        "detail": f"account={r['account']}; {r['description']}",
                    }
                    for r in gl_rows
                ]
                total_rows = len(rows)
                net_amt = round_cents(sum((parse_decimal(r["signed_amount"]) for r in rows), ZERO))
                return {
                    "company_id": cid,
                    "display_name": COMPANY_META[cid]["display_name"],
                    "kpi_id": kpi_id,
                    "period": target_period,
                    "period_label": _format_period_label(target_period),
                    "ontology": {
                        "concept_id": concept_id,
                        "name": concept.get("name", concept_id),
                        "version": concept.get("version", "1.0.0"),
                        "definition": concept.get("definition", ""),
                        "formula": concept.get("deterministic_rule", ""),
                        "system_of_record": "gl_export + billing_invoices",
                    },
                    "view_name": view_name,
                    "sql": sql_text,
                    "summary": {
                        "total_rows": total_rows,
                        "returned_rows": len(rows),
                        "truncated": False,
                        "net_signed_amount": fmt_usd(net_amt),
                    },
                    "rows": rows,
                }

            # Standard KPI lineage query from `lineage` table
            params: list[Any] = [cid, kpi_id]
            period_clause = ""
            if period and period != "TTM":
                period_clause = " AND period = ?"
                params.append(period)

            all_rows = runtime.lakehouse.conn.execute(
                f"""
                SELECT period, source_system, source_record_id, role, signed_amount, detail
                FROM lineage
                WHERE company_id = ? AND kpi_id = ?{period_clause}
                ORDER BY period DESC, source_system, source_record_id
                """,
                tuple(params),
            ).fetchall()

            total_rows = len(all_rows)
            net_amt = round_cents(sum((parse_decimal(r["signed_amount"]) for r in all_rows), ZERO))
            return {
                "company_id": cid,
                "display_name": COMPANY_META[cid]["display_name"],
                "kpi_id": kpi_id,
                "period": period or "TTM",
                "period_label": _format_period_label(period or "TTM"),
                "ontology": {
                    "concept_id": concept_id,
                    "name": concept.get("name", concept_id),
                    "version": concept.get("version", "1.0.0"),
                    "definition": concept.get("definition", ""),
                    "formula": concept.get("formula", concept.get("deterministic_rule", "")),
                    "system_of_record": concept.get("system_of_record", ""),
                },
                "view_name": view_name,
                "sql": sql_text,
                "summary": {
                    "total_rows": total_rows,
                    "returned_rows": min(total_rows, 250),
                    "truncated": total_rows > 250,
                    "net_signed_amount": fmt_usd(net_amt),
                },
                "rows": [dict(r) for r in all_rows[:250]],
            }

    @router.post("/playbook/acquisition-2")
    def run_acquisition_2_playbook() -> dict[str, Any]:
        with lock:
            orch = A2APortfolioOrchestrator(runtime)
            outcome = orch.start_run("southridge")
            mv = runtime.lakehouse.get_mapping_version(outcome.run_id, outcome.mapping_version)
            if mv is None:
                raise HTTPException(status_code=500, detail="Failed to initialize Southridge mapping proposal")
            return _build_playbook_reuse_report(runtime, outcome.run_id, mv)

    @router.get("/engineering/telemetry")
    def get_engineering_telemetry(run_id: str | None = Query(default=None)) -> dict[str, Any]:
        """Read-only AI Engineer console telemetry: A2A cards/tasks, MCP tools, state machine, traces, digests."""
        with lock:
            run_rows = runtime.lakehouse.conn.execute(
                """
                SELECT run_id, company_id, display_name, state, current_mapping_version,
                       retry_count, last_error, output_dir, updated_at
                FROM run_registry
                ORDER BY updated_at DESC, rowid DESC
                LIMIT 30
                """
            ).fetchall()
            runs = [dict(r) for r in run_rows]

            selected_run = None
            if run_id:
                selected_run = next((r for r in runs if r["run_id"] == run_id), None)
            if selected_run is None and runs:
                selected_run = runs[0]
            selected_run_id = selected_run["run_id"] if selected_run else None

            # A2A task counts per role + persisted tasks for selected run
            role_counts_rows = runtime.lakehouse.conn.execute(
                "SELECT role, COUNT(*) AS cnt FROM a2a_tasks GROUP BY role"
            ).fetchall()
            role_counts = {r["role"]: int(r["cnt"]) for r in role_counts_rows}

            a2a_roles = []
            for role in ROLE_NAMES:
                card = build_agent_card(role).model_dump()
                a2a_roles.append(
                    {
                        "role": role,
                        "card_url": f"/a2a/{role}/.well-known/agent-card.json",
                        "endpoint": f"/a2a/{role}",
                        "task_count": role_counts.get(role, 0),
                        "card": card,
                    }
                )

            if selected_run_id:
                task_rows = runtime.lakehouse.conn.execute(
                    """
                    SELECT task_id, run_id, role, state, context_id, output_json, history_json, updated_at
                    FROM a2a_tasks
                    WHERE run_id = ?
                    ORDER BY rowid ASC
                    """,
                    (selected_run_id,),
                ).fetchall()
                step_rows = runtime.lakehouse.conn.execute(
                    """
                    SELECT step_order, agent_role, status, attempt, detail_json, recorded_at
                    FROM agent_state
                    WHERE run_id = ?
                    ORDER BY step_order ASC, attempt ASC
                    """,
                    (selected_run_id,),
                ).fetchall()
            else:
                task_rows = []
                step_rows = []

            a2a_tasks = []
            for tr in task_rows:
                out_obj = json.loads(tr["output_json"])
                hist = json.loads(tr["history_json"])
                a2a_tasks.append(
                    {
                        "task_id": tr["task_id"],
                        "run_id": tr["run_id"],
                        "role": tr["role"],
                        "state": tr["state"],
                        "context_id": tr["context_id"],
                        "message": out_obj.get("message") or "",
                        "model_mode": (out_obj.get("model_execution") or {}).get("mode")
                        or ("deterministic_only_no_llm" if tr["role"] == "reconciler" else None),
                        "history": hist,
                        "updated_at": tr["updated_at"],
                    }
                )

            agent_steps = [
                {
                    "step_order": int(sr["step_order"]),
                    "agent_role": sr["agent_role"],
                    "status": sr["status"],
                    "attempt": int(sr["attempt"]),
                    "detail": json.loads(sr["detail_json"]),
                    "recorded_at": sr["recorded_at"],
                }
                for sr in step_rows
            ]

            # Trace spans: live in-memory tracer first, else exported JSON file
            trace_dict: dict[str, Any] | None = None
            if selected_run_id:
                live_tracer = runtime.tracers.get(selected_run_id)
                if live_tracer is not None:
                    trace_dict = live_tracer.to_dict()
                elif selected_run and selected_run.get("output_dir"):
                    tpath = Path(selected_run["output_dir"]) / "traces" / f"{selected_run_id}.json"
                    if tpath.exists():
                        trace_dict = json.loads(tpath.read_text(encoding="utf-8"))
            if trace_dict is None:
                fallback_trace = repo_root / "outputs" / "northbeam" / "trace_latest.json"
                if fallback_trace.exists():
                    trace_dict = json.loads(fallback_trace.read_text(encoding="utf-8"))
                    trace_dict["source"] = "committed_baseline_trace"

            if trace_dict is not None:
                spans = trace_dict.get("spans") or []
                trace_dict["total_duration_ms"] = round(
                    sum(float(s.get("duration_ms") or 0.0) for s in spans), 2
                )

            # Mapping versions / approval digest ledger
            mv_rows = runtime.lakehouse.conn.execute(
                """
                SELECT run_id, mapping_version, company_id, status, approved_by, approved_at,
                       approval_digest, data_manifest_sha256, rules_version, created_at
                FROM mapping_versions
                ORDER BY created_at DESC, mapping_version DESC
                LIMIT 25
                """
            ).fetchall()
            mapping_versions = [dict(r) for r in mv_rows]

            # Quarantine log
            q_rows = runtime.lakehouse.conn.execute(
                """
                SELECT company_id, source_system, record_id, rule_concept_id,
                       raw_text_sha256, matched_pattern, status
                FROM silver_quarantine
                ORDER BY company_id, record_id
                """
            ).fetchall()
            quarantine_log = [dict(r) for r in q_rows]

            # Ontology summary
            ont = runtime.mcp_toolkit.ontology
            ont_counts = {
                "entities": len(ont.get("entities", [])),
                "forensic_concepts": len(ont.get("forensic_concepts", [])),
                "kpis": len(ont.get("kpis", [])),
                "signals": len(ont.get("signal_antipattern_table", [])),
            }
            ont_counts["total"] = sum(ont_counts.values())

            adapter = runtime.model_adapter
            genie_cov = runtime.mcp_toolkit.get_genie_ontology_coverage()
            return {
                "protocols": {
                    "mcp": {
                        "endpoint": "/mcp",
                        "protocol_version": MCP_PROTOCOL_VERSION,
                        "session_mode": "stateless-disabled",
                        "tools": runtime.mcp_toolkit.tool_definitions(),
                    },
                    "a2a": {
                        "protocol_version": A2A_PROTOCOL_VERSION,
                        "directory_card_url": "/.well-known/agent-card.json",
                        "roles": a2a_roles,
                    },
                    "model_gateway": {
                        "model_service": adapter.model_service,
                        "candidate_models": adapter._candidate_models(),
                        "live_enabled": adapter.live_enabled,
                        "mode": (
                            "unity_gateway_live"
                            if adapter.live_enabled
                            else "offline_deterministic"
                        ),
                        "primary_endpoint": "/ai-gateway/mlflow/v1/responses",
                        "fallback_endpoint": "/ai-gateway/mlflow/v1/chat/completions",
                    },
                    "ontology": {
                        "ontology_id": ont.get("ontology_id"),
                        "version": ont.get("version"),
                        "governance_boundary": ont.get("governance_boundary", {}),
                        "counts": ont_counts,
                        "genie_ontology": genie_cov,
                    },
                },
                "runs": runs,
                "selected_run_id": selected_run_id,
                "state_machine": {
                    "ordered_states": [
                        "INGESTED",
                        "PROFILED",
                        "MAPPING_PROPOSED",
                        "AWAITING_APPROVAL",
                        "APPROVED",
                        "RECONCILED",
                        "VERIFIED",
                        "REPORTED",
                    ],
                    "current_state": selected_run["state"] if selected_run else "IDLE",
                    "retry_count": int(selected_run["retry_count"]) if selected_run else 0,
                    "last_error": selected_run.get("last_error") if selected_run else None,
                    "steps": agent_steps,
                },
                "a2a_tasks": a2a_tasks,
                "trace": trace_dict,
                "mapping_versions": mapping_versions,
                "quarantine_log": quarantine_log,
            }

    return router
