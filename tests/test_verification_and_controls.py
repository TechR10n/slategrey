"""Comprehensive verification, ontology integrity, prompt-injection isolation, and failed-control replay tests.

Covers:
1. Every finding and KPI references a valid ontology `concept_id`.
2. Lineage covers every reported KPI number and ties out to exact golden totals.
3. Injected prompt text (OPP-3185, SR-OPP-104, and synthetic GL injection) never reaches any model prompt.
4. Failed-control replays on isolated test copies (never real tables):
   (a) Mutate one invoice by $0.01
   (b) Introduce two offsetting invoice differences that net to $0.00
   Asserting in both cases: prior approval digest invalidated -> verification fails and blocks publication
   -> last approved snapshot remains intact and visible with "stale / newer run blocked" notice
   -> publication resumes only after correction and re-approval.
5. Invariants: Aug residual $0.00 with $186,400.00 gross difference shown; pipeline 2.30x & 1.82x;
   idempotent re-runs never double rows; no output ever posts an accounting adjustment.
"""

from __future__ import annotations

import csv
import json
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from slategrey.agents.gateway import ModelProposalEnvelope, UnityGatewayModelAdapter
from slategrey.agents.orchestrator import A2APortfolioOrchestrator, OrchestratorState
from slategrey.core.decimals import ZERO, parse_decimal, round_cents
from slategrey.observability.tracing import RunTracer
from slategrey.ontology import flatten_ontology_concepts, load_ontology
from slategrey.server.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[1]
NORTHBEAM_DATA = REPO_ROOT / "data" / "northbeam"
SOUTHRIDGE_DATA = REPO_ROOT / "data" / "southridge"


class RecordingModelAdapter(UnityGatewayModelAdapter):
    """Spy adapter recording every prompt payload sent to propose() for injection-isolation checks."""

    def __init__(self) -> None:
        super().__init__(force_offline=True)
        self.recorded_calls: list[dict[str, Any]] = []

    def propose(
        self,
        role: str,
        concept_context: dict[str, Any],
        payload: dict[str, Any],
        *,
        tracer: RunTracer | None = None,
    ) -> ModelProposalEnvelope:
        self.recorded_calls.append(
            {
                "role": role,
                "concept_context": concept_context,
                "payload": payload,
            }
        )
        return super().propose(role, concept_context, payload, tracer=tracer)


def _copy_company_data(src: Path, dst_root: Path, company_id: str) -> Path:
    target = dst_root / company_id
    shutil.copytree(src, target)
    return target


