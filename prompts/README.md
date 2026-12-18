# Prompts & Compiled Trace Catalog

This directory consolidates every prompt, prompt evolution diff, coding-agent session summary, and compiled execution trace used across both the pre-Databricks research lab phase and the clean Databricks-native production build.

## Directory Index

| Category | File | Purpose |
|---|---|---|
| **Compiled Trace & Prompt Log** | [`traces/compiled_trace_and_prompt_log.md`](traces/compiled_trace_and_prompt_log.md) | Chronological compilation linking lab-phase prompting, skills, Comet Opik evals/traces, runtime agent prompts, and live MLflow/JSON 19-span execution traces (`Northbeam` & `Southridge`). |
| **Runtime Agent Prompts (v1 / v2)** | [`runtime/profiler_v1.md`](runtime/profiler_v1.md) | ProfilerAgent (`/a2a/profiler`) — source profiling & pre-LLM quarantine boundary. |
| | [`runtime/mapper_v2.md`](runtime/mapper_v2.md) | SchemaMapperAgent (`/a2a/mapper`) — concept-referenced Pydantic `MapperProposal` (`v2`). |
| | [`runtime/reconciler_deterministic_v1.md`](runtime/reconciler_deterministic_v1.md) | ReconcilerAgent (`/a2a/reconciler`) — **zero-LLM** deterministic `Decimal(18,2)` calculation spec. |
| | [`runtime/verifier_reporter_v1.md`](runtime/verifier_reporter_v1.md) | VerifierReporterAgent (`/a2a/verifier_reporter`) — 6-check verification gate + Gold-table-only memo prompt. |
| **Prompt Evolution & Engineering Logs** | [`build/mapper_prompt_v1_vs_v2.md`](build/mapper_prompt_v1_vs_v2.md) | Concrete `v1` (drifted LLM arithmetic) → `v2` (structured concept-referenced JSON) failure-mode diff. |
| | [`build/coding_agent_session_summary.md`](build/coding_agent_session_summary.md) | Sanitized session log of human engineering interventions across Build Prompts 01–04. |
| **Build Prompts (Chronological)** | [`build/01_foundation_lakehouse_ontology.md`](build/01_foundation_lakehouse_ontology.md) | Step 0 Free Edition probe, sanitized PE ontology, vertical slice, lakehouse & semantic views. |
| | [`build/02_protocols_orchestration_deploy.md`](build/02_protocols_orchestration_deploy.md) | Stateless MCP (`2026-07-28`), A2A `1.0.0` role servers, Unity AI Gateway adapter, tracing & DAB deploy. |
| | [`build/03_editorial_vp_app_ui.md`](build/03_editorial_vp_app_ui.md) | Calm 4-step Executive VP Databricks App UI (`/`) + live EBITDA impact preview + lineage drawer. |
| | [`build/04_verification_reuse_deck_ship.md`](build/04_verification_reuse_deck_ship.md) | Failed-control replays (`$0.01` & offsetting net-zero), Acquisition #2 reuse, decks & release checks. |
| **Legacy / Baseline Prompt Templates** | [`profiler.md`](profiler.md), [`schema_mapper.md`](schema_mapper.md), [`reconciler.md`](reconciler.md), [`verifier.md`](verifier.md) | Initial compact role prompt specifications retained for diff traceability. |

## Related Documents

- **Engineering Lab Notebook:** [`../docs/engineering_lab_notebook.pdf`](../docs/engineering_lab_notebook.pdf) ([Markdown](../docs/engineering_lab_notebook.md) · [HTML](../docs/engineering_lab_notebook.html))
- **Raw Exported Execution Traces:** [`../outputs/northbeam/trace_latest.json`](../outputs/northbeam/trace_latest.json) · [`../outputs/southridge/trace_latest.json`](../outputs/southridge/trace_latest.json)
- **Verification & Failed-Control Report:** [`../outputs/verification.md`](../outputs/verification.md)
