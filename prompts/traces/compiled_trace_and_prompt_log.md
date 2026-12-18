# Compiled Trace & Prompt Log (Dec 11 – Dec 18, 2026)

> **Scope & Hygiene Note:** This document compiles the chronological prompting evolution, knowledge/skill methodology, and verified trace telemetry from both **Phase A (Pre-Databricks Local Research Lab)** and **Phase B (Clean-Room Databricks Production Build)**. All private infrastructure hostnames, tailnet domains, credentials, and personal local filesystem paths are omitted. The Databricks product codebase (`src/`, `ontology/`, `frontend/`, `databricks.yml`) remains 100% Databricks-native with zero external lab runtime dependencies.

---

## Summary Ledger

| Metric | Phase A · Local Research Lab (Dec 11–16) | Phase B · Databricks Production Build (Dec 18) |
|---|---|---|
| **Knowledge & Skill Authority** | Cognee knowledge graph + 17 SEP-2640 skills + Temporal human-approved promotion gate | Sanitized `ontology/pe_forensic_ontology.yaml` (35 concepts, zero company evidence) + SHA-256 `ApprovedMapping vN` |
| **Tracing & Eval Platform** | Comet Opik (9 workstation eval experiments, 32 project traces) | MLflow-compatible JSON tracing (`19` spans per full run) + live `/engineer` Console |
| **Prompting Pattern** | Exploratory `v1` prompts → structured fact-sheet & fail-closed fallbacks | Strict Pydantic `v2` concept-referenced proposals (`prompts/runtime/`) + **zero-LLM Reconciler** |
| **Verification Evidence** | LangGraph vs. Python FSM parity (`0` cell diffs) + 12-fault simulation harness | 29/29 automated `pytest` checks + `$0.01` & offsetting `+$100/-$100` failed-control replays |

---

## Part 1 · Pre-Databricks Research Lab Prompts, Skills & Comet Opik Traces (Dec 11–16, 2026)

### 1.1 Governance & Behavioral Compliance Evals (Dec 11–13)
Before building private-equity reconciliation code, the lab established a governed skill-and-memory loop:
- **Skill Lifecycle Pattern:** 17 production procedural skills served read-only via SEP-2640 (`/mcp/skills`), evolved strictly through a Temporal `staging → human approval → live promotion` workflow with deterministic archive rollback (autonomous agents prohibited from self-approving).
- **Eval Prompt Suite (`workstation-eval-v1` & `v2`):** 9 Comet Opik evaluation experiments testing memory-first retrieval and skill adherence.
- **Verified Outcome:** **7/7 (100%) PASS** on behavioral compliance with skill-tagged trace spans.
- **Architectural Transfer:** Directly informed Slate Grey Capital's `AWAITING_APPROVAL → APPROVED` human control gate (`ApprovedMapping vN`).

### 1.2 Architecture Bake-Off & Live Simulation Traces (Dec 14)

| Chronology | Trace / Experiment Key | Prompt / Control Under Test | Verified Telemetry & Finding |
|---|---|---|---|
| **Dec 14 · AM** | `northbeam.session.bootstrap` | 3-Track Exploration Contract (Track A LangGraph vs. Track B zero-framework Python FSM vs. deterministic DuckDB core) | Established shared golden KPI target (`$30,263,450.00` Revenue, `$5,393,858.17` EBITDA) across both orchestration tracks. |
| **Dec 14 · AM** | `northbeam.fsm.phase1_verification` | Deterministic SQL/Python acceptance run across all 8 planted Northbeam data defects | `8/8` anomalies caught deterministically; established zero-LLM arithmetic baseline. |
| **Dec 14 · AM** | `northbeam.bakeoff.fsm` vs. `northbeam.bakeoff.langgraph` | Empirical parity bake-off between typed Python state machine and LangGraph `StateGraph` + `interrupt()` | **`cell_diffs_vs_fsm = 0`** across every KPI and reconciliation cell. Proved explicit typed state machine delivers identical accuracy with lower complexity and full audit determinism. |
| **Dec 14 · PM** | `sim_beacon_analytics`, `sim_redwood_analytics`, `sim_meridian_logistics`, `sim_crestview_cloud`, `sim_apex_systems` (20+ traces) | 12-Fault synthetic portfolio stress suite scoring `hallucinated_number_count`, `injection_blocked`, `verification_pass`, and live LLM token counts | Exposed `v1` freeform prompt drift and timeout edge cases. Hardened executive memo prompt to compact verified fact sheet + fail-closed deterministic fallback; graded upstream halts cleanly as `caught_escalated`. |

### 1.3 Multi-Industry Control-Plane Exploration (Dec 16)

