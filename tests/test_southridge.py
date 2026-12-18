"""Tests for Acquisition #2 (Southridge Logistics) ontology reuse & tenant isolation."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from slategrey.agents.orchestrator import PortfolioOrchestrator
from slategrey.lakehouse.catalog import LakehouseCatalog

REPO_ROOT = Path(__file__).resolve().parents[1]
NORTHBEAM_DATA = REPO_ROOT / "data" / "northbeam"
SOUTHRIDGE_DATA = REPO_ROOT / "data" / "southridge"


def test_southridge_acquisition_2_reuse_and_tenant_isolation(tmp_path: Path) -> None:
    lh = LakehouseCatalog(tmp_path / "multi_tenant.db")
    try:
        orch = PortfolioOrchestrator(lh)

        nb = orch.run_company(
            company_id="northbeam",
            display_name="Northbeam Services",
            data_dir=NORTHBEAM_DATA,
            output_dir=tmp_path / "nb",
            require_human_approval=False,
        )
        sr = orch.run_company(
            company_id="southridge",
            display_name="Southridge Logistics",
            data_dir=SOUTHRIDGE_DATA,
            output_dir=tmp_path / "sr",
            require_human_approval=False,
        )

        assert nb.baseline is not None and sr.baseline is not None

        # Southridge has distinct GL labels and customer alias (Summit Retail -> Summit Retail Corp.)
        assert "4100 Freight & Logistics Rev" in sr.mapping.account_buckets
        assert sr.mapping.account_buckets["4100 Freight & Logistics Rev"] == "revenue"
        assert sr.mapping.customer_aliases == {"Summit Retail": "Summit Retail Corp."}

        # Southridge forensic detections fire using the exact same generic ontology rules
        assert len(sr.audit.duplicate_gl_findings) == 1
        assert sr.audit.duplicate_gl_findings[0].duplicate_entry_id == "SR-JE-1018"
        assert sr.audit.duplicate_gl_findings[0].date_format_masked is True
        assert sr.audit.duplicate_gl_total == Decimal("94000.00")

        assert [v.invoice_id for v in sr.audit.void_invoices] == ["SR-2004"]
        assert sr.audit.void_invoices[0].reissued_as_invoice_id == "SR-2005"
        assert [p.invoice_id for p in sr.audit.paid_without_date] == ["SR-2003"]
        assert [q.record_id for q in sr.audit.quarantined_records] == ["SR-OPP-104"]

        # October 2026 unbilled manual accrual SR-JE-1015 isolated with $0.00 unexplained residual
        recons = {r.period: r for r in sr.audit.monthly_reconciliations}
        oct_rec = recons["2026-10"]
        assert oct_rec.gross_difference == Decimal("45000.00")
        assert oct_rec.unexplained_invoiced_residual == Decimal("0.00")
        assert [m.entry_id for m in oct_rec.explained_manual_entries] == ["SR-JE-1015"]

        # Southridge revenue & EBITDA (3 months: 550k + 600k + 650k = 1,800,000)
        assert sr.baseline.ttm_revenue == Decimal("1800000.00")
        assert sr.baseline.pipeline_coverage_all_open_x == Decimal("1.30")
        assert sr.baseline.pipeline_coverage_net_new_x == Decimal("1.00")

        # Strict tenant isolation in SQL views: Northbeam stays untouched after Southridge load
        nb_rev = lh.conn.execute(
            "SELECT ROUND(SUM(revenue_usd), 2) AS s FROM mv_revenue WHERE company_id='northbeam'"
        ).fetchone()["s"]
        sr_rev = lh.conn.execute(
            "SELECT ROUND(SUM(revenue_usd), 2) AS s FROM mv_revenue WHERE company_id='southridge'"
        ).fetchone()["s"]
        assert nb_rev == 30263450.00
        assert sr_rev == 1800000.00
    finally:
        lh.close()
