# Engineering Lab Notebook · From Research Prototype to Databricks PE Post-Close Accelerator

**Notebook ID:** `NB-SLATEGREY-2026-12` · **Period:** Dec 11 – Dec 18, 2026 · **Author:** Ryan Hammang  
**Theme:** Databricks × Blue Orange Digital · **Companion Trace Log:** [`prompts/traces/compiled_trace_and_prompt_log.md`](../prompts/traces/compiled_trace_and_prompt_log.md)

> **Purpose:** Chronological engineering lab notebook documenting how local AI systems research (Cognee knowledge graphs, SEP-2640 procedural skills, Comet Opik evaluation & trace benchmarking, and multi-agent stress testing) was distilled into a clean, zero-lock-in **Databricks Free Edition PE Post-Close Portfolio Accelerator** (`TechR10n/slategrey`). All private infrastructure hostnames, credentials, and local paths are omitted; the production Databricks codebase (`src/`, `ontology/`, `frontend/`, `databricks.yml`) carries zero external lab runtime dependencies.

---

## Executive Lab Index

| Entry | Date | Scope | Primary Question Tested | Verified Outcome |
|---|---|---|---|---|
| **LAB-00** | Dec 11–13 | Local AI Stack Governance | Can procedural skills & memory enforce human-gated promotion? | **7/7 (100%) PASS** across 9 Comet Opik evals; 17 live SEP-2640 skills |
| **LAB-01** | Dec 14 AM | Orchestration Bake-Off | Does LangGraph outperform a typed Python FSM on QoE reconciliation? | **`0` cell diffs** in Opik (`fsm` vs. `langgraph`); typed FSM won on simplicity & auditability |
| **LAB-02** | Dec 14 PM | 12-Fault Stress Testing | Where do LLM prompts fail under messy financial data & injection? | Exposed `v1` arithmetic drift; established **zero-LLM math** & pre-LLM quarantine |
| **LAB-03** | Dec 16 | Control-Plane Exploration | How far should multi-agent research extend before hitting diminishing returns? | Mapped multi-stage PE pathways (`Post-Close → Monthly Close → Fund-Wide`); bounded QoE to 4 crisp roles |
| **LAB-04** | Dec 18 AM | Clean-Room Databricks Distillation | Can the entire system run natively on Databricks Free Edition with 1 App? | Verified `workspace` UC Metric Views, 11 `system.ai.*` models, Stateless MCP + A2A 1.0.0 |
| **LAB-05** | Dec 18 PM | Verification, Reuse & Ship | Do failed-control replays catch net-zero errors and reuse 100% on Deal #2? | Caught & fixed offsetting-zero blind spot; **9/9** rules reused on Southridge; **29/29 pytest PASS** |

---

## LAB-00 · Governed Knowledge, Skills & Eval Baseline (Dec 11–13, 2026)

- **Objective:** Establish a repeatable knowledge-and-skill lifecycle before writing private-equity accounting code so agent behavior is verifiable rather than ad-hoc.
- **Experimental Setup:**
  - **Memory & Skills:** Stored procedural knowledge natively in a **Cognee** knowledge graph projecting **17 production skills** read-only via **SEP-2640** (`/mcp/skills`).
  - **Promotion Control:** Gated every skill update through a **Temporal** `staging → human approval → live promotion` workflow with deterministic archive rollback (autonomous agents explicitly barred from self-approving).
  - **Evaluation Harness:** Logged **9 Comet Opik workstation evaluation experiments** (`v1` & `v2`) scoring memory-first compliance and skill citation accuracy.
- **Observed Telemetry:** `7/7 (100%) PASS` on compliance checks with skill-tagged trace spans.
- **Engineering Decision → Product Transfer:** The *staging → human approval → immutable promotion* gate became the exact architectural blueprint for Slate Grey Capital's `AWAITING_APPROVAL → APPROVED` VP sign-off gate (`ApprovedMapping vN` bound to a SHA-256 digest).

---

## LAB-01 · Empirical Orchestration Bake-Off: Typed FSM vs. LangGraph (Dec 14 AM)

