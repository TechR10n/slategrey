"""Explicit Orchestrator State Machine (A2A 1.0.0 Client) + Direct Batch Runner.

State machine:
    INGESTED -> PROFILED -> MAPPING_PROPOSED -> AWAITING_APPROVAL
    -> APPROVED -> RECONCILED -> VERIFIED -> REPORTED
    with REPAIR (Verifier -> Mapper feedback loop, max 2 retries) and FAILED (circuit breaker).

Protocol boundaries:
- Orchestrator communicates with the 4 role agents strictly via A2A 1.0.0
  (`SendMessage` and `GetTask` at `/a2a/<role>`).
- Role agents access data/ontology/calculations strictly via Stateless MCP (`/mcp`).
- Human gate maps to A2A `TASK_STATE_INPUT_REQUIRED`; approval resumes the task.
- Every run produces one MLflow/local trace exported as JSON to `outputs/<company>/`.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi.testclient import TestClient

from slategrey.agents.gateway import ALLOWED_COA_BUCKETS, UnityGatewayModelAdapter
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

if TYPE_CHECKING:
    from slategrey.server.app import SlateGreyRuntime


class OrchestratorState(StrEnum):
    INGESTED = "INGESTED"
    PROFILED = "PROFILED"
    MAPPING_PROPOSED = "MAPPING_PROPOSED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    RECONCILED = "RECONCILED"
    VERIFIED = "VERIFIED"
    REPORTED = "REPORTED"
    REPAIR = "REPAIR"
    FAILED = "FAILED"


@dataclass(frozen=True)
class A2AOrchestrationOutcome:
    run_id: str
    company_id: str
    state: OrchestratorState
    task_state: str  # A2A TaskState (e.g. TASK_STATE_INPUT_REQUIRED, TASK_STATE_COMPLETED, TASK_STATE_FAILED)
    mapping_version: int
    retry_count: int
    state_history: tuple[OrchestratorState, ...]
    last_task: dict[str, Any]
    trace_path: Path | None
    last_approved_snapshot: dict[str, Any] | None = None


class A2APortfolioOrchestrator:
    """A2A 1.0.0 client driving the 4 role servers through the explicit state machine."""

    def __init__(
        self,
        runtime: SlateGreyRuntime,
        *,
        base_url: str = "http://slategrey.local",
        max_retries: int = 2,
    ) -> None:
        self.runtime = runtime
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries

    def _client(self) -> TestClient:
        return TestClient(self.runtime.app, base_url=self.base_url)

    def _a2a_send_and_get(
        self,
        role: str,
        run_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Call A2A 1.0.0 `SendMessage` followed by `GetTask` to confirm persisted state."""
        tracer = self.runtime.tracers.get_or_create(
            run_id, company_id=str(payload.get("company") or payload.get("company_id") or "unknown")
        )
        with self._client() as client:
            send_resp = client.post(
                f"/a2a/{role}",
                json={
                    "jsonrpc": "2.0",
                    "id": f"req-{uuid.uuid4().hex[:8]}",
                    "method": "SendMessage",
                    "params": {
                        "message": {
                            "role": "user",
                            "contextId": run_id,
                            "parts": [{"data": {"run_id": run_id, **payload}}],
                        }
                    },
                },
            )
            send_resp.raise_for_status()
            send_body = send_resp.json()
            if "error" in send_body:
                raise RuntimeError(f"A2A SendMessage error ({role}): {send_body['error']}")
            task = send_body["result"]

            with tracer.span(
                "a2a.get_task",
                "A2A",
                inputs={"role": role, "task_id": task["id"]},
                attributes={"role": role},
            ) as sp:
                get_resp = client.post(
                    f"/a2a/{role}",
                    json={
                        "jsonrpc": "2.0",
                        "id": f"get-{uuid.uuid4().hex[:8]}",
                        "method": "GetTask",
                        "params": {"id": task["id"]},
                    },
                )
                get_resp.raise_for_status()
                fetched = get_resp.json()["result"]
                sp.outputs = {"task_id": fetched["id"], "state": fetched["status"]["state"]}
            return fetched

    def _set_state(
        self,
        run_id: str,
        state: OrchestratorState,
        history: list[OrchestratorState],
        *,
        mapping_version: int | None = None,
        retry_count: int | None = None,
        last_error: str | None = None,
    ) -> None:
        history.append(state)
        run_info = self.runtime.lakehouse.get_run(run_id)
        if run_info is not None:
            self.runtime.lakehouse.upsert_run(
                run_id=run_id,
                company_id=run_info["company_id"],
                display_name=run_info["display_name"],
                data_dir=run_info["data_dir"],
                output_dir=run_info["output_dir"],
                state=state.value,
                current_mapping_version=(
                    mapping_version
                    if mapping_version is not None
                    else int(run_info["current_mapping_version"])
                ),
                retry_count=(
                    retry_count if retry_count is not None else int(run_info["retry_count"])
                ),
                last_error=last_error,
            )

    def start_run(
        self,
        company: str,
        *,
        run_id: str | None = None,
        mapper_overrides: dict[str, Any] | None = None,
    ) -> A2AOrchestrationOutcome:
        """Execute INGESTED -> PROFILED -> MAPPING_PROPOSED -> AWAITING_APPROVAL (HITL pause)."""
        cid = company.strip().lower()
        rid = run_id or f"run-{cid}-{uuid.uuid4().hex[:8]}"
        tracer = self.runtime.tracers.get_or_create(rid, company_id=cid)
        history: list[OrchestratorState] = []

        # 1. Profiler (handles Bronze ingest + forensic scan + injection quarantine)
        history.append(OrchestratorState.INGESTED)
        prof_task = self._a2a_send_and_get("profiler", rid, {"company": cid})
        if prof_task["status"]["state"] != "TASK_STATE_COMPLETED":
            self._set_state(rid, OrchestratorState.FAILED, history, last_error="Profiler failed")
            return A2AOrchestrationOutcome(
                run_id=rid,
                company_id=cid,
                state=OrchestratorState.FAILED,
                task_state=prof_task["status"]["state"],
                mapping_version=0,
                retry_count=0,
                state_history=tuple(history),
                last_task=prof_task,
                trace_path=self._export_trace(rid),
            )
        self._set_state(rid, OrchestratorState.PROFILED, history)

        # 2. Mapper (proposes CoA buckets, customer merges, policy choices -> TASK_STATE_INPUT_REQUIRED)
        mapper_payload: dict[str, Any] = {"company": cid}
        if mapper_overrides:
            mapper_payload.update(mapper_overrides)
        map_task = self._a2a_send_and_get("mapper", rid, mapper_payload)
        self._set_state(rid, OrchestratorState.MAPPING_PROPOSED, history)
        mv_num = int(map_task["artifacts"][0]["mapping_version"])
        self._set_state(rid, OrchestratorState.AWAITING_APPROVAL, history, mapping_version=mv_num)

        tracer.record_event(
            "hitl.pause",
            "HITL",
            inputs={"run_id": rid, "mapping_version": mv_num},
            outputs={"state": OrchestratorState.AWAITING_APPROVAL.value, "task_state": map_task["status"]["state"]},
        )
        trace_path = self._export_trace(rid)
        return A2AOrchestrationOutcome(
            run_id=rid,
            company_id=cid,
            state=OrchestratorState.AWAITING_APPROVAL,
            task_state=map_task["status"]["state"],
            mapping_version=mv_num,
            retry_count=0,
            state_history=tuple(history),
            last_task=map_task,
            trace_path=trace_path,
        )

    def approve_run(
        self,
        run_id: str,
        *,
        mapping_version: int,
        approver: str,
        approved_at: str | None = None,
        account_overrides: dict[str, str] | None = None,
        customer_alias_overrides: dict[str, str] | None = None,
        replace_customer_aliases: bool = False,
        policy_overrides: dict[str, Any] | None = None,
    ) -> MappingProposal:
        """Record human approval binding (approver, timestamp, SHA-256 digest)."""
        run_info = self.runtime.lakehouse.get_run(run_id)
        if run_info is None:
            raise KeyError(f"Unknown run_id: {run_id!r}")
        approved = self.runtime.lakehouse.approve_mapping_version(
            run_id=run_id,
            mapping_version=mapping_version,
            approver=approver,
            approved_at=approved_at,
            account_overrides=account_overrides,
            customer_alias_overrides=customer_alias_overrides,
            replace_customer_aliases=replace_customer_aliases,
            policy_overrides=policy_overrides,
        )
        self.runtime.lakehouse.upsert_run(
            run_id=run_id,
            company_id=run_info["company_id"],
            display_name=run_info["display_name"],
            data_dir=run_info["data_dir"],
            output_dir=run_info["output_dir"],
            state=OrchestratorState.APPROVED.value,
            current_mapping_version=mapping_version,
            retry_count=int(run_info["retry_count"]),
        )
        tracer = self.runtime.tracers.get_or_create(run_id, company_id=run_info["company_id"])
        tracer.record_event(
            "hitl.resume",
            "HITL",
            inputs={"run_id": run_id, "mapping_version": mapping_version, "approver": approver},
            outputs={"approval_digest": approved.approval_digest, "state": OrchestratorState.APPROVED.value},
        )
        return approved

    def resume_run(
        self,
        run_id: str,
        *,
        verifier_overrides: dict[str, Any] | None = None,
        auto_approve_repair_by: str | None = None,
    ) -> A2AOrchestrationOutcome:
        """Resume APPROVED -> RECONCILED -> VERIFIED -> REPORTED (with REPAIR up to max_retries -> FAILED)."""
        run_info = self.runtime.lakehouse.get_run(run_id)
        if run_info is None:
            raise KeyError(f"Unknown run_id: {run_id!r}")
        cid = run_info["company_id"]
        mv_num = int(run_info["current_mapping_version"])
        retry_count = int(run_info["retry_count"])
        tracer = self.runtime.tracers.get_or_create(run_id, company_id=cid)
        history: list[OrchestratorState] = [OrchestratorState(run_info["state"])]

        while True:
            # 1. Reconciler (strictly deterministic; refuses unapproved or stale approval digest)
            rec_task = self._a2a_send_and_get(
                "reconciler",
                run_id,
                {"company": cid, "mapping_version": mv_num},
            )
            rec_state = rec_task["status"]["state"]
            if rec_state == "TASK_STATE_INPUT_REQUIRED":
                self._set_state(
                    run_id,
                    OrchestratorState.AWAITING_APPROVAL,
                    history,
                    mapping_version=mv_num,
                    retry_count=retry_count,
                    last_error=rec_task["status"].get("message"),
                )
                return A2AOrchestrationOutcome(
                    run_id=run_id,
                    company_id=cid,
                    state=OrchestratorState.AWAITING_APPROVAL,
                    task_state="TASK_STATE_INPUT_REQUIRED",
                    mapping_version=mv_num,
                    retry_count=retry_count,
                    state_history=tuple(history),
                    last_task=rec_task,
                    trace_path=self._export_trace(run_id),
                    last_approved_snapshot=self.runtime.lakehouse.get_last_approved_snapshot(cid),
                )
            if rec_state != "TASK_STATE_COMPLETED":
                self._set_state(
                    run_id,
                    OrchestratorState.FAILED,
                    history,
                    mapping_version=mv_num,
                    retry_count=retry_count,
                    last_error=rec_task["status"].get("message"),
                )
                return A2AOrchestrationOutcome(
                    run_id=run_id,
                    company_id=cid,
                    state=OrchestratorState.FAILED,
                    task_state=rec_state,
                    mapping_version=mv_num,
                    retry_count=retry_count,
                    state_history=tuple(history),
                    last_task=rec_task,
                    trace_path=self._export_trace(run_id),
                )
            self._set_state(
                run_id,
                OrchestratorState.RECONCILED,
                history,
                mapping_version=mv_num,
                retry_count=retry_count,
            )

            # 2. Verifier / Reporter
            ver_payload: dict[str, Any] = {"company": cid, "mapping_version": mv_num}
            if verifier_overrides:
                ver_payload.update(verifier_overrides)
            ver_task = self._a2a_send_and_get("verifier_reporter", run_id, ver_payload)
            ver_state = ver_task["status"]["state"]

            if ver_state == "TASK_STATE_COMPLETED":
                self._set_state(
                    run_id,
                    OrchestratorState.VERIFIED,
                    history,
                    mapping_version=mv_num,
                    retry_count=retry_count,
                )
                self._set_state(
                    run_id,
                    OrchestratorState.REPORTED,
                    history,
                    mapping_version=mv_num,
                    retry_count=retry_count,
                )
                return A2AOrchestrationOutcome(
                    run_id=run_id,
                    company_id=cid,
                    state=OrchestratorState.REPORTED,
                    task_state="TASK_STATE_COMPLETED",
                    mapping_version=mv_num,
                    retry_count=retry_count,
                    state_history=tuple(history),
                    last_task=ver_task,
                    trace_path=self._export_trace(run_id),
                    last_approved_snapshot=self.runtime.lakehouse.get_last_approved_snapshot(cid),
                )

            # 3. Verification failed -> REPAIR loop (max_retries=2), then FAILED circuit breaker
            feedback = ver_task["artifacts"][0].get("repair_feedback", ["Verification failed"])
            if retry_count >= self.max_retries:
                tracer.record_event(
                    "verifier.circuit_breaker_failed",
                    "VERIFIER",
                    inputs={"run_id": run_id, "retry_count": retry_count, "max_retries": self.max_retries},
                    outputs={"state": OrchestratorState.FAILED.value, "feedback": feedback},
                    status="ERROR",
                )
                self._set_state(
                    run_id,
                    OrchestratorState.FAILED,
                    history,
                    mapping_version=mv_num,
                    retry_count=retry_count,
                    last_error=f"Circuit breaker tripped after {retry_count} repair retries: {feedback}",
                )
                return A2AOrchestrationOutcome(
                    run_id=run_id,
                    company_id=cid,
                    state=OrchestratorState.FAILED,
                    task_state="TASK_STATE_FAILED",
                    mapping_version=mv_num,
                    retry_count=retry_count,
                    state_history=tuple(history),
                    last_task=ver_task,
                    trace_path=self._export_trace(run_id),
                    last_approved_snapshot=self.runtime.lakehouse.get_last_approved_snapshot(cid),
                )

            retry_count += 1
            self._set_state(
                run_id,
                OrchestratorState.REPAIR,
                history,
                mapping_version=mv_num,
                retry_count=retry_count,
                last_error="; ".join(feedback),
            )
            tracer.record_event(
                "verifier.repair",
                "VERIFIER",
                inputs={"run_id": run_id, "retry_count": retry_count, "feedback": feedback},
                outputs={"routed_to": "mapper"},
            )
            # Route structured repair feedback back to Mapper via A2A
            repaired_map_task = self._a2a_send_and_get(
                "mapper",
                run_id,
                {"company": cid, "repair_feedback": feedback},
            )
            mv_num = int(repaired_map_task["artifacts"][0]["mapping_version"])

            if auto_approve_repair_by is not None:
                self.approve_run(run_id, mapping_version=mv_num, approver=auto_approve_repair_by)
                self._set_state(
                    run_id,
                    OrchestratorState.APPROVED,
                    history,
                    mapping_version=mv_num,
                    retry_count=retry_count,
                )
                continue

            # Otherwise pause for human re-approval of the repaired mapping
            self._set_state(
                run_id,
                OrchestratorState.AWAITING_APPROVAL,
                history,
                mapping_version=mv_num,
                retry_count=retry_count,
            )
            return A2AOrchestrationOutcome(
                run_id=run_id,
                company_id=cid,
                state=OrchestratorState.AWAITING_APPROVAL,
                task_state="TASK_STATE_INPUT_REQUIRED",
                mapping_version=mv_num,
                retry_count=retry_count,
                state_history=tuple(history),
                last_task=repaired_map_task,
                trace_path=self._export_trace(run_id),
                last_approved_snapshot=self.runtime.lakehouse.get_last_approved_snapshot(cid),
            )

    def _export_trace(self, run_id: str) -> Path | None:
        run_info = self.runtime.lakehouse.get_run(run_id)
        tracer = self.runtime.tracers.get(run_id)
        if run_info is None or tracer is None:
            return None
        return tracer.export_json(Path(run_info["output_dir"]))


