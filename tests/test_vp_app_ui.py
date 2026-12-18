"""End-to-end tests for the Editorial 4-Step VP Databricks App UI & thin-UI API."""

from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from slategrey.agents.gateway import UnityGatewayModelAdapter
from slategrey.server.app import create_app

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_runtime(tmp_path: Path):
    return create_app(
        db_path=tmp_path / "ui_app.db",
        data_root=REPO_ROOT / "data",
        outputs_root=tmp_path / "out",
        model_adapter=UnityGatewayModelAdapter(force_offline=True),
    )


def test_single_databricks_app_serves_ui_mcp_and_a2a(tmp_path: Path) -> None:
    bundle = yaml.safe_load((REPO_ROOT / "databricks.yml").read_text(encoding="utf-8"))
    assert len(bundle["resources"]["apps"]) == 1

    runtime = _make_runtime(tmp_path)
    try:
        with TestClient(runtime.app, base_url="http://slategrey.local") as client:
            # Built React UI served at / and /engineer
            r_root = client.get("/")
            assert r_root.status_code == 200
            assert "text/html" in r_root.headers["content-type"]
            assert "no-store" in r_root.headers.get("cache-control", "")
            assert "Slate Grey Capital" in r_root.text
            assert "Post-Close Quality of Earnings" in r_root.text
            assert client.head("/").status_code == 200

            r_eng = client.get("/engineer")
            assert r_eng.status_code == 200
            assert "text/html" in r_eng.headers["content-type"]
            assert client.get("/engineer/").status_code == 200

            # Engineering telemetry endpoint works on cold start too
            r_tel = client.get("/api/engineering/telemetry")
            assert r_tel.status_code == 200
            tel = r_tel.json()
            assert tel["protocols"]["mcp"]["session_mode"] == "stateless-disabled"
            assert len(tel["protocols"]["mcp"]["tools"]) == 9
            assert len(tel["protocols"]["a2a"]["roles"]) == 4
            assert tel["protocols"]["ontology"]["counts"]["total"] == 35

            # Status endpoint confirms UI + MCP + A2A all on one app
            r_status = client.get("/api/status")
            assert r_status.status_code == 200
            assert r_status.json()["ui_ready"] is True
            assert r_status.json()["mcp_endpoint"] == "/mcp"

            # Same app serves /mcp and /a2a/*
            r_mcp = client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            assert r_mcp.status_code == 200
            assert len(r_mcp.json()["result"]["tools"]) == 9

            r_a2a = client.get("/a2a/profiler/.well-known/agent-card.json")
            assert r_a2a.status_code == 200
    finally:
        runtime.lakehouse.close()


