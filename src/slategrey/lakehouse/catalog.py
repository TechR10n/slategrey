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

CREATE TABLE IF NOT EXISTS run_registry (
    run_id TEXT NOT NULL,
    company_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    data_dir TEXT NOT NULL,
    output_dir TEXT NOT NULL,
    state TEXT NOT NULL,
    current_mapping_version INTEGER NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (run_id)
);

CREATE TABLE IF NOT EXISTS mapping_versions (
    run_id TEXT NOT NULL,
    mapping_version INTEGER NOT NULL,
    company_id TEXT NOT NULL,
    status TEXT NOT NULL,
    approved_by TEXT,
    approved_at TEXT,
    approval_digest TEXT NOT NULL,
    data_manifest_sha256 TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    account_buckets_json TEXT NOT NULL,
    customer_aliases_json TEXT NOT NULL,
    policy_json TEXT NOT NULL,
    proposals_json TEXT NOT NULL,
    approved_snapshot_json TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (run_id, mapping_version)
);

CREATE TABLE IF NOT EXISTS run_quality_findings (
    run_id TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    company_id TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    severity TEXT NOT NULL,
    human_decision_required INTEGER NOT NULL,
    disposition TEXT NOT NULL,
    record_ids_json TEXT NOT NULL,
    amount_dec TEXT NOT NULL,
    summary TEXT NOT NULL,
    PRIMARY KEY (run_id, finding_id)
);

CREATE TABLE IF NOT EXISTS a2a_tasks (
    task_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    role TEXT NOT NULL,
    state TEXT NOT NULL,
    context_id TEXT,
    input_json TEXT NOT NULL,
    output_json TEXT NOT NULL,
    history_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (task_id)
);