# --- Legacy Direct Batch Orchestrator (kept for CLI/Bundle batch compatibility & golden tests) ---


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
    """Direct deterministic batch orchestrator used by CLI & Databricks Asset Bundle jobs."""

    def __init__(
        self,
        lakehouse: LakehouseCatalog,
        proposer: UnityGatewayModelAdapter | None = None,
        max_mapping_attempts: int = 3,
    ) -> None:
        self.lakehouse = lakehouse
        self.proposer = proposer or UnityGatewayModelAdapter()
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
                env = self.proposer.propose(
                    "mapper",
                    concept_context={"feedback": feedback},
                    payload={
                        "distinct_gl_accounts": distinct_accounts,
                        "bookings_target_usd": f"{pack.bookings_target_usd:.2f}",
                    },
                )
                proposed_buckets = {
                    item["raw_account"]: item["coa_bucket"]
                    for item in env.proposal["account_mappings"]
                }
                source_engine = env.metadata.mode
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
                    run_id, company_id, step, "ReconcilerAgent", "rejected", attempt, {"error": reason}
                )
                continue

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
            approved_mapping = None
        else:
            raise RuntimeError(
                f"VerifierAgent rejected mapping after {self.max_mapping_attempts} attempts: {verifier_rejections}"
            )

        assert mapping is not None and audit is not None
        self.lakehouse.record_mapping_approval(mapping)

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
        for acc, bucket in mapping.account_buckets.items():
            if bucket not in ALLOWED_COA_BUCKETS:
                reasons.append(f"Invalid CoA bucket {bucket!r} for GL account {acc!r}")
        for rec in audit.monthly_reconciliations:
            if (
                rec.unexplained_invoiced_residual != ZERO
                or rec.unmatched_gl_invoiced_keys
                or rec.unmatched_billing_keys
            ):
                reasons.append(
                    f"Period {rec.period} failed strict invoice tie-out: "
                    f"unexplained_residual={rec.unexplained_invoiced_residual}, "
                    f"unmatched_gl={len(rec.unmatched_gl_invoiced_keys)}, "
                    f"unmatched_billing={len(rec.unmatched_billing_keys)}"
                )
        if mapping.data_manifest_sha256 != pack.data_manifest_sha256:
            reasons.append("Mapping data_manifest_sha256 does not match current raw CSV manifest")
        return VerificationVerdict(passed=len(reasons) == 0, reasons=tuple(reasons))
