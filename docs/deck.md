---
marp: true
theme: default
paginate: true
backgroundColor: "#f8f6f1"
color: "#17191c"
style: |
  section {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    padding: 44px 56px;
    font-size: 20px;
    line-height: 1.45;
  }
  h1, h2, h3 {
    font-family: 'Newsreader', Georgia, serif;
    color: #1e2d3b;
    font-weight: 500;
  }
  h1 { font-size: 40px; border-bottom: 2px solid #1e2d3b; padding-bottom: 10px; }
  h2 { font-size: 30px; border-bottom: 1px solid #bdb5a7; padding-bottom: 8px; }
  strong { color: #1e2d3b; }
  code { background: #f1ede5; padding: 2px 6px; font-size: 16px; color: #1e2d3b; }
  table { font-size: 16px; width: 100%; border-collapse: collapse; }
  th { background: #f1ede5; color: #1e2d3b; text-align: left; border-bottom: 2px solid #1e2d3b; }
  td, th { padding: 7px 10px; border-bottom: 1px solid #ddd7cc; }
  .accent { color: #b84a1c; font-weight: 600; }
---

# Slate Grey Capital · Day-1 PE Portfolio Accelerator
### Ontology-Grounded Architecture & Agent Roles

> **Core Invariant:** *Models propose, deterministic code validates. LLMs never compute KPIs, totals, or adjusting entries.*

- **Ontology at the Center (`ontology/pe_forensic_ontology.yaml`):** 14 PE entities (`PortfolioCompany`, `ApprovedMapping`, `LineageRecord`, `QualityOfEarningsAdjustment`), 9 forensic rules (`DuplicateExpenseDetection`, `UnbilledRevenueAccrual`, `RevenueRecognitionTieOut`, `PromptInjectionQuarantine`), 6 KPI definitions, and 6 antipattern signals—**sanitized of company evidence** so it replicates safely into Unity Ontology.
- **One Databricks App (`slategrey-pe-accelerator`):** Serves the editorial 4-step VP UI (`/`), **Stateless MCP** (`/mcp`, 9 tools, zero server sessions), and **4 A2A 1.0.0 Role Servers** (`/a2a/<role>`):
  1. **Profiler (`/a2a/profiler`)** — Idempotent Bronze load, forensic tagging, deterministic pre-LLM prompt-injection quarantine (`OPP-3185`).
  2. **Schema Mapper (`/a2a/mapper`)** — Proposes CoA buckets, 1:1 customer merges, and policy choices citing `concept_id`s via Unity Gateway; pauses at `TASK_STATE_INPUT_REQUIRED`.
  3. **Reconciler (`/a2a/reconciler`)** — **Zero LLM calls.** Deterministic `Decimal(18,2)` KPI engine, strict `(invoice_id, period, amount)` tie-out, row-level lineage.
  4. **Verifier & Reporter (`/a2a/verifier_reporter`)** — Runs 6 control checks; routes structured repair feedback to Mapper on failure, or drafts the Operating Partner memo from Gold tables only.

---

## Orchestration, A2A Task States & Failure Handling

```text
INGESTED -> PROFILED -> MAPPING_PROPOSED -> AWAITING_APPROVAL [TASK_STATE_INPUT_REQUIRED]
         -> APPROVED -> RECONCILED -> VERIFIED -> REPORTED
                                 └──> REPAIR (Verifier -> Mapper, max 2 retries) -> FAILED (circuit breaker)
```

- **Cryptographic Approval Binding:** Signing `ApprovedMapping vN` locks `(approver, timestamp, SHA-256(data_manifest, mapping, rules_version, policy))`. Steps 3 & 4 return `403` before approval.
- **Isolated Failed-Control Replays (Zero Real Tables Touched):**
  - **(a) `$0.01` Single-Invoice Mutation:** Immediately triggers `STALE_APPROVAL_DIGEST` (marks approval `stale`), fails `gl_billing_invoiced_tie_out`, and blocks publication.
  - **(b) Two Offsetting Differences (`+$100 / -$100`, Net `$0.00`):** Strict 1-for-1 `matched_invoiced_total == billing_revenue` catches both mismatched invoices even when the monthly total is unchanged.
- **Safe Executive Continuity:** While a newer run is blocked, Step 3 continues displaying the **last approved snapshot** (`$30,263,450.00`) with a quiet **"Stale — newer run blocked"** notice. Publication resumes **only** after correction and fresh VP sign-off.

---

## Why Databricks Free Edition + Enterprise Scale Path

| Capability | Live Free Edition Verification (`docs/free_edition_probe.md`) | Enterprise Scale Path |
|---|---|---|
| **Catalog & Storage** | `workspace` catalog + managed Volume (`raw_exports`) **PASS** | Per-PortCo Unity Catalog isolation + Delta Lake RLS/ABAC |
| **Semantic Layer** | Live `CREATE VIEW ... WITH METRICS LANGUAGE YAML` **PASS** (+ SQL fallback) | Fund-wide certified UC Metric Views + **Genie Agents** for Operating Partner Q&A |
| **Ontology** | Sanitized YAML + `gold.ontology_concepts` (`knowledge/pages` HTTP 200) | Managed **Unity Ontology Domains & Pages** replicated across fund workspaces |
| **Model Access** | Live Unity AI Gateway (`11` `system.ai.*` models; `llama-4-maverick` HTTP 200) | Unity Gateway routing, PII/injection guardrails, rate limits & **Inference Tables** |
| **Tools & Apps** | 1 Databricks App hosting VP UI + `/mcp` + `/a2a/*` (24h auto-stop handled cleanly) | Registered Unity Catalog **MCP Services** + always-on Databricks Apps + Serverless Workflows |

- **Zero Vendor / Harness Lock-In:** Parameterized `databricks.yml` (`free` & `prod` targets), local SQLite/offline deterministic fallback for CI, and model-service abstraction allowing drop-in swap to open-weight endpoints (e.g. NVIDIA NIM).

---

## Prompt Evolution (v1 → v2) & AI Tooling Retrospective

### Mapper Prompt Failure: v1 → v2 (`prompts/build/mapper_prompt_v1_vs_v2.md`)
- **v1 (Retired):** Asked the LLM to classify GL accounts, remove duplicates, compute TTM EBITDA, and propose an August adjusting entry. **Result:** floating-point arithmetic drift, missed date-format-masked duplicates (`JE-70612`/`JE-70613`, `$323k` error), risked false amount-only matching against `INV-10701` (`$186,400`), and exposed the model to `OPP-3185` prompt injection.
- **v2 (Production):** Restricts the LLM strictly to Pydantic `MapperProposal` JSON with ontology `concept_id` citations; all arithmetic runs in deterministic Python `Decimal` after pre-LLM quarantine and VP approval.

### AI Tools Used (Antigravity `agy` CLI) — Where They Helped vs. Where I Stepped In
- **Where AI Accelerated:** Scaffolding clean modular Python/TypeScript layers, generating 6 UC Metric View YAML specs + equivalent SQL views, building the custom editorial CSS design system, and writing comprehensive pytest fixtures.
- **Where Human Engineering Stepped In:** Enforcing the ontology-vs-evidence governance boundary; designing the strict `(invoice_id, period, amount)` multiset tie-out; fixing a GitHub Actions secret-gate syntax error; aligning `verifier_reporter` with the VP's actual pipeline policy choice; and catching the offsetting-zero gap in `verify_run`.

---

## Verification, What Broke & What I'd Do With Another Week

- **Verified End-to-End (`outputs/verification.md` — 29 / 29 Tests Passing):**
  - Exact Northbeam golden numbers (`$30,263,450.00` TTM Rev, `38.41%` GM, `$5,393,858.17` / `17.82%` EBITDA, `57.34d` Nov DSO, `52.20%` Top-10, `2.30x` & `1.82x` Pipeline Coverage, Aug `$186,400.00` bridge explained by `JE-70443` with `$0.00` unexplained residual).
  - Spy adapter proves **zero** prompt-injection tokens reach any LLM call; every finding/KPI maps to a valid ontology `concept_id`; 2,419 Northbeam + 75 Southridge lineage rows reconcile to the penny.
- **What Broke During Build & How It Was Fixed:**
  1. **Offsetting-Zero Verification Blind Spot:** Initial `verify_run()` checked only `unexplained_invoiced_residual != 0`—which nets to `$0.00` under `+$100 / -$100` same-month invoice edits. Hardened to require exact `matched_invoiced_total == billing_revenue == gl_revenue - explained_manual_total`.
  2. **Circular Import (`orchestrator` ↔ `app`) & Read-Only App Mounts:** Fixed with `TYPE_CHECKING` imports and `SLATEGREY_OUTPUTS_ROOT=/tmp/slategrey_outputs` in `app.yaml`.
  3. **Pipeline Policy Hardcode in Memo:** Fixed `verifier_reporter` to read the VP's actually approved `pipeline_coverage_basis`.
- **With Another Week:** Wire live Unity Catalog Delta writes inside the interactive app (not only batch jobs), add interactive SOW document attachment for Controller sign-off on `JE-70443`, automate Playwright visual regression + 5-min walkthrough recording, and add multi-currency FX translation rules to the ontology.

---

## Plain-Language Note to the Operating Partner & One Contrarian View

### Note to the Operating Partner
- **Platform:** Built on **Databricks** so raw accounting exports, certified KPIs, and full invoice-level audit trails live in one governed data platform rather than fragile spreadsheets.
- **Cost Drivers:** Serverless SQL + a single lightweight web app keep Day-1 onboarding costs minimal (tens of dollars per month per company at pilot scale); primary enterprise costs scale with Portfolio Company count, Delta storage, and governed LLM inference volume.
- **Key Risks & Mitigations:** (1) *Silent data changes after sign-off* → blocked by cryptographic approval digests; (2) *Unverified revenue accruals* → disclosed separately for Controller SOW review, never auto-booked; (3) *Tampered CRM notes* → deterministically quarantined before analysis.
- **Rollout Timeline:** Week 1–2: onboard Acquisitions #1–#2 with Controller sign-off; Weeks 3–6: connect live ERP/billing/CRM extractors and roll out monthly close refreshes across the fund.

### Contrarian Opinion on Agent Tooling
> **Most "multi-agent frameworks" are over-engineered theater for financial workloads.** Autonomous agent swarms with open-ended loops create nondeterministic failure modes that CFOs and auditors will never sign off on. An explicit 10-state typed state machine calling stateless MCP tools, Pydantic-validated model proposals, and a **zero-LLM deterministic calculation engine** is simpler, cheaper, auditable, and strictly safer.

---

## PE Portfolio Pathways — Beyond Day-1 QoE

The exact same sanitized ontology, approval-digest control plane, and medallion semantic layer scale across the PE holding period:

| Stage | Portfolio Capability | Reused Foundation | Company-Specific Gate |
|---|---|---|---|
| **1. Day-1 QoE (Live Today)** | TTM Revenue, GM%, EBITDA, DSO, Top-10 Concentration, Pipeline Hygiene, GL-to-Billing Bridge | 14 entities · 9 forensic rules · 6 KPIs · 6 UC Metric Views (proven on **Northbeam** & **Southridge**) | CoA crosswalk, 1:1 customer aliases, commercial policy sign-off (`ApprovedMapping vN`) |
| **2. Financial Statement Analysis (Days 30–90)** | Monthly close variance bridges, working-capital cash conversion, customer cohort retention & NRR | Same `silver_gl` / `silver_billing` lineage + governed `mv_*` semantic layer | Add balance-sheet & cash-flow buckets to ontology; Controller close sign-off |
| **3. Fund-Wide Reporting & Pipeline Quality (Ongoing)** | Cross-portfolio benchmark rollups, board packs, Q-over-Q pipeline coverage hygiene & Genie self-service Q&A | Shared firm-wide Unity Ontology + strict `company_id` tenant isolation across Acquisitions #1..N | Independent per-PortCo approval digests and quarterly target updates |