CREATE TABLE IF NOT EXISTS company_approved_snapshots (
    company_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    mapping_version INTEGER NOT NULL,
    approval_digest TEXT NOT NULL,
    approved_by TEXT,
    approved_at TEXT,
    baseline_json TEXT NOT NULL,
    memo_json TEXT,
    memo_markdown TEXT,
    recorded_at TEXT NOT NULL,
    PRIMARY KEY (company_id)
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
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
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

    # --- Run Registry, Versioned Approvals, Findings, and A2A Tasks ---

    def upsert_run(
        self,
        *,
        run_id: str,
        company_id: str,
        display_name: str,
        data_dir: str,
        output_dir: str,
        state: str,
        current_mapping_version: int = 0,
        retry_count: int = 0,
        last_error: str | None = None,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO run_registry (
                    run_id, company_id, display_name, data_dir, output_dir,
                    state, current_mapping_version, retry_count, last_error, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    company_id,
                    display_name,
                    data_dir,
                    output_dir,
                    state,
                    current_mapping_version,
                    retry_count,
                    last_error,
                    _utc_now(),
                ),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM run_registry WHERE run_id = ?", (run_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_latest_run_for_company(self, company_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            """
            SELECT * FROM run_registry
            WHERE company_id = ?
            ORDER BY updated_at DESC, rowid DESC
            LIMIT 1
            """,
            (company_id,),
        ).fetchone()
        return dict(row) if row else None

    def list_runs_for_company(self, company_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT * FROM run_registry
            WHERE company_id = ?
            ORDER BY updated_at DESC, rowid DESC
            """,
            (company_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def save_approved_baseline_snapshot(
        self,
        *,
        company_id: str,
        run_id: str,
        mapping_version: int,
        approval_digest: str,
        approved_by: str | None,
        approved_at: str | None,
        baseline_payload: dict[str, Any],
        memo_payload: dict[str, Any] | None = None,
        memo_markdown: str | None = None,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO company_approved_snapshots (
                    company_id, run_id, mapping_version, approval_digest,
                    approved_by, approved_at, baseline_json, memo_json,
                    memo_markdown, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    company_id,
                    run_id,
                    mapping_version,
                    approval_digest,
                    approved_by,
                    approved_at,
                    json.dumps(baseline_payload, sort_keys=True),
                    json.dumps(memo_payload, sort_keys=True) if memo_payload is not None else None,
                    memo_markdown,
                    _utc_now(),
                ),
            )

    def get_approved_baseline_snapshot(self, company_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM company_approved_snapshots WHERE company_id = ?",
            (company_id,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["baseline"] = json.loads(d.pop("baseline_json"))
        d["memo"] = json.loads(d.pop("memo_json")) if d["memo_json"] else None
        return d

    def save_quality_findings(
        self, run_id: str, company_id: str, findings: list[dict[str, Any]]
    ) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM run_quality_findings WHERE run_id = ?", (run_id,))
            self.conn.executemany(
                """
                INSERT INTO run_quality_findings (
                    run_id, finding_id, company_id, concept_id, severity,
                    human_decision_required, disposition, record_ids_json, amount_dec, summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        f["finding_id"],
                        company_id,
                        f["concept_id"],
                        f["severity"],
                        1 if f["human_decision_required"] else 0,
                        f["disposition"],
                        json.dumps(f["record_ids"]),
                        str(f["amount_dec"]),
                        f["summary"],
                    )
                    for f in findings
                ],
            )

    def get_quality_findings(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM run_quality_findings WHERE run_id = ? ORDER BY finding_id",
            (run_id,),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["human_decision_required"] = bool(d["human_decision_required"])
            d["record_ids"] = json.loads(d.pop("record_ids_json"))
            out.append(d)
        return out

    def save_mapping_version(
        self,
        *,
        run_id: str,
        mapping: MappingProposal,
        proposals_meta: dict[str, Any] | None = None,
        mapping_version: int | None = None,
    ) -> int:
        if mapping_version is None:
            row = self.conn.execute(
                "SELECT COALESCE(MAX(mapping_version), 0) AS mv FROM mapping_versions WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            mapping_version = int(row["mv"]) + 1 if row else 1

        snapshot = None
        if mapping.approval_status == "approved":
            snapshot = json.dumps(
                {
                    "run_id": run_id,
                    "mapping_version": mapping_version,
                    "approved_by": mapping.approved_by,
                    "approved_at": mapping.approved_at,
                    "approval_digest": mapping.approval_digest,
                    "data_manifest_sha256": mapping.data_manifest_sha256,
                    "rules_version": mapping.rules_version,
                    "account_buckets": mapping.account_buckets,
                    "customer_aliases": mapping.customer_aliases,
                    "policy": mapping.policy,
                },
                sort_keys=True,
            )

        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO mapping_versions (
                    run_id, mapping_version, company_id, status, approved_by, approved_at,
                    approval_digest, data_manifest_sha256, rules_version,
                    account_buckets_json, customer_aliases_json, policy_json,
                    proposals_json, approved_snapshot_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    mapping_version,
                    mapping.company_id,
                    mapping.approval_status,
                    mapping.approved_by,
                    mapping.approved_at,
                    mapping.approval_digest,
                    mapping.data_manifest_sha256,
                    mapping.rules_version,
                    json.dumps(mapping.account_buckets, sort_keys=True),
                    json.dumps(mapping.customer_aliases, sort_keys=True),
                    json.dumps(mapping.policy, sort_keys=True),
                    json.dumps(proposals_meta or {}, sort_keys=True),
                    snapshot,
                    _utc_now(),
                ),
            )
        self.record_mapping_approval(mapping)
        return mapping_version

    def get_mapping_version(self, run_id: str, mapping_version: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM mapping_versions WHERE run_id = ? AND mapping_version = ?",
            (run_id, mapping_version),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["account_buckets"] = json.loads(d.pop("account_buckets_json"))
        d["customer_aliases"] = json.loads(d.pop("customer_aliases_json"))
        d["policy"] = json.loads(d.pop("policy_json"))
        d["proposals"] = json.loads(d.pop("proposals_json"))
        d["approved_snapshot"] = (
            json.loads(d["approved_snapshot_json"]) if d["approved_snapshot_json"] else None
        )
        return d

    def approve_mapping_version(
        self,
        *,
        run_id: str,
        mapping_version: int,
        approver: str,
        approved_at: str | None = None,
        account_overrides: dict[str, str] | None = None,
        customer_alias_overrides: dict[str, str] | None = None,
        replace_customer_aliases: bool = False,
        policy_overrides: dict[str, Any] | None = None,
    ) -> MappingProposal:
        from slategrey.core.forensic import compute_approval_digest

        rec = self.get_mapping_version(run_id, mapping_version)
        if rec is None:
            raise KeyError(f"Unknown mapping_version {mapping_version} for run {run_id}")
        run_info = self.get_run(run_id)
        display_name = run_info["display_name"] if run_info else rec["company_id"]

        buckets = dict(rec["account_buckets"])
        if account_overrides:
            buckets.update(account_overrides)
        if replace_customer_aliases and customer_alias_overrides is not None:
            aliases = dict(customer_alias_overrides)
        else:
            aliases = dict(rec["customer_aliases"])
            if customer_alias_overrides:
                aliases.update(customer_alias_overrides)
        policy = dict(rec["policy"])
        if policy_overrides:
            policy.update(policy_overrides)

        ts = approved_at or _utc_now()
        digest = compute_approval_digest(
            data_manifest_sha256=rec["data_manifest_sha256"],
            account_buckets=buckets,
            customer_aliases=aliases,
            rules_version=rec["rules_version"],
            policy=policy,
        )
        approved = MappingProposal(
            company_id=rec["company_id"],
            display_name=display_name,
            approval_status="approved",
            approved_by=approver,
            approved_at=ts,
            data_manifest_sha256=rec["data_manifest_sha256"],
            rules_version=rec["rules_version"],
            account_buckets=buckets,
            customer_aliases=aliases,
            policy=policy,
            approval_digest=digest,
        )
        self.save_mapping_version(
            run_id=run_id,
            mapping=approved,
            proposals_meta=rec["proposals"],
            mapping_version=mapping_version,
        )
        return approved

    def mark_mapping_version_stale(self, run_id: str, mapping_version: int) -> None:
        """Mark an approval stale while preserving its `approved_snapshot_json` readable."""
        with self.conn:
            self.conn.execute(
                """
                UPDATE mapping_versions
                SET status = 'stale'
                WHERE run_id = ? AND mapping_version = ?
                """,
                (run_id, mapping_version),
            )
            rec = self.conn.execute(
                "SELECT company_id, approval_digest FROM mapping_versions WHERE run_id = ? AND mapping_version = ?",
                (run_id, mapping_version),
            ).fetchone()
            if rec:
                self.conn.execute(
                    "UPDATE approved_mappings SET status = 'stale' WHERE company_id = ? AND approval_digest = ?",
                    (rec["company_id"], rec["approval_digest"]),
                )

    def get_last_approved_snapshot(self, company_id: str) -> dict[str, Any] | None:
        """Keep the last approved snapshot readable even after an approval goes stale."""
        row = self.conn.execute(
            """
            SELECT approved_snapshot_json, status
            FROM mapping_versions
            WHERE company_id = ? AND approved_snapshot_json IS NOT NULL
            ORDER BY approved_at DESC, mapping_version DESC
            LIMIT 1
            """,
            (company_id,),
        ).fetchone()
        if not row:
            return None
        snap = json.loads(row["approved_snapshot_json"])
        snap["current_approval_status"] = row["status"]
        return snap

    def save_a2a_task(
        self,
        *,
        task_id: str,
        run_id: str,
        company_id: str,
        role: str,
        state: str,
        context_id: str | None,
        task_input: dict[str, Any],
        task_output: dict[str, Any],
        history: list[dict[str, Any]],
    ) -> None:
        now = _utc_now()
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO a2a_tasks (
                    task_id, run_id, role, state, context_id,
                    input_json, output_json, history_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    run_id,
                    role,
                    state,
                    context_id,
                    json.dumps(task_input, sort_keys=True),
                    json.dumps(task_output, sort_keys=True),
                    json.dumps(history, sort_keys=True),
                    now,
                ),
            )
        # Mirror every A2A task state transition into gold.agent_state
        step_row = self.conn.execute(
            "SELECT COALESCE(MAX(step_order), 0) AS s FROM agent_state WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        next_step = int(step_row["s"]) + 1 if step_row else 1
        self.record_agent_step(
            run_id=run_id,
            company_id=company_id,
            step_order=next_step,
            agent_role=f"a2a:{role}",
            status=state,
            attempt=len(history) or 1,
            detail={"task_id": task_id, "context_id": context_id, "state": state},
        )

    def get_a2a_task(self, task_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM a2a_tasks WHERE task_id = ?", (task_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["input"] = json.loads(d.pop("input_json"))
        d["output"] = json.loads(d.pop("output_json"))
        d["history"] = json.loads(d.pop("history_json"))
        return d
