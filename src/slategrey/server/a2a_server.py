"""A2A (spec 1.0.0) Role Servers mounted at `/a2a/<role>`.

Protocol Boundary:
- A2A = agents to agents ONLY (`SendMessage`, `GetTask`, and Agent Cards at
  `/.well-known/agent-card.json`).
- Each role calls MCP tools for data/ontology access and Unity Gateway `propose()`
  for governed model proposals (Reconciler is strictly deterministic: zero LLM).
- All tasks and transitions are persisted to `a2a_tasks` and mirrored into `agent_state`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from slategrey.agents.gateway import ALLOWED_COA_BUCKETS, UnityGatewayModelAdapter
from slategrey.core.forensic import (
    RULES_VERSION,
    MappingProposal,
    compute_approval_digest,
)
from slategrey.core.reports import render_approved_mapping_yaml
from slategrey.lakehouse.catalog import LakehouseCatalog
from slategrey.observability.tracing import TraceRegistry
from slategrey.server.mcp_server import MCPToolError, StatelessMCPToolkit

A2A_PROTOCOL_VERSION = "1.0.0"

TaskState = Literal[
    "TASK_STATE_SUBMITTED",
    "TASK_STATE_WORKING",
    "TASK_STATE_INPUT_REQUIRED",
    "TASK_STATE_COMPLETED",
    "TASK_STATE_FAILED",
    "TASK_STATE_REJECTED",
]

ROLE_NAMES = ("profiler", "mapper", "reconciler", "verifier_reporter")


# --- Pydantic A2A 1.0.0 Models ---


class SupportedInterface(BaseModel):
    url: str
    protocolBinding: Literal["JSONRPC", "HTTP+JSON", "GRPC"] = "JSONRPC"
    protocolVersion: str = A2A_PROTOCOL_VERSION


class AgentCapabilities(BaseModel):
    streaming: bool = False
    pushNotifications: bool = False
    stateTransitionHistory: bool = True


class AgentSkill(BaseModel):
    id: str
    name: str
    description: str
    tags: list[str]
    examples: list[str] = Field(default_factory=list)


class AgentCard(BaseModel):
    name: str
    description: str
    version: str = A2A_PROTOCOL_VERSION
    supportedInterfaces: list[SupportedInterface]
    capabilities: AgentCapabilities
    defaultInputModes: list[str] = Field(default_factory=lambda: ["application/json"])
    defaultOutputModes: list[str] = Field(default_factory=lambda: ["application/json"])
    skills: list[AgentSkill]


class A2ATaskStatus(BaseModel):
    state: TaskState
    timestamp: str
    message: str | None = None


class A2ATask(BaseModel):
    id: str
    contextId: str
    role: str
    status: A2ATaskStatus
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    history: list[dict[str, Any]] = Field(default_factory=list)


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_agent_card(role: str, base_url: str = "") -> AgentCard:
    """Build a Pydantic-validated A2A 1.0.0 Agent Card for one of the 4 roles."""
    endpoint = f"{base_url.rstrip('/')}/a2a/{role}" if base_url else f"/a2a/{role}"
    iface = [SupportedInterface(url=endpoint, protocolBinding="JSONRPC", protocolVersion=A2A_PROTOCOL_VERSION)]
    caps = AgentCapabilities(streaming=False, pushNotifications=False, stateTransitionHistory=True)

    if role == "profiler":
        return AgentCard(
            name="SlateGrey Profiler Agent",
            description="Profiles raw GL, billing, and CRM exports via stateless MCP, tags findings with ontology concept_ids and severities, and quarantines prompt-injection payloads.",
            version=A2A_PROTOCOL_VERSION,
            supportedInterfaces=iface,
            capabilities=caps,
            skills=[
                AgentSkill(
                    id="forensic-source-profiling",
                    name="Forensic Source Profiling & Injection Quarantine",
                    description="Runs deterministic forensic rules via MCP profile_sources and tags findings with ontology concept_ids.",
                    tags=[
                        "pe.forensic.duplicate_expense_detection",
                        "pe.forensic.void_reissued_invoice_exclusion",
                        "pe.forensic.paid_without_paid_date_anomaly",
                        "pe.forensic.prompt_injection_quarantine",
                    ],
                    examples=["Profile Northbeam raw exports and quarantine adversarial CRM notes."],
                )
            ],
        )

    if role == "mapper":
        return AgentCard(
            name="SlateGrey Schema Mapper Agent",
            description="Proposes GL account-to-bucket mappings, 1:1 customer entity merges, and QoE policy choices citing ontology concept_ids with confidence scores. Performs zero arithmetic.",
            version=A2A_PROTOCOL_VERSION,
            supportedInterfaces=iface,
            capabilities=caps,
            skills=[
                AgentSkill(
                    id="coa-and-entity-mapping",
                    name="CoA Alias & Customer Entity Mapping Proposal",
                    description="Uses Unity Gateway propose() with ontology context to emit structured editable approved_mapping.yaml and pauses at TASK_STATE_INPUT_REQUIRED.",
                    tags=[
                        "pe.forensic.account_alias_normalization",
                        "pe.forensic.customer_entity_resolution",
                        "pe.forensic.pipeline_classification_hygiene",
                    ],
                    examples=["Propose Northbeam GL account buckets and customer alias merges."],
                )
            ],
        )

    if role == "reconciler":
        return AgentCard(
            name="SlateGrey Deterministic Reconciler Agent",
            description="Strictly deterministic accounting execution agent (zero LLM calls). Executes approved mappings via MCP compute_kpis, computes KPIs and monthly GL-to-billing tie-outs, writes lineage, and flags accruals for controller review without posting adjustments.",
            version=A2A_PROTOCOL_VERSION,
            supportedInterfaces=iface,
            capabilities=caps,
            skills=[
                AgentSkill(
                    id="deterministic-kpi-and-tie-out",
                    name="Approved KPI Computation & GL-to-Billing Tie-Out",
                    description="Enforces SHA-256 approval digest binding, runs Decimal KPI math, isolates manual unbilled accruals, and writes row-level lineage.",
                    tags=[
                        "pe.forensic.revenue_recognition_tie_out",
                        "pe.forensic.unbilled_revenue_accrual",
                        "pe.kpi.monthly_revenue",
                        "pe.kpi.gross_margin_pct",
                        "pe.kpi.ebitda",
                        "pe.kpi.dso",
                    ],
                    examples=["Execute approved mapping version 1 for Northbeam and reconcile August 2026."],
                )
            ],
        )

    if role == "verifier_reporter":
        return AgentCard(
            name="SlateGrey Verifier & Reporter Agent",
            description="Verifies computed KPIs against ontology definitions and tolerances via MCP verify_run; returns structured feedback to Mapper on failure (circuit-breaker at max 2 retries), or drafts the Operating Partner memo citing only gold tables, concept_ids, and lineage.",
            version=A2A_PROTOCOL_VERSION,
            supportedInterfaces=iface,
            capabilities=caps,
            skills=[
                AgentSkill(
                    id="kpi-verification-and-memo",
                    name="Ontology Tolerance Verification & Operating Partner Memo",
                    description="Validates tie-out residuals, lineage completeness, and approval freshness before drafting a source-grounded Operating Partner memo.",
                    tags=[
                        "pe.entity.lineage_record",
                        "pe.entity.approved_mapping",
                        "pe.kpi.top10_customer_concentration",
                        "pe.kpi.pipeline_coverage",
                    ],
                    examples=["Verify run KPIs against ontology and draft Operating Partner baseline memo."],
                )
            ],
        )

    raise ValueError(f"Unknown A2A role: {role!r}")


class A2ARoleExecutor:
    """Executes A2A 1.0.0 SendMessage / GetTask requests for each of the 4 roles."""

    def __init__(
        self,
        *,
        lakehouse: LakehouseCatalog,
        mcp_toolkit: StatelessMCPToolkit,
        model_adapter: UnityGatewayModelAdapter,
        tracers: TraceRegistry,
    ) -> None:
        self.lakehouse = lakehouse
        self.mcp = mcp_toolkit
        self.model = model_adapter
        self.tracers = tracers

    def get_task(self, role: str, task_id: str) -> A2ATask | None:
        rec = self.lakehouse.get_a2a_task(task_id)
        if rec is None or rec["role"] != role:
            return None
        return A2ATask(
            id=rec["task_id"],
            contextId=rec["context_id"] or rec["run_id"],
            role=rec["role"],
            status=A2ATaskStatus(
                state=rec["state"],
                timestamp=rec["updated_at"],
                message=rec["output"].get("message"),
            ),
            artifacts=[rec["output"]],
            history=rec["history"],
        )

    def handle_send_message(self, role: str, params: dict[str, Any]) -> A2ATask:
        # Extract structured payload from A2A 1.0.0 message parts (data or text)
        message = params.get("message") or {}
        payload: dict[str, Any] = {}
        for part in message.get("parts") or []:
            if isinstance(part, dict):
                if "data" in part and isinstance(part["data"], dict):
                    payload.update(part["data"])
                elif "metadata" in part and isinstance(part["metadata"], dict):
                    payload.update(part["metadata"])
        if not payload and isinstance(params.get("payload"), dict):
            payload = dict(params["payload"])

        run_id = str(payload.get("run_id") or message.get("contextId") or f"run-{uuid.uuid4().hex[:8]}")
        company_id = str(payload.get("company") or payload.get("company_id") or "northbeam")
        task_id = str(params.get("taskId") or f"task-{role}-{uuid.uuid4().hex[:8]}")
        tracer = self.tracers.get_or_create(run_id, company_id=company_id)

        history: list[dict[str, Any]] = [
            {"state": "TASK_STATE_SUBMITTED", "timestamp": _utc_now()},
            {"state": "TASK_STATE_WORKING", "timestamp": _utc_now()},
        ]

        with tracer.span(
            "a2a.send_message",
            "A2A",
            inputs={"role": role, "task_id": task_id, "run_id": run_id},
            attributes={"role": role, "protocol_version": A2A_PROTOCOL_VERSION},
        ) as sp:
            if role == "profiler":
                state, output = self._run_profiler(run_id, company_id, payload)
            elif role == "mapper":
                state, output = self._run_mapper(run_id, company_id, payload)
            elif role == "reconciler":
                state, output = self._run_reconciler(run_id, company_id, payload)
            elif role == "verifier_reporter":
                state, output = self._run_verifier_reporter(run_id, company_id, payload)
            else:
                raise ValueError(f"Unsupported role: {role!r}")

            history.append({"state": state, "timestamp": _utc_now(), "message": output.get("message")})
            self.lakehouse.save_a2a_task(
                task_id=task_id,
                run_id=run_id,
                company_id=company_id,
                role=role,
                state=state,
                context_id=run_id,
                task_input=payload,
                task_output=output,
                history=history,
            )
            sp.outputs = {"task_id": task_id, "state": state}

        return A2ATask(
            id=task_id,
            contextId=run_id,
            role=role,
            status=A2ATaskStatus(state=state, timestamp=_utc_now(), message=output.get("message")),
            artifacts=[output],
            history=history,
        )

    def _run_profiler(
        self, run_id: str, company_id: str, payload: dict[str, Any]
    ) -> tuple[TaskState, dict[str, Any]]:
        profile = self.mcp.call_tool("profile_sources", {"company": company_id, "run_id": run_id})
        # Ground findings in ontology via MCP ontology_lookup
        looked_up: dict[str, Any] = {}
        for f in profile["findings"]:
            cid = f["concept_id"]
            if cid not in looked_up:
                looked_up[cid] = self.mcp.call_tool("ontology_lookup", {"concept_id": cid})["concept"]["name"]
        return "TASK_STATE_COMPLETED", {
            "role": "profiler",
            "run_id": run_id,
            "company_id": company_id,
            "message": f"Profiled {company_id}: {profile['findings_count']} findings tagged; quarantined={profile['quarantined_record_ids']}.",
            "profile": profile,
            "ontology_grounding": looked_up,
        }

    def _run_mapper(
        self, run_id: str, company_id: str, payload: dict[str, Any]
    ) -> tuple[TaskState, dict[str, Any]]:
        tracer = self.tracers.get_or_create(run_id, company_id=company_id)
        ctx = self.mcp.call_tool("propose_mapping_context", {"company": company_id, "run_id": run_id})
        concepts = self.mcp.call_tool("list_ontology_concepts", {})

        concept_context = {
            "ontology_version": concepts["version"],
            "relevant_concept_ids": ctx["relevant_concept_ids"],
            "repair_feedback": payload.get("repair_feedback"),
        }
        envelope = self.model.propose(
            "mapper",
            concept_context=concept_context,
            payload=ctx,
            tracer=tracer,
        )
        prop = envelope.proposal
        account_buckets = {
            item["raw_account"]: item["coa_bucket"] for item in prop["account_mappings"]
        }
        # Support explicit test injection of defective mapping overrides during repair-loop testing
        if isinstance(payload.get("force_account_overrides"), dict):
            account_buckets.update(payload["force_account_overrides"])

        customer_aliases = {
            item["raw_customer"]: item["canonical_customer"] for item in prop["customer_merges"]
        }
        policy = {
            item["policy_key"]: item["proposed_value"] for item in prop["policy_choices"]
        }
        if isinstance(payload.get("policy_overrides"), dict):
            policy.update(payload["policy_overrides"])

        # Deterministic validation: every bucket must be known unless deliberately testing verifier rejection
        for acc, b in list(account_buckets.items()):
            if b not in ALLOWED_COA_BUCKETS and not payload.get("allow_invalid_bucket_for_test"):
                account_buckets[acc] = "opex"

        run_info = self.lakehouse.get_run(run_id)
        data_dir = Path(run_info["data_dir"]) if run_info else self.mcp.data_root / company_id
        output_dir = Path(run_info["output_dir"]) if run_info else self.mcp.outputs_root / company_id
        display_name = run_info["display_name"] if run_info else ctx["display_name"]

        digest = compute_approval_digest(
            data_manifest_sha256=ctx["data_manifest_sha256"],
            account_buckets=account_buckets,
            customer_aliases=customer_aliases,
            rules_version=RULES_VERSION,
            policy=policy,
        )
        proposal = MappingProposal(
            company_id=company_id,
            display_name=display_name,
            approval_status="awaiting_approval",
            approved_by=None,
            approved_at=None,
            data_manifest_sha256=ctx["data_manifest_sha256"],
            rules_version=RULES_VERSION,
            account_buckets=account_buckets,
            customer_aliases=customer_aliases,
            policy=policy,
            approval_digest=digest,
        )
        mv_num = self.lakehouse.save_mapping_version(
            run_id=run_id,
            mapping=proposal,
            proposals_meta={
                "model_metadata": envelope.metadata.model_dump(),
                "proposal": prop,
                "repair_feedback": payload.get("repair_feedback"),
            },
        )
        self.lakehouse.upsert_run(
            run_id=run_id,
            company_id=company_id,
            display_name=display_name,
            data_dir=str(data_dir),
            output_dir=str(output_dir),
            state="AWAITING_APPROVAL",
            current_mapping_version=mv_num,
            retry_count=int(run_info["retry_count"]) if run_info else 0,
        )

        # Write editable approved_mapping.yaml awaiting human approval
        output_dir.mkdir(parents=True, exist_ok=True)
        mapping_path = output_dir / "approved_mapping.yaml"
        mapping_path.write_text(render_approved_mapping_yaml(proposal), encoding="utf-8")

        return "TASK_STATE_INPUT_REQUIRED", {
            "role": "mapper",
            "run_id": run_id,
            "company_id": company_id,
            "mapping_version": mv_num,
            "approval_digest": digest,
            "approval_status": "awaiting_approval",
            "mapping_path": str(mapping_path),
            "model_execution": envelope.metadata.model_dump(),
            "proposal": prop,
            "message": f"Proposed mapping_version={mv_num} (digest={digest[:12]}); awaiting human approval.",
        }

    def _run_reconciler(
        self, run_id: str, company_id: str, payload: dict[str, Any]
    ) -> tuple[TaskState, dict[str, Any]]:
        # Strictly deterministic — NEVER calls any LLM!
        mv_num = int(payload["mapping_version"])
        try:
            kpis = self.mcp.call_tool(
                "compute_kpis", {"run_id": run_id, "mapping_version": mv_num}
            )
        except MCPToolError as exc:
            if exc.code in ("MAPPING_NOT_APPROVED", "STALE_APPROVAL_DIGEST"):
                return "TASK_STATE_INPUT_REQUIRED", {
                    "role": "reconciler",
                    "run_id": run_id,
                    "company_id": company_id,
                    "error_code": exc.code,
                    "detail": exc.detail or {},
                    "message": exc.message,
                }
            return "TASK_STATE_FAILED", {
                "role": "reconciler",
                "run_id": run_id,
                "company_id": company_id,
                "error_code": exc.code,
                "message": exc.message,
            }

        return "TASK_STATE_COMPLETED", {
            "role": "reconciler",
            "run_id": run_id,
            "company_id": company_id,
            "mapping_version": mv_num,
            "model_execution": {"mode": "deterministic_only_no_llm"},
            "kpis": kpis,
            "message": (
                f"Deterministically reconciled {company_id} (mapping_version={mv_num}); "
                f"TTM revenue=${kpis['ttm_revenue']}, EBITDA=${kpis['ttm_ebitda']}; "
                "zero automatic accounting adjustments posted."
            ),
        }

    def _run_verifier_reporter(
        self, run_id: str, company_id: str, payload: dict[str, Any]
    ) -> tuple[TaskState, dict[str, Any]]:
        tracer = self.tracers.get_or_create(run_id, company_id=company_id)
        verdict = self.mcp.call_tool("verify_run", {"run_id": run_id})

        # Allow deterministic test fault injection to exercise Verifier -> Mapper repair loop & circuit breaker
        if payload.get("force_verification_failure"):
            verdict = {
                **verdict,
                "passed": False,
                "repair_feedback": [str(payload["force_verification_failure"])],
            }

        if not verdict["passed"]:
            return "TASK_STATE_FAILED", {
                "role": "verifier_reporter",
                "run_id": run_id,
                "company_id": company_id,
                "passed": False,
                "checks": verdict["checks"],
                "repair_feedback": verdict["repair_feedback"],
                "message": f"Verification failed: {'; '.join(verdict['repair_feedback'])}",
            }

        # Pull ONLY governed gold tables, semantic metrics, lineage, and ontology concepts
        rev_metric = self.mcp.call_tool("get_metric", {"measure": "revenue", "dimensions": {"company_id": company_id}})
        ebitda_metric = self.mcp.call_tool("get_metric", {"measure": "ebitda", "dimensions": {"company_id": company_id}})
        conc_metric = self.mcp.call_tool("get_metric", {"measure": "top10_concentration", "dimensions": {"company_id": company_id}})
        pipe_metric = self.mcp.call_tool("get_metric", {"measure": "pipeline_coverage", "dimensions": {"company_id": company_id}})
        lin_rev = self.mcp.call_tool("get_lineage", {"run_id": run_id, "kpi": "monthly_revenue"})
        findings = self.mcp.call_tool("get_quality_findings", {"run_id": run_id})

        run_info = self.lakehouse.get_run(run_id)
        assert run_info is not None
        display_name = run_info["display_name"]
        output_dir = Path(run_info["output_dir"])
        mv_num = int(run_info["current_mapping_version"])
        mv_rec = self.lakehouse.get_mapping_version(run_id, mv_num)
        approved_pipeline_policy = (
            str(mv_rec["policy"].get("pipeline_coverage_basis", "exclude_quarantined_and_renewals"))
            if mv_rec
            else "exclude_quarantined_and_renewals"
        )

        # Query gold_kpis summary + gold_reconciliation manual accruals (never raw untrusted text!)
        gold_kpis_rows = self.lakehouse.conn.execute(
            "SELECT kpi_id, period, value_str, policy_variant FROM gold_kpis WHERE company_id = ?",
            (company_id,),
        ).fetchall()
        kpi_map = {(r["kpi_id"], r["period"], r["policy_variant"]): r["value_str"] for r in gold_kpis_rows}
        dso_rows = [r for r in gold_kpis_rows if r["kpi_id"] == "dso" and r["policy_variant"] == "approved"]
        latest_dso = max(dso_rows, key=lambda r: r["period"])["value_str"] if dso_rows else "N/A"

        recon_rows = self.lakehouse.conn.execute(
            "SELECT period, explained_manual_total, explained_manual_entry_ids FROM gold_reconciliation WHERE company_id = ? AND explained_manual_entry_ids != ''",
            (company_id,),
        ).fetchall()
        manual_accruals = [
            {
                "period": r["period"],
                "entry_id": r["explained_manual_entry_ids"],
                "amount": r["explained_manual_total"],
            }
            for r in recon_rows
        ]
        quarantined = [
            {"record_id": r["record_id"], "rule_concept_id": r["rule_concept_id"]}
            for r in self.lakehouse.conn.execute(
                "SELECT record_id, rule_concept_id FROM silver_quarantine WHERE company_id = ?",
                (company_id,),
            ).fetchall()
        ]
        paid_no_date = [
            {"invoice_id": r["invoice_id"], "amount": r["amount_dec"]}
            for r in self.lakehouse.conn.execute(
                "SELECT invoice_id, amount_dec FROM silver_billing WHERE company_id = ? AND paid_without_paid_date = 1",
                (company_id,),
            ).fetchall()
        ]

        memo_payload = {
            "display_name": display_name,
            "gold_kpis_summary": {
                "ttm_revenue": f"${kpi_map.get(('monthly_revenue', 'TTM', 'approved'), 'N/A')}",
                "ttm_gross_margin_pct": f"{kpi_map.get(('gross_margin_pct', 'TTM', 'approved'), 'N/A')}%",
                "ttm_ebitda": f"${kpi_map.get(('ebitda', 'TTM', 'approved'), 'N/A')}",
                "ttm_ebitda_margin_pct": f"{kpi_map.get(('ebitda_margin_pct', 'TTM', 'approved'), 'N/A')}%",
                "latest_dso": latest_dso,
                "top10_concentration_pct": f"{kpi_map.get(('top10_customer_concentration', 'TTM', 'approved'), 'N/A')}%",
                "pipeline_all_open_x": f"{kpi_map.get(('pipeline_coverage', '2027-Q1', 'exclude_quarantined_only'), 'N/A')}x",
                "pipeline_net_new_x": f"{kpi_map.get(('pipeline_coverage', '2027-Q1', 'exclude_quarantined_and_renewals'), 'N/A')}x",
                "pipeline_reported_coverage_x": f"{kpi_map.get(('pipeline_coverage', '2027-Q1', approved_pipeline_policy), 'N/A')}x",
                "pipeline_reported_policy": approved_pipeline_policy,
            },
            "semantic_view_counts": {
                "mv_revenue_rows": rev_metric["row_count"],
                "mv_ebitda_rows": ebitda_metric["row_count"],
                "mv_top10_rows": conc_metric["row_count"],
                "mv_pipeline_rows": pipe_metric["row_count"],
            },
            "lineage_revenue_rows": lin_rev["row_count"],
            "quality_findings_count": findings["count"],
            "manual_accruals": manual_accruals,
            "quarantined_records": quarantined,
            "paid_without_date": paid_no_date,
        }

        envelope = self.model.propose(
            "verifier_reporter",
            concept_context={"ontology_version": self.mcp.ontology["version"]},
            payload=memo_payload,
            tracer=tracer,
        )
        memo = envelope.proposal
        memo_md = _render_operating_partner_memo(memo, envelope.metadata.model_dump())
        output_dir.mkdir(parents=True, exist_ok=True)
        memo_path = output_dir / "operating_partner_memo.md"
        memo_path.write_text(memo_md, encoding="utf-8")

        return "TASK_STATE_COMPLETED", {
            "role": "verifier_reporter",
            "run_id": run_id,
            "company_id": company_id,
            "passed": True,
            "checks": verdict["checks"],
            "model_execution": envelope.metadata.model_dump(),
            "memo": memo,
            "memo_path": str(memo_path),
            "message": f"Verified all {len(verdict['checks'])} ontology checks and drafted Operating Partner memo.",
        }


def _render_operating_partner_memo(memo: dict[str, Any], meta: dict[str, Any]) -> str:
    lines = [
        f"# {memo['headline']}",
        "",
        f"- **Model Adapter Mode:** `{meta['mode']}` (`{meta['model_service']}`, endpoint=`{meta['endpoint_used']}`)",
        f"- **Cited Gold Tables:** {', '.join(f'`{t}`' for t in memo['cited_gold_tables'])}",
        f"- **Cited Lineage Artifact:** `{memo['cited_lineage_artifact']}`",
        "",
        "## Executive KPI Summary (Verified Gold Layer)",
        "",
    ]
    for b in memo["executive_bullets"]:
        lines.append(f"- {b}")
    lines.extend(["", "## Controller & Governance Review Items", ""])
    for flag in memo["controller_review_items"]:
        lines.append(f"- {flag}")
    lines.extend(["", "## Grounded Ontology Concept IDs", ""])
    lines.append(", ".join(f"`{c}`" for c in memo["cited_concept_ids"]))
    lines.append("")
    return "\n".join(lines)


def build_a2a_router(executor: A2ARoleExecutor) -> APIRouter:
    """Mount all 4 A2A 1.0.0 role servers at `/a2a/<role>`."""
    router = APIRouter()

    for role in ROLE_NAMES:
        _mount_single_role(router, executor, role)

    return router


def _mount_single_role(router: APIRouter, executor: A2ARoleExecutor, role: str) -> None:
    @router.get(f"/a2a/{role}/.well-known/agent-card.json")
    async def get_agent_card(request: Request, _role: str = role) -> JSONResponse:
        base = str(request.base_url).rstrip("/")
        card = build_agent_card(_role, base_url=base)
        return JSONResponse(
            headers={"A2A-Version": A2A_PROTOCOL_VERSION},
            content=card.model_dump(),
        )

    @router.post(f"/a2a/{role}")
    async def a2a_rpc(request: Request, _role: str = role) -> JSONResponse:
        headers = {"A2A-Version": A2A_PROTOCOL_VERSION}
        body = await request.json()
        req_id = body.get("id")
        method = body.get("method", "")
        params = body.get("params") or {}

        if method in ("SendMessage", "message/send"):
            task = executor.handle_send_message(_role, params)
            return JSONResponse(
                headers=headers,
                content={"jsonrpc": "2.0", "id": req_id, "result": task.model_dump()},
            )

        if method in ("GetTask", "tasks/get"):
            task_id = str(params.get("id") or params.get("taskId") or "")
            task = executor.get_task(_role, task_id)
            if task is None:
                return JSONResponse(
                    headers=headers,
                    content={
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32001, "message": f"Task not found: {task_id!r}"},
                    },
                )
            return JSONResponse(
                headers=headers,
                content={"jsonrpc": "2.0", "id": req_id, "result": task.model_dump()},
            )

        return JSONResponse(
            headers=headers,
            content={
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unsupported A2A method: {method!r}"},
            },
        )
