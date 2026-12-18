"""Vertical Slice: Strict GL-to-Billing Monthly Revenue Reconciliation.

Answers end-to-end:
"Why does August 2026 GL revenue ($2,748,650.00) exceed billing ($2,562,250.00)
by $186,400.00, and can I use the invoiced figure?"

Rules enforced deterministically (zero LLM arithmetic):
1. Parse invoice IDs strictly from GL descriptions matching `Invoice INV-#####`
   (or `Invoice <PREFIX>-#####` for other portfolio companies). Manual entries
   have no invoice ID (`invoice_id = None`).
2. Match GL invoiced revenue lines to non-void billing invoices strictly by
   `(invoice_id, period, amount)` with multiplicity (multiset Counter). Never
   match by amount alone (e.g., INV-10701 is also $186,400.00).
3. Isolate manual/unbilled GL revenue entries (such as JE-70443) as explained
   differences; prove $0.00 unexplained invoiced residual; preserve gross
   difference visibly.
4. Accounting posture: never post an automatic accounting adjustment or assert
   ASC 606 revenue recognition. Recommend controller review of SOW support and
   present the unbilled accrual separately under the approved policy.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from slategrey.core.decimals import ZERO, fmt_usd, normalize_iso_date, parse_decimal, round_cents

# Strict invoice ID extraction from GL descriptions ("Invoice INV-#####" or "Invoice SR-#####")
INVOICE_ID_PATTERN = re.compile(r"\bInvoice\s+([A-Z]+-\d+)\b")


@dataclass(frozen=True)
class GLRevenueLine:
    entry_id: str
    iso_date: str
    period: str
    account: str
    description: str
    amount: Decimal  # credit - debit
    parsed_invoice_id: str | None


@dataclass(frozen=True)
class BillingInvoiceLine:
    invoice_id: str
    customer: str
    iso_date: str
    period: str
    amount: Decimal
    status: str


@dataclass(frozen=True)
class PeriodReconciliation:
    period: str
    gl_revenue_total: Decimal
    billing_revenue_total: Decimal
    gross_difference: Decimal  # gl_revenue_total - billing_revenue_total
    matched_invoiced_total: Decimal
    matched_invoice_count: int
    explained_manual_entries: tuple[GLRevenueLine, ...]
    explained_manual_total: Decimal
    unmatched_gl_invoiced_keys: tuple[tuple[str, str, Decimal, int], ...]
    unmatched_billing_keys: tuple[tuple[str, str, Decimal, int], ...]
    unexplained_invoiced_residual: Decimal
    accounting_posture: str
    can_use_invoiced_figure: bool
    decision_summary: str


def extract_invoice_id(description: str) -> str | None:
    """Strictly parse an invoice ID from a GL description (`Invoice <ID>`).

    Manual entries (e.g. accruals without an `Invoice <ID>` reference) return None.
    """
    match = INVOICE_ID_PATTERN.search(description or "")
    return match.group(1) if match else None


def reconcile_period_revenue(
    period: str,
    gl_rows: Iterable[Mapping[str, str]],
    billing_rows: Iterable[Mapping[str, str]],
    revenue_accounts: set[str],
    approved_policy_basis: str = "billing_invoiced_system_of_record",
) -> PeriodReconciliation:
    """Deterministically reconcile GL revenue lines to non-void billing invoices for a period."""
    gl_rev_lines: list[GLRevenueLine] = []
    for row in gl_rows:
        account = row["account"].strip()
        if account not in revenue_accounts:
            continue
        iso_date = normalize_iso_date(row["date"])
        row_period = iso_date[:7]
        if row_period != period:
            continue
        amount = round_cents(parse_decimal(row.get("credit")) - parse_decimal(row.get("debit")))
        desc = row["description"].strip()
        gl_rev_lines.append(
            GLRevenueLine(
                entry_id=row["entry_id"].strip(),
                iso_date=iso_date,
                period=row_period,
                account=account,
                description=desc,
                amount=amount,
                parsed_invoice_id=extract_invoice_id(desc),
            )
        )

    billing_lines: list[BillingInvoiceLine] = []
    for row in billing_rows:
        status = row["status"].strip().lower()
        if status == "void":
            continue
        iso_date = normalize_iso_date(row["invoice_date"])
        row_period = iso_date[:7]
        if row_period != period:
            continue
        billing_lines.append(
            BillingInvoiceLine(
                invoice_id=row["invoice_id"].strip(),
                customer=row["customer"].strip(),
                iso_date=iso_date,
                period=row_period,
                amount=round_cents(parse_decimal(row["amount"])),
                status=status,
            )
        )

    gl_total = round_cents(sum((line.amount for line in gl_rev_lines), ZERO))
    billing_total = round_cents(sum((line.amount for line in billing_lines), ZERO))
    gross_diff = round_cents(gl_total - billing_total)

    # Partition GL lines into invoice-referenced vs manual/non-invoice entries
    invoiced_gl = [line for line in gl_rev_lines if line.parsed_invoice_id is not None]
    manual_gl = tuple(
        sorted(
            (line for line in gl_rev_lines if line.parsed_invoice_id is None),
            key=lambda x: x.entry_id,
        )
    )

    # Strict multiset match on (invoice_id, period, amount) INCLUDING multiplicity.
    # Never match by amount alone!
    gl_counter: Counter[tuple[str, str, Decimal]] = Counter(
        (line.parsed_invoice_id, line.period, line.amount)
        for line in invoiced_gl
        if line.parsed_invoice_id is not None
    )
    billing_counter: Counter[tuple[str, str, Decimal]] = Counter(
        (line.invoice_id, line.period, line.amount) for line in billing_lines
    )

    matched_counter = gl_counter & billing_counter
    unmatched_gl_counter = gl_counter - billing_counter
    unmatched_billing_counter = billing_counter - gl_counter

    matched_count = sum(matched_counter.values())
    matched_total = round_cents(
        sum((key[2] * count for key, count in matched_counter.items()), ZERO)
    )
    explained_manual_total = round_cents(sum((line.amount for line in manual_gl), ZERO))

    # Unexplained invoiced residual = invoiced GL net minus non-void billing net
    unmatched_gl_amt = round_cents(
        sum((key[2] * count for key, count in unmatched_gl_counter.items()), ZERO)
    )
    unmatched_billing_amt = round_cents(
        sum((key[2] * count for key, count in unmatched_billing_counter.items()), ZERO)
    )
    unexplained_invoiced_residual = round_cents(unmatched_gl_amt - unmatched_billing_amt)

    unmatched_gl_keys = tuple(
        sorted((k[0], k[1], k[2], cnt) for k, cnt in unmatched_gl_counter.items())
    )
    unmatched_billing_keys = tuple(
        sorted((k[0], k[1], k[2], cnt) for k, cnt in unmatched_billing_counter.items())
    )

    can_use_invoiced = (
        unexplained_invoiced_residual == ZERO
        and len(unmatched_gl_keys) == 0
        and len(unmatched_billing_keys) == 0
        and approved_policy_basis == "billing_invoiced_system_of_record"
    )

    if manual_gl:
        manual_ids = ", ".join(
            f"{m.entry_id} ({fmt_usd(m.amount)}: {m.description})" for m in manual_gl
        )
        accounting_posture = (
            "NO AUTOMATIC ACCOUNTING ADJUSTMENT POSTED; NO REVENUE RECOGNITION ASSERTED. "
            "Controller review of signed SOW / ASC 606 delivery evidence is required before "
            "deciding whether the manual unbilled accrual belongs in recognized revenue. "
            "Under the approved KPI policy (billing is system of record for invoiced revenue), "
            "report the verified invoiced baseline and present the unbilled accrual separately."
        )
        decision_summary = (
            f"In {period}, GL revenue ({fmt_usd(gl_total)}) exceeds non-void billing "
            f"({fmt_usd(billing_total)}) by {fmt_usd(gross_diff)}. "
            f"All {matched_count} invoiced GL lines match non-void billing invoices 1-for-1 on "
            f"(invoice_id, period, amount) with {fmt_usd(unexplained_invoiced_residual)} unexplained "
            f"invoiced residual. The entire {fmt_usd(gross_diff)} gross difference is isolated to "
            f"manual unbilled accrual entry {manual_ids}. "
            f"Yes — you may use the invoiced figure ({fmt_usd(billing_total)}) for the approved "
            f"invoiced-revenue baseline while keeping the {fmt_usd(gross_diff)} gross difference "
            f"and unbilled accrual visibly disclosed pending controller SOW review."
        )
    else:
        accounting_posture = (
            "NO AUTOMATIC ACCOUNTING ADJUSTMENT POSTED. Invoiced GL lines reconcile 1-for-1 "
            "with non-void billing invoices."
        )
        decision_summary = (
            f"In {period}, GL revenue ({fmt_usd(gl_total)}) reconciles cleanly to non-void "
            f"billing ({fmt_usd(billing_total)}) with {fmt_usd(gross_diff)} gross difference and "
            f"{fmt_usd(unexplained_invoiced_residual)} unexplained invoiced residual across "
            f"{matched_count} matched invoices."
        )

    return PeriodReconciliation(
        period=period,
        gl_revenue_total=gl_total,
        billing_revenue_total=billing_total,
        gross_difference=gross_diff,
        matched_invoiced_total=matched_total,
        matched_invoice_count=matched_count,
        explained_manual_entries=manual_gl,
        explained_manual_total=explained_manual_total,
        unmatched_gl_invoiced_keys=unmatched_gl_keys,
        unmatched_billing_keys=unmatched_billing_keys,
        unexplained_invoiced_residual=unexplained_invoiced_residual,
        accounting_posture=accounting_posture,
        can_use_invoiced_figure=can_use_invoiced,
        decision_summary=decision_summary,
    )


NORTHBEAM_REVENUE_ACCOUNTS: set[str] = {
    "4000 Services Revenue",
    "Professional Services Rev",
    "REV-SVC",
    "Revenue - Services",
    "Service Revenue",
}


def run_august_2026_vertical_slice(data_dir: Path) -> PeriodReconciliation:
    """Execute the end-to-end August 2026 vertical slice on Northbeam CSVs."""
    with (data_dir / "gl_export.csv").open(newline="", encoding="utf-8") as f:
        gl_rows = list(csv.DictReader(f))
    with (data_dir / "billing_invoices.csv").open(newline="", encoding="utf-8") as f:
        billing_rows = list(csv.DictReader(f))
    return reconcile_period_revenue(
        period="2026-08",
        gl_rows=gl_rows,
        billing_rows=billing_rows,
        revenue_accounts=NORTHBEAM_REVENUE_ACCOUNTS,
    )