def test_four_step_vp_workflow_human_gate_preview_lineage_stale_and_southridge_playbook(
    tmp_path: Path,
) -> None:
    runtime = _make_runtime(tmp_path)
    try:
        with TestClient(runtime.app, base_url="http://slategrey.local") as client:
            # 1. Step 1: Ingest & Triage (auto-start Northbeam on first visit)
            ws_resp = client.get("/api/companies/northbeam/workspace?auto_start=true")
            assert ws_resp.status_code == 200
            ws = ws_resp.json()
            assert ws["company"]["state"] == "AWAITING_APPROVAL"
            assert ws["company"]["can_access_baseline"] is False
            assert ws["baseline"] is None
            assert ws["memo"] is None

            # Verify Steps 3 & 4 are strictly unreachable before approval
            assert client.get("/api/companies/northbeam/baseline").status_code == 403
            assert client.get("/api/companies/northbeam/memo").status_code == 403
            assert client.get("/api/companies/northbeam/memo.md").status_code == 403
            assert (
                client.get("/api/companies/northbeam/lineage?kpi_id=ebitda").status_code == 403
            )

            # Verify Step 1 triage structure & raw source rows
            triage = ws["triage"]
            assert len(triage["exports_summary"]) == 3
            fixed_ids = {f["finding_id"] for f in triage["fixed_automatically"]}
            decision_ids = {f["finding_id"] for f in triage["needs_decision"]}
            assert fixed_ids == {"f-01-non-iso-dates", "f-02-duplicate-gl", "f-03-void-invoices"}
            assert decision_ids == {
                "f-08-unbilled-accrual",
                "f-06-customer-aliases",
                "f-07-q1-renewals",
                "f-04-paid-without-date",
            }
            for grp in (triage["fixed_automatically"], triage["needs_decision"]):
                for f in grp:
                    assert f["ontology"]["concept_id"].startswith("pe.forensic.")
                    assert len(f["raw_rows"]) > 0

            # Duplicate finding contains $535,736.15 and JE-70612 / JE-70613
            dup_finding = next(
                f for f in triage["fixed_automatically"] if f["finding_id"] == "f-02-duplicate-gl"
            )
            assert dup_finding["impact_display"] == "$535,736.15"
            dup_entry_ids = {r["duplicate_entry_id"] for r in dup_finding["raw_rows"]}
            assert {"JE-70612", "JE-70613"}.issubset(dup_entry_ids)

            # Unbilled accrual finding contains JE-70443 ($186,400.00)
            accrual_finding = next(
                f for f in triage["needs_decision"] if f["finding_id"] == "f-08-unbilled-accrual"
            )
            assert accrual_finding["impact_display"] == "$186,400.00"
            assert accrual_finding["raw_rows"][0]["entry_id"] == "JE-70443"

            # Quiet quarantine notice for OPP-3185
            assert [q["record_id"] for q in triage["quarantine_notice"]] == ["OPP-3185"]

            # 2. Step 2: Live EBITDA Decision Impact Preview & editable mapping/policy
            review = ws["mapping_review"]
            run_id = review["run_id"]
            base_buckets = {
                a["raw_account"]: a["current_bucket"] for a in review["account_mappings"]
            }
            base_aliases = {
                m["raw_customer"]: m["canonical_customer"] for m in review["customer_merges"]
            }
            base_policy = dict(review["policy"])
            base_digest = review["impact_preview"]["approval_digest"]
            assert review["impact_preview"]["resulting_ebitda"] == "$5,393,858.17"
            assert review["impact_preview"]["pipeline_all_open_x"] == "2.30x"
            assert review["impact_preview"]["pipeline_net_new_x"] == "1.82x"

            # Toggle duplicate removal OFF -> exact -$535,736.15 EBITDA delta & digest changes
            prev_raw = client.post(
                f"/api/runs/{run_id}/preview",
                json={
                    "account_buckets": base_buckets,
                    "customer_aliases": base_aliases,
                    "policy": {**base_policy, "remove_duplicate_gl_expenses": "keep_raw_duplicates"},
                },
            )
            assert prev_raw.status_code == 200
            prev_raw_data = prev_raw.json()
            assert prev_raw_data["resulting_ebitda"] == "$4,858,122.02"
            assert prev_raw_data["approval_digest"] != base_digest

            # Remove customer merge -> Top-10 concentration drops from 52.20% to 49.22%
            prev_unmerged = client.post(
                f"/api/runs/{run_id}/preview",
                json={
                    "account_buckets": base_buckets,
                    "customer_aliases": {},
                    "policy": base_policy,
                },
            )
            assert prev_unmerged.status_code == 200
            assert prev_unmerged.json()["resulting_top10_pct"] == "49.22%"

            # Toggle paid-without-date DSO policy -> 58.16 days
            prev_dso = client.post(
                f"/api/runs/{run_id}/preview",
                json={
                    "account_buckets": base_buckets,
                    "customer_aliases": base_aliases,
                    "policy": {
                        **base_policy,
                        "dso_paid_without_paid_date_policy": "treat_paid_without_date_as_unpaid",
                    },
                },
            )
            assert prev_dso.status_code == 200
            assert prev_dso.json()["resulting_dso_days"] == "58.16 days"

            # Approve & Lock Mapping with VP choosing 2.30x pipeline coverage policy
            chosen_policy = {**base_policy, "pipeline_coverage_basis": "exclude_quarantined_only"}
            approve_resp = client.post(
                f"/api/runs/{run_id}/approve",
                json={
                    "approver": "VP of Account Quality",
                    "account_buckets": base_buckets,
                    "customer_aliases": base_aliases,
                    "policy": chosen_policy,
                },
            )
            assert approve_resp.status_code == 200
            app_body = approve_resp.json()
            assert app_body["approved"] is True
            assert app_body["state"] == "REPORTED"

            # 3. Step 3: Reconciled KPI Baseline & Lineage unlocked
            baseline = app_body["workspace"]["baseline"]
            assert baseline is not None
            kpi_by_id = {k["kpi_id"]: k for k in baseline["kpis"]}
            assert kpi_by_id["monthly_revenue"]["value_display"] == "$30,263,450.00"
            assert kpi_by_id["gross_margin_pct"]["value_display"] == "38.41%"
            assert kpi_by_id["ebitda"]["value_display"] == "$5,393,858.17"
            assert "17.82%" in kpi_by_id["ebitda"]["secondary_display"]
            assert kpi_by_id["dso"]["value_display"] == "57.34 days"
            assert kpi_by_id["top10_customer_concentration"]["value_display"] == "52.20%"
            assert kpi_by_id["pipeline_coverage"]["value_display"] == "2.30x"
            assert kpi_by_id["pipeline_coverage"]["alternate_value"] == "1.82x"
            assert len(baseline["monthly_series"]) == 12

            # GL-to-billing bridge (August 2026)
            bridge = baseline["gl_billing_bridge"]
            assert bridge["highlighted_period"] == "2026-08"
            assert bridge["gl_revenue_display"] == "$2,748,650.00"
            assert bridge["billing_revenue_display"] == "$2,562,250.00"
            assert bridge["gross_difference_display"] == "$186,400.00"
            assert bridge["unexplained_invoiced_residual_display"] == "$0.00"
            assert bridge["explained_manual_entries"][0]["entry_id"] == "JE-70443"

            # Lineage right-hand drawer query (KPI + GL-to-billing bridge)
            lin_resp = client.get(
                "/api/companies/northbeam/lineage?kpi_id=ebitda&period=2026-08"
            )
            assert lin_resp.status_code == 200
            lin_data = lin_resp.json()
            assert lin_data["ontology"]["concept_id"] == "pe.kpi.ebitda"
            assert "CREATE VIEW mv_ebitda" in lin_data["sql"]
            assert lin_data["summary"]["total_rows"] > 0

            bridge_lin = client.get(
                "/api/companies/northbeam/lineage?kpi_id=gl_billing_bridge&period=2026-08"
            )
            assert bridge_lin.status_code == 200
            assert any(r["source_record_id"] == "JE-70443" for r in bridge_lin.json()["rows"])

            # 4. Step 4: Grounded Operating Partner Memo & Markdown export
            memo = app_body["workspace"]["memo"]
            assert memo is not None
            assert any("2.30x" in b for b in memo["executive_bullets"])
            memo_md = client.get("/api/companies/northbeam/memo.md")
            assert memo_md.status_code == 200
            assert "text/markdown" in memo_md.headers["content-type"]
            assert "JE-70443" in memo_md.text
            assert "OPP-3185" in memo_md.text

            # 5. Newer run blocked -> last approved snapshot stays readable with stale notice!
            rev_resp = client.post("/api/companies/northbeam/runs/start")
            assert rev_resp.status_code == 200
            rev_ws = rev_resp.json()
            assert rev_ws["company"]["is_stale_or_blocked"] is True
            assert rev_ws["company"]["stale_notice"] is not None
            assert rev_ws["company"]["can_access_baseline"] is True
            assert rev_ws["baseline"]["kpis"][0]["value_display"] == "$30,263,450.00"

            # 6. Run Playbook on Acquisition #2 (Southridge Logistics)
            pb_resp = client.post("/api/playbook/acquisition-2")
            assert pb_resp.status_code == 200
            pb = pb_resp.json()
            assert pb["company_id"] == "southridge"
            assert pb["reused_forensic_concept_count"] == 9
            assert pb["reused_kpi_count"] == 6
            assert len(pb["new_approvals_required"]) == 3
            # Southridge baseline remains strictly locked until independently approved!
            assert client.get("/api/companies/southridge/baseline").status_code == 403

            # 7. AI Engineer Console telemetry reflects live runs, A2A tasks, spans, digests, and quarantine log
            tel_resp = client.get(f"/api/engineering/telemetry?run_id={run_id}")
            assert tel_resp.status_code == 200
            tel = tel_resp.json()
            assert tel["selected_run_id"] == run_id
            assert tel["state_machine"]["current_state"] == "REPORTED"
            assert len(tel["a2a_tasks"]) == 4
            assert tel["trace"] is not None and tel["trace"]["span_count"] > 0
            assert len(tel["mapping_versions"]) >= 1
            assert any(q["record_id"] == "OPP-3185" for q in tel["quarantine_log"])
    finally:
        runtime.lakehouse.close()