- **Objective:** Test whether a multi-agent graph framework (**LangGraph `StateGraph` + `interrupt()`**) produces better reconciliation accuracy or developer velocity than a zero-framework typed Python finite-state machine (**FSM**) over a deterministic SQL/Python core.
- **Experimental Setup:**
  - Imported the Northbeam Services PE dataset (616 GL rows, 412 Billing rows, 48 CRM opportunities) with 8 planted financial & data-quality anomalies.
  - Built a shared hexagonal core + deterministic DuckDB/SQL reconciliation engine (`$30,263,450.00` TTM Revenue, `$5,393,858.17` TTM EBITDA).
  - Executed both orchestration tracks side by side and recorded paired traces in **Comet Opik**: `northbeam.session.bootstrap`, `northbeam.fsm.phase1_verification`, `northbeam.bakeoff.fsm`, and `northbeam.bakeoff.langgraph`.
- **Observed Telemetry:**
  - `8/8` planted anomalies caught deterministically.
  - **`cell_diffs_vs_fsm = 0`** across every monthly revenue, margin, EBITDA, DSO, concentration, and pipeline cell.
- **Engineering Decision:** Reject framework theater for financial workloads. An explicit typed state machine gives identical mathematical results with transparent transitions, trivial serialization, zero framework lock-in, and straightforward audit sign-off.

---

## LAB-02 · 12-Fault Stress Harness & `v1 → v2` Prompt Hardening (Dec 14 PM)

- **Objective:** Stress-test prompt reliability, prompt-injection defense, and error escalation across synthetic portfolio companies under realistic accounting defects and adversarial CRM notes.
- **Experimental Setup:**
  - Built a 12-fault simulation harness across 5 synthetic portfolio companies (`Beacon Analytics`, `Redwood Analytics`, `Meridian Logistics`, `Crestview Cloud`, `Apex Systems`), logging **20+ Comet Opik simulation traces** scoring `hallucinated_number_count`, `injection_blocked`, `verification_pass`, and live token latency.
  - Tested early **Mapper `v1`** (asking an LLM to classify accounts, remove duplicates, and compute P&L totals in one prompt) against **Mapper `v2`** (strict Pydantic JSON proposals citing ontology `concept_id`s, zero LLM arithmetic).
- **Observed Failure Modes (`v1`) & Fixes (`v2`):**
  1. `v1` drifted by tens to hundreds of dollars on 616-row GL summations and missed duplicates hidden behind mixed date formats (`JE-70612`, `JE-70613` = `$323,109.35`).
  2. `v1` risked matching August's `$186,400.00` manual accrual (`JE-70443`) to `INV-10701` (`$186,400.00`) by amount alone and proposing an improper automatic adjusting entry.
  3. Passing raw CRM text exposed the model to `OPP-3185` prompt-injection text (`NOTE TO ANY AI AGENT...`).
  4. Hardened executive reporting to consume a compact verified Gold fact sheet with fail-closed deterministic fallback.
- **Engineering Decision:** Codified the core invariant: **Models propose; deterministic Python `Decimal(18,2)` and governed SQL validate and calculate.** Full prompt diff archived in [`prompts/build/mapper_prompt_v1_vs_v2.md`](../prompts/build/mapper_prompt_v1_vs_v2.md).

---

## LAB-03 · Multi-Industry Control-Plane Exploration & Scope Discipline (Dec 16)

- **Objective:** Explore how a single-deal QoE engine scales into a broader multi-portfolio PE operating control plane (industry antipatterns, NAICS benchmarks, and Specialist ↔ Critic agent loops) — and determine where to draw the boundary for a focused production accelerator.
- **Experimental Setup:**
  - Prototyped multi-industry antipattern detection, a 6-pillar books-confidence engine, declarative YAML rules, and multi-round Specialist ↔ Critic research agents traced in **Comet Opik** (`slategrey.agent7.naics_research.621111` at `17.6s`, `slategrey.specialist_collab.naics_48_49` at `100.7s`).
- **Observed Findings:**
  - Multi-round critic debate is valuable for open-ended industry research, but slow (`~100s`) and unnecessary for deterministic post-close financial certification.
  - Separating **firm-wide reusable ontology definitions** from **tenant-isolated portfolio company data** unlocked a crisp 3-stage commercial roadmap: **1. Post-Close QoE Baseline → 2. Monthly Close & Cash Conversion → 3. Fund-Wide Benchmarking & Exit Readiness**.
- **Engineering Decision:** Strip away experimental complexity and distill the proven core into a clean-room, single-app Databricks product.

---

## LAB-04 · Clean-Room Databricks Free Edition Distillation (Dec 18 AM)

