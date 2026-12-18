"""Vertical slice tests — MUST pass before expanding to all six KPIs."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from slategrey.vertical_slice import (
    NORTHBEAM_REVENUE_ACCOUNTS,
    extract_invoice_id,
    reconcile_period_revenue,
    run_august_2026_vertical_slice,
)

NORTHBEAM_DATA = Path(__file__).resolve().parents[1] / "data" / "northbeam"


def test_strict_invoice_id_parsing() -> None:
    assert extract_invoice_id("Invoice INV-10701 Pinecrest Health Partners") == "INV-10701"
    assert extract_invoice_id("Manual JE - accrue Halverson renewal (pending SOW)") is None
    assert extract_invoice_id("INV-10701 without keyword") is None


def test_august_2026_vertical_slice_end_to_end() -> None:
    res = run_august_2026_vertical_slice(NORTHBEAM_DATA)

    assert res.period == "2026-08"
    assert res.gl_revenue_total == Decimal("2748650.00")
    assert res.billing_revenue_total == Decimal("2562250.00")
    assert res.gross_difference == Decimal("186400.00")

    # Every non-void billing invoice (35 rows, incl. INV-10701 at $186,400.00) matched strictly
    assert res.matched_invoice_count == 35
    assert res.matched_invoiced_total == Decimal("2562250.00")
    assert res.unmatched_gl_invoiced_keys == ()
    assert res.unmatched_billing_keys == ()
    assert res.unexplained_invoiced_residual == Decimal("0.00")

    # JE-70443 isolated cleanly as the sole explained manual accrual
    assert len(res.explained_manual_entries) == 1
    accrual = res.explained_manual_entries[0]
    assert accrual.entry_id == "JE-70443"
    assert accrual.amount == Decimal("186400.00")
    assert accrual.parsed_invoice_id is None
    assert "accrue Halverson renewal (pending SOW)" in accrual.description
    assert res.explained_manual_total == Decimal("186400.00")

    # Gross difference remains visible and accounting posture prohibits auto-adjustments
    assert res.gross_difference == res.explained_manual_total
    assert res.can_use_invoiced_figure is True
    assert "NO AUTOMATIC ACCOUNTING ADJUSTMENT" in res.accounting_posture
    assert "Controller review" in res.accounting_posture
    assert "JE-70443" in res.decision_summary


def test_never_matches_by_amount_alone_and_respects_multiplicity() -> None:
    """If an invoice ID differs or multiplicity diverges, residual MUST be non-zero."""
    gl_rows = [
        {
            "entry_id": "JE-1",
            "date": "2026-08-28",
            "account": "Service Revenue",
            "description": "Invoice INV-10701 Pinecrest Health Partners",
            "debit": "",
            "credit": "186400.00",
        },
        {
            # Duplicate invoiced GL line for the SAME invoice_id & amount
            "entry_id": "JE-2",
            "date": "2026-08-28",
            "account": "Service Revenue",
            "description": "Invoice INV-10701 Pinecrest Health Partners",
            "debit": "",
            "credit": "186400.00",
        },
    ]
    billing_rows = [
        {
            "invoice_id": "INV-10701",
            "customer": "Pinecrest Health Partners",
            "invoice_date": "2026-08-28",
            "amount": "186400.00",
            "status": "paid",
            "paid_date": "2026-10-08",
        },
        {
            # Different invoice ID with same $186,400 amount must NOT match the duplicate INV-10701
            "invoice_id": "INV-99999",
            "customer": "Other Co",
            "invoice_date": "2026-08-29",
            "amount": "186400.00",
            "status": "open",
            "paid_date": "",
        },
    ]
    res = reconcile_period_revenue(
        period="2026-08",
        gl_rows=gl_rows,
        billing_rows=billing_rows,
        revenue_accounts=NORTHBEAM_REVENUE_ACCOUNTS,
    )
    assert res.matched_invoice_count == 1
    assert len(res.unmatched_gl_invoiced_keys) == 1
    assert res.unmatched_gl_invoiced_keys[0][:3] == ("INV-10701", "2026-08", Decimal("186400.00"))
    assert len(res.unmatched_billing_keys) == 1
    assert res.unmatched_billing_keys[0][:3] == ("INV-99999", "2026-08", Decimal("186400.00"))
    assert res.can_use_invoiced_figure is False
