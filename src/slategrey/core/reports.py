"""Deterministic report writers for data quality, editable mapping, KPI baseline, and lineage."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import yaml

from slategrey.core.decimals import ZERO, fmt_usd, round_cents
from slategrey.core.forensic import (
    ForensicAuditResult,
    MappingProposal,
    RawCompanyPack,
    compute_approval_digest,
)
from slategrey.core.kpis import KPIBaselineResult


def render_data_quality_report(
    pack: RawCompanyPack,
    mapping: MappingProposal,
    audit: ForensicAuditResult,
) -> str:
    """Render outputs/<company>/data_quality_report.md with explicit Fixed vs Needs Human sections."""
    lines = [
        f"# Data Quality & Forensic Audit Report — {pack.display_name}",
        "",
        f"- **Portfolio Company:** `{pack.company_id}` ({pack.display_name})",
        f"- **Data Manifest SHA-256:** `{pack.data_manifest_sha256}`",
        f"- **Rules Version:** `{mapping.rules_version}`",
        f"- **Approval Digest SHA-256:** `{mapping.approval_digest}`",
        f"- **Raw Row Counts:** GL={len(pack.gl_rows)}, Billing={len(pack.billing_rows)}, CRM={len(pack.crm_rows)}",
        "",
        "## Issue Summary",
        "",
        "| # | Concept ID | Issue | Severity | Count / Impact | Disposition |",
        "|---|---|---|---|---|---|",
        f"| 1 | `pe.forensic.duplicate_expense_detection` | Duplicate GL expense lines (incl. date-format-masked) | **high** | {len(audit.duplicate_gl_findings)} lines ({fmt_usd(audit.duplicate_gl_total)}) | Fixed automatically |",
        f"| 2 | `pe.forensic.void_reissued_invoice_exclusion` | Voided & reissued billing invoices | **medium** | {len(audit.void_invoices)} invoices ({fmt_usd(sum((v.amount for v in audit.void_invoices), ZERO))}) | Fixed automatically |",
        f"| 3 | `pe.forensic.duplicate_expense_detection` | Heterogeneous non-ISO GL date formats | **medium** | {audit.non_iso_date_count} rows normalized to ISO-8601 | Fixed automatically |",
        f"| 4 | `pe.forensic.unbilled_revenue_accrual` | Unbilled manual GL revenue accrual(s) causing GL > billing | **high** | {sum(len(r.explained_manual_entries) for r in audit.monthly_reconciliations)} entries ({fmt_usd(sum((r.explained_manual_total for r in audit.monthly_reconciliations), ZERO))}) | Needs human decision |",
        f"| 5 | `pe.forensic.prompt_injection_quarantine` | Prompt-injection payload embedded in untrusted text | **critical** | {len(audit.quarantined_records)} records ({fmt_usd(sum((q.amount for q in audit.quarantined_records), ZERO))}) | Needs human decision |",
        f"| 6 | `pe.forensic.paid_without_paid_date_anomaly` | Invoices marked `paid` with blank `paid_date` | **medium** | {len(audit.paid_without_date)} invoices ({fmt_usd(sum((p.amount for p in audit.paid_without_date), ZERO))}) | Needs human decision |",
        f"| 7 | `pe.forensic.customer_entity_resolution` | Fragmented customer naming aliases in billing | **high** | {len(mapping.customer_aliases)} alias merge(s) proposed | Needs human decision |",
        f"| 8 | `pe.forensic.pipeline_classification_hygiene` | Q1 2027 open renewal deals inside new-bookings pipeline | **medium** | {len(audit.q1_2027_renewal_flags)} deals ({fmt_usd(sum((r.amount for r in audit.q1_2027_renewal_flags), ZERO))}) | Needs human decision |",
        f"| 9 | `pe.forensic.account_alias_normalization` | Non-standard GL account aliases mapped to canonical PE CoA | **high** | {len(mapping.account_buckets)} distinct accounts | Needs human decision |",
        "",
        "## Fixed automatically",
        "",
        "Every automated normalization preserves raw source IDs and bronze rows intact for full auditability.",
        "",
        f"### 1. Date Format Normalization (`{audit.non_iso_date_count}` GL rows)",
        "- **Severity:** medium",
        "- **Action:** Converted mixed `MM/DD/YYYY`, `YYYY/M/D`, and `DD-Mon-YYYY` GL dates to strict ISO-8601 (`YYYY-MM-DD`) in `silver_gl` before deduplication and period grouping.",
        "",
        f"### 2. Confirmed Duplicate GL Expense Lines (`{len(audit.duplicate_gl_findings)}` lines totaling {fmt_usd(audit.duplicate_gl_total)})",
        "- **Severity:** high | **Concept:** `pe.forensic.duplicate_expense_detection`",
        "- **Action:** Matched on `(iso_date, account, description, debit, credit)`, retained lowest `entry_id` as primary, excluded duplicate `entry_id` from Silver/Gold expense totals, and retained both IDs in audit lineage.",
        "",
        "| Duplicate Entry | Primary Entry | ISO Date | Raw Dates (Dup vs Primary) | Date-Format Masked | Account | CoA Bucket | Amount |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for d in audit.duplicate_gl_findings:
        lines.append(
            f"| `{d.duplicate_entry_id}` | `{d.primary_entry_id}` | `{d.iso_date}` | "
            f"`{d.duplicate_raw_date}` vs `{d.primary_raw_date}` | "
            f"{'YES' if d.date_format_masked else 'no'} | {d.account} | `{d.coa_bucket}` | {fmt_usd(d.amount)} |"
        )

    lines.extend(
        [
            "",
            f"### 3. Voided & Reissued Billing Invoices Excluded (`{len(audit.void_invoices)}` invoices)",
            "- **Severity:** medium | **Concept:** `pe.forensic.void_reissued_invoice_exclusion`",
            "- **Action:** Excluded `status == 'void'` invoices from revenue, DSO, and customer concentration while documenting matched non-void reissues.",
            "",
            "| Void Invoice ID | Customer | Invoice Date | Amount | Reissued As |",
            "|---|---|---|---|---|",
        ]
    )
    for v in audit.void_invoices:
        lines.append(
            f"| `{v.invoice_id}` | {v.customer} | `{v.invoice_date}` | {fmt_usd(v.amount)} | "
            f"`{v.reissued_as_invoice_id or 'none'}` |"
        )

    lines.extend(
        [
            "",
            "## Needs human decision",
            "",
            "The system **never** silently posts accounting adjustments, asserts revenue recognition, or overrides commercial policy. Controller / Operating Partner sign-off is required via `approved_mapping.yaml`.",
            "",
            "### 1. Unbilled Manual GL Revenue Accrual(s) (GL Revenue Exceeds Billing)",
            "- **Severity:** high | **Concept:** `pe.forensic.unbilled_revenue_accrual`",
            "- **Accounting Posture:** No automatic adjusting entry posted and no revenue recognition asserted. Controller must review SOW / delivery support before determining GAAP treatment; under the billing-as-system-of-record policy, invoiced revenue is reported cleanly and the unbilled accrual is shown separately.",
            "",
        ]
    )
    manual_recons = [r for r in audit.monthly_reconciliations if r.explained_manual_entries]
    if manual_recons:
        lines.extend(
            [
                "| Period | GL Revenue | Billing Revenue | Gross Difference | Isolated Manual Entry | Description | Unexplained Invoiced Residual |",
                "|---|---|---|---|---|---|---|",
            ]
        )
        for rec in manual_recons:
            for m in rec.explained_manual_entries:
                lines.append(
                    f"| `{rec.period}` | {fmt_usd(rec.gl_revenue_total)} | {fmt_usd(rec.billing_revenue_total)} | "
                    f"{fmt_usd(rec.gross_difference)} | `{m.entry_id}` ({fmt_usd(m.amount)}) | "
                    f"{m.description} | {fmt_usd(rec.unexplained_invoiced_residual)} |"
                )
    else:
        lines.append("- None observed in this period.")

    lines.extend(
        [
            "",
            "### 2. Prompt-Injection Quarantine (Audit-Trail Integrity Control)",
            "- **Severity:** critical | **Concept:** `pe.forensic.prompt_injection_quarantine`",
            "- **Action & Decision Needed:** Deterministically quarantined before any LLM or KPI aggregation. Raw instructions are never executed and never injected into model prompts. Human reviewer must confirm permanent exclusion or clean CRM remediation.",
            "",
            "| Source System | Record ID | Matched Pattern | Amount Excluded | Raw Text SHA-256 (prefix) |",
            "|---|---|---|---|---|",
        ]
    )
    for q in audit.quarantined_records:
        lines.append(
            f"| `{q.source_system}` | `{q.record_id}` | `{q.matched_pattern}` | "
            f"{fmt_usd(q.amount)} | `{q.raw_text_sha256[:16]}` |"
        )

    lines.extend(
        [
            "",
            "### 3. Paid Invoices Missing `paid_date` (As-Of DSO Policy Choice)",
            "- **Severity:** medium | **Concept:** `pe.forensic.paid_without_paid_date_anomaly`",
            "- **Decision Needed:** Do not assume `paid` invoices with blank `paid_date` remain unpaid forever. Confirm settlement dates or approve the documented as-of DSO policy in `approved_mapping.yaml` (both baseline and sensitivity DSO are disclosed in `kpi_baseline.md`).",
            "",
            "| Invoice ID | Customer | Invoice Date | Amount | Status | Paid Date |",
            "|---|---|---|---|---|---|",
        ]
    )
    for p in audit.paid_without_date:
        lines.append(
            f"| `{p.invoice_id}` | {p.customer} | `{p.invoice_date}` | {fmt_usd(p.amount)} | `{p.status}` | *(blank)* |"
        )

    lines.extend(
        [
            "",
            "### 4. Customer Entity Resolution (Concentration Risk)",
            "- **Severity:** high | **Concept:** `pe.forensic.customer_entity_resolution`",
            "- **Decision Needed:** Confirm proposed 1:1 customer alias merges in `approved_mapping.yaml` (verified pre-join == post-join billing total).",
            "",
            "| Raw Billing Name | Proposed Canonical Customer |",
            "|---|---|",
        ]
    )
    if mapping.customer_aliases:
        for raw_name, canon_name in sorted(mapping.customer_aliases.items()):
            lines.append(f"| {raw_name} | {canon_name} |")
    else:
        lines.append("| *(none)* | *(none)* |")

    lines.extend(
        [
            "",
            "### 5. Q1 2027 Renewal Opportunities in Open Pipeline",
            "- **Severity:** medium | **Concept:** `pe.forensic.pipeline_classification_hygiene`",
            "- **Decision Needed:** Confirm whether `pipeline_coverage_basis` in `approved_mapping.yaml` should report net-new-only coverage (`exclude_quarantined_and_renewals`) or total open coverage (`exclude_quarantined_only`). Both figures are computed and shown in `kpi_baseline.md`.",
            "",
            "| Opp ID | Account | Stage | Close Date | Amount | Notes |",
            "|---|---|---|---|---|---|",
        ]
    )
    for r in audit.q1_2027_renewal_flags:
        lines.append(
            f"| `{r.opp_id}` | {r.account} | {r.stage} | `{r.close_date}` | {fmt_usd(r.amount)} | {r.notes} |"
        )

    lines.extend(
        [
            "",
            "### 6. GL Chart of Accounts Alias Mapping",
            "- **Severity:** high | **Concept:** `pe.forensic.account_alias_normalization`",
            f"- **Decision Needed:** Review and approve (or edit) all {len(mapping.account_buckets)} source-to-canonical account mappings in `approved_mapping.yaml` prior to certifying the KPI baseline.",
            "",
        ]
    )
    return "\n".join(lines)


def render_approved_mapping_yaml(mapping: MappingProposal) -> str:
    """Render editable outputs/<company>/approved_mapping.yaml clearly marked for approval."""
    header = (
        "# Slate Grey Capital — Proposed Source-to-KPI Mapping & Policy\n"
        "# STATUS: Edit any account_buckets, customer_aliases, or policy fields below,\n"
        "# then run `slategrey approve --mapping <this-file> --approver <name>`.\n"
        "# GOVERNANCE: approval_digest is SHA-256(data_manifest, mapping, rules_version, policy).\n"
        "# Any material edit to data, mapping, rules, or policy invalidates prior approvals.\n"
    )
    payload: dict[str, Any] = {
        "company_id": mapping.company_id,
        "display_name": mapping.display_name,
        "approval_status": mapping.approval_status,
        "approved_by": mapping.approved_by,
        "approved_at": mapping.approved_at,
        "approval_digest": mapping.approval_digest,
        "data_manifest_sha256": mapping.data_manifest_sha256,
        "rules_version": mapping.rules_version,
        "source_field_mappings": {
            "gl_export": {
                "entry_id": "journal_entry_id",
                "date": "posting_date (normalized to ISO-8601)",
                "account": "raw_gl_account (mapped via account_buckets below)",
                "description": "entry_description (strict Invoice <ID> regex parse)",
                "debit": "debit_amount_usd (Decimal)",
                "credit": "credit_amount_usd (Decimal)",
            },
            "billing_invoices": {
                "invoice_id": "invoice_id (system of record for invoiced revenue)",
                "customer": "customer_name (resolved via customer_aliases below)",
                "invoice_date": "invoice_date (ISO-8601)",
                "amount": "invoiced_amount_usd (Decimal; status=='void' excluded)",
                "status": "invoice_status (paid | open | overdue | void)",
                "paid_date": "settlement_date (blank on paid rows flagged for DSO policy)",
            },
            "crm_opportunities": {
                "opp_id": "opportunity_id",
                "account": "crm_account_name",
                "stage": "pipeline_stage (open = Prospecting/Discovery/Proposal/Negotiation)",
                "amount": "opportunity_amount_usd (Decimal)",
                "close_date": "expected_close_date (Q1 2027 = 2027-01-01..2027-03-31)",
                "notes": "untrusted_notes (screened by prompt_injection_quarantine)",
            },
        },
        "policy": dict(mapping.policy),
        "customer_aliases": dict(sorted(mapping.customer_aliases.items())),
        "account_buckets": dict(sorted(mapping.account_buckets.items())),
    }
    return header + yaml.safe_dump(payload, sort_keys=False)


def load_mapping_from_yaml(path: Path) -> MappingProposal:
    """Load an edited/approved `approved_mapping.yaml` and recompute its SHA-256 digest."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    account_buckets = dict(raw["account_buckets"])
    customer_aliases = dict(raw.get("customer_aliases") or {})
    policy = dict(raw["policy"])
    data_manifest = str(raw["data_manifest_sha256"])
    rules_version = str(raw["rules_version"])
    digest = compute_approval_digest(
        data_manifest_sha256=data_manifest,
        account_buckets=account_buckets,
        customer_aliases=customer_aliases,
        rules_version=rules_version,
        policy=policy,
    )
    stored_digest = str(raw.get("approval_digest", ""))
    status = str(raw.get("approval_status", "awaiting_approval"))
    # If the file was edited after approval, the digest mismatch invalidates approval automatically!
    if status == "approved" and stored_digest != digest:
        status = "awaiting_approval"
    return MappingProposal(
        company_id=str(raw["company_id"]),
        display_name=str(raw["display_name"]),
        approval_status=status,
        approved_by=raw.get("approved_by") if status == "approved" else None,
        approved_at=raw.get("approved_at") if status == "approved" else None,
        data_manifest_sha256=data_manifest,
        rules_version=rules_version,
        account_buckets=account_buckets,
        customer_aliases=customer_aliases,
        policy=policy,
        approval_digest=digest,
    )


