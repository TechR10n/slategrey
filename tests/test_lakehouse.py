"""Lakehouse tests: idempotent replay, approval digest invalidation, semantic views."""

from __future__ import annotations

from pathlib import Path

from slategrey.core.forensic import (
    build_mapping_proposal,
    load_raw_company_pack,
    run_forensic_audit,
)
from slategrey.core.kpis import compute_kpi_baseline
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.lakehouse.semantic import (
    EXPECTED_METRIC_VIEWS,
    apply_sql_semantic_layer,
    load_metric_view_specs,
)

NORTHBEAM_DATA = Path(__file__).resolve().parents[1] / "data" / "northbeam"


def test_idempotent_bronze_replay_never_doubles_rows(tmp_path: Path) -> None:
    pack = load_raw_company_pack("northbeam", "Northbeam Services", NORTHBEAM_DATA)
    lh = LakehouseCatalog(tmp_path / "lakehouse.db")
    try:
        first = lh.load_bronze(pack)
        second = lh.load_bronze(pack)
        assert first == {"bronze_gl": 616, "bronze_billing": 444, "bronze_crm": 85}
        assert second == first
    finally:
        lh.close()


def test_approval_digest_invalidation_on_any_material_change(tmp_path: Path) -> None:
    pack = load_raw_company_pack("northbeam", "Northbeam Services", NORTHBEAM_DATA)
    lh = LakehouseCatalog(tmp_path / "lakehouse.db")
    try:
        approved = build_mapping_proposal(
            pack,
            approval_status="approved",
            approved_by="controller@slategrey.example",
            approved_at="2026-12-06T00:00:00Z",
        )
        lh.record_mapping_approval(approved)
        assert lh.is_digest_approved("northbeam", approved.approval_digest) is True

        # 1. Policy change invalidates approval
        changed_policy = build_mapping_proposal(
            pack,
            policy_overrides={"pipeline_coverage_basis": "exclude_quarantined_only"},
        )
        assert changed_policy.approval_digest != approved.approval_digest
        assert lh.is_digest_approved("northbeam", changed_policy.approval_digest) is False

        # 2. Mapping change invalidates approval
        changed_mapping = build_mapping_proposal(
            pack,
            account_overrides={"T&E": "cost_of_delivery"},
        )
        assert changed_mapping.approval_digest != approved.approval_digest
        assert lh.is_digest_approved("northbeam", changed_mapping.approval_digest) is False

        # 3. Customer alias change invalidates approval
        changed_alias = build_mapping_proposal(
            pack,
            customer_alias_overrides={"Sable Energy": "Sable Energy Corp."},
        )
        assert changed_alias.approval_digest != approved.approval_digest
        assert lh.is_digest_approved("northbeam", changed_alias.approval_digest) is False
    finally:
        lh.close()


def test_semantic_views_and_metric_view_specs_match_decimal_core(tmp_path: Path) -> None:
    specs = load_metric_view_specs()
    assert set(specs.keys()) == set(EXPECTED_METRIC_VIEWS)
    for name, spec in specs.items():
        assert spec["concept_id"].startswith("pe.")
        assert spec["synonyms"]
        assert spec["display_name"]
        assert name == spec["view_name"]

    pack = load_raw_company_pack("northbeam", "Northbeam Services", NORTHBEAM_DATA)
    mapping = build_mapping_proposal(
        pack,
        approval_status="approved",
        approved_by="controller@slategrey.example",
        approved_at="2026-12-06T00:00:00Z",
    )
    audit = run_forensic_audit(pack, mapping)
    baseline = compute_kpi_baseline(audit, mapping, require_approved=True)

    lh = LakehouseCatalog(tmp_path / "lakehouse.db")
    try:
        lh.load_ontology_concepts()
        lh.load_bronze(pack)
        lh.record_mapping_approval(mapping)
        lh.write_silver_and_gold(audit, baseline)
        views = apply_sql_semantic_layer(lh)
        for mv in EXPECTED_METRIC_VIEWS:
            assert mv in views

        # Verify SQL views agree with Python Decimal engine
        rev_sum = lh.conn.execute(
            "SELECT ROUND(SUM(revenue_usd), 2) AS s FROM mv_revenue WHERE company_id='northbeam'"
        ).fetchone()["s"]
        assert rev_sum == 30263450.00

        ebitda_sum = lh.conn.execute(
            "SELECT ROUND(SUM(ebitda_usd), 2) AS s FROM mv_ebitda WHERE company_id='northbeam'"
        ).fetchone()["s"]
        assert ebitda_sum == 5393858.17

        conc = lh.conn.execute(
            "SELECT top10_concentration_pct FROM mv_top10_concentration WHERE company_id='northbeam'"
        ).fetchone()["top10_concentration_pct"]
        assert conc == 52.20

        pipe = lh.conn.execute(
            "SELECT coverage_all_x, coverage_net_new_x FROM mv_pipeline_coverage WHERE company_id='northbeam'"
        ).fetchone()
        assert pipe["coverage_all_x"] == 2.30
        assert pipe["coverage_net_new_x"] == 1.82
    finally:
        lh.close()
