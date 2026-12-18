"""Tests for Stateless MCP (/mcp), A2A 1.0.0 (/a2a/<role>), Approval Binding, Repair Loop & Tracing."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from slategrey.agents.gateway import (
    MapperProposal,
    UnityGatewayModelAdapter,
    _extract_json_from_chat_api,
    _extract_json_from_responses_api,
)
from slategrey.agents.orchestrator import A2APortfolioOrchestrator, OrchestratorState
from slategrey.server.a2a_server import A2A_PROTOCOL_VERSION, ROLE_NAMES, AgentCard
from slategrey.server.app import create_app
from slategrey.server.mcp_server import MCP_PROTOCOL_VERSION

REPO_ROOT = Path(__file__).resolve().parents[1]
NORTHBEAM_DATA = REPO_ROOT / "data" / "northbeam"


def _copy_northbeam_data(tmp_path: Path) -> Path:
    data_root = tmp_path / "data"
    shutil.copytree(NORTHBEAM_DATA, data_root / "northbeam")
    return data_root


def test_all_four_a2a_agent_cards_validate_spec_1_0_0(tmp_path: Path) -> None:
    runtime = create_app(
        db_path=tmp_path / "a2a.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        with TestClient(runtime.app, base_url="http://slategrey.local") as client:
            for role in ROLE_NAMES:
                resp = client.get(f"/a2a/{role}/.well-known/agent-card.json")
                assert resp.status_code == 200
                assert resp.headers.get("A2A-Version") == A2A_PROTOCOL_VERSION
                card = AgentCard.model_validate(resp.json())
                assert card.version == A2A_PROTOCOL_VERSION
                assert card.name
                assert card.description
                assert len(card.supportedInterfaces) == 1
                assert card.supportedInterfaces[0].protocolVersion == A2A_PROTOCOL_VERSION
                assert card.supportedInterfaces[0].url.endswith(f"/a2a/{role}")
                assert card.capabilities.stateTransitionHistory is True
                assert len(card.skills) >= 1
                assert any(t.startswith("pe.") for t in card.skills[0].tags)
    finally:
        runtime.lakehouse.close()


def test_mcp_tools_work_stateless_without_session(tmp_path: Path) -> None:
    runtime = create_app(
        db_path=tmp_path / "mcp.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        with TestClient(runtime.app, base_url="http://slategrey.local") as client:
            # Call tools/list directly WITHOUT calling initialize and WITHOUT any session header
            r_list = client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            assert r_list.status_code == 200
            assert r_list.headers.get("MCP-Protocol-Version") == MCP_PROTOCOL_VERSION
            assert r_list.headers.get("X-MCP-Session-Mode") == "stateless-disabled"
            assert "Mcp-Session-Id" not in r_list.headers

            tool_names = {t["name"] for t in r_list.json()["result"]["tools"]}
            assert tool_names == {
                "ontology_lookup",
                "list_ontology_concepts",
                "profile_sources",
                "get_quality_findings",
                "propose_mapping_context",
                "compute_kpis",
                "get_metric",
                "get_lineage",
                "verify_run",
            }

            # Call ontology_lookup & list_ontology_concepts statelessly with no session
            r_ont = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "ontology_lookup",
                        "arguments": {"concept_id": "pe.forensic.unbilled_revenue_accrual"},
                    },
                },
            )
            body = r_ont.json()["result"]
            assert body["isError"] is False
            assert body["structuredContent"]["concept"]["name"] == "UnbilledRevenueAccrual"

            # Profile sources + get_quality_findings using explicit run_id only
            r_prof = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "profile_sources",
                        "arguments": {"company": "northbeam", "run_id": "run-stateless-1"},
                    },
                },
            )
            prof_data = r_prof.json()["result"]["structuredContent"]
            assert prof_data["quarantined_record_ids"] == ["OPP-3185"]

            r_find = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "get_quality_findings",
                        "arguments": {"run_id": "run-stateless-1"},
                    },
                },
            )
            assert r_find.json()["result"]["structuredContent"]["count"] == 7
    finally:
        runtime.lakehouse.close()


def test_compute_kpis_refuses_before_approval(tmp_path: Path) -> None:
    runtime = create_app(
        db_path=tmp_path / "gate.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        orch = A2APortfolioOrchestrator(runtime)
        paused = orch.start_run("northbeam", run_id="run-unapproved")
        assert paused.state == OrchestratorState.AWAITING_APPROVAL
        assert paused.task_state == "TASK_STATE_INPUT_REQUIRED"

        # Directly call MCP compute_kpis before human approval -> MUST refuse
        with TestClient(runtime.app, base_url="http://slategrey.local") as client:
            resp = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {
                        "name": "compute_kpis",
                        "arguments": {
                            "run_id": paused.run_id,
                            "mapping_version": paused.mapping_version,
                        },
                    },
                },
            )
            res = resp.json()["result"]
            assert res["isError"] is True
            assert res["structuredContent"]["error_code"] == "MAPPING_NOT_APPROVED"
            assert res["structuredContent"]["detail"]["task_state"] == "TASK_STATE_INPUT_REQUIRED"

        # Verify zero gold_kpis rows were published before approval
        cnt = runtime.lakehouse.conn.execute(
            "SELECT COUNT(*) AS c FROM gold_kpis WHERE company_id = 'northbeam'"
        ).fetchone()["c"]
        assert cnt == 0
    finally:
        runtime.lakehouse.close()


def test_compute_kpis_refuses_when_approval_digest_stale_and_preserves_snapshot(
    tmp_path: Path,
) -> None:
    data_root = _copy_northbeam_data(tmp_path)
    runtime = create_app(
        db_path=tmp_path / "stale.db",
        data_root=data_root,
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        orch = A2APortfolioOrchestrator(runtime)
        paused = orch.start_run("northbeam", run_id="run-stale-check")
        approved = orch.approve_run(
            paused.run_id,
            mapping_version=paused.mapping_version,
            approver="controller@slategrey.example",
            approved_at="2026-12-06T12:00:00Z",
        )
        # Complete once so an approved baseline exists
        done = orch.resume_run(paused.run_id)
        assert done.state == OrchestratorState.REPORTED

        # Mutate underlying data manifest AFTER approval (append a harmless comment row or whitespace)
        crm_csv = data_root / "northbeam" / "crm_opportunities.csv"
        crm_csv.write_text(crm_csv.read_text(encoding="utf-8") + "\n", encoding="utf-8")

        # 1. Direct MCP compute_kpis MUST refuse with STALE_APPROVAL_DIGEST
        with TestClient(runtime.app, base_url="http://slategrey.local") as client:
            resp = client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {
                        "name": "compute_kpis",
                        "arguments": {
                            "run_id": paused.run_id,
                            "mapping_version": paused.mapping_version,
                        },
                    },
                },
            )
            res = resp.json()["result"]
            assert res["isError"] is True
            assert res["structuredContent"]["error_code"] == "STALE_APPROVAL_DIGEST"
            assert res["structuredContent"]["detail"]["approval_status"] == "stale"
            assert res["structuredContent"]["detail"]["task_state"] == "TASK_STATE_INPUT_REQUIRED"

        # 2. Approval is now marked stale in lakehouse, yet last approved snapshot remains readable!
        mv_after = runtime.lakehouse.get_mapping_version(paused.run_id, paused.mapping_version)
        assert mv_after is not None and mv_after["status"] == "stale"

        snap = runtime.lakehouse.get_last_approved_snapshot("northbeam")
        assert snap is not None
        assert snap["approval_digest"] == approved.approval_digest
        assert snap["approved_by"] == "controller@slategrey.example"
        assert snap["current_approval_status"] == "stale"

        # 3. Orchestrator resume blocks publication & returns TASK_STATE_INPUT_REQUIRED
        blocked = orch.resume_run(paused.run_id)
        assert blocked.state == OrchestratorState.AWAITING_APPROVAL
        assert blocked.task_state == "TASK_STATE_INPUT_REQUIRED"
        assert blocked.last_approved_snapshot is not None
    finally:
        runtime.lakehouse.close()


def test_orchestrator_full_lifecycle_hitl_pause_resume_and_trace_export(tmp_path: Path) -> None:
    runtime = create_app(
        db_path=tmp_path / "full.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        orch = A2APortfolioOrchestrator(runtime)
        paused = orch.start_run("northbeam", run_id="run-e2e-nb")
        assert paused.state == OrchestratorState.AWAITING_APPROVAL
        assert paused.task_state == "TASK_STATE_INPUT_REQUIRED"
        assert paused.state_history == (
            OrchestratorState.INGESTED,
            OrchestratorState.PROFILED,
            OrchestratorState.MAPPING_PROPOSED,
            OrchestratorState.AWAITING_APPROVAL,
        )

        orch.approve_run(
            paused.run_id,
            mapping_version=paused.mapping_version,
            approver="operating_partner@slategrey.example",
        )
        completed = orch.resume_run(paused.run_id)
        assert completed.state == OrchestratorState.REPORTED
        assert completed.task_state == "TASK_STATE_COMPLETED"
        assert completed.state_history == (
            OrchestratorState.APPROVED,
            OrchestratorState.RECONCILED,
            OrchestratorState.VERIFIED,
            OrchestratorState.REPORTED,
        )

        # Verify Operating Partner memo cites gold tables, concept_ids, and lineage
        memo_path = tmp_path / "out" / "northbeam" / "operating_partner_memo.md"
        assert memo_path.exists()
        memo_text = memo_path.read_text(encoding="utf-8")
        assert "gold_kpis" in memo_text
        assert "gold_reconciliation" in memo_text
        assert "pe.kpi.monthly_revenue" in memo_text
        assert "lineage.csv" in memo_text
        assert "JE-70443" in memo_text
        assert "OPP-3185" in memo_text
        assert "offline_deterministic" in memo_text

        # Verify exported trace JSON contains all required span types
        assert completed.trace_path is not None and completed.trace_path.exists()
        trace = json.loads(completed.trace_path.read_text(encoding="utf-8"))
        assert trace["run_id"] == paused.run_id
        span_names = {s["name"] for s in trace["spans"]}
        assert {
            "a2a.send_message",
            "a2a.get_task",
            "mcp.tool_call",
            "model.propose",
            "forensic.injection_quarantine",
            "hitl.pause",
            "hitl.resume",
        }.issubset(span_names)

        # Verify A2A tasks persisted in both a2a_tasks and agent_state
        task_cnt = runtime.lakehouse.conn.execute(
            "SELECT COUNT(*) AS c FROM a2a_tasks WHERE run_id = ?", (paused.run_id,)
        ).fetchone()["c"]
        state_cnt = runtime.lakehouse.conn.execute(
            "SELECT COUNT(*) AS c FROM agent_state WHERE run_id = ?", (paused.run_id,)
        ).fetchone()["c"]
        assert task_cnt == 4
        assert state_cnt >= 4
    finally:
        runtime.lakehouse.close()


def test_repair_loop_recovers_and_stops_at_max_retries_circuit_breaker(tmp_path: Path) -> None:
    # Part A: Recoverable mapping defect (REV-SVC misclassified to opex -> Verifier fails -> Mapper repairs)
    runtime_a = create_app(
        db_path=tmp_path / "repair_ok.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out_a",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        orch_a = A2APortfolioOrchestrator(runtime_a, max_retries=2)
        paused_a = orch_a.start_run(
            "northbeam",
            run_id="run-repair-recover",
            mapper_overrides={"force_account_overrides": {"REV-SVC": "opex"}},
        )
        orch_a.approve_run(
            paused_a.run_id,
            mapping_version=paused_a.mapping_version,
            approver="controller@slategrey.example",
        )
        repaired = orch_a.resume_run(
            paused_a.run_id,
            auto_approve_repair_by="controller@slategrey.example",
        )
        assert repaired.state == OrchestratorState.REPORTED
        assert repaired.retry_count == 1
        assert OrchestratorState.REPAIR in repaired.state_history
        assert repaired.mapping_version == 2

        trace_a = json.loads(repaired.trace_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
        assert any(s["name"] == "verifier.repair" for s in trace_a["spans"])
    finally:
        runtime_a.lakehouse.close()

    # Part B: Unrecoverable failure trips circuit breaker at max_retries=2 -> FAILED
    runtime_b = create_app(
        db_path=tmp_path / "repair_fail.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out_b",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        orch_b = A2APortfolioOrchestrator(runtime_b, max_retries=2)
        paused_b = orch_b.start_run("northbeam", run_id="run-circuit-breaker")
        orch_b.approve_run(
            paused_b.run_id,
            mapping_version=paused_b.mapping_version,
            approver="controller@slategrey.example",
        )
        failed = orch_b.resume_run(
            paused_b.run_id,
            verifier_overrides={"force_verification_failure": "Simulated persistent tolerance breach"},
            auto_approve_repair_by="controller@slategrey.example",
        )
        assert failed.state == OrchestratorState.FAILED
        assert failed.task_state == "TASK_STATE_FAILED"
        assert failed.retry_count == 2
        assert failed.state_history.count(OrchestratorState.REPAIR) == 2

        trace_b = json.loads(failed.trace_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
        assert any(s["name"] == "verifier.circuit_breaker_failed" for s in trace_b["spans"])
    finally:
        runtime_b.lakehouse.close()


def test_unity_gateway_adapter_pydantic_validation_and_parsers() -> None:
    adapter = UnityGatewayModelAdapter(force_offline=True, model_service="system.ai.test-model")
    env = adapter.propose(
        "mapper",
        concept_context={"ontology_version": "1.0.0"},
        payload={
            "distinct_gl_accounts": ["4000 Services Revenue", "5000 Delivery Payroll"],
            "proposed_customer_aliases": {"Pinecrest Health": "Pinecrest Health Partners"},
            "bookings_target_usd": "3500000.00",
        },
    )
    assert env.metadata.mode == "offline_deterministic"
    assert env.metadata.model_service == "system.ai.test-model"
    validated = MapperProposal.model_validate(env.proposal)
    assert len(validated.account_mappings) == 2
    assert validated.account_mappings[0].concept_id == "pe.forensic.account_alias_normalization"
    assert validated.customer_merges[0].canonical_customer == "Pinecrest Health Partners"

    # Verify /v1/responses & /v1/chat/completions payload parsers
    assert _extract_json_from_responses_api({"output_text": '{"ok": true}'}) == {"ok": True}
    assert _extract_json_from_chat_api(
        {"choices": [{"message": {"content": '{"ok": true}'}}]}
    ) == {"ok": True}


def test_databricks_app_entrypoint_bundle_and_workflow_configs() -> None:
    import yaml

    from slategrey.server.app import app as asgi_app

    with TestClient(asgi_app, base_url="http://slategrey.local") as client:
        r_health = client.get("/healthz")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_card = client.get("/.well-known/agent-card.json")
        assert r_card.status_code == 200
        assert set(r_card.json()["roles"]) == set(ROLE_NAMES)

    app_cfg = yaml.safe_load((REPO_ROOT / "app.yaml").read_text(encoding="utf-8"))
    assert app_cfg["command"][0] == "uvicorn"
    assert "slategrey.server.app:app" in app_cfg["command"]

    bundle = yaml.safe_load((REPO_ROOT / "databricks.yml").read_text(encoding="utf-8"))
    assert "free" in bundle["targets"]
    assert bundle["targets"]["free"]["default"] is True
    assert "apps" in bundle["resources"]
    assert "schemas" in bundle["resources"]
    assert "volumes" in bundle["resources"]
    assert len(bundle["resources"]["jobs"]) == 4

    wf = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "deploy-databricks.yml").read_text(encoding="utf-8")
    )
    assert "test" in wf["jobs"] and "deploy" in wf["jobs"]
    deploy_env = wf["jobs"]["deploy"]["env"]
    assert "secrets.DATABRICKS_HOST" in deploy_env["DATABRICKS_HOST"]
    assert "secrets.DATABRICKS_TOKEN" in deploy_env["DATABRICKS_TOKEN"]
    assert any(s.get("id") == "check_secrets" for s in wf["jobs"]["deploy"]["steps"])
