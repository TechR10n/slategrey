---
marp: true
theme: default
paginate: true
backgroundColor: "#f8f6f1"
color: "#17191c"
style: |
  section {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    padding: 40px 52px;
    font-size: 19px;
    line-height: 1.44;
  }
  h1, h2, h3 {
    font-family: 'Newsreader', Georgia, serif;
    color: #1e2d3b;
    font-weight: 500;
  }
  h1 { font-size: 38px; border-bottom: 2px solid #1e2d3b; padding-bottom: 10px; }
  h2 { font-size: 29px; border-bottom: 1px solid #bdb5a7; padding-bottom: 8px; }
  strong { color: #1e2d3b; }
  code { background: #f1ede5; padding: 2px 6px; font-size: 15px; color: #1e2d3b; }
  table { font-size: 15.5px; width: 100%; border-collapse: collapse; }
  th { background: #f1ede5; color: #1e2d3b; text-align: left; border-bottom: 2px solid #1e2d3b; }
  td, th { padding: 7px 10px; border-bottom: 1px solid #ddd7cc; }
---

# Databricks PE Post-Close Portfolio Accelerator — Design Philosophy & Standards
### Open Protocols, Human Governance & Key Architectural Decisions (Slate Grey Capital)

> **Core Design Philosophy:** *Models propose; deterministic Python `Decimal(18,2)` and governed SQL validate and calculate. LLMs never compute KPIs, financial totals, or adjusting journal entries.*

1. **Stateless Streamable HTTP MCP (`2026-07-28`, Zero Sessions):** All 9 tools on `/mcp` disable server-held session state (`X-MCP-Session-Mode: stateless-disabled`) and require explicit `(run_id, mapping_version)` arguments for serverless horizontal scaling and deterministic replay.
2. **Live Databricks Genie Ontology (17 Published Knowledge Pages · 35 Concepts):** All 35 PE entities, forensic rules, KPIs, and antipatterns are published live to `/api/2.0/knowledge/pages` with **zero company evidence**, backing both the live **Slate Grey Genie Space** and live MCP `ontology_lookup` calls (with deterministic YAML fallback when offline).
3. **A2A `1.0.0` Role Isolation + Explicit Typed State Machine:** 4 isolated role servers (`/a2a/profiler`, `/a2a/mapper`, `/a2a/reconciler` [0 LLM], `/a2a/verifier_reporter`) coordinated by a typed 10-state FSM (proven **0 cell diffs** vs. LangGraph) with a max-2 repair circuit breaker.
4. **Cryptographic Human Sign-Off Gate (`ApprovedMapping vN`):** Pauses at `TASK_STATE_INPUT_REQUIRED` until a VP locks `SHA-256(data_manifest, mapping, rules, policy)`. Any post-approval edit—even `$0.01` or net-zero offsetting errors—blocks publication and keeps the last approved snapshot intact.
5. **Pre-LLM Guardrails, Free AI Gateway Models & Zero-LLM Reconciler:** Deterministic `PromptInjectionQuarantine` screens hostile free text (`OPP-3185`) before calling live free Databricks AI Gateway models (`system.ai.llama-4-maverick` with fallback to `meta-llama-3-3-70b-instruct` / `qwen3-next-80b-a3b-instruct`); Reconciler executes 100% deterministic math and 1-for-1 `(invoice_id, period, amount)` tie-outs with zero LLM calls.
6. **Single Databricks App · Dual UX & Live Genie Ontology Inspector:** One deployable app serves the 4-step VP QoE UI (`/`), top-nav **Engineer Dashboard (`/engineer`)** with live Genie Ontology coverage, A2A tasks, stateless MCP probes, and trace waterfall, plus `/mcp` and `/a2a/*` over Unity Catalog + UC Metric Views.

---

## Orchestration, A2A Task States & Failure Handling

```text
INGESTED -> PROFILED -> MAPPING_PROPOSED -> AWAITING_APPROVAL [TASK_STATE_INPUT_REQUIRED]
         -> APPROVED -> RECONCILED -> VERIFIED -> REPORTED
                                 └──> REPAIR (Verifier -> Mapper, max 2 retries) -> FAILED (circuit breaker)
```

- **Cryptographic Human Gate:** Signing `ApprovedMapping vN` locks `(approver, timestamp, SHA-256(data_manifest, mapping, rules_version, policy))`. Steps 3 & 4 return `403` before VP sign-off.
- **Editable VP Review:** VPs can edit GL account buckets, customer merges, and policy toggles (incl. `2.30x` vs `1.82x` Q1 pipeline basis) with a **Live EBITDA Decision Impact Preview**.
- **Isolated Failed-Control Replays (Zero Real Tables Touched):**
  - **(a) `+$0.01` Single-Invoice Mutation:** Triggers `STALE_APPROVAL_DIGEST`, fails `gl_billing_invoiced_tie_out`, and blocks publication.
  - **(b) Two Offsetting Errors (`+$100 / -$100`, Net `$0.00`):** Strict 1-for-1 `matched_invoiced_total == billing_revenue` catches both mismatched invoices even when the monthly total is unchanged.
- **Safe Executive Continuity:** While a newer run is blocked, Step 3 preserves the **last approved snapshot** (`$30,263,450.00`) with a quiet **"Stale — newer run blocked"** notice until corrected and re-approved.

---

## Built on Databricks Free Edition — Engineered for Enterprise Scale

| Layer | Live Free Edition Verification (`docs/free_edition_probe.md`) | Enterprise Consultancy Scale Path |
|---|---|---|
| **Catalog & Storage** | `workspace.slategrey` + managed Volume `raw_exports` (**PASS**) | Dedicated catalogs per PortCo + Unity Catalog row/column ACLs |
| **Semantic Layer** | Live `CREATE VIEW ... WITH METRICS LANGUAGE YAML` (**PASS**) + SQL views | Fund-wide certified UC Metric Views + **Genie Agents** for Operating Partner Q&A |
| **Ontology** | **17 PUBLISHED Genie / Unity Ontology Knowledge Pages** (`/api/2.0/knowledge/pages`, 35/35 concepts live via `/mcp`) + YAML fallback | Account-wide custom Tag-Policy **Unity Ontology Domains** synced across every PE deal team |
| **Model Gateway** | Live free Unity AI Gateway models (`system.ai.llama-4-maverick` primary, 11 `system.ai.*` models) via OAuth M2M / CLI + offline fallback | Unity Gateway routing, PII/injection guardrails, rate limits, open-weight swap & **Inference Tables** |
| **App & Tool Hosting** | **1 Databricks App** serving VP UI + `/mcp` + `/a2a/*` (24h auto-stop) | Registered Unity Catalog **MCP Services**, always-on Apps & Serverless Workflows |

---

## Working Databricks Capabilities, MLflow Tracing & Navigation

| Databricks Capability | Technical Spec & Live Status | Databricks UI Navigation Path |
|---|---|---|
| **Unified Databricks App** | 1 FastAPI/React app (`app.yaml`) serving VP UI (`/`), **AI Engineer Console (`/engineer`)**, Stateless MCP (`/mcp`, 9 tools), & 4 A2A 1.0.0 roles (`/a2a/*`). **LIVE & RUNNING.** | **Compute → Apps → `slategrey-pe-accelerator`** → `/` or `/engineer` |
| **Unity Catalog & Metric Views** | `workspace.dev_<user>_slategrey` + Volume `raw_exports`; 6 UC Metric Views (`mv_*`, live `WITH METRICS` **PASS**) + 12 governed SQL views. | **Catalog → `workspace` → `dev_<user>_slategrey`** · **SQL Editor** |
| **Serverless Bundle Jobs (4)** | 4 Python wheel tasks (`slategrey-jobs`): `01 Create Schemas`, `02 Bronze Load`, `03 Semantic Layer`, `04 Core Baseline`. **DEPLOYED.** | **Jobs & Pipelines → Jobs** → filter `SlateGrey` |
| **Unity AI Gateway** | Live free `system.ai.llama-4-maverick` (fallback `meta-llama-3-3-70b-instruct` / `qwen3-next-80b-a3b-instruct`) via `/ai-gateway/mlflow/v1/responses` + OAuth M2M. **LIVE.** | **Serving / AI Gateway** · CLI `databricks ai-gateway list-model-services` |
| **MLflow Tracing & Spans** | 1 trace/run across 10 span types (`A2A`, `MCP`, `LLM`, `GUARDRAIL`, `HITL`, `VERIFIER`). Live `mlflow.start_span` with `--extra databricks`; JSON traces by default. | **App `/engineer` Waterfall** · **Experiments → Traces** · `outputs/<co>/trace_latest.json` |
| **Genie Space & Genie Ontology** | **17 PUBLISHED Knowledge Pages** (`35/35` concepts live via `/mcp`), 9 Delta tables + 6 UC Metric Views, and live **Slate Grey Genie Space** (`uv run slategrey sync-databricks`). **LIVE.** | **Genie → `Slate Grey Capital — PE Post-Close Portfolio Accelerator`** · **Knowledge Pages** · **App `/engineer`** |

> **Full Technical Specifications, Endpoint Matrix & MLflow Setup:** [github.com/TechR10n/slategrey#databricks-technical-specifications--navigation-guide](https://github.com/TechR10n/slategrey#databricks-technical-specifications--navigation-guide)

---

## Prompt Evolution (v1 → v2) & AI Tooling Retrospective

### Mapper Prompt Failure: v1 → v2 (`prompts/build/mapper_prompt_v1_vs_v2.md`)
- **v1 (Retired):** Asked the LLM to classify GL accounts, remove duplicates, compute TTM EBITDA, and propose an August adjusting entry. **Result:** floating-point arithmetic drift, missed date-format-masked duplicates (`JE-70612`/`JE-70613`, `$323k` error), risked false amount-only matching against `INV-10701` (`$186,400`), and exposed prompts to `OPP-3185` injection.
- **v2 (Production):** Restricts the model strictly to Pydantic `MapperProposal` JSON citing ontology `concept_id`s; deterministic Python `Decimal` runs 100% of math after quarantine & VP approval.

### AI Tools Used (Antigravity `agy` CLI) — Where They Helped vs. Human Judgment
- **Where AI Accelerated (~6.5 hrs total):** Scaffolding modular Python/FastAPI/React TypeScript layers, 6 UC Metric View YAML specs + SQL equivalents, bespoke editorial CSS, and comprehensive pytest fixtures.
- **Where Human Engineering Stepped In:** Enforcing ontology-vs-evidence separation, designing multiset `(invoice_id, period, amount)` tie-outs, fixing CI secret-gate syntax, aligning the memo with the VP's approved pipeline policy, and catching the offsetting-zero verification gap.

---

## Verification, What Broke & What I'd Build With Another Week

- **Verified Northbeam Golden Baseline (`outputs/verification.md` — 29 / 29 Tests Passing):**
  - `$30,263,450.00` TTM Revenue, `38.41%` GM, `$5,393,858.17` (`17.82%`) EBITDA (removing 5 dup lines totaling `$535,736.15`), `57.34d` Nov DSO (`58.16d` sens.), `52.20%` Top-10 concentration, `2.30x` & `1.82x` Q1 pipeline coverage, Aug bridge `$2,748,650 vs $2,562,250` → `$186,400` explained by `JE-70443` with `$0.00` unexplained residual and zero auto adjustments.
  - Spy adapter proves **zero** prompt-injection tokens reach any LLM call; `2,419` Northbeam + `75` Southridge lineage rows reconcile to the penny.
- **What Broke & How It Was Fixed:**
  1. **Offsetting-Zero Blind Spot:** Hardened `verify_run()` to enforce exact 1-for-1 `matched_invoiced_total == billing_revenue == gl_revenue - explained_manual_total`.
  2. **Databricks App Mounts & Git Hygiene:** Routed runtime outputs to `/tmp` in `app.yaml` and anchored `/build/` in `.gitignore` so `prompts/build/` is tracked & scanned.
- **With Another Week:** Live Delta writes from interactive UI approvals, Controller SOW evidence attachment for `JE-70443`, multi-currency FX ontology rules, and Playwright E2E + walkthrough video.

---

## Plain-Language Note to the Operating Partner & One Contrarian View

### Note to the Operating Partner
- **Platform:** Runs inside Databricks so raw accounting exports, certified KPIs, and invoice-level audit trails live in one governed platform—never disconnected spreadsheets.
- **Cost Drivers:** Serverless compute + one lightweight app cost tens of dollars/month per PortCo at pilot scale; enterprise spend scales predictably with PortCo count, storage, and LLM review volume.
- **Risks & Mitigations:** Silent source drift after sign-off is blocked by cryptographic approval digests; unbilled accruals escalate to Controller SOW review (never auto-booked); tampered CRM notes are quarantined automatically.
- **Timeline:** Weeks 1–2: certify Acquisitions #1 & #2 with Controllers; Weeks 3–6: connect live ERP/billing/CRM extractors for automated monthly close cadence.

### Contrarian Opinion on Agent Tooling
> **Most "multi-agent frameworks" are over-engineered theater for financial workloads.** Open-ended autonomous agent swarms create nondeterministic loops that CFOs and auditors will never sign off on. An explicit 10-state typed state machine, stateless MCP tools, Pydantic-validated proposals, and a **zero-LLM deterministic calculation core** win on auditability, cost, reliability, and time-to-value.

---

## PE Portfolio Pathways & 2-Week Consultancy Delivery Motion

| Phase | Client Capability Sold | Reused Accelerator Core (Zero Rewrite) | Company-Specific Human Gate |
|---|---|---|---|
| **1. Post-Close QoE Baseline** *(Live: Northbeam & Southridge)* | TTM Revenue, GM%, EBITDA, DSO, Top-10 Concentration, Pipeline Hygiene, GL Bridge | 14 entities · 9 forensic rules · 6 KPIs · 6 UC Metric Views · A2A/MCP control plane | CoA crosswalk, 1:1 customer aliases, commercial policy sign-off (`ApprovedMapping vN`) |
| **2. Financial Statement Analysis** *(Days 30–90)* | Monthly close bridges, working-capital cash conversion, cohort retention & NRR | Same `silver_gl` / `silver_billing` lineage + governed semantic SQL layer | Balance-sheet & cash-flow ontology extensions + Controller close approval |
| **3. Fund Reporting & Pipeline Quality** *(Acquisitions #3..N)* | Cross-portfolio benchmarking, board packs, pipeline hygiene & Genie Q&A | Shared Unity Ontology Domains + strict `company_id` tenant isolation | Independent approval digests & quarterly bookings targets per PortCo |

- **Proven on Acquisition #2 (Southridge Logistics):** Reused **9 / 9 forensic rules** and **6 / 6 KPIs** with zero code changes—catching `SR-JE-1018` ($94k), `SR-JE-1015` ($45k), and `SR-OPP-104` ($1.5M) while gating 10 new logistics GL accounts for fresh VP approval.
- **Recommended 2-Week Pilot Motion:** Week 1: deploy bundle to client Databricks workspace & ingest PortCo #1 exports; Week 2: Controller sign-off, certified KPI baseline & Operating Partner memo, plus replay blueprint for PortCo #2 (`github.com/TechR10n/slategrey`).
