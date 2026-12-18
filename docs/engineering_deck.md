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

# Databricks PE Post-Close Portfolio Accelerator (Slate Grey Capital)
### Repeatable Consultancy Offering · Ontology-Centered Architecture & Agent Roles

> **Core Invariant:** *Models propose, deterministic code validates. LLMs never compute KPIs, totals, or adjusting entries.*

- **Why Consultancies Sell This:** Eliminates the 30-day post-close QoE spreadsheet fire drill across every PE acquisition by reusing one sanitized ontology & Databricks control plane across Acquisitions #1..N.
- **Ontology at the Center (`ontology/pe_forensic_ontology.yaml`):** 14 PE entities (`PortfolioCompany`, `ApprovedMapping`, `LineageRecord`, `QualityOfEarningsAdjustment`), 9 forensic rules (`DuplicateExpenseDetection`, `UnbilledRevenueAccrual`, `RevenueRecognitionTieOut`, `PromptInjectionQuarantine`), 6 KPI definitions, and 6 antipattern signals—**zero company evidence**, Unity Ontology safe.
- **One Databricks App (`slategrey-pe-accelerator`):** Editorial 4-step VP UI (`/`), **Stateless MCP** (`/mcp`, 9 tools), and **4 A2A 1.0.0 Role Servers** (`/a2a/<role>`):
  1. **Profiler (`/a2a/profiler`)** — Idempotent Bronze load, ontology-tagged triage, pre-LLM quarantine (`OPP-3185`).
  2. **Schema Mapper (`/a2a/mapper`)** — Proposes CoA buckets, 1:1 customer merges & policies citing `concept_id`s via Unity Gateway; pauses at `TASK_STATE_INPUT_REQUIRED`.
  3. **Reconciler (`/a2a/reconciler`)** — **Zero LLM calls.** Deterministic `Decimal(18,2)` KPI engine, strict `(invoice_id, period, amount)` tie-out, row-level lineage.
  4. **Verifier & Reporter (`/a2a/verifier_reporter`)** — Runs 6 control checks; routes repair feedback to Mapper on failure, or drafts the Operating Partner memo from Gold tables only.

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
| **Ontology** | Sanitized YAML + `gold.ontology_concepts` (`knowledge/pages` HTTP 200) | Managed **Unity Ontology Domains & Pages** synced across every PE deal team |
| **Model Gateway** | Live Unity AI Gateway (11 `system.ai.*` models; `llama-4-maverick` 200) | Unity Gateway routing, PII/injection guardrails, open-weight swap & **Inference Tables** |
| **App & Tool Hosting** | **1 Databricks App** serving VP UI + `/mcp` + `/a2a/*` (24h auto-stop) | Registered Unity Catalog **MCP Services**, always-on Apps & Serverless Workflows |

---

## Working Databricks Capabilities, MLflow Tracing & Navigation

| Databricks Capability | Technical Spec & Live Status | Databricks UI Navigation Path |
|---|---|---|
| **Unified Databricks App** | 1 FastAPI/React app (`app.yaml`) serving VP UI (`/`), **AI Engineer Console (`/engineer`)**, Stateless MCP (`/mcp`, 9 tools), & 4 A2A 1.0.0 roles (`/a2a/*`). **LIVE & RUNNING.** | **Compute → Apps → `slategrey-pe-accelerator`** → `/` or `/engineer` |
| **Unity Catalog & Metric Views** | `workspace.dev_<user>_slategrey` + Volume `raw_exports`; 6 UC Metric Views (`mv_*`, live `WITH METRICS` **PASS**) + 12 governed SQL views. | **Catalog → `workspace` → `dev_<user>_slategrey`** · **SQL Editor** |
| **Serverless Bundle Jobs (4)** | 4 Python wheel tasks (`slategrey-jobs`): `01 Create Schemas`, `02 Bronze Load`, `03 Semantic Layer`, `04 Core Baseline`. **DEPLOYED.** | **Jobs & Pipelines → Jobs** → filter `SlateGrey` |
| **Unity AI Gateway** | `/ai-gateway/mlflow/v1/responses` (fallback `chat/completions`), 11 live `system.ai.*` models (`llama-4-maverick` HTTP 200) + offline fallback. | **Serving / AI Gateway** · CLI `databricks ai-gateway list-model-services` |
| **MLflow Tracing & Spans** | 1 trace/run across 10 span types (`A2A`, `MCP`, `LLM`, `GUARDRAIL`, `HITL`, `VERIFIER`). Live `mlflow.start_span` with `--extra databricks`; JSON traces by default. | **App `/engineer` Waterfall** · **Experiments → Traces** · `outputs/<co>/trace_latest.json` |
| **Genie & Ontology** | Sanitized `pe_forensic_ontology.yaml` + `gold.ontology_concepts`; `/genie/spaces` & `/knowledge/pages` HTTP 200 on Free Edition. | **Genie** (bind to `mv_*` views) · **Workspace → `.bundle/.../files`** |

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
