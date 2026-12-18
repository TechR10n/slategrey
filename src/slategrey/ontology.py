"""Loader and validator for the sanitized PE & Forensic Accounting Ontology."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_ONTOLOGY_PATH = Path(__file__).resolve().parents[2] / "ontology" / "pe_forensic_ontology.yaml"

REQUIRED_ENTITIES = {
    "PortfolioCompany",
    "AcquisitionClose",
    "SourceSystem",
    "JournalEntry",
    "GLAccount",
    "ChartOfAccountsBucket",
    "Customer",
    "Invoice",
    "Opportunity",
    "RenewalVsNewBookings",
    "QualityOfEarningsAdjustment",
    "WorkingCapitalDSO",
    "ApprovedMapping",
    "LineageRecord",
}

REQUIRED_FORENSIC_CONCEPTS = {
    "DuplicateExpenseDetection",
    "UnbilledRevenueAccrual",
    "RevenueRecognitionTieOut",
    "VoidReissuedInvoiceExclusion",
    "PaidWithoutPaidDateAnomaly",
    "CustomerEntityResolution",
    "PipelineClassificationHygiene",
    "PromptInjectionQuarantine",
    "AccountAliasNormalization",
}

REQUIRED_KPI_IDS = {
    "pe.kpi.monthly_revenue",
    "pe.kpi.gross_margin_pct",
    "pe.kpi.ebitda",
    "pe.kpi.dso",
    "pe.kpi.top10_customer_concentration",
    "pe.kpi.pipeline_coverage",
}

# Sanitization guard: company-specific financial evidence must NEVER appear in the ontology.
FORBIDDEN_COMPANY_EVIDENCE_TOKENS = (
    "JE-70443",
    "JE-70612",
    "JE-70613",
    "INV-10519",
    "INV-10521",
    "INV-10686",
    "INV-10698",
    "INV-10701",
    "OPP-3185",
    "Halverson",
    "Pinecrest",
    "30,263,450",
    "5,393,858",
)


@dataclass(frozen=True)
class OntologyConceptRow:
    concept_id: str
    category: str  # entity | forensic | kpi | signal
    name: str
    version: str
    synonyms_json: str
    definition: str
    severity: str
    human_decision_required: bool
    deterministic_rule: str


def load_ontology(path: Path = DEFAULT_ONTOLOGY_PATH) -> dict[str, Any]:
    """Load and structurally validate `ontology/pe_forensic_ontology.yaml`."""
    raw_text = path.read_text(encoding="utf-8")
    for token in FORBIDDEN_COMPANY_EVIDENCE_TOKENS:
        if token in raw_text:
            raise ValueError(
                f"Governance violation: company evidence token {token!r} found in {path.name}"
            )
    data = yaml.safe_load(raw_text)
    if not isinstance(data, dict):
        raise TypeError("Ontology YAML root must be a mapping")
    validate_ontology(data)
    return data


def validate_ontology(data: dict[str, Any]) -> None:
    """Validate completeness, unique concept_ids, governance split, and 6-row table."""
    gov = data.get("governance_boundary", {})
    if gov.get("classification") != "sanitized_reusable_rules":
        raise ValueError("Ontology governance_boundary.classification must be sanitized_reusable_rules")
    if gov.get("evidence_storage_boundary") != "restricted_delta_tables_only":
        raise ValueError("Ontology evidence_storage_boundary must be restricted_delta_tables_only")

    seen_ids: set[str] = set()

    entities = data.get("entities", [])
    entity_names = {e["name"] for e in entities}
    missing_entities = REQUIRED_ENTITIES - entity_names
    if missing_entities:
        raise ValueError(f"Missing required ontology entities: {sorted(missing_entities)}")
    for e in entities:
        _check_common_concept(e, seen_ids)

    forensics = data.get("forensic_concepts", [])
    forensic_names = {f["name"] for f in forensics}
    missing_forensics = REQUIRED_FORENSIC_CONCEPTS - forensic_names
    if missing_forensics:
        raise ValueError(f"Missing required forensic concepts: {sorted(missing_forensics)}")
    for f in forensics:
        _check_common_concept(f, seen_ids)
        for req_key in ("deterministic_rule", "severity", "human_decision_required"):
            if req_key not in f:
                raise ValueError(f"Forensic concept {f['concept_id']} missing {req_key}")

    kpis = data.get("kpis", [])
    kpi_ids = {k["concept_id"] for k in kpis}
    missing_kpis = REQUIRED_KPI_IDS - kpi_ids
    if missing_kpis:
        raise ValueError(f"Missing required KPI concepts: {sorted(missing_kpis)}")
    for k in kpis:
        _check_common_concept(k, seen_ids)

    signals = data.get("signal_antipattern_table", [])
    if len(signals) != 6:
        raise ValueError(f"Expected exactly 6 signal/antipattern rows, found {len(signals)}")


def _check_common_concept(item: dict[str, Any], seen_ids: set[str]) -> None:
    cid = item.get("concept_id")
    if not cid or cid in seen_ids:
        raise ValueError(f"Invalid or duplicate concept_id: {cid!r}")
    seen_ids.add(cid)
    if not item.get("version"):
        raise ValueError(f"Concept {cid} missing version")
    if not isinstance(item.get("synonyms"), list) or not item["synonyms"]:
        raise ValueError(f"Concept {cid} missing non-empty synonyms")
    if not item.get("definition"):
        raise ValueError(f"Concept {cid} missing definition")


def flatten_ontology_concepts(data: dict[str, Any]) -> list[OntologyConceptRow]:
    """Flatten ontology YAML into rows suitable for `gold.ontology_concepts`."""
    import json

    rows: list[OntologyConceptRow] = []
    for e in data["entities"]:
        rows.append(
            OntologyConceptRow(
                concept_id=e["concept_id"],
                category="entity",
                name=e["name"],
                version=e["version"],
                synonyms_json=json.dumps(e["synonyms"]),
                definition=e["definition"],
                severity="info",
                human_decision_required=False,
                deterministic_rule="",
            )
        )
    for f in data["forensic_concepts"]:
        rows.append(
            OntologyConceptRow(
                concept_id=f["concept_id"],
                category="forensic",
                name=f["name"],
                version=f["version"],
                synonyms_json=json.dumps(f["synonyms"]),
                definition=f["definition"],
                severity=f["severity"],
                human_decision_required=bool(f["human_decision_required"]),
                deterministic_rule=f["deterministic_rule"],
            )
        )
    for k in data["kpis"]:
        rows.append(
            OntologyConceptRow(
                concept_id=k["concept_id"],
                category="kpi",
                name=k["name"],
                version=k["version"],
                synonyms_json=json.dumps(k["synonyms"]),
                definition=k["definition"],
                severity="info",
                human_decision_required=False,
                deterministic_rule=k["formula"],
            )
        )
    for s in data["signal_antipattern_table"]:
        rows.append(
            OntologyConceptRow(
                concept_id=s["signal_id"],
                category="signal",
                name=s["signal"],
                version=data["version"],
                synonyms_json=json.dumps(s.get("related_concepts", [])),
                definition=f"Antipattern: {s['antipattern']}",
                severity="info",
                human_decision_required=False,
                deterministic_rule=s["recommended_check"],
            )
        )
    return rows
