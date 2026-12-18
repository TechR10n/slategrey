"""Idempotent Bronze / Silver / Gold lakehouse catalog (local SQLite mirror + Databricks SQL DDL).

Guarantees:
1. Idempotent batch loads using `(company_id, record_id)` primary keys and `manifest_sha256`
   so re-running a batch never doubles rows.
2. Approval digest governance: `approved_mappings` stores a SHA-256 digest of
   `(data_manifest, mapping, rules, policy)`. Any material change to those inputs
   invalidates the stored approval.
3. Strict tenant isolation by `company_id` across Acquisition #1 (Northbeam) and
   Acquisition #2 (Southridge).
4. Governance split: `ontology_concepts` contains only sanitized PE/forensic rules loaded
   from `ontology/pe_forensic_ontology.yaml`.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from slategrey.core.forensic import ForensicAuditResult, MappingProposal, RawCompanyPack
from slategrey.core.kpis import KPIBaselineResult
from slategrey.ontology import DEFAULT_ONTOLOGY_PATH, flatten_ontology_concepts, load_ontology

SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS bronze_manifests (
    company_id TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    gl_row_count INTEGER NOT NULL,
    billing_row_count INTEGER NOT NULL,
    crm_row_count INTEGER NOT NULL,
    loaded_at TEXT NOT NULL,
    PRIMARY KEY (company_id, manifest_sha256)
);

CREATE TABLE IF NOT EXISTS bronze_gl (
    company_id TEXT NOT NULL,
    entry_id TEXT NOT NULL,
    raw_date TEXT NOT NULL,
    account TEXT NOT NULL,
    description TEXT NOT NULL,
    debit TEXT NOT NULL,
    credit TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    loaded_at TEXT NOT NULL,
    PRIMARY KEY (company_id, entry_id)
);

CREATE TABLE IF NOT EXISTS bronze_billing (
    company_id TEXT NOT NULL,
    invoice_id TEXT NOT NULL,
    customer TEXT NOT NULL,
    invoice_date TEXT NOT NULL,
    amount TEXT NOT NULL,
    status TEXT NOT NULL,
    paid_date TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    loaded_at TEXT NOT NULL,
    PRIMARY KEY (company_id, invoice_id)
);

CREATE TABLE IF NOT EXISTS bronze_crm (
    company_id TEXT NOT NULL,
    opp_id TEXT NOT NULL,
    account TEXT NOT NULL,
    stage TEXT NOT NULL,
    amount TEXT NOT NULL,
    close_date TEXT NOT NULL,
    owner TEXT NOT NULL,
    notes TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    loaded_at TEXT NOT NULL,
    PRIMARY KEY (company_id, opp_id)
);

CREATE TABLE IF NOT EXISTS silver_gl (
    company_id TEXT NOT NULL,
    entry_id TEXT NOT NULL,
    raw_date TEXT NOT NULL,
    iso_date TEXT NOT NULL,
    period TEXT NOT NULL,
    account TEXT NOT NULL,
    coa_bucket TEXT NOT NULL,
    description TEXT NOT NULL,
    debit_dec TEXT NOT NULL,
    credit_dec TEXT NOT NULL,
    parsed_invoice_id TEXT,
    is_duplicate INTEGER NOT NULL,
    duplicate_of_entry_id TEXT,
    date_format_masked INTEGER NOT NULL,
    PRIMARY KEY (company_id, entry_id)
);

CREATE TABLE IF NOT EXISTS silver_billing (
    company_id TEXT NOT NULL,
    invoice_id TEXT NOT NULL,
    raw_customer TEXT NOT NULL,
    canonical_customer TEXT NOT NULL,
    invoice_date TEXT NOT NULL,
    invoice_period TEXT NOT NULL,
    amount_dec TEXT NOT NULL,
    status TEXT NOT NULL,
    paid_date TEXT,
    is_void INTEGER NOT NULL,
    reissued_as_invoice_id TEXT,
    paid_without_paid_date INTEGER NOT NULL,
    PRIMARY KEY (company_id, invoice_id)
);

CREATE TABLE IF NOT EXISTS silver_crm (
    company_id TEXT NOT NULL,
    opp_id TEXT NOT NULL,
    account TEXT NOT NULL,
    stage TEXT NOT NULL,
    amount_dec TEXT NOT NULL,
    close_date TEXT NOT NULL,
    owner TEXT NOT NULL,
    sanitized_notes TEXT NOT NULL,
    is_quarantined INTEGER NOT NULL,
    is_renewal_flagged INTEGER NOT NULL,
    in_q1_2027_open INTEGER NOT NULL,
    bookings_target_dec TEXT NOT NULL,
    PRIMARY KEY (company_id, opp_id)
);

CREATE TABLE IF NOT EXISTS silver_quarantine (
    company_id TEXT NOT NULL,
    source_system TEXT NOT NULL,
    record_id TEXT NOT NULL,
    rule_concept_id TEXT NOT NULL,
    raw_text_sha256 TEXT NOT NULL,
    matched_pattern TEXT NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY (company_id, source_system, record_id)
);

CREATE TABLE IF NOT EXISTS gold_monthly_pnl_base (
    company_id TEXT NOT NULL,
    period TEXT NOT NULL,
    revenue_dec TEXT NOT NULL,
    cost_of_delivery_dec TEXT NOT NULL,
    opex_dec TEXT NOT NULL,
    PRIMARY KEY (company_id, period)
);

CREATE TABLE IF NOT EXISTS gold_customer_revenue_ranked (
    company_id TEXT NOT NULL,
    canonical_customer TEXT NOT NULL,
    customer_revenue_dec TEXT NOT NULL,
    revenue_rank INTEGER NOT NULL,
    PRIMARY KEY (company_id, canonical_customer)
);

CREATE TABLE IF NOT EXISTS gold_kpis (
    company_id TEXT NOT NULL,
    kpi_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    period TEXT NOT NULL,
    value_str TEXT NOT NULL,
    unit TEXT NOT NULL,
    policy_variant TEXT NOT NULL,
    approval_digest TEXT NOT NULL,
    computed_at TEXT NOT NULL,
    PRIMARY KEY (company_id, kpi_id, period, policy_variant)
);

CREATE TABLE IF NOT EXISTS gold_reconciliation (
    company_id TEXT NOT NULL,
    period TEXT NOT NULL,
    gl_revenue TEXT NOT NULL,
    billing_revenue TEXT NOT NULL,
    gross_difference TEXT NOT NULL,
    matched_invoiced_total TEXT NOT NULL,
    matched_invoice_count INTEGER NOT NULL,
    explained_manual_total TEXT NOT NULL,
    explained_manual_entry_ids TEXT NOT NULL,
    unexplained_invoiced_residual TEXT NOT NULL,
    accounting_posture TEXT NOT NULL,
    PRIMARY KEY (company_id, period)
);

CREATE TABLE IF NOT EXISTS lineage (
    company_id TEXT NOT NULL,
    kpi_id TEXT NOT NULL,
    period TEXT NOT NULL,
    source_system TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    role TEXT NOT NULL,
    signed_amount TEXT NOT NULL,
    detail TEXT NOT NULL,
    PRIMARY KEY (company_id, kpi_id, period, source_system, source_record_id, role)
);

CREATE TABLE IF NOT EXISTS approved_mappings (
    company_id TEXT NOT NULL,
    approval_digest TEXT NOT NULL,
    status TEXT NOT NULL,
    approved_by TEXT,
    approved_at TEXT,
    data_manifest_sha256 TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    policy_json TEXT NOT NULL,
    mapping_yaml TEXT NOT NULL,
    PRIMARY KEY (company_id, approval_digest)
);

CREATE TABLE IF NOT EXISTS agent_state (
    run_id TEXT NOT NULL,
    company_id TEXT NOT NULL,
    step_order INTEGER NOT NULL,
    agent_role TEXT NOT NULL,
    status TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    detail_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    PRIMARY KEY (run_id, step_order, attempt)
);

CREATE TABLE IF NOT EXISTS ontology_concepts (
    concept_id TEXT NOT NULL,
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    synonyms_json TEXT NOT NULL,
    definition TEXT NOT NULL,
    severity TEXT NOT NULL,
    human_decision_required INTEGER NOT NULL,
    deterministic_rule TEXT NOT NULL,
    PRIMARY KEY (concept_id)
);
"""


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class LakehouseCatalog:
    """Idempotent Bronze/Silver/Gold catalog backed by SQLite locally."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.create_schemas()

    def close(self) -> None:
        self.conn.close()

    def create_schemas(self) -> None:
        self.conn.executescript(SCHEMA_DDL)
        self.conn.commit()

    def load_ontology_concepts(self, ontology_path: Path = DEFAULT_ONTOLOGY_PATH) -> int:
        data = load_ontology(ontology_path)
        rows = flatten_ontology_concepts(data)
        with self.conn:
            self.conn.executemany(
                """
                INSERT OR REPLACE INTO ontology_concepts (
                    concept_id, category, name, version, synonyms_json,
                    definition, severity, human_decision_required, deterministic_rule
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r.concept_id,
                        r.category,
                        r.name,
                        r.version,
                        r.synonyms_json,
                        r.definition,
                        r.severity,
                        1 if r.human_decision_required else 0,
                        r.deterministic_rule,
                    )
                    for r in rows
                ],
            )
        return len(rows)

    def load_bronze(self, pack: RawCompanyPack) -> dict[str, int]:
        """Idempotently load raw CSV exports into bronze tables keyed on (company_id, id)."""
        now = _utc_now()
        manifest = pack.data_manifest_sha256
        cid = pack.company_id

        with self.conn:
            # Replace company's bronze slice atomically keyed by manifest + stable IDs
            self.conn.execute(
                """
                INSERT OR REPLACE INTO bronze_manifests (
                    company_id, manifest_sha256, gl_row_count, billing_row_count,
                    crm_row_count, loaded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (cid, manifest, len(pack.gl_rows), len(pack.billing_rows), len(pack.crm_rows), now),
            )
            self.conn.executemany(
                """
                INSERT OR REPLACE INTO bronze_gl (
                    company_id, entry_id, raw_date, account, description,
                    debit, credit, manifest_sha256, loaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        cid,
                        r["entry_id"].strip(),
                        r["date"].strip(),
                        r["account"].strip(),
                        r["description"].strip(),
                        (r.get("debit") or "").strip(),
                        (r.get("credit") or "").strip(),
                        manifest,
                        now,
                    )
                    for r in pack.gl_rows
                ],
            )
            self.conn.executemany(
                """
                INSERT OR REPLACE INTO bronze_billing (
                    company_id, invoice_id, customer, invoice_date, amount,
                    status, paid_date, manifest_sha256, loaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        cid,
                        r["invoice_id"].strip(),
                        r["customer"].strip(),
                        r["invoice_date"].strip(),
                        r["amount"].strip(),
                        r["status"].strip(),
                        (r.get("paid_date") or "").strip(),
                        manifest,
                        now,
                    )
                    for r in pack.billing_rows
                ],
            )
            self.conn.executemany(
                """
                INSERT OR REPLACE INTO bronze_crm (
                    company_id, opp_id, account, stage, amount,
                    close_date, owner, notes, manifest_sha256, loaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        cid,
                        r["opp_id"].strip(),
                        r["account"].strip(),
                        r["stage"].strip(),
                        r["amount"].strip(),
                        r["close_date"].strip(),
                        r["owner"].strip(),
                        (r.get("notes") or "").strip(),
                        manifest,
                        now,
                    )
                    for r in pack.crm_rows
                ],
            )

        return {
            "bronze_gl": self._count("bronze_gl", cid),
            "bronze_billing": self._count("bronze_billing", cid),
            "bronze_crm": self._count("bronze_crm", cid),
        }

    def record_mapping_approval(self, mapping: MappingProposal) -> None:
        """Persist a mapping proposal or approval with its SHA-256 digest."""
        mapping_doc = {
            "company_id": mapping.company_id,
            "display_name": mapping.display_name,
            "approval_status": mapping.approval_status,
            "approval_digest": mapping.approval_digest,
            "data_manifest_sha256": mapping.data_manifest_sha256,
            "rules_version": mapping.rules_version,
            "account_buckets": mapping.account_buckets,
            "customer_aliases": mapping.customer_aliases,
            "policy": mapping.policy,
        }
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO approved_mappings (
                    company_id, approval_digest, status, approved_by, approved_at,
                    data_manifest_sha256, rules_version, policy_json, mapping_yaml
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mapping.company_id,
                    mapping.approval_digest,
                    mapping.approval_status,
                    mapping.approved_by,
                    mapping.approved_at,
                    mapping.data_manifest_sha256,
                    mapping.rules_version,
                    json.dumps(mapping.policy, sort_keys=True),
                    yaml.safe_dump(mapping_doc, sort_keys=False),
                ),
            )

    def is_digest_approved(self, company_id: str, approval_digest: str) -> bool:
        """Return True iff the exact SHA-256 approval_digest is approved for this company."""
        row = self.conn.execute(
            """
            SELECT status FROM approved_mappings
            WHERE company_id = ? AND approval_digest = ?
            """,
            (company_id, approval_digest),
        ).fetchone()
        return row is not None and row["status"] == "approved"

    def write_silver_and_gold(
        self,
        audit: ForensicAuditResult,
        baseline: KPIBaselineResult,
    ) -> None:
        """Idempotently replace Silver and Gold rows for a single company_id."""
        cid = audit.company_id
        now = _utc_now()

        with self.conn:
            for tbl in (
                "silver_gl",
                "silver_billing",
                "silver_crm",
                "silver_quarantine",
                "gold_monthly_pnl_base",
                "gold_customer_revenue_ranked",
                "gold_kpis",
                "gold_reconciliation",
                "lineage",
            ):
                self.conn.execute(f"DELETE FROM {tbl} WHERE company_id = ?", (cid,))

            self.conn.executemany(
                """
                INSERT INTO silver_gl (
                    company_id, entry_id, raw_date, iso_date, period, account,
                    coa_bucket, description, debit_dec, credit_dec,
                    parsed_invoice_id, is_duplicate, duplicate_of_entry_id, date_format_masked
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r["company_id"],
                        r["entry_id"],
                        r["raw_date"],
                        r["iso_date"],
                        r["period"],
                        r["account"],
                        r["coa_bucket"],
                        r["description"],
                        r["debit_dec"],
                        r["credit_dec"],
                        r["parsed_invoice_id"],
                        r["is_duplicate"],
                        r["duplicate_of_entry_id"],
                        r["date_format_masked"],
                    )
                    for r in audit.silver_gl
                ],
            )
            self.conn.executemany(
                """
                INSERT INTO silver_billing (
                    company_id, invoice_id, raw_customer, canonical_customer,
                    invoice_date, invoice_period, amount_dec, status, paid_date,
                    is_void, reissued_as_invoice_id, paid_without_paid_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r["company_id"],
                        r["invoice_id"],
                        r["raw_customer"],
                        r["canonical_customer"],
                        r["invoice_date"],
                        r["invoice_period"],
                        r["amount_dec"],
                        r["status"],
                        r["paid_date"],
                        r["is_void"],
                        r["reissued_as_invoice_id"],
                        r["paid_without_paid_date"],
                    )
                    for r in audit.silver_billing
                ],
            )
            self.conn.executemany(
                """
                INSERT INTO silver_crm (
                    company_id, opp_id, account, stage, amount_dec, close_date,
                    owner, sanitized_notes, is_quarantined, is_renewal_flagged,
                    in_q1_2027_open, bookings_target_dec
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r["company_id"],
                        r["opp_id"],
                        r["account"],
                        r["stage"],
                        r["amount_dec"],
                        r["close_date"],
                        r["owner"],
                        r["sanitized_notes"],
                        r["is_quarantined"],
                        r["is_renewal_flagged"],
                        r["in_q1_2027_open"],
                        r["bookings_target_dec"],
                    )
                    for r in audit.silver_crm
                ],
            )
            self.conn.executemany(
                """
                INSERT INTO silver_quarantine (
                    company_id, source_system, record_id, rule_concept_id,
                    raw_text_sha256, matched_pattern, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        cid,
                        q.source_system,
                        q.record_id,
                        q.rule_concept_id,
                        q.raw_text_sha256,
                        q.matched_pattern,
                        "quarantined_pending_human_review",
                    )
                    for q in audit.quarantined_records
                ],
            )

            # Gold helper tables feeding metric views / SQL views
            self.conn.executemany(
                """
                INSERT INTO gold_monthly_pnl_base (
                    company_id, period, revenue_dec, cost_of_delivery_dec, opex_dec
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        cid,
                        m.period,
                        f"{m.revenue:.2f}",
                        f"{m.cost_of_delivery:.2f}",
                        f"{m.opex:.2f}",
                    )
                    for m in baseline.monthly
                ],
            )

            # Full ranked customer revenue table for mv_top10_concentration
            from collections import defaultdict
            from decimal import Decimal

            from slategrey.core.decimals import ZERO, parse_decimal, round_cents

            cust_totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
            for b in audit.silver_billing:
                if b["is_void"] == 0:
                    cust_totals[b["canonical_customer"]] = round_cents(
                        cust_totals[b["canonical_customer"]] + parse_decimal(b["amount_dec"])
                    )
            ranked = sorted(cust_totals.items(), key=lambda x: (-x[1], x[0]))
            self.conn.executemany(
                """
                INSERT INTO gold_customer_revenue_ranked (
                    company_id, canonical_customer, customer_revenue_dec, revenue_rank
                ) VALUES (?, ?, ?, ?)
                """,
                [(cid, cust, f"{amt:.2f}", idx) for idx, (cust, amt) in enumerate(ranked, start=1)],
            )

            # Gold KPIs (monthly + TTM + concentration + pipeline both variants)
            kpi_rows: list[tuple[Any, ...]] = []
            digest = baseline.approval_digest
            for m in baseline.monthly:
                kpi_rows.extend(
                    [
                        (cid, "monthly_revenue", "pe.kpi.monthly_revenue", m.period, f"{m.revenue:.2f}", "USD", "approved", digest, now),
                        (cid, "gross_margin_pct", "pe.kpi.gross_margin_pct", m.period, f"{m.gross_margin_pct:.2f}", "percent", "approved", digest, now),
                        (cid, "ebitda", "pe.kpi.ebitda", m.period, f"{m.ebitda:.2f}", "USD", "approved", digest, now),
                        (cid, "dso", "pe.kpi.dso", m.period, f"{m.dso_days:.2f}", "days", "approved", digest, now),
                        (cid, "dso", "pe.kpi.dso", m.period, f"{m.dso_days_incl_null_paid:.2f}", "days", "sensitivity_incl_null_paid_date", digest, now),
                    ]
                )
            kpi_rows.extend(
                [
                    (cid, "monthly_revenue", "pe.kpi.monthly_revenue", "TTM", f"{baseline.ttm_revenue:.2f}", "USD", "approved", digest, now),
                    (cid, "gross_margin_pct", "pe.kpi.gross_margin_pct", "TTM", f"{baseline.ttm_gross_margin_pct:.2f}", "percent", "approved", digest, now),
                    (cid, "ebitda", "pe.kpi.ebitda", "TTM", f"{baseline.ttm_ebitda:.2f}", "USD", "approved", digest, now),
                    (cid, "ebitda_margin_pct", "pe.kpi.ebitda", "TTM", f"{baseline.ttm_ebitda_margin_pct:.2f}", "percent", "approved", digest, now),
                    (cid, "top10_customer_concentration", "pe.kpi.top10_customer_concentration", "TTM", f"{baseline.top10_concentration_pct:.2f}", "percent", "approved", digest, now),
                    (cid, "pipeline_coverage", "pe.kpi.pipeline_coverage", "2027-Q1", f"{baseline.pipeline_coverage_all_open_x:.2f}", "ratio_x", "exclude_quarantined_only", digest, now),
                    (cid, "pipeline_coverage", "pe.kpi.pipeline_coverage", "2027-Q1", f"{baseline.pipeline_coverage_net_new_x:.2f}", "ratio_x", "exclude_quarantined_and_renewals", digest, now),
                ]
            )
            self.conn.executemany(
                """
                INSERT INTO gold_kpis (
                    company_id, kpi_id, concept_id, period, value_str, unit,
                    policy_variant, approval_digest, computed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                kpi_rows,
            )

            self.conn.executemany(
                """
                INSERT INTO gold_reconciliation (
                    company_id, period, gl_revenue, billing_revenue, gross_difference,
                    matched_invoiced_total, matched_invoice_count, explained_manual_total,
                    explained_manual_entry_ids, unexplained_invoiced_residual, accounting_posture
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        cid,
                        rec.period,
                        f"{rec.gl_revenue_total:.2f}",
                        f"{rec.billing_revenue_total:.2f}",
                        f"{rec.gross_difference:.2f}",
                        f"{rec.matched_invoiced_total:.2f}",
                        rec.matched_invoice_count,
                        f"{rec.explained_manual_total:.2f}",
                        ",".join(m.entry_id for m in rec.explained_manual_entries),
                        f"{rec.unexplained_invoiced_residual:.2f}",
                        rec.accounting_posture,
                    )
                    for rec in audit.monthly_reconciliations
                ],
            )

            self.conn.executemany(
                """
                INSERT OR REPLACE INTO lineage (
                    company_id, kpi_id, period, source_system, source_record_id,
                    role, signed_amount, detail
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        row.company_id,
                        row.kpi_id,
                        row.period,
                        row.source_system,
                        row.source_record_id,
                        row.role,
                        f"{row.signed_amount:.2f}",
                        row.detail,
                    )
                    for row in baseline.lineage
                ],
            )

    def record_agent_step(
        self,
        run_id: str,
        company_id: str,
        step_order: int,
        agent_role: str,
        status: str,
        attempt: int,
        detail: dict[str, Any],
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO agent_state (
                    run_id, company_id, step_order, agent_role, status,
                    attempt, detail_json, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    company_id,
                    step_order,
                    agent_role,
                    status,
                    attempt,
                    json.dumps(detail, sort_keys=True),
                    _utc_now(),
                ),
            )

    def _count(self, table: str, company_id: str) -> int:
        row = self.conn.execute(
            f"SELECT COUNT(*) AS c FROM {table} WHERE company_id = ?", (company_id,)
        ).fetchone()
        return int(row["c"]) if row else 0
