# Sanitized Coding-Agent Session Summary (Antigravity / AGY)

This document summarizes the interactive coding-agent build sessions used to construct `slategrey` across Prompts 1–4. All internal hostnames, private tokens, and local filesystem paths have been omitted for public repository hygiene.

---

## Session 1 · Foundation, Ontology, Vertical Slice & Live Free Edition Probe
- **Harness:** Antigravity (`agy` CLI)
- **What the Agent Accelerated:**
  - Scaffolded `pyproject.toml`, deterministic Python `Decimal` utilities, `ontology/pe_forensic_ontology.yaml` (14 entities, 9 forensic concepts, 6 KPIs, 6 antipatterns), strict August 2026 GL-to-billing vertical slice, SQLite/Databricks lakehouse catalog, 6 UC Metric View specs + SQL fallback views, and both Northbeam and Southridge test suites.
  - Built and executed `slategrey probe` against live Databricks Free Edition, confirming `workspace` catalog access, live `CREATE VIEW ... WITH METRICS LANGUAGE YAML` support, and 11 live `system.ai.*` Unity AI Gateway model services (`system.ai.llama-4-maverick`, `system.ai.meta-llama-3-3-70b-instruct`, etc.).
- **Human Engineering Interventions:**
  - Enforced the ontology governance split (automated test rejecting any company evidence token like `JE-70443` or `OPP-3185` inside `pe_forensic_ontology.yaml`).
  - Locked down the exact accounting posture: no automatic adjusting entry for `JE-70443`, strict `(invoice_id, period, amount)` multiset matching to prevent false matches against `INV-10701` (`$186,400.00`).

## Session 2 · Stateless MCP, A2A 1.0.0 Role Servers, Unity Gateway & Databricks Bundle
- **Harness:** Antigravity (`agy` CLI)
- **What the Agent Accelerated:**
  - Implemented Stateless Streamable HTTP MCP (`/mcp`, spec `2026-07-28`, zero sessions), 4 A2A 1.0.0 role servers (`/a2a/<role>` + Pydantic-validated `AgentCard`s), `UnityGatewayModelAdapter` (`propose()` with Pydantic validation + offline deterministic fallback), explicit 10-state orchestrator with `REPAIR` loop and max-2 circuit breaker, MLflow-compatible JSON tracing, and parameterized `databricks.yml` + `app.yaml` + GitHub Actions CI.
- **Human Engineering Interventions:**
  - Fixed GitHub Actions syntax by gating Databricks deploy via a `check_secrets` step output rather than an invalid job-level `secrets.*` expression.
  - Added automated public-mirror hygiene tests (`tests/test_repo_hygiene.py`) to block accidental leakage of private URLs, workspace hosts, or credentials.

## Session 3 · Editorial 4-Step VP Databricks App UI
- **Harness:** Antigravity (`agy` CLI)
- **What the Agent Accelerated:**
  - Built `src/slategrey/server/ui_api.py` (thin-UI REST endpoints calling `A2APortfolioOrchestrator` and deterministic `Decimal` preview/baseline/lineage/playbook helpers) and the bespoke editorial React 19 + TypeScript frontend (`frontend/`), compiled into `src/slategrey/server/static/` (`81.9 kB` gzipped JS) on the single Databricks App.
  - Resolved a circular import between `orchestrator.py` and `app.py` cleanly via `TYPE_CHECKING`, and ensured sync FastAPI worker threads invoke in-process A2A/MCP routes cleanly under `uvicorn`.
- **Human Engineering Interventions:**
  - Verified that `verifier_reporter` respects the VP's actually chosen `pipeline_coverage_basis` (`2.30x` vs `1.82x`) rather than hardcoding one variant in the Operating Partner memo.
  - Added `SLATEGREY_OUTPUTS_ROOT=/tmp/slategrey_outputs` to `app.yaml` so interactive approvals in Databricks Apps never fail on read-only workspace mounts.

## Session 4 · Verification, Failed-Control Replays, Deck & Ship
- **Harness:** Antigravity (`agy` CLI)
- **What the Agent Accelerated:**
  - Authored `tests/test_verification_and_controls.py` testing ontology concept coverage, complete row-level lineage reconciliation, prompt-injection isolation via a spy adapter, idempotency, and isolated failed-control replays (`$0.01` drift + offsetting `+$100 / -$100` net-zero errors).
  - Generated `outputs/verification.md`, `outputs/southridge/*`, `docs/reuse.md`, versioned `prompts/runtime/` and `prompts/build/`, updated `README.md`, and created the 6-slide executive sales deck (`docs/sales_deck.*`) and 8-slide engineering architecture deck (`docs/engineering_deck.*`).
- **Critical Defect Caught During Failed-Control Replay:**
  - Running the offsetting `+$100 / -$100` replay revealed that `mcp_server.py::verify_run` originally checked only `unexplained_invoiced_residual != 0`, which cancels to `$0.00` under offsetting same-month errors even though `matched_invoiced_total` drops below `billing_revenue`. Hardened `verify_run` to enforce strict 1-for-1 `matched_invoiced_total == billing_revenue == gl_revenue - explained_manual_total`, ensuring offsetting invoice errors always fail verification and block publication.