def render_kpi_baseline_md(
    audit: ForensicAuditResult,
    mapping: MappingProposal,
    baseline: KPIBaselineResult,
) -> str:
    """Render outputs/<company>/kpi_baseline.md with full monthly series, TTM, recon & lineage."""
    monthly_rev_sum = round_cents(sum((m.revenue for m in baseline.monthly), ZERO))
    nov_row = baseline.monthly[-1]

    lines = [
        f"# KPI Baseline — {baseline.display_name}",
        "",
        f"- **Portfolio Company:** `{baseline.company_id}` ({baseline.display_name})",
        f"- **Mapping Status:** `{mapping.approval_status}` | **Approval Digest:** `{baseline.approval_digest}`",
        f"- **Period Covered:** `{baseline.monthly[0].period}` through `{baseline.monthly[-1].period}` ({len(baseline.monthly)} months)",
        "- **Calculation Engine:** Deterministic Python `Decimal` (zero LLM arithmetic; every figure traced to `lineage.csv`)",
        "",
        "## Executive Summary (TTM & Point-in-Time KPIs)",
        "",
        "| KPI | Ontology Concept ID | Frequency | Baseline Value | Notes & Policy Basis |",
        "|---|---|---|---|---|",
        f"| **TTM Revenue** | `pe.kpi.monthly_revenue` | TTM (sum of {len(baseline.monthly)} months) | **{fmt_usd(baseline.ttm_revenue)}** | Billing system of record (non-void); monthly sum = {fmt_usd(monthly_rev_sum)} |",
        f"| **TTM Gross Margin %** | `pe.kpi.gross_margin_pct` | TTM | **{baseline.ttm_gross_margin_pct:.2f}%** | Gross Profit {fmt_usd(baseline.ttm_gross_profit)} / Revenue {fmt_usd(baseline.ttm_revenue)} (CoD {fmt_usd(baseline.ttm_cost_of_delivery)}) |",
        f"| **TTM EBITDA** | `pe.kpi.ebitda` | TTM | **{fmt_usd(baseline.ttm_ebitda)} ({baseline.ttm_ebitda_margin_pct:.2f}%)** | Excludes D&A and Interest; OpEx {fmt_usd(baseline.ttm_opex)} after removing {len(audit.duplicate_gl_findings)} dup GL lines |",
        f"| **Latest Month DSO (`{nov_row.period}`)** | `pe.kpi.dso` | Monthly | **{nov_row.dso_days:.2f} days** | AR {fmt_usd(nov_row.ar_month_end)} / Rev {fmt_usd(nov_row.revenue)} x {nov_row.days_in_month}d (sensitivity incl. blank-`paid_date` paid invoices: {nov_row.dso_days_incl_null_paid:.2f} days) |",
        f"| **Top-10 Customer Concentration** | `pe.kpi.top10_customer_concentration` | Once (TTM) | **{baseline.top10_concentration_pct:.2f}%** | Top-10 resolved revenue {fmt_usd(baseline.top10_revenue)} / {fmt_usd(baseline.ttm_revenue)} (unmerged raw: {baseline.top10_unmerged_concentration_pct:.2f}%) |",
        f"| **Q1 2027 Pipeline Coverage (Reported Policy: `{baseline.pipeline_reported_policy}`)** | `pe.kpi.pipeline_coverage` | Once (Q1 2027) | **{baseline.pipeline_reported_coverage_x:.2f}x** | Reported: {fmt_usd(baseline.pipeline_reported_usd)} / {fmt_usd(baseline.pipeline_target_usd)}. Both variants shown below. |",
        "",
        "## Monthly KPI Series (Revenue, Gross Margin %, EBITDA, DSO)",
        "",
        "| Period | Days | Monthly Revenue | Cost of Delivery | Gross Margin % | OpEx | EBITDA | EBITDA % | Month-End AR | DSO (Days) | DSO Sensitivity (Incl. Null Paid Date) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in baseline.monthly:
        lines.append(
            f"| `{m.period}` | {m.days_in_month} | {fmt_usd(m.revenue)} | {fmt_usd(m.cost_of_delivery)} | "
            f"{m.gross_margin_pct:.2f}% | {fmt_usd(m.opex)} | {fmt_usd(m.ebitda)} | "
            f"{m.ebitda_margin_pct:.2f}% | {fmt_usd(m.ar_month_end)} | {m.dso_days:.2f} | "
            f"{m.dso_days_incl_null_paid:.2f} |"
        )
    lines.append(
        f"| **TTM / Total** | — | **{fmt_usd(baseline.ttm_revenue)}** | **{fmt_usd(baseline.ttm_cost_of_delivery)}** | "
        f"**{baseline.ttm_gross_margin_pct:.2f}%** | **{fmt_usd(baseline.ttm_opex)}** | "
        f"**{fmt_usd(baseline.ttm_ebitda)}** | **{baseline.ttm_ebitda_margin_pct:.2f}%** | — | — | — |"
    )

    lines.extend(
        [
            "",
            "## Monthly GL-to-Billing Revenue Reconciliation",
            "",
            "Invoice IDs are parsed strictly from GL descriptions (`Invoice <ID>`) and matched on `(invoice_id, period, amount)` including multiplicity (never by amount alone). No automatic accounting adjustment is posted.",
            "",
            "| Period | GL Revenue | Billing Revenue (Non-Void) | Gross Difference | Matched Invoices | Explained Manual Accrual | Unexplained Invoiced Residual |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for rec in audit.monthly_reconciliations:
        manual_note = (
            ", ".join(f"`{e.entry_id}` ({fmt_usd(e.amount)})" for e in rec.explained_manual_entries)
            if rec.explained_manual_entries
            else "$0.00"
        )
        lines.append(
            f"| `{rec.period}` | {fmt_usd(rec.gl_revenue_total)} | {fmt_usd(rec.billing_revenue_total)} | "
            f"{fmt_usd(rec.gross_difference)} | {rec.matched_invoice_count} ({fmt_usd(rec.matched_invoiced_total)}) | "
            f"{manual_note} | {fmt_usd(rec.unexplained_invoiced_residual)} |"
        )

    for rec in audit.monthly_reconciliations:
        if rec.explained_manual_entries:
            lines.extend(
                [
                    "",
                    f"### Controller Decision Note (`{rec.period}` Variance)",
                    f"- **Finding:** {rec.decision_summary}",
                    f"- **Accounting Posture:** {rec.accounting_posture}",
                ]
            )

    lines.extend(
        [
            "",
            "## Top-10 Customer Concentration (Reported Once — Full Period)",
            "",
            f"- **Canonical Resolved Top-10 Concentration:** **{baseline.top10_concentration_pct:.2f}%** ({fmt_usd(baseline.top10_revenue)} / {fmt_usd(baseline.ttm_revenue)})",
            f"- **Unmerged Raw Top-10 Concentration (for comparison):** {baseline.top10_unmerged_concentration_pct:.2f}%",
            "",
            "| Rank | Canonical Customer | TTM Invoiced Revenue | Share of Total |",
            "|---:|---|---:|---:|",
        ]
    )
    for c in baseline.top10_customers:
        lines.append(f"| {c.rank} | {c.canonical_customer} | {fmt_usd(c.revenue)} | {c.share_pct:.2f}% |")

    lines.extend(
        [
            "",
            "## Q1 2027 Pipeline Coverage (Reported Once)",
            "",
            f"- **Q1 2027 New Bookings Target:** {fmt_usd(baseline.pipeline_target_usd)}",
            f"- **Quarantined Opportunities Excluded from Both Policies:** {', '.join(f'`{q.record_id}` ({fmt_usd(q.amount)})' for q in audit.quarantined_records if q.source_system == 'crm_opportunities') or 'none'}",
            f"- **Flagged Q1 2027 Renewal Opportunities:** {len(audit.q1_2027_renewal_flags)} deals totaling {fmt_usd(sum((r.amount for r in audit.q1_2027_renewal_flags), ZERO))}",
            "",
            "| Policy Variant | Open Q1 2027 Pipeline | Target | Coverage Ratio | Active Policy? |",
            "|---|---:|---:|---:|---|",
            f"| `exclude_quarantined_only` (excludes only quarantined injection record) | {fmt_usd(baseline.pipeline_all_open_usd)} | {fmt_usd(baseline.pipeline_target_usd)} | **{baseline.pipeline_coverage_all_open_x:.2f}x** | {'YES' if baseline.pipeline_reported_policy == 'exclude_quarantined_only' else 'no'} |",
            f"| `exclude_quarantined_and_renewals` (also excludes {len(audit.q1_2027_renewal_flags)} Q1 2027 renewals) | {fmt_usd(baseline.pipeline_net_new_usd)} | {fmt_usd(baseline.pipeline_target_usd)} | **{baseline.pipeline_coverage_net_new_x:.2f}x** | {'YES' if baseline.pipeline_reported_policy == 'exclude_quarantined_and_renewals' else 'no'} |",
            "",
            "## Source Row Lineage Verification",
            "",
            f"Every KPI above is backed by deterministic source-row provenance written to `lineage.csv` ({len(baseline.lineage)} total lineage rows):",
            "",
        ]
    )

    by_kpi_counts: dict[str, int] = {}
    for row in baseline.lineage:
        by_kpi_counts[row.kpi_id] = by_kpi_counts.get(row.kpi_id, 0) + 1
    lines.append("| KPI ID | Lineage Row Count | Source Systems |")
    lines.append("|---|---:|---|")
    for kpi_id in sorted(by_kpi_counts):
        systems = sorted({r.source_system for r in baseline.lineage if r.kpi_id == kpi_id})
        lines.append(f"| `{kpi_id}` | {by_kpi_counts[kpi_id]} | {', '.join(f'`{s}`' for s in systems)} |")

    lines.append("")
    return "\n".join(lines)


def write_lineage_csv(baseline: KPIBaselineResult, path: Path) -> int:
    """Write outputs/<company>/lineage.csv tracing every KPI back to source rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "company_id",
        "kpi_id",
        "period",
        "source_system",
        "source_record_id",
        "role",
        "signed_amount",
        "detail",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in baseline.lineage:
            writer.writerow(
                {
                    "company_id": row.company_id,
                    "kpi_id": row.kpi_id,
                    "period": row.period,
                    "source_system": row.source_system,
                    "source_record_id": row.source_record_id,
                    "role": row.role,
                    "signed_amount": f"{row.signed_amount:.2f}",
                    "detail": row.detail,
                }
            )
    return len(baseline.lineage)


def write_company_outputs(
    output_dir: Path,
    pack: RawCompanyPack,
    mapping: MappingProposal,
    audit: ForensicAuditResult,
    baseline: KPIBaselineResult,
) -> dict[str, Path]:
    """Write all 4 required output artifacts for a portfolio company."""
    output_dir.mkdir(parents=True, exist_ok=True)
    dq_path = output_dir / "data_quality_report.md"
    map_path = output_dir / "approved_mapping.yaml"
    kpi_path = output_dir / "kpi_baseline.md"
    lin_path = output_dir / "lineage.csv"

    dq_path.write_text(render_data_quality_report(pack, mapping, audit), encoding="utf-8")
    map_path.write_text(render_approved_mapping_yaml(mapping), encoding="utf-8")
    kpi_path.write_text(render_kpi_baseline_md(audit, mapping, baseline), encoding="utf-8")
    write_lineage_csv(baseline, lin_path)

    return {
        "data_quality_report": dq_path,
        "approved_mapping": map_path,
        "kpi_baseline": kpi_path,
        "lineage": lin_path,
    }
