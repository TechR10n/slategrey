# Build Prompt 02 · Protocols (Stateless MCP + A2A 1.0.0), Unity Gateway, Tracing & Databricks Bundle

## Build Goal
Layer clean protocol boundaries and Databricks Free Edition deployment onto the deterministic core:
1. **Stateless Streamable HTTP MCP (`/mcp`, spec `2026-07-28`, sessions disabled):** Expose 9 governed tools (`ontology_lookup`, `list_ontology_concepts`, `profile_sources`, `get_quality_findings`, `propose_mapping_context`, `compute_kpis`, `get_metric`, `get_lineage`, `verify_run`) with explicit `run_id` and `mapping_version` parameters and zero server-held session state.
2. **A2A 1.0.0 Role Servers (`/a2a/<role>` + `/.well-known/agent-card.json`):** Four role agents (`profiler`, `mapper`, `reconciler`, `verifier_reporter`) supporting `SendMessage` and `GetTask`, persisted to `a2a_tasks` and mirrored into `agent_state`.
3. **Unity Gateway Model Adapter (`src/slategrey/agents/gateway.py`):** Single `propose(role, concept_context, payload)` interface targeting `<workspace>/ai-gateway/mlflow/v1/responses` (fallback `chat/completions`) using `system.ai.<model>` with Pydantic validation and offline deterministic fallback. Reconciler uses zero LLM calls.
4. **Explicit Orchestrator State Machine:** `INGESTED -> PROFILED -> MAPPING_PROPOSED -> AWAITING_APPROVAL (TASK_STATE_INPUT_REQUIRED) -> APPROVED -> RECONCILED -> VERIFIED -> REPORTED`, plus `REPAIR` loop (max 2 retries) and `FAILED` circuit breaker. Enforce SHA-256 approval digest binding over `(data_manifest, mapping, rules, policy)`.
5. **MLflow Tracing & Databricks Asset Bundle:** Export one structured JSON trace per run (`outputs/<company>/traces/`), parameterize `databricks.yml` (`free` default + `prod` targets) + `app.yaml` + GitHub Actions CI/CD workflow with zero hardcoded secrets or workspace hosts.