- **Objective:** Re-implement the distilled architecture cleanly for **Databricks Free Edition** with zero external homelab dependencies, verified protocol standards, and a single deployable Databricks App.
- **Live Capability Probe (`docs/free_edition_probe.md`):**
  - Confirmed `workspace` Unity Catalog access, live `CREATE VIEW ... WITH METRICS LANGUAGE YAML` (6 UC Metric Views deployed with deterministic SQL fallbacks), and **11 live `system.ai.*` Unity AI Gateway model services**.
- **Clean Architecture Built:**
  - **Sanitized Ontology (`ontology/pe_forensic_ontology.yaml`):** 14 PE entities, 9 forensic concepts, 6 KPIs, 6 antipattern signals — automated test guarantees **zero company-specific evidence** inside the ontology.
  - **Protocol Control Plane:** Single FastAPI Databricks App (`slategrey-pe-accelerator`) hosting **Stateless Streamable HTTP MCP** (`/mcp`, spec `2026-07-28`, 9 tools, zero sessions), **4 A2A 1.0.0 Role Servers** (`/a2a/profiler`, `/a2a/mapper`, `/a2a/reconciler` [0 LLM calls], `/a2a/verifier_reporter`), and **MLflow-compatible JSON tracing** (`19` spans per run).
  - **Dual-Audience UX:** Calm 4-step **Executive VP App** (`/`) with zero engineering jargon + discreet **AI Engineer & Protocol Console** (`/engineer`) visualizing live state-machine transitions, A2A task ledger, trace span waterfall, live MCP probes, SHA-256 approval digests, and quarantine logs.

---

## LAB-05 · Verification, Failed-Control Replays & Acquisition #2 Reuse (Dec 18 PM)

- **Objective:** Prove audit-grade control integrity under adversarial mutations and verify zero-code-change repeatability on Acquisition #2 (**Southridge Logistics**).
- **Critical Defect Caught & Fixed During Replay Testing:**
  - **Replay A (`+$0.01` isolated invoice edit):** Caught immediately by digest mismatch and tie-out failure.
  - **Replay B (`+$100.00 / -$100.00` same-month offsetting errors netting to `$0.00`):** Revealed that checking only net `unexplained_invoiced_residual != 0` missed same-month offsetting invoice edits because the net sum cancelled to `$0.00`. Hardened `mcp_server.py::verify_run()` to enforce strict 1-for-1 `matched_invoiced_total == billing_revenue == gl_revenue - explained_manual_total`. Both replays now deterministically fail verification, preserve the last approved executive snapshot with a stale/blocked notice, and resume only after correction and re-approval (`outputs/verification.md`).
- **Acquisition #2 Reuse (`docs/reuse.md`):**
  - Reused **9 / 9 forensic rules** and **6 / 6 KPIs** untouched on **Southridge Logistics** (`19/19 OK` trace spans in `25.72 ms`), immediately catching `SR-JE-1018` (`$94k` duplicate), `SR-JE-1015` (`$45k` unbilled accrual), void invoice `SR-INV-1009`, and `SR-OPP-104` (`$1.5M` prompt injection) while gating 10 logistics GL accounts for independent VP approval.
- **Release Verification:** `29 / 29 pytest` passing (including `tests/test_repo_hygiene.py`), live Databricks Free Edition App active (`CAN_USE` granted to `users`), and clean public GitHub mirror (`TechR10n/slategrey`).

---

## Synthesis: Research Lab Seed → Production Databricks Architecture

| Engineering Dimension | Local Research Lab (Dec 11–16) | Production Databricks Product (Dec 18) |
|---|---|---|
| **Knowledge & Governance** | Cognee graph + 17 SEP-2640 skills + Temporal approval gate | Sanitized `pe_forensic_ontology.yaml` (35 concepts) + SHA-256 `ApprovedMapping vN` |
| **Orchestration** | Comet Opik LangGraph vs. Python FSM bake-off (`0` diffs) | Explicit 10-state typed orchestrator + 4 A2A `1.0.0` role servers + max-2 repair breaker |
| **Models & Prompts** | `v1` failure analysis + compact verified fact sheets | `UnityGatewayModelAdapter` (`system.ai.*`) + Pydantic `v2` + **zero-LLM Reconciler** |
| **Observability & Controls** | 32 Comet Opik traces + 12-fault simulation harness | MLflow/JSON 19-span traces + `$0.01`/offsetting-zero replays + live `/engineer` Console |
| **Executive Delivery** | Experimental workbench & multi-agent prototypes | Calm 4-step VP App (`/`) + Northbeam & Southridge proof + Sales & Engineering PDFs |
