"""Tests for the sanitized PE & Forensic Accounting Ontology."""

from __future__ import annotations

from pathlib import Path

import pytest

from slategrey.ontology import (
    DEFAULT_ONTOLOGY_PATH,
    FORBIDDEN_COMPANY_EVIDENCE_TOKENS,
    REQUIRED_ENTITIES,
    REQUIRED_FORENSIC_CONCEPTS,
    REQUIRED_KPI_IDS,
    flatten_ontology_concepts,
    load_ontology,
)


def test_ontology_loads_and_validates_all_sections() -> None:
    data = load_ontology(DEFAULT_ONTOLOGY_PATH)
    assert data["ontology_id"] == "slategrey.pe_forensic_ontology"
    assert data["governance_boundary"]["unity_ontology_replicable"] is True
    assert data["governance_boundary"]["evidence_storage_boundary"] == "restricted_delta_tables_only"

    entity_names = {e["name"] for e in data["entities"]}
    assert REQUIRED_ENTITIES.issubset(entity_names)

    forensic_names = {f["name"] for f in data["forensic_concepts"]}
    assert REQUIRED_FORENSIC_CONCEPTS.issubset(forensic_names)

    kpi_ids = {k["concept_id"] for k in data["kpis"]}
    assert REQUIRED_KPI_IDS == kpi_ids

    signals = data["signal_antipattern_table"]
    assert len(signals) == 6
    signal_texts = [s["signal"] for s in signals]
    assert "Ledger exceeds billing" in signal_texts
    assert "Expense repeats under a different date format" in signal_texts
    assert "Invoice total rises after a join" in signal_texts
    assert "Rerunning a batch doubles rows" in signal_texts
    assert "Paid invoice has no payment date" in signal_texts
    assert "Billing is unexpectedly low" in signal_texts


def test_ontology_contains_zero_company_evidence() -> None:
    raw = DEFAULT_ONTOLOGY_PATH.read_text(encoding="utf-8")
    for token in FORBIDDEN_COMPANY_EVIDENCE_TOKENS:
        assert token not in raw


def test_ontology_flattens_for_gold_table() -> None:
    data = load_ontology(DEFAULT_ONTOLOGY_PATH)
    rows = flatten_ontology_concepts(data)
    # 14 entities + 9 forensic + 6 KPIs + 6 signals = 35 rows
    assert len(rows) == 35
    assert len({r.concept_id for r in rows}) == 35


def test_ontology_rejects_company_evidence_leak(tmp_path: Path) -> None:
    leaked = tmp_path / "bad_ontology.yaml"
    leaked.write_text(
        DEFAULT_ONTOLOGY_PATH.read_text(encoding="utf-8") + "\n# leaked JE-70443\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Governance violation"):
        load_ontology(leaked)
