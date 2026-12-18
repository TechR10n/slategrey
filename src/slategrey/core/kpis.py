"""Deterministic KPI calculation engine and row-level lineage generator.

Core Invariant: Every KPI and total is calculated purely in Python `Decimal`
from verified Silver tables after the human-approved mapping gate. LLMs never
compute KPIs or totals.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from slategrey.core.decimals import ZERO, parse_decimal, round_2dp, round_cents
from slategrey.core.forensic import ForensicAuditResult, MappingProposal


@dataclass(frozen=True)
class MonthlyKPIRow:
    period: str
    days_in_month: int
    revenue: Decimal
    cost_of_delivery: Decimal
    gross_profit: Decimal
    gross_margin_pct: Decimal
    opex: Decimal
    ebitda: Decimal
    ebitda_margin_pct: Decimal
    ar_month_end: Decimal
    dso_days: Decimal
    ar_month_end_incl_null_paid: Decimal
    dso_days_incl_null_paid: Decimal


@dataclass(frozen=True)
class CustomerShareRow:
    rank: int
    canonical_customer: str
    revenue: Decimal
    share_pct: Decimal


@dataclass(frozen=True)
class LineageRow:
    company_id: str
    kpi_id: str
    period: str
    source_system: str
    source_record_id: str
    role: str
    signed_amount: Decimal
    detail: str


@dataclass(frozen=True)
class KPIBaselineResult:
    company_id: str
    display_name: str
    approval_digest: str
    monthly: tuple[MonthlyKPIRow, ...]
    ttm_revenue: Decimal
    ttm_cost_of_delivery: Decimal
    ttm_gross_profit: Decimal
    ttm_gross_margin_pct: Decimal
    ttm_opex: Decimal
    ttm_ebitda: Decimal
    ttm_ebitda_margin_pct: Decimal
    top10_customers: tuple[CustomerShareRow, ...]
    top10_revenue: Decimal
    top10_concentration_pct: Decimal
    top10_unmerged_concentration_pct: Decimal
    pipeline_target_usd: Decimal
    pipeline_all_open_usd: Decimal
    pipeline_coverage_all_open_x: Decimal
    pipeline_net_new_usd: Decimal
    pipeline_coverage_net_new_x: Decimal
    pipeline_reported_policy: str
    pipeline_reported_usd: Decimal
    pipeline_reported_coverage_x: Decimal
    lineage: tuple[LineageRow, ...]


def _month_end_date(period: str) -> tuple[date, int]:
    year_s, month_s = period.split("-")
    year, month = int(year_s), int(month_s)
    days = calendar.monthrange(year, month)[1]
    return date(year, month, days), days


def compute_kpi_baseline(
    audit: ForensicAuditResult,
    mapping: MappingProposal,
    require_approved: bool = False,
) -> KPIBaselineResult:
    """Compute all 6 KPIs (monthly + TTM + concentration + pipeline) and full row lineage."""
    if require_approved and mapping.approval_status != "approved":
        raise PermissionError(
            f"Cannot compute certified KPIs while mapping status is {mapping.approval_status!r}. "
            "Human approval is required before calculation."
        )

    company_id = audit.company_id
    lineage: list[LineageRow] = []

    non_void_billing = [r for r in audit.silver_billing if r["is_void"] == 0]
    dup_policy = mapping.policy.get("remove_duplicate_gl_expenses", "remove_confirmed_duplicates")
    remove_dups = dup_policy not in (False, "false", "False", "keep_raw_duplicates")
    dedup_gl = (
        [r for r in audit.silver_gl if r["is_duplicate"] == 0]
        if remove_dups
        else list(audit.silver_gl)
    )

    periods = sorted({r["invoice_period"] for r in non_void_billing})

    rev_by_period: dict[str, Decimal] = defaultdict(lambda: ZERO)
    cod_by_period: dict[str, Decimal] = defaultdict(lambda: ZERO)
    opex_by_period: dict[str, Decimal] = defaultdict(lambda: ZERO)

    # 1. Monthly Revenue (from non-void billing) + lineage
    for inv in non_void_billing:
        p = inv["invoice_period"]
        amt = parse_decimal(inv["amount_dec"])
        rev_by_period[p] = round_cents(rev_by_period[p] + amt)
        lineage.append(
            LineageRow(
                company_id=company_id,
                kpi_id="monthly_revenue",
                period=p,
                source_system="billing_invoices",
                source_record_id=inv["invoice_id"],
                role="invoiced_revenue",
                signed_amount=amt,
                detail=f"customer={inv['canonical_customer']}; status={inv['status']}",
            )
        )
        # Revenue also feeds Gross Margin and EBITDA numerator/base
        lineage.append(
            LineageRow(
                company_id=company_id,
                kpi_id="gross_margin_pct",
                period=p,
                source_system="billing_invoices",
                source_record_id=inv["invoice_id"],
                role="revenue_component",
                signed_amount=amt,
                detail=f"customer={inv['canonical_customer']}",
            )
        )
        lineage.append(
            LineageRow(
                company_id=company_id,
                kpi_id="ebitda",
                period=p,
                source_system="billing_invoices",
                source_record_id=inv["invoice_id"],
                role="revenue_component",
                signed_amount=amt,
                detail=f"customer={inv['canonical_customer']}",
            )
        )

    # 2. Cost of Delivery & OpEx (from deduplicated GL) + lineage
    for gl in dedup_gl:
        p = gl["period"]
        bucket = gl["coa_bucket"]
        net_debit = round_cents(parse_decimal(gl["debit_dec"]) - parse_decimal(gl["credit_dec"]))
        if bucket == "cost_of_delivery":
            cod_by_period[p] = round_cents(cod_by_period[p] + net_debit)
            lineage.append(
                LineageRow(
                    company_id=company_id,
                    kpi_id="gross_margin_pct",
                    period=p,
                    source_system="gl_export",
                    source_record_id=gl["entry_id"],
                    role="cost_of_delivery",
                    signed_amount=-net_debit,
                    detail=f"account={gl['account']}; bucket=cost_of_delivery",
                )
            )
            lineage.append(
                LineageRow(
                    company_id=company_id,
                    kpi_id="ebitda",
                    period=p,
                    source_system="gl_export",
                    source_record_id=gl["entry_id"],
                    role="cost_of_delivery",
                    signed_amount=-net_debit,
                    detail=f"account={gl['account']}; bucket=cost_of_delivery",
                )
            )
        elif bucket == "opex":
            opex_by_period[p] = round_cents(opex_by_period[p] + net_debit)
            lineage.append(
                LineageRow(
                    company_id=company_id,
                    kpi_id="ebitda",
                    period=p,
                    source_system="gl_export",
                    source_record_id=gl["entry_id"],
                    role="operating_expense",
                    signed_amount=-net_debit,
                    detail=f"account={gl['account']}; bucket=opex",
                )
            )

    # 3. Monthly P&L + As-Of DSO per month
    dso_policy = str(
        mapping.policy.get(
            "dso_paid_without_paid_date_policy",
            "exclude_paid_status_with_flag_and_sensitivity",
        )
    )
    monthly_rows: list[MonthlyKPIRow] = []
    for p in periods:
        m_end, days_in_month = _month_end_date(p)
        m_end_iso = m_end.isoformat()
        rev = round_cents(rev_by_period[p])
        cod = round_cents(cod_by_period[p])
        opex = round_cents(opex_by_period[p])
        gp = round_cents(rev - cod)
        gm_pct = round_2dp((gp / rev) * Decimal(100)) if rev != ZERO else ZERO
        ebitda = round_cents(rev - cod - opex)
        ebitda_pct = round_2dp((ebitda / rev) * Decimal(100)) if rev != ZERO else ZERO

        ar_excl_null = ZERO
        ar_incl_null = ZERO
        for inv in non_void_billing:
            if inv["invoice_date"] > m_end_iso:
                continue
            amt = parse_decimal(inv["amount_dec"])
            paid_date = inv["paid_date"]
            status = inv["status"]
            if paid_date is not None:
                is_unpaid_excl = paid_date > m_end_iso
                is_unpaid_incl = paid_date > m_end_iso
            else:
                if status == "paid":
                    # Paid-without-paid_date anomaly: policy governs whether counted in AR
                    is_unpaid_excl = False
                    is_unpaid_incl = True
                else:
                    is_unpaid_excl = True
                    is_unpaid_incl = True

            if is_unpaid_excl:
                ar_excl_null = round_cents(ar_excl_null + amt)
            if is_unpaid_incl:
                ar_incl_null = round_cents(ar_incl_null + amt)

            counted_under_policy = (
                is_unpaid_incl
                if dso_policy == "treat_paid_without_date_as_unpaid"
                else is_unpaid_excl
            )
            if counted_under_policy:
                lineage.append(
                    LineageRow(
                        company_id=company_id,
                        kpi_id="dso",
                        period=p,
                        source_system="billing_invoices",
                        source_record_id=inv["invoice_id"],
                        role="ar_month_end_receivable",
                        signed_amount=amt,
                        detail=f"as_of={m_end_iso}; status={status}; paid_date={paid_date or 'NULL'}",
                    )
                )

        ar_selected = (
            ar_incl_null
            if dso_policy == "treat_paid_without_date_as_unpaid"
            else ar_excl_null
        )
        dso_selected = (
            round_2dp((ar_selected / rev) * Decimal(days_in_month)) if rev != ZERO else ZERO
        )
        dso_incl = (
            round_2dp((ar_incl_null / rev) * Decimal(days_in_month)) if rev != ZERO else ZERO
        )

        monthly_rows.append(
            MonthlyKPIRow(
                period=p,
                days_in_month=days_in_month,
                revenue=rev,
                cost_of_delivery=cod,
                gross_profit=gp,
                gross_margin_pct=gm_pct,
                opex=opex,
                ebitda=ebitda,
                ebitda_margin_pct=ebitda_pct,
                ar_month_end=ar_selected,
                dso_days=dso_selected,
                ar_month_end_incl_null_paid=ar_incl_null,
                dso_days_incl_null_paid=dso_incl,
            )
        )

    # 4. TTM Totals
    ttm_rev = round_cents(sum((m.revenue for m in monthly_rows), ZERO))
    ttm_cod = round_cents(sum((m.cost_of_delivery for m in monthly_rows), ZERO))
    ttm_opex = round_cents(sum((m.opex for m in monthly_rows), ZERO))
    ttm_gp = round_cents(ttm_rev - ttm_cod)
    ttm_gm_pct = round_2dp((ttm_gp / ttm_rev) * Decimal(100)) if ttm_rev != ZERO else ZERO
    ttm_ebitda = round_cents(ttm_rev - ttm_cod - ttm_opex)
    ttm_ebitda_pct = (
        round_2dp((ttm_ebitda / ttm_rev) * Decimal(100)) if ttm_rev != ZERO else ZERO
    )

    # 5. Top-10 Customer Concentration (canonical resolved + unmerged diagnostic)
    by_canon_cust: dict[str, Decimal] = defaultdict(lambda: ZERO)
    by_raw_cust: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for inv in non_void_billing:
        amt = parse_decimal(inv["amount_dec"])
        by_canon_cust[inv["canonical_customer"]] = round_cents(
            by_canon_cust[inv["canonical_customer"]] + amt
        )
        by_raw_cust[inv["raw_customer"]] = round_cents(by_raw_cust[inv["raw_customer"]] + amt)

    ranked_canon = sorted(by_canon_cust.items(), key=lambda x: (-x[1], x[0]))
    top10_slice = ranked_canon[:10]
    top10_set = {c for c, _ in top10_slice}
    top10_rows = tuple(
        CustomerShareRow(
            rank=idx,
            canonical_customer=cust,
            revenue=amt,
            share_pct=round_2dp((amt / ttm_rev) * Decimal(100)) if ttm_rev != ZERO else ZERO,
        )
        for idx, (cust, amt) in enumerate(top10_slice, start=1)
    )
    top10_rev = round_cents(sum((r.revenue for r in top10_rows), ZERO))
    top10_pct = round_2dp((top10_rev / ttm_rev) * Decimal(100)) if ttm_rev != ZERO else ZERO

    top10_raw_rev = round_cents(
        sum((amt for _, amt in sorted(by_raw_cust.items(), key=lambda x: (-x[1], x[0]))[:10]), ZERO)
    )
    top10_unmerged_pct = (
        round_2dp((top10_raw_rev / ttm_rev) * Decimal(100)) if ttm_rev != ZERO else ZERO
    )

    for inv in non_void_billing:
        if inv["canonical_customer"] in top10_set:
            lineage.append(
                LineageRow(
                    company_id=company_id,
                    kpi_id="top10_customer_concentration",
                    period="TTM",
                    source_system="billing_invoices",
                    source_record_id=inv["invoice_id"],
                    role="top10_customer_revenue",
                    signed_amount=parse_decimal(inv["amount_dec"]),
                    detail=f"canonical_customer={inv['canonical_customer']}; raw_customer={inv['raw_customer']}",
                )
            )

    # 6. Pipeline Coverage (Q1 2027 open stages — compute BOTH policies)
    pipeline_target = round_cents(
        parse_decimal(mapping.policy.get("pipeline_bookings_target_usd", "3500000.00"))
    )
    q1_open_non_quarantined = [
        r for r in audit.silver_crm if r["is_quarantined"] == 0 and r["in_q1_2027_open"] == 1
    ]
    pipeline_all_open = round_cents(
        sum((parse_decimal(r["amount_dec"]) for r in q1_open_non_quarantined), ZERO)
    )
    pipeline_net_new = round_cents(
        sum(
            (
                parse_decimal(r["amount_dec"])
                for r in q1_open_non_quarantined
                if r["is_renewal_flagged"] == 0
            ),
            ZERO,
        )
    )
    cov_all_open = (
        round_2dp(pipeline_all_open / pipeline_target) if pipeline_target != ZERO else ZERO
    )
    cov_net_new = (
        round_2dp(pipeline_net_new / pipeline_target) if pipeline_target != ZERO else ZERO
    )

    pipeline_policy = str(
        mapping.policy.get("pipeline_coverage_basis", "exclude_quarantined_and_renewals")
    )
    if pipeline_policy == "exclude_quarantined_only":
        reported_pipeline_usd = pipeline_all_open
        reported_cov_x = cov_all_open
    else:
        reported_pipeline_usd = pipeline_net_new
        reported_cov_x = cov_net_new

    for opp in q1_open_non_quarantined:
        is_ren = opp["is_renewal_flagged"] == 1
        role = (
            "q1_open_renewal_flagged"
            if is_ren
            else "q1_open_net_new_pipeline"
        )
        lineage.append(
            LineageRow(
                company_id=company_id,
                kpi_id="pipeline_coverage",
                period="2027-Q1",
                source_system="crm_opportunities",
                source_record_id=opp["opp_id"],
                role=role,
                signed_amount=parse_decimal(opp["amount_dec"]),
                detail=f"account={opp['account']}; stage={opp['stage']}; close_date={opp['close_date']}",
            )
        )

    return KPIBaselineResult(
        company_id=company_id,
        display_name=mapping.display_name,
        approval_digest=mapping.approval_digest,
        monthly=tuple(monthly_rows),
        ttm_revenue=ttm_rev,
        ttm_cost_of_delivery=ttm_cod,
        ttm_gross_profit=ttm_gp,
        ttm_gross_margin_pct=ttm_gm_pct,
        ttm_opex=ttm_opex,
        ttm_ebitda=ttm_ebitda,
        ttm_ebitda_margin_pct=ttm_ebitda_pct,
        top10_customers=top10_rows,
        top10_revenue=top10_rev,
        top10_concentration_pct=top10_pct,
        top10_unmerged_concentration_pct=top10_unmerged_pct,
        pipeline_target_usd=pipeline_target,
        pipeline_all_open_usd=pipeline_all_open,
        pipeline_coverage_all_open_x=cov_all_open,
        pipeline_net_new_usd=pipeline_net_new,
        pipeline_coverage_net_new_x=cov_net_new,
        pipeline_reported_policy=pipeline_policy,
        pipeline_reported_usd=reported_pipeline_usd,
        pipeline_reported_coverage_x=reported_cov_x,
        lineage=tuple(lineage),
    )
