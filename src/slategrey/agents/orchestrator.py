"""Explicit multi-agent orchestration layer with verifier feedback loop & HITL gate.

Four distinct agents coordinated by an explicit state machine persisted to `gold.agent_state`:
1. ProfilerAgent       — ingests raw CSVs idempotently, profiles anomalies, quarantines prompt injections.
2. SchemaMapperAgent   — proposes CoA bucket & customer alias mappings (AI Gateway or deterministic fallback).
3. ReconcilerAgent     — runs deterministic Python Decimal forensic audit & monthly GL-to-billing tie-out.
4. VerifierAgent       — enforces guardrails; if a mapping fails validation (e.g. unmapped account or
                         unexplained invoiced residual), REJECTS and loops work back to SchemaMapperAgent.

Human-in-the-loop (HITL) checkpoint:
- When `require_human_approval=True` and the SHA-256 approval_digest is not yet approved in
  `approved_mappings`, orchestration pauses cleanly after writing `data_quality_report.md` and
  `approved_mapping.yaml` (status: `awaiting_approval`) without certifying `kpi_baseline.md`.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from slategrey.agents.gateway import ALLOWED_COA_BUCKETS, AIGatewayProposer
from slategrey.core.decimals import ZERO
from slategrey.core.forensic import (
    ForensicAuditResult,
    MappingProposal,
    RawCompanyPack,
    build_mapping_proposal,
    detect_prompt_injection,
    load_raw_company_pack,
    run_forensic_audit,
)
from slategrey.core.kpis import KPIBaselineResult, compute_kpi_baseline
from slategrey.core.reports import (
    render_approved_mapping_yaml,
    render_data_quality_report,
    write_company_outputs,
)
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.lakehouse.semantic import apply_sql_semantic_layer


@dataclass(frozen=True)
class VerificationVerdict:
    passed: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class OrchestrationResult:
    run_id: str
    company_id: str
    status: str  # awaiting_approval | completed | failed
    attempts: int
    verifier_rejections: tuple[str, ...]
    pack: RawCompanyPack
    mapping: MappingProposal
    audit: ForensicAuditResult
    baseline: KPIBaselineResult | None
    output_paths: dict[str, Path]


class PortfolioOrchestrator:
    """Explicit state-machine orchestrator coordinating 4 specialized agents."""

    def __init__(
        self,
        lakehouse: LakehouseCatalog,
        proposer: AIGatewayProposer | None = None,
        max_mapping_attempts: int = 3,
    ) -> None:
        self.lakehouse = lakehouse
        self.proposer = proposer or AIGatewayProposer()
        self.max_mapping_attempts = max_mapping_attempts

    def run_company(
        self,
        company_id: str,
        display_name: str,
        data_dir: Path,
        output_dir: Path,
        *,
        initial_account_overrides: Mapping[str, str] | None = None,
        policy_overrides: Mapping[str, Any] | None = None,
        approved_mapping: MappingProposal | None = None,
        require_human_approval: bool = False,
        write_outputs: bool = True,
    ) -> OrchestrationResult:
        run_id = f"run-{company_id}-{uuid.uuid4().hex[:8]}"
        step = 0
        self.lakehouse.load_ontology_concepts()

        # --- AGENT 1: ProfilerAgent ---
        step += 1
        pack = load_raw_company_pack(company_id, display_name, data_dir)
        bronze_counts = self.lakehouse.load_bronze(pack)
        quarantined_preview = [
            r["opp_id"] for r in pack.crm_rows if detect_prompt_injection(r.get("notes", ""))
        ]
        self.lakehouse.record_agent_step(
            run_id,
            company_id,
            step,
            "ProfilerAgent",
            "completed",
            1,
            {
                "manifest_sha256": pack.data_manifest_sha256,
                "bronze_counts": bronze_counts,
                "pre_llm_quarantined_crm_ids": quarantined_preview,
            },
        )

        # --- LOOP: SchemaMapperAgent -> ReconcilerAgent -> VerifierAgent ---
        verifier_rejections: list[str] = []
        feedback: str | None = None
        mapping: MappingProposal | None = None
        audit: ForensicAuditResult | None = None

        for attempt in range(1, self.max_mapping_attempts + 1):
            step += 1
            if approved_mapping is not None and attempt == 1:
                mapping = approved_mapping
                source_engine = "human_approved_mapping"
            else:
                distinct_accounts = sorted({r["account"].strip() for r in pack.gl_rows})
                proposed_buckets, source_engine = self.proposer.propose_account_buckets(
                    distinct_accounts, verifier_feedback=feedback
                )
                # Inject deliberate initial override ONLY on attempt 1 (used to test verifier feedback loop)
                if initial_account_overrides and attempt == 1:
                    proposed_buckets.update(initial_account_overrides)

                mapping = build_mapping_proposal(
                    pack,
                    account_overrides=proposed_buckets,
                    policy_overrides=policy_overrides,
                    approval_status="awaiting_approval",
                )

            self.lakehouse.record_agent_step(
                run_id,
                company_id,
                step,
                "SchemaMapperAgent",
                "completed",
                attempt,
                {
                    "proposer_engine": source_engine,
                    "account_count": len(mapping.account_buckets),
                    "alias_count": len(mapping.customer_aliases),
                    "approval_digest": mapping.approval_digest,
                    "received_feedback": feedback,
                },
            )

            # --- AGENT 3: ReconcilerAgent ---
            step += 1
            try:
                audit = run_forensic_audit(pack, mapping)
                self.lakehouse.record_agent_step(
                    run_id,
                    company_id,
                    step,
                    "ReconcilerAgent",
                    "completed",
                    attempt,
                    {
                        "duplicate_gl_count": len(audit.duplicate_gl_findings),
                        "duplicate_gl_total": str(audit.duplicate_gl_total),
                        "void_invoice_count": len(audit.void_invoices),
                        "quarantined_count": len(audit.quarantined_records),
                        "periods_reconciled": len(audit.monthly_reconciliations),
                    },
                )
            except Exception as exc:  # noqa: BLE001
                reason = f"ReconcilerAgent rejected mapping: {exc}"
                verifier_rejections.append(reason)
                feedback = reason
                self.lakehouse.record_agent_step(
                    run_id,
                    company_id,
                    step,
                    "ReconcilerAgent",
                    "rejected",
                    attempt,
                    {"error": reason},
                )
                continue

            # --- AGENT 4: VerifierAgent ---
            step += 1
            verdict = self._verify(pack, mapping, audit)
            self.lakehouse.record_agent_step(
                run_id,
                company_id,
                step,
                "VerifierAgent",
                "passed" if verdict.passed else "rejected_loop_back",
                attempt,
                {"reasons": list(verdict.reasons)},
            )
            if verdict.passed:
                break

            rejection_msg = "; ".join(verdict.reasons)
            verifier_rejections.append(rejection_msg)
            feedback = rejection_msg
            # Clear approved_mapping so mapper re-proposes cleanly on next attempt
            approved_mapping = None
        else:
            raise RuntimeError(
                f"VerifierAgent rejected mapping after {self.max_mapping_attempts} attempts: {verifier_rejections}"
            )

        assert mapping is not None and audit is not None
        self.lakehouse.record_mapping_approval(mapping)

        # --- HUMAN-IN-THE-LOOP APPROVAL CHECKPOINT ---
        is_approved = (
            mapping.approval_status == "approved"
            and self.lakehouse.is_digest_approved(company_id, mapping.approval_digest)
        )
        if require_human_approval and not is_approved:
            output_paths: dict[str, Path] = {}
            if write_outputs:
                output_dir.mkdir(parents=True, exist_ok=True)
                dq_path = output_dir / "data_quality_report.md"
                map_path = output_dir / "approved_mapping.yaml"
                dq_path.write_text(render_data_quality_report(pack, mapping, audit), encoding="utf-8")
                map_path.write_text(render_approved_mapping_yaml(mapping), encoding="utf-8")
                output_paths = {"data_quality_report": dq_path, "approved_mapping": map_path}
            step += 1
            self.lakehouse.record_agent_step(
                run_id,
                company_id,
                step,
                "HITLApprovalGate",
                "paused_awaiting_approval",
                attempt,
                {"approval_digest": mapping.approval_digest},
            )
            return OrchestrationResult(
                run_id=run_id,
                company_id=company_id,
                status="awaiting_approval",
                attempts=attempt,
                verifier_rejections=tuple(verifier_rejections),
                pack=pack,
                mapping=mapping,
                audit=audit,
                baseline=None,
                output_paths=output_paths,
            )

        # --- DETERMINISTIC KPI BASELINE + GOLD + SEMANTIC VIEWS ---
        baseline = compute_kpi_baseline(audit, mapping, require_approved=require_human_approval)
        self.lakehouse.write_silver_and_gold(audit, baseline)
        apply_sql_semantic_layer(self.lakehouse)

        output_paths = {}
        if write_outputs:
            output_paths = write_company_outputs(output_dir, pack, mapping, audit, baseline)

        step += 1
        self.lakehouse.record_agent_step(
            run_id,
            company_id,
            step,
            "ReportWriter",
            "completed",
            attempt,
            {
                "ttm_revenue": str(baseline.ttm_revenue),
                "ttm_ebitda": str(baseline.ttm_ebitda),
                "lineage_rows": len(baseline.lineage),
            },
        )
        return OrchestrationResult(
            run_id=run_id,
            company_id=company_id,
            status="completed",
            attempts=attempt,
            verifier_rejections=tuple(verifier_rejections),
            pack=pack,
            mapping=mapping,
            audit=audit,
            baseline=baseline,
            output_paths=output_paths,
        )

    @staticmethod
    def _verify(
        pack: RawCompanyPack,
        mapping: MappingProposal,
        audit: ForensicAuditResult,
    ) -> VerificationVerdict:
        reasons: list[str] = []

        # 1. Every GL account must map to a valid canonical bucket
        for acc, bucket in mapping.account_buckets.items():
            if bucket not in ALLOWED_COA_BUCKETS:
                reasons.append(f"Invalid CoA bucket {bucket!r} for GL account {acc!r}")

        # 2. Every period must have $0.00 unexplained invoiced residual
        for rec in audit.monthly_reconciliations:
            if rec.unexplained_invoiced_residual != ZERO or rec.unmatched_gl_invoiced_keys or rec.unmatched_billing_keys:
                reasons.append(
                    f"Period {rec.period} failed strict invoice tie-out: "
                    f"unexplained_residual={rec.unexplained_invoiced_residual}, "
                    f"unmatched_gl={len(rec.unmatched_gl_invoiced_keys)}, "
                    f"unmatched_billing={len(rec.unmatched_billing_keys)}"
                )

        # 3. Manifest digest integrity
        if mapping.data_manifest_sha256 != pack.data_manifest_sha256:
            reasons.append("Mapping data_manifest_sha256 does not match current raw CSV manifest")

        return VerificationVerdict(passed=len(reasons) == 0, reasons=tuple(reasons))
