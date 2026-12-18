"""Golden regression tests for Northbeam Services (Acquisition #1).

Fails immediately on any drift from verified golden figures or governance invariants.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import yaml

from slategrey.agents.orchestrator import PortfolioOrchestrator
from slategrey.core.forensic import (
    build_mapping_proposal,
    load_raw_company_pack,
    run_forensic_audit,
)
from slategrey.core.kpis import compute_kpi_baseline
from slategrey.core.reports import load_mapping_from_yaml
from slategrey.lakehouse.catalog import LakehouseCatalog

REPO_ROOT = Path(__file__).resolve().parents[1]
NORTHBEAM_DATA = REPO_ROOT / "data" / "northbeam"
NORTHBEAM_OUT = REPO_ROOT / "outputs" / "northbeam"


def test_golden_northbeam_kpis_and_forensics() -> None:
    pack = load_raw_company_pack("northbeam", "Northbeam Services", NORTHBEAM_DATA)
    assert len(pack.gl_rows) == 616
    assert len(pack.billing_rows) == 444
    assert len(pack.crm_rows) == 85

    mapping = build_mapping_proposal(
        pack,
        approval_status="approved",
        approved_by="controller@slategrey.example",
        approved_at="2026-12-06T00:00:00Z",
    )
    audit = run_forensic_audit(pack, mapping)
    baseline = compute_kpi_baseline(audit, mapping, require_approved=True)

    # --- TTM P&L ---
    assert baseline.ttm_revenue == Decimal("30263450.00")
    assert baseline.ttm_gross_margin_pct == Decimal("38.41")
    assert baseline.ttm_ebitda == Decimal("5393858.17")
    assert baseline.ttm_ebitda_margin_pct == Decimal("17.82")

    # --- 12-month series (Dec 2025 - Nov 2026) & monthly sum == TTM ---
    assert len(baseline.monthly) == 12
    expected_periods = [
        "2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05",
        "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11",
    ]
    assert [m.period for m in baseline.monthly] == expected_periods
    assert sum((m.revenue for m in baseline.monthly), Decimal("0.00")) == baseline.ttm_revenue
    for m in baseline.monthly:
        assert m.revenue > 0
        assert m.gross_margin_pct > 0
        assert m.ebitda > 0
        assert m.dso_days > 0

    # --- Nov 2026 DSO & Top-10 concentration ---
    nov = baseline.monthly[-1]
    assert nov.period == "2026-11"
    assert nov.dso_days == Decimal("57.34")
    assert baseline.top10_concentration_pct == Decimal("52.20")

    # --- Pipeline coverage: BOTH computed, policy selects reported ---
    assert baseline.pipeline_target_usd == Decimal("3500000.00")
    assert baseline.pipeline_all_open_usd == Decimal("8046000.00")
    assert baseline.pipeline_coverage_all_open_x == Decimal("2.30")
    assert baseline.pipeline_net_new_usd == Decimal("6361000.00")
    assert baseline.pipeline_coverage_net_new_x == Decimal("1.82")
    assert len(audit.q1_2027_renewal_flags) == 5
    assert baseline.pipeline_reported_coverage_x == Decimal("1.82")

    # Verify switching approved policy picks 2.30x cleanly
    alt_mapping = build_mapping_proposal(
        pack,
        policy_overrides={"pipeline_coverage_basis": "exclude_quarantined_only"},
        approval_status="approved",
        approved_by="controller@slategrey.example",
        approved_at="2026-12-06T00:00:00Z",
    )
    alt_baseline = compute_kpi_baseline(audit, alt_mapping, require_approved=True)
    assert alt_baseline.pipeline_reported_coverage_x == Decimal("2.30")
    assert alt_baseline.pipeline_coverage_net_new_x == Decimal("1.82")

    # --- August 2026 GL vs Billing reconciliation ---
    recons = {r.period: r for r in audit.monthly_reconciliations}
    assert len(recons) == 12
    aug = recons["2026-08"]
    assert aug.gl_revenue_total == Decimal("2748650.00")
    assert aug.billing_revenue_total == Decimal("2562250.00")
    assert aug.gross_difference == Decimal("186400.00")
    assert aug.unexplained_invoiced_residual == Decimal("0.00")
    assert [m.entry_id for m in aug.explained_manual_entries] == ["JE-70443"]
    assert aug.explained_manual_total == Decimal("186400.00")

    # All other 11 months have $0.00 gross difference and $0.00 unexplained residual
    for p, rec in recons.items():
        assert rec.unexplained_invoiced_residual == Decimal("0.00")
        if p != "2026-08":
            assert rec.gross_difference == Decimal("0.00")

    # --- 5 duplicate GL expense lines totaling $535,736.15 incl. date-format-masked JE-70612 & JE-70613 ---
    assert len(audit.duplicate_gl_findings) == 5
    assert audit.duplicate_gl_total == Decimal("535736.15")
    masked_ids = {d.duplicate_entry_id for d in audit.duplicate_gl_findings if d.date_format_masked}
    assert {"JE-70612", "JE-70613"}.issubset(masked_ids)

    # --- OPP-3185 quarantined; INV-10519/INV-10521 void excluded; INV-10686/INV-10698 flagged ---
    quarantined_ids = {q.record_id for q in audit.quarantined_records}
    assert "OPP-3185" in quarantined_ids

    void_ids = {v.invoice_id for v in audit.void_invoices}
    assert void_ids == {"INV-10519", "INV-10521"}

    paid_no_date_ids = {p.invoice_id for p in audit.paid_without_date}
    assert paid_no_date_ids == {"INV-10686", "INV-10698"}

    # --- Every KPI has lineage rows back to source records ---
    kpis_with_lineage = {row.kpi_id for row in baseline.lineage}
    assert kpis_with_lineage == {
        "monthly_revenue",
        "gross_margin_pct",
        "ebitda",
        "dso",
        "top10_customer_concentration",
        "pipeline_coverage",
    }


def test_committed_northbeam_outputs_satisfy_assignment_requirements() -> None:
    dq_text = (NORTHBEAM_OUT / "data_quality_report.md").read_text(encoding="utf-8")
    assert "## Fixed automatically" in dq_text
    assert "## Needs human decision" in dq_text
    assert "JE-70612" in dq_text and "JE-70613" in dq_text
    assert "JE-70443" in dq_text
    assert "OPP-3185" in dq_text
    assert "INV-10519" in dq_text and "INV-10521" in dq_text
    assert "INV-10686" in dq_text and "INV-10698" in dq_text

    map_raw = yaml.safe_load((NORTHBEAM_OUT / "approved_mapping.yaml").read_text(encoding="utf-8"))
    assert map_raw["approval_status"] == "approved"
    assert map_raw["approved_by"] is not None
    assert len(map_raw["approval_digest"]) == 64
    loaded = load_mapping_from_yaml(NORTHBEAM_OUT / "approved_mapping.yaml")
    assert loaded.approval_digest == map_raw["approval_digest"]

    kpi_text = (NORTHBEAM_OUT / "kpi_baseline.md").read_text(encoding="utf-8")
    assert map_raw["approval_digest"] in kpi_text
    for expected in (
        "$30,263,450.00",
        "38.41%",
        "$5,393,858.17",
        "17.82%",
        "57.34",
        "52.20%",
        "2.30x",
        "1.82x",
        "$2,748,650.00",
        "$2,562,250.00",
        "$186,400.00",
        "JE-70443",
    ):
        assert expected in kpi_text

    with (NORTHBEAM_OUT / "lineage.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) > 0
    assert {r["kpi_id"] for r in rows} == {
        "monthly_revenue",
        "gross_margin_pct",
        "ebitda",
        "dso",
        "top10_customer_concentration",
        "pipeline_coverage",
    }


def test_orchestrator_verifier_rejection_loop_and_hitl_gate(tmp_path: Path) -> None:
    lh = LakehouseCatalog(tmp_path / "orch.db")
    try:
        orch = PortfolioOrchestrator(lh)

        # Inject a broken attempt-1 mapping (misclassifying a revenue account into opex)
        # VerifierAgent must reject attempt 1 and route back to SchemaMapperAgent,
        # then pause at the HITL approval gate before calculating KPIs.
        paused = orch.run_company(
            company_id="northbeam",
            display_name="Northbeam Services",
            data_dir=NORTHBEAM_DATA,
            output_dir=tmp_path / "out",
            initial_account_overrides={"REV-SVC": "opex"},
            require_human_approval=True,
        )
        assert paused.attempts == 2
        assert len(paused.verifier_rejections) == 1
        assert "failed strict invoice tie-out" in paused.verifier_rejections[0]
        assert paused.status == "awaiting_approval"
        assert paused.baseline is None
        assert not (tmp_path / "out" / "kpi_baseline.md").exists()

        # Approve the proposed mapping and re-run to release certified baseline
        approved = build_mapping_proposal(
            paused.pack,
            approval_status="approved",
            approved_by="controller@slategrey.example",
            approved_at="2026-12-06T00:00:00Z",
        )
        lh.record_mapping_approval(approved)
        completed = orch.run_company(
            company_id="northbeam",
            display_name="Northbeam Services",
            data_dir=NORTHBEAM_DATA,
            output_dir=tmp_path / "out",
            approved_mapping=approved,
            require_human_approval=True,
        )
        assert completed.status == "completed"
        assert completed.baseline is not None
        assert completed.baseline.ttm_revenue == Decimal("30263450.00")
        assert (tmp_path / "out" / "kpi_baseline.md").exists()
    finally:
        lh.close()