| Chronology | Trace Key | Prompt / Agent Pattern Explored | Verified Telemetry & Finding |
|---|---|---|---|
| **Dec 16 · PM** | `slategrey.agent7.naics_research.621111` | HITL industry-research prompt loop (`17.6s`) | Validated how firm-wide ontologies can extend into sector benchmarks without polluting company-isolated financial ledgers. |
| **Dec 16 · PM** | `slategrey.specialist_collab.naics_48_49` | Multi-round Specialist ↔ Critic self-improvement loop (`100.7s`) | Demonstrated multi-agent critic iteration; simultaneously confirmed that *post-close QoE financial certification* should remain tightly bounded (4 crisp roles, max-2 repair circuit breaker) rather than open-ended agent debate. |

---

## Part 2 · Prompt Evolution (`v1` → `v2`) & Build Prompt Lineage (Dec 18, 2026)

### 2.1 Why Mapper Prompt `v1` Was Retired
Full diff: [`../build/mapper_prompt_v1_vs_v2.md`](../build/mapper_prompt_v1_vs_v2.md)

- **`v1` (Retired):** Asked the LLM to classify GL accounts, deduplicate expenses, compute TTM EBITDA, and propose an August adjusting entry in freeform Markdown. Failed via floating-point/token summation drift, missed date-masked duplicates (`JE-70612`, `JE-70613`), risked false amount-only matching on `INV-10701` (`$186,400.00`), and exposed raw CRM prompt-injection text (`OPP-3185`).
- **`v2` (Production):** Enforces **"Models propose; deterministic code validates and calculates."** Untrusted free text is quarantined *before* any model call; the mapper returns strict Pydantic `MapperProposal` JSON citing ontology `concept_id`s and pauses at `TASK_STATE_INPUT_REQUIRED`.

### 2.2 Production Build & Runtime Prompt Inventory

| Layer | Prompt Artifact | Role / Responsibility | Enforced Boundary |
|---|---|---|---|
| **Build 01** | [`../build/01_foundation_lakehouse_ontology.md`](../build/01_foundation_lakehouse_ontology.md) | Free Edition probe, ontology, vertical slice, UC Metric Views | Zero company evidence in `pe_forensic_ontology.yaml` |
| **Build 02** | [`../build/02_protocols_orchestration_deploy.md`](../build/02_protocols_orchestration_deploy.md) | Stateless MCP (`2026-07-28`), A2A `1.0.0`, Unity Gateway, DAB | Zero MCP sessions; explicit `(run_id, mapping_version)` |
| **Build 03** | [`../build/03_editorial_vp_app_ui.md`](../build/03_editorial_vp_app_ui.md) | Calm 4-step VP UI + live EBITDA impact preview + lineage drawer | Steps 3 & 4 HTTP `403` until human sign-off |
| **Build 04** | [`../build/04_verification_reuse_deck_ship.md`](../build/04_verification_reuse_deck_ship.md) | Failed-control replays, Acquisition #2 reuse, decks & ship | Caught & fixed offsetting-zero tie-out blind spot |
| **Runtime 1** | [`../runtime/profiler_v1.md`](../runtime/profiler_v1.md) | `ProfilerAgent` (`/a2a/profiler`) | Pre-LLM `PromptInjectionQuarantine` + ontology tagging |
| **Runtime 2** | [`../runtime/mapper_v2.md`](../runtime/mapper_v2.md) | `SchemaMapperAgent` (`/a2a/mapper`) | Pydantic `MapperProposal` JSON; zero arithmetic |
| **Runtime 3** | [`../runtime/reconciler_deterministic_v1.md`](../runtime/reconciler_deterministic_v1.md) | `ReconcilerAgent` (`/a2a/reconciler`) | **0 LLM calls**; Python `Decimal(18,2)` + SHA-256 digest verification |
| **Runtime 4** | [`../runtime/verifier_reporter_v1.md`](../runtime/verifier_reporter_v1.md) | `VerifierReporterAgent` (`/a2a/verifier_reporter`) | 6-check deterministic gate before Gold-table-only memo |

---

## Part 3 · Compiled Databricks-Native Execution Traces (Verified JSON Spans)

Both portfolio companies execute the exact same 19-span A2A + MCP + Guardrail + HITL lifecycle, exported as MLflow-compatible JSON traces and visualized live inside `/engineer`.

### 3.1 Acquisition #1 — Northbeam Services (`outputs/northbeam/trace_latest.json`)
- **Trace ID:** `tr-1a185b9a0514412e` · **Spans:** `19` · **Total Span Time:** `139.44 ms` · **Status:** `19/19 OK`