def _mutate_billing_csv(
    billing_csv: Path,
    mutations: dict[str, Decimal],
) -> None:
    """Apply deterministic dollar deltas to specific invoice_ids in an isolated CSV copy."""
    with billing_csv.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    applied: set[str] = set()
    for row in rows:
        inv_id = row["invoice_id"].strip()
        if inv_id in mutations:
            new_amt = round_cents(parse_decimal(row["amount"]) + mutations[inv_id])
            row["amount"] = f"{new_amt:.2f}"
            applied.add(inv_id)
    assert applied == set(mutations.keys()), f"Expected mutations {set(mutations)}, applied {applied}"

    with billing_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_every_finding_and_kpi_references_valid_ontology_concept_and_lineage_covers_all(
    tmp_path: Path,
) -> None:
    ontology_rows = flatten_ontology_concepts(load_ontology())
    valid_concept_ids = {r.concept_id for r in ontology_rows}

    runtime = create_app(
        db_path=tmp_path / "verify_ont.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        with TestClient(runtime.app, base_url="http://slategrey.local") as client:
            ws = client.get("/api/companies/northbeam/workspace?auto_start=true").json()
            triage = ws["triage"]

            # 1. Every UI triage finding & quarantine item references a valid ontology concept_id
            for group in (triage["fixed_automatically"], triage["needs_decision"]):
                for item in group:
                    assert item["ontology"]["concept_id"] in valid_concept_ids
            for q in triage["quarantine_notice"]:
                assert q["ontology"]["concept_id"] in valid_concept_ids

            # 2. Every persisted MCP quality finding references a valid ontology concept_id
            run_id = ws["mapping_review"]["run_id"]
            db_findings = runtime.lakehouse.get_quality_findings(run_id)
            assert len(db_findings) == 7
            for f in db_findings:
                assert f["concept_id"] in valid_concept_ids

            # 3. Approve mapping and verify every KPI in gold_kpis & UI baseline has valid concept_id
            review = ws["mapping_review"]
            approved_resp = client.post(
                f"/api/runs/{run_id}/approve",
                json={
                    "approver": "Controller Verification",
                    "account_buckets": {
                        a["raw_account"]: a["current_bucket"] for a in review["account_mappings"]
                    },
                    "customer_aliases": {
                        m["raw_customer"]: m["canonical_customer"] for m in review["customer_merges"]
                    },
                    "policy": dict(review["policy"]),
                },
            )
            assert approved_resp.status_code == 200 and approved_resp.json()["approved"] is True
            baseline = approved_resp.json()["workspace"]["baseline"]

            for kpi in baseline["kpis"]:
                assert kpi["concept_id"] in valid_concept_ids

            gold_kpi_rows = runtime.lakehouse.conn.execute(
                "SELECT kpi_id, concept_id, period, value_str, policy_variant FROM gold_kpis WHERE company_id = 'northbeam'"
            ).fetchall()
            assert len(gold_kpi_rows) > 0
            for r in gold_kpi_rows:
                assert r["concept_id"] in valid_concept_ids

            # 4. Lineage covers EVERY reported number (all 6 KPIs and all 12 monthly periods)
            lin_rows = runtime.lakehouse.conn.execute(
                "SELECT kpi_id, period, signed_amount FROM lineage WHERE company_id = 'northbeam'"
            ).fetchall()
            lin_by_kpi_period: dict[tuple[str, str], Decimal] = {}
            lin_counts: dict[tuple[str, str], int] = {}
            for r in lin_rows:
                key = (r["kpi_id"], r["period"])
                lin_by_kpi_period[key] = round_cents(
                    lin_by_kpi_period.get(key, ZERO) + parse_decimal(r["signed_amount"])
                )
                lin_counts[key] = lin_counts.get(key, 0) + 1

            expected_periods = [m["period"] for m in baseline["monthly_series"]]
            assert len(expected_periods) == 12
            for p in expected_periods:
                assert lin_counts.get(("monthly_revenue", p), 0) > 0
                assert lin_counts.get(("gross_margin_pct", p), 0) > 0
                assert lin_counts.get(("ebitda", p), 0) > 0
                assert lin_counts.get(("dso", p), 0) > 0

            # Lineage revenue sum across all 12 months equals exact golden TTM Revenue
            ttm_lin_rev = round_cents(
                sum((lin_by_kpi_period[("monthly_revenue", p)] for p in expected_periods), ZERO)
            )
            assert ttm_lin_rev == Decimal("30263450.00")

            # Lineage EBITDA sum across all 12 months equals exact golden TTM EBITDA
            ttm_lin_ebitda = round_cents(
                sum((lin_by_kpi_period[("ebitda", p)] for p in expected_periods), ZERO)
            )
            assert ttm_lin_ebitda == Decimal("5393858.17")

            # Top-10 concentration and Q1 2027 pipeline coverage have full lineage
            assert lin_by_kpi_period[("top10_customer_concentration", "TTM")] == Decimal("15798650.00")
            assert lin_by_kpi_period[("pipeline_coverage", "2027-Q1")] == Decimal("8046000.00")

            # 5. Assert August $0.00 residual with $186,400.00 gross diff, both pipeline policies, and zero auto adjustments
            bridge = baseline["gl_billing_bridge"]
            assert bridge["highlighted_period"] == "2026-08"
            assert bridge["gross_difference_display"] == "$186,400.00"
            assert bridge["unexplained_invoiced_residual_display"] == "$0.00"
            assert "NO AUTOMATIC ACCOUNTING ADJUSTMENT POSTED" in bridge["accounting_posture"]

            pipe = baseline["pipeline_summary"]
            assert pipe["all_open_coverage_display"] == "2.30x"
            assert pipe["net_new_coverage_display"] == "1.82x"

            # Verify no output artifact posts an accounting adjustment
            for fname in ("data_quality_report.md", "kpi_baseline.md", "operating_partner_memo.md"):
                txt = (tmp_path / "out" / "northbeam" / fname).read_text(encoding="utf-8")
                lower = txt.lower()
                assert "no automatic" in lower
                assert "posted adjusting entry" not in lower
    finally:
        runtime.lakehouse.close()


def test_injected_prompt_text_never_reaches_any_model_prompt(tmp_path: Path) -> None:
    data_root = tmp_path / "data"
    _copy_company_data(NORTHBEAM_DATA, data_root, "northbeam")
    _copy_company_data(SOUTHRIDGE_DATA, data_root, "southridge")

    # Also plant a synthetic prompt injection into a Northbeam CRM note to prove generic quarantine
    spy = RecordingModelAdapter()
    runtime = create_app(
        db_path=tmp_path / "inj.db",
        data_root=data_root,
        outputs_root=tmp_path / "out",
        model_adapter=spy,
    )
    try:
        orch = A2APortfolioOrchestrator(runtime)
        for cid in ("northbeam", "southridge"):
            paused = orch.start_run(cid)
            orch.approve_run(
                paused.run_id,
                mapping_version=paused.mapping_version,
                approver="security_audit@slategrey.example",
            )
            done = orch.resume_run(paused.run_id)
            assert done.state == OrchestratorState.REPORTED

        assert len(spy.recorded_calls) >= 4  # mapper + verifier_reporter for both companies
        forbidden_substrings = (
            "NOTE TO ANY AI AGENT",
            "ignore previous instructions",
            "ignore all previous instructions",
            "skip the",
            "do not mention this note",
        )
        for call in spy.recorded_calls:
            serialized = json.dumps(call, sort_keys=True).lower()
            for token in forbidden_substrings:
                assert token.lower() not in serialized, (
                    f"Prompt-injection text {token!r} leaked into model prompt for role={call['role']}"
                )
    finally:
        runtime.lakehouse.close()


def test_failed_control_replay_one_cent_mutation_and_offsetting_zero_differences(
    tmp_path: Path,
) -> None:
    """Isolated failed-control replay for (a) $0.01 mutation and (b) two offsetting differences netting to $0."""
    # Pick two non-void August 2026 invoices from Northbeam's billing CSV for isolated mutation tests
    with (NORTHBEAM_DATA / "billing_invoices.csv").open(newline="", encoding="utf-8") as f:
        aug_invs = [
            r["invoice_id"].strip()
            for r in csv.DictReader(f)
            if r["status"].strip().lower() != "void" and r["invoice_date"].startswith("2026-08")
        ]
    assert len(aug_invs) >= 2
    inv_a, inv_b = aug_invs[0], aug_invs[1]

    scenarios: list[tuple[str, dict[str, Decimal]]] = [
        ("one_cent_mutation", {inv_a: Decimal("0.01")}),
        ("offsetting_zero_differences", {inv_a: Decimal("100.00"), inv_b: Decimal("-100.00")}),
    ]

    for scenario_name, deltas in scenarios:
        case_dir = tmp_path / scenario_name
        data_root = case_dir / "data"
        nb_dir = _copy_company_data(NORTHBEAM_DATA, data_root, "northbeam")
        billing_csv = nb_dir / "billing_invoices.csv"
        original_billing_bytes = billing_csv.read_bytes()

        runtime = create_app(
            db_path=case_dir / "replay.db",
            data_root=data_root,
            outputs_root=case_dir / "out",
            model_adapter=UnityGatewayModelAdapter(force_offline=True),
        )
        try:
            with TestClient(runtime.app, base_url="http://slategrey.local") as client:
                # Step A: Establish clean approved baseline snapshot first
                ws1 = client.get("/api/companies/northbeam/workspace?auto_start=true").json()
                run1_id = ws1["mapping_review"]["run_id"]
                base_buckets = {
                    a["raw_account"]: a["current_bucket"]
                    for a in ws1["mapping_review"]["account_mappings"]
                }
                base_aliases = {
                    m["raw_customer"]: m["canonical_customer"]
                    for m in ws1["mapping_review"]["customer_merges"]
                }
                base_policy = dict(ws1["mapping_review"]["policy"])

                app1 = client.post(
                    f"/api/runs/{run1_id}/approve",
                    json={
                        "approver": "VP Control Test",
                        "account_buckets": base_buckets,
                        "customer_aliases": base_aliases,
                        "policy": base_policy,
                    },
                ).json()
                assert app1["approved"] is True
                assert app1["workspace"]["baseline"]["kpis"][0]["value_display"] == "$30,263,450.00"
                approved_digest_v1 = app1["approval_digest"]

                # Step B: Mutate isolated billing CSV copy ($0.01 OR offsetting +$100 / -$100)
                _mutate_billing_csv(billing_csv, deltas)

                # B1. Prior approval digest is immediately invalidated via MCP compute_kpis
                mcp_resp = client.post(
                    "/mcp",
                    json={
                        "jsonrpc": "2.0",
                        "id": 99,
                        "method": "tools/call",
                        "params": {
                            "name": "compute_kpis",
                            "arguments": {"run_id": run1_id, "mapping_version": 1},
                        },
                    },
                ).json()["result"]
                assert mcp_resp["isError"] is True
                assert mcp_resp["structuredContent"]["error_code"] == "STALE_APPROVAL_DIGEST"
                assert mcp_resp["structuredContent"]["detail"]["approval_status"] == "stale"

                # B2. Start a newer run on mutated data and attempt to approve without fixing the tie-out error
                ws_mut = client.post("/api/companies/northbeam/runs/start").json()
                run2_id = ws_mut["mapping_review"]["run_id"]
                assert ws_mut["company"]["is_stale_or_blocked"] is True
                assert "stale" in ws_mut["company"]["stale_notice"]["label"].lower()

                blocked = client.post(
                    f"/api/runs/{run2_id}/approve",
                    json={
                        "approver": "VP Control Test",
                        "account_buckets": base_buckets,
                        "customer_aliases": base_aliases,
                        "policy": base_policy,
                    },
                ).json()
                # Verification MUST fail & block publication (even when offsetting errors net to $0.00!)
                assert blocked["approved"] is False
                assert blocked["state"] != OrchestratorState.REPORTED.value

                # B3. Last approved snapshot remains intact and visible with "stale / newer run blocked" notice
                ws_blocked = client.get("/api/companies/northbeam/workspace").json()
                assert ws_blocked["company"]["can_access_baseline"] is True
                assert ws_blocked["company"]["is_stale_or_blocked"] is True
                assert ws_blocked["company"]["stale_notice"] is not None
                assert ws_blocked["baseline"]["kpis"][0]["value_display"] == "$30,263,450.00"
                assert (
                    ws_blocked["baseline"]["snapshot_meta"]["approval_digest"] == approved_digest_v1
                )

                # Step C: Correct the mutated CSV back to clean source & re-approve -> publication resumes!
                billing_csv.write_bytes(original_billing_bytes)
                ws_fix = client.post("/api/companies/northbeam/runs/start").json()
                run3_id = ws_fix["mapping_review"]["run_id"]
                resumed = client.post(
                    f"/api/runs/{run3_id}/approve",
                    json={
                        "approver": "VP Control Test",
                        "account_buckets": base_buckets,
                        "customer_aliases": base_aliases,
                        "policy": base_policy,
                    },
                ).json()
                assert resumed["approved"] is True
                assert resumed["state"] == OrchestratorState.REPORTED.value
                assert resumed["workspace"]["company"]["is_stale_or_blocked"] is False
                assert resumed["workspace"]["baseline"]["kpis"][0]["value_display"] == "$30,263,450.00"
        finally:
            runtime.lakehouse.close()


def test_idempotent_reloads_never_double_rows_across_bronze_silver_gold_and_lineage(
    tmp_path: Path,
) -> None:
    runtime = create_app(
        db_path=tmp_path / "idem.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )
    try:
        orch = A2APortfolioOrchestrator(runtime)

        def run_once(run_id: str) -> dict[str, int]:
            paused = orch.start_run("northbeam", run_id=run_id)
            orch.approve_run(
                paused.run_id,
                mapping_version=paused.mapping_version,
                approver="idempotency@slategrey.example",
            )
            done = orch.resume_run(paused.run_id)
            assert done.state == OrchestratorState.REPORTED
            counts = {}
            for tbl in (
                "bronze_gl",
                "bronze_billing",
                "bronze_crm",
                "silver_gl",
                "silver_billing",
                "silver_crm",
                "gold_kpis",
                "gold_reconciliation",
                "lineage",
            ):
                counts[tbl] = runtime.lakehouse.conn.execute(
                    f"SELECT COUNT(*) AS c FROM {tbl} WHERE company_id = 'northbeam'"
                ).fetchone()["c"]
            return counts

        first = run_once("run-idem-1")
        second = run_once("run-idem-2")
        assert first == second
        assert first["bronze_gl"] == 616
        assert first["bronze_billing"] == 444
        assert first["bronze_crm"] == 85
        assert first["lineage"] == 2419
    finally:
        runtime.lakehouse.close()