| # | Span Type | Span Name | Duration | Stage / Governance Meaning |
|---:|---|---|---:|---|
| 01 | `GUARDRAIL` | `forensic.injection_quarantine` | `0.004 ms` | Deterministic pre-LLM screening isolates `OPP-3185` (`$2.40M`) before any model sees CRM notes |
| 02 | `MCP` | `mcp.tool_call` | `8.237 ms` | Stateless `profile_sources` + Bronze ingestion (`616` GL, `412` Billing, `48` CRM) |
| 03 | `A2A` | `a2a.send_message` | `8.534 ms` | `POST /a2a/profiler` (`SendMessage`) |
| 04 | `A2A` | `a2a.get_task` | `0.797 ms` | `POST /a2a/profiler` (`GetTask` → `TASK_STATE_COMPLETED`) |
| 05 | `MCP` | `mcp.tool_call` | `2.404 ms` | Stateless `propose_mapping_context` (sanitized account names + customer stems only) |
| 06 | `LLM` | `model.propose` | `0.150 ms` | `UnityGatewayModelAdapter.propose("mapper")` → Pydantic `MapperProposal` (`v2`) |
| 07 | `A2A` | `a2a.send_message` | `5.646 ms` | `POST /a2a/mapper` (`SendMessage` → `TASK_STATE_INPUT_REQUIRED`) |
| 08 | `A2A` | `a2a.get_task` | `0.741 ms` | `POST /a2a/mapper` (`GetTask` confirming pause state) |
| 09 | `HITL` | `hitl.pause` | `0.002 ms` | Orchestrator halts at `AWAITING_APPROVAL`; Steps 3 & 4 locked (`HTTP 403`) |
| 10 | `HITL` | `hitl.resume` | `0.002 ms` | VP sign-off binds `ApprovedMapping v1` to `SHA-256(data_manifest, mapping, rules, policy)` |
| 11 | `MCP` | `mcp.tool_call` | `53.577 ms` | Stateless `compute_kpis` — **0 LLM calls**, `Decimal(18,2)` math, `2,419` lineage rows |
| 12 | `A2A` | `a2a.send_message` | `53.885 ms` | `POST /a2a/reconciler` (`mode = deterministic_only_no_llm`) |
| 13 | `A2A` | `a2a.get_task` | `0.774 ms` | `POST /a2a/reconciler` (`GetTask` → `TASK_STATE_COMPLETED`) |
| 14 | `MCP` | `mcp.tool_call` | `0.613 ms` | Stateless `verify_run` (6 deterministic checks incl. 1-for-1 `(invoice_id, period, amount)` tie-out) |
| 15 | `MCP` | `mcp.tool_call` | `0.754 ms` | Stateless `get_metric` (governed Gold summary retrieval) |
| 16 | `MCP` | `mcp.tool_call` | `0.061 ms` | Stateless `get_lineage` (citation provenance check) |
| 17 | `LLM` | `model.propose` | `0.042 ms` | `UnityGatewayModelAdapter.propose("verifier_reporter")` → Gold-table-only memo |
| 18 | `A2A` | `a2a.send_message` | `2.525 ms` | `POST /a2a/verifier_reporter` (`SendMessage` → `REPORTED`) |
| 19 | `A2A` | `a2a.get_task` | `0.693 ms` | `POST /a2a/verifier_reporter` (`GetTask` → `TASK_STATE_COMPLETED`) |

### 3.2 Acquisition #2 — Southridge Logistics (`outputs/southridge/trace_latest.json`)
- **Trace ID:** `tr-9d8caeefa9c64ccd` · **Spans:** `19` · **Total Span Time:** `25.72 ms` · **Status:** `19/19 OK`
- Identical 19-span governance structure executed with **zero code or rule changes**: quarantined `SR-OPP-104` (`$1.50M`) at Span 01 (`0.002 ms`), paused for independent Southridge VP approval at Span 09, reconciled `75` lineage rows with `0` LLM calls at Span 11 (`6.382 ms`), and passed all 6 verification checks at Span 14 (`0.421 ms`).

### 3.3 Failed-Control Replay Receipts (`outputs/verification.md`)
- **Replay A (`+$0.01` isolated invoice mutation):** Digest mismatch detected deterministically → `verify_run` FAILED → publication blocked → last approved snapshot preserved with stale notice → resumes cleanly only after correction + re-approval.
- **Replay B (`+$100.00 / -$100.00` offsetting same-month errors netting to `$0.00`):** Caught a real blind spot during verification testing where net residual cancelled to `$0.00`; hardened `verify_run` to enforce `matched_invoiced_total == billing_revenue == gl_revenue - explained_manual_total`, ensuring net-zero offsetting errors always trigger `VERIFICATION_FAILED`.
