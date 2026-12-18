# Slate Grey Capital — PE Post-Close Portfolio Accelerator

### What This Project Is (In Plain English)

When a private equity firm acquires a new portfolio company, leadership usually waits weeks to get trustworthy financial numbers. Raw exports from accounting, billing, and sales systems arrive with inconsistent account names, duplicate expenses hidden behind mixed date formats, disputed revenue accruals, customer names spelled two ways, and existing renewals mixed into "new sales" pipeline.

**Slate Grey Capital — PE Post-Close Portfolio Accelerator** replaces that 30-day spreadsheet fire drill with a calm, 4-step web application built on Databricks:

1. **Ingest & Triage:** Automatically flags routine data cleanup ("Fixed Automatically") separately from judgment calls ("Needs Your Decision")—showing the exact raw rows behind every issue.
2. **Review & Lock (Human Sign-Off):** Lets a VP of Operations or Controller edit account groupings, customer merges, and accounting policies while previewing the exact dollar impact on EBITDA before locking approval. Nothing publishes until a human signs off.
3. **Certified KPI Baseline & Audit Trail:** Delivers board-ready Revenue, Gross Margin, EBITDA, DSO, Top-10 Customer Concentration, Pipeline Coverage, and a GL-to-billing bridge—where clicking any number opens the exact invoices and journal entries behind it.
4. **Operating Partner Memo & Repeatability:** Exports a clean executive memo and replays the exact same rules on **Acquisition #2 (Southridge Logistics)** without rewriting code or mixing data between companies.

> **Core Rule:** *AI helps propose groupings and draft explanations; deterministic accounting code verifies and calculates every dollar to the penny. AI never computes KPIs, totals, or adjusting journal entries.*

---

### Choose Your Depth (Start High-Level, Go Deeper As Needed)

| Audience / Goal | Start Here |
|---|---|
| **Business & PE Leadership** *(5-min overview, zero jargon)* | **[Executive Sales Pitch Deck (PDF, 6 Slides)](docs/sales_deck.pdf)** · [Verified Northbeam Results](#verified-golden-figures-northbeam-services-dec-2025--nov-2026) |
| **See It Running Yourself** *(30 seconds locally or 2 commands on Databricks)* | [Try It Now](#try-it-now-30-seconds-locally--2-commands-on-databricks) · [60-Second Executive Demo Script](#60-second-executive-demo-script) |
| **Inspect the Actual Outputs** *(Northbeam #1 & Southridge #2)* | [Committed Deliverables & Key Outputs](#committed-deliverables--key-outputs) · [Acquisition #2 Reuse Analysis](docs/reuse.md) |
| **Engineering & Architecture Review** *(ontology, protocols, controls, tests, live `/engineer` console)* | **[Engineering Architecture Deck (PDF, 8 Slides)](docs/engineering_deck.pdf)** · [Architecture (Ontology at the Center)](#architecture-ontology-at-the-center) · [How to Run Tests](#how-to-run-tests) |
| **Chronological R&D History, Prompts & Traces** *(lab notebook, Opik → MLflow, v1 → v2 prompts)* | **[Engineering Lab Notebook (PDF, 6 Pages)](docs/engineering_lab_notebook.pdf)** · **[Compiled Trace & Prompt Log](prompts/traces/compiled_trace_and_prompt_log.md)** · [Prompts Index](prompts/README.md) |
| **Databricks Platform Deep-Dive** *(Unity Catalog, AI Gateway, MLflow tracing, UI navigation)* | [Databricks Technical Specifications & Navigation Guide](#databricks-technical-specifications--navigation-guide) · [Enterprise Scale Path](#enterprise-scale-path-beyond-free-edition) |

---

## Try It Now (30 Seconds Locally · 2 Commands on Databricks)

- **Executive Sales Pitch Deck (PDF, 6 Slides — Non-Technical Overview & Northbeam Problem→Resolution Map):** [docs/sales_deck.pdf](docs/sales_deck.pdf) *(inline-viewable on GitHub; also [docs/sales_deck.md](docs/sales_deck.md) & [docs/sales_deck.html](docs/sales_deck.html))*
- **Engineering Architecture & Databricks Specs Deck (PDF, 8 Slides):** [docs/engineering_deck.pdf](docs/engineering_deck.pdf) *(also [docs/engineering_deck.md](docs/engineering_deck.md) & [docs/engineering_deck.html](docs/engineering_deck.html))*
- **Engineering Lab Notebook (PDF, 6 Pages — Chronological Research-to-Databricks Log):** [docs/engineering_lab_notebook.pdf](docs/engineering_lab_notebook.pdf) *(also [docs/engineering_lab_notebook.md](docs/engineering_lab_notebook.md) & [docs/engineering_lab_notebook.html](docs/engineering_lab_notebook.html))*
- **Compiled Prompts & Execution Trace Catalog:** [prompts/README.md](prompts/README.md) · [prompts/traces/compiled_trace_and_prompt_log.md](prompts/traces/compiled_trace_and_prompt_log.md)

### Option A — Run Locally on Your Machine in 30 Seconds (Zero Databricks Setup Required)

```bash
git clone https://github.com/TechR10n/slategrey.git
cd slategrey
uv sync --extra dev
uv run uvicorn slategrey.server.app:app --reload --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000 (VP App) or http://127.0.0.1:8000/engineer (AI Engineer Console)
```

### Option B — Deploy Live to Your Own Databricks Workspace (2 Commands)

*(Databricks Apps enforce workspace OAuth and cannot be exposed anonymously; deploying to your own Databricks Free Edition or enterprise workspace takes ~60 seconds.)*

```bash
databricks auth login --host "https://<your-workspace>.cloud.databricks.com"
databricks bundle deploy -t free && databricks bundle run slategrey_app -t free
```

- **Full Technical Specifications & Databricks UI Navigation Guide:** [Jump to Databricks Tech Specs & Navigation](#databricks-technical-specifications--navigation-guide)

---

## Committed Deliverables & Key Outputs

| Deliverable | Acquisition #1 · Northbeam Services | Acquisition #2 · Southridge Logistics |
|---|---|---|
| **1. Data Quality & Forensic Report** | [outputs/northbeam/data_quality_report.md](outputs/northbeam/data_quality_report.md) | [outputs/southridge/data_quality_report.md](outputs/southridge/data_quality_report.md) |
| **2. Proposed / Editable Mapping** | [outputs/northbeam/approved_mapping.yaml](outputs/northbeam/approved_mapping.yaml) | [outputs/southridge/approved_mapping.yaml](outputs/southridge/approved_mapping.yaml) |
| **3. Approved KPI Baseline** | [outputs/northbeam/kpi_baseline.md](outputs/northbeam/kpi_baseline.md) | [outputs/southridge/kpi_baseline.md](outputs/southridge/kpi_baseline.md) |
| **Row-Level Source Lineage** | [outputs/northbeam/lineage.csv](outputs/northbeam/lineage.csv) (`2,419` rows) | [outputs/southridge/lineage.csv](outputs/southridge/lineage.csv) (`75` rows) |
| **Operating Partner Memo** | [outputs/northbeam/operating_partner_memo.md](outputs/northbeam/operating_partner_memo.md) | [outputs/southridge/operating_partner_memo.md](outputs/southridge/operating_partner_memo.md) |
| **Execution Trace (JSON)** | [outputs/northbeam/trace_latest.json](outputs/northbeam/trace_latest.json) | [outputs/southridge/trace_latest.json](outputs/southridge/trace_latest.json) |

**Complete Document, Governance & Prompt Library (All Included in This Repo):**
- **Executive Sales Pitch Deck (6 Slides):** [docs/sales_deck.pdf](docs/sales_deck.pdf) · [docs/sales_deck.md](docs/sales_deck.md) · [docs/sales_deck.html](docs/sales_deck.html)
- **Engineering Architecture Deck (8 Slides):** [docs/engineering_deck.pdf](docs/engineering_deck.pdf) · [docs/engineering_deck.md](docs/engineering_deck.md) · [docs/engineering_deck.html](docs/engineering_deck.html)
- **Engineering Lab Notebook (6 Pages):** [docs/engineering_lab_notebook.pdf](docs/engineering_lab_notebook.pdf) · [docs/engineering_lab_notebook.md](docs/engineering_lab_notebook.md) · [docs/engineering_lab_notebook.html](docs/engineering_lab_notebook.html)
- **Compiled Prompts & Traces Directory:** [prompts/README.md](prompts/README.md) · [Compiled Trace & Prompt Log](prompts/traces/compiled_trace_and_prompt_log.md) · [v1 → v2 Mapper Evolution](prompts/build/mapper_prompt_v1_vs_v2.md) · [Session Summary](prompts/build/coding_agent_session_summary.md) · [Build Prompts](prompts/build/) · [Runtime Prompts](prompts/runtime/)
- **Verification & Failed-Control Replay Report:** [outputs/verification.md](outputs/verification.md)
- **Sanitized PE & Forensic Ontology:** [ontology/pe_forensic_ontology.yaml](ontology/pe_forensic_ontology.yaml)
- **Acquisition #2 Reuse Analysis:** [docs/reuse.md](docs/reuse.md)
- **Databricks Free Edition Capability Probe:** [docs/free_edition_probe.md](docs/free_edition_probe.md)

---

## Architecture (Ontology at the Center)

```mermaid
flowchart TB
    VP["VP of Operations / Account Quality<br/>Editorial 4-Step React UI (/)"] -->|"Thin REST (/api/*)"| ORCH["Explicit State-Machine Orchestrator<br/>(A2A 1.0.0 Client · Max-2 Repair Circuit Breaker)"]

    subgraph ONT["Sanitized PE & Forensic Ontology (ontology/pe_forensic_ontology.yaml)"]
        O1["14 PE Entities · 9 Forensic Concepts · 6 KPIs · 6 Antipattern Signals<br/>(Zero company evidence — Unity Ontology safe)"]
    end

    ORCH -->|"A2A 1.0.0 SendMessage / GetTask<br/>(/a2a/profiler, mapper, reconciler, verifier_reporter)"| AGENTS["4 Role Agent Servers<br/>Profiler · Schema Mapper · Deterministic Reconciler (Zero LLM) · Verifier/Reporter"]

    AGENTS -->|"Stateless Streamable HTTP MCP (/mcp)<br/>9 Governed Tools · Zero Server Sessions"| LAKE["Idempotent Medallion Lakehouse<br/>Bronze -> Silver (+ Quarantine) -> Gold + Lineage<br/>Delta / SQLite + UC Metric Views (mv_*) & SQL Views"]

    AGENTS -->|"Governed Model Proposals<br/>(Pydantic Validated)"| GW["Unity AI Gateway Adapter<br/>/ai-gateway/mlflow/v1/responses -> chat/completions<br/>(Deterministic Offline Fallback)"]

    ONT -.->|"Concept IDs, Rules, Definitions"| AGENTS
    ONT -.->|"gold.ontology_concepts"| LAKE
    ORCH -.->|"One Trace per Run"| TRACE["MLflow Tracing / JSON Export<br/>(A2A, MCP, Model, Quarantine, HITL, Repair Spans)"]
```

### Protocol Boundaries (Each Protocol Does One Job)

| Layer | Surface | Single Responsibility |
|---|---|---|
| **VP Web UI & AI Engineer Console** | `/` + `/engineer` + `/api/*` (same FastAPI app) | Calm 4-step editorial VP UI at `/` (zero engineering jargon), plus a separate **AI Engineer & Protocol Console** at `/engineer` (footer link) visualizing live A2A 1.0.0 role cards & tasks, orchestrator state machine, trace span waterfall, live stateless MCP probes, approval digests, and quarantine log. |
| **Agent-to-Agent** | **A2A 1.0.0** (`/a2a/<role>` + `/.well-known/agent-card.json`) | Orchestrator client (`SendMessage` / `GetTask`) driving 4 role servers; human gate maps cleanly to `TASK_STATE_INPUT_REQUIRED`. |
| **Tools & Data** | **Stateless MCP** (`POST /mcp`, spec `2026-07-28`, sessions disabled) | Agents to governed tools/data (`ontology_lookup`, `list_ontology_concepts`, `profile_sources`, `get_quality_findings`, `propose_mapping_context`, `compute_kpis`, `get_metric`, `get_lineage`, `verify_run`). Explicit `run_id` / `mapping_version`; zero server-held sessions. |
| **Model Access** | **Unity Gateway** (`UnityGatewayModelAdapter.propose(...)`)[^1] | Structured Pydantic proposals via `<workspace>/ai-gateway/mlflow/v1/responses` (fallback `chat/completions`) using `system.ai.<model>`, or deterministic offline fallback. **Reconciler makes zero LLM calls.** |
| **Governance** | **SHA-256 Approval Digest** | Human sign-off locks `ApprovedMapping vN` to `SHA-256(data_manifest, mapping, rules_version, policy)`. Any `$0.01` drift or offsetting invoice mutation invalidates approval, blocks publication, and keeps the last approved snapshot visible with a quiet stale notice. |

### Verified Golden Figures (Northbeam Services, Dec 2025 – Nov 2026)

| KPI | Verified Value | Policy / Reconciliation Note |
|---|---:|---|
| **TTM Revenue** | **$30,263,450.00** | 12-month non-void billing sum; `$0.00` unexplained residual in all 12 months |
| **TTM Gross Margin %** | **38.41%** | Gross Profit `$11,624,314.49` / Revenue `$30,263,450.00` |
| **TTM EBITDA** | **$5,393,858.17 (17.82%)** | Removes 5 confirmed duplicate GL lines (`$535,736.15`, incl. date-masked `JE-70612`/`JE-70613`) |
| **Nov 2026 DSO** | **57.34 days** | Sensitivity incl. blank-`paid_date` paid invoices (`INV-10686`, `INV-10698`): `58.16 days` |
| **Top-10 Concentration** | **52.20%** | Resolved (`Pinecrest Health → Pinecrest Health Partners`); unmerged raw `49.22%` |
| **Q1 2027 Pipeline Coverage** | **2.30x** / **1.82x** | `2.30x` (`$8,046,000 / $3.5M`) excl. quarantined `OPP-3185`; `1.82x` (`$6,361,000 / $3.5M`) also excl. 5 Q1 renewals |
| **Aug 2026 GL-to-Billing Bridge** | **$186,400.00 diff / $0.00 residual** | GL `$2,748,650.00` vs Billing `$2,562,250.00`; isolated to manual unbilled accrual `JE-70443` disclosed separately (zero automatic adjusting entry) |

---

## Local Quickstart & 60-Second Demo Script

### Run Locally

```bash
uv sync --extra dev
uv run slategrey serve --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000
```

*(To develop the frontend with hot reload: `cd frontend && npm install && npm run dev`, which proxies `/api`, `/mcp`, and `/a2a` to `:8000`. Production builds compile directly into `src/slategrey/server/static` via `npm run build`.)*

### 60-Second Executive Demo Script

1. **0:00–0:15 · Step 1 (Ingest & Triage):** Open `/` on **Northbeam Services**. Point out the plain-English summary of the 3 exports, the quiet quarantine notice for `OPP-3185`, and expand a finding under **Needs Your Decision** (`$186,400` unbilled accrual `JE-70443`) and **Fixed Automatically** (5 duplicates `$535,736.15` showing date-format-masked `JE-70612`/`JE-70613`) to reveal raw source rows. Note that Steps 3 and 4 are **locked**.
2. **0:15–0:35 · Step 2 (Human Approval Gate & Live Impact):** Click **Review & Approve Mapping**. Toggle **Duplicate Expense Removal** off/on and watch **Live EBITDA Decision Impact Preview** move by exact `+$535,736.15` (`$4,858,122.02 → $5,393,858.17`) while the SHA-256 approval digest updates live. Toggle **Q1 2027 Pipeline Coverage** between **2.30x** (`$8,046,000 / $3.5M`) and **1.82x** (`$6,361,000 / $3.5M`). Click **Approve & Lock Mapping (v1)**.
3. **0:35–0:50 · Step 3 (Reconciled Baseline & Lineage Drawer):** Steps 3 & 4 unlock immediately. Inspect the 6 KPIs (with period, ontology definition, source, and alternate pipeline figure), the 12-month small multiples & schedule, and the **August GL-to-Billing Bridge** (`$2,748,650.00` vs `$2,562,250.00`, `$186,400.00` explained by `JE-70443`, `$0.00` unexplained residual). Click **$5,393,858.17** (or any monthly cell) to open the right-hand **Lineage Drawer** showing the ontology definition, governed SQL (`mv_ebitda`), and supporting source rows.
4. **0:50–1:00 · Step 4 (Operating Partner Memo & Acquisition #2):** Advance to Step 4, export the grounded Markdown memo, and click **Run Playbook on Acquisition #2 (Southridge Logistics)** to see all 9 forensic concepts & 6 KPIs reused with zero code changes while Southridge's 10 logistics GL accounts, `Summit Retail → Summit Retail Corp.`, and `$2.0M` bookings target pause for fresh VP sign-off. *(Bonus for technical reviewers: click **AI Engineer Console** in the footer—or open `/engineer`—to inspect live A2A tasks, state-machine progression, trace span waterfall, and stateless MCP probes.)*

---

## How to Run Tests

```bash
# Lint + full 29-test suite (golden figures, ontology, protocols, UI, failed-control replays, hygiene)
uv run ruff check src tests
uv run pytest -v

# Optional: rebuild React frontend bundle
cd frontend && npm install && npm run build
```

Test coverage includes:
- `tests/test_golden_northbeam.py` — Penny-exact golden KPIs, 12-month sum, August tie-out, and committed output validation
- `tests/test_verification_and_controls.py` — Ontology `concept_id` validation, full lineage reconciliation, prompt-injection isolation spy, idempotency, and isolated **failed-control replays** (`+$0.01` invoice mutation & offsetting `+$100 / -$100` net-zero errors)
- `tests/test_vp_app_ui.py` — Single-app UI + MCP + A2A check, 403 human-gate enforcement, live preview, approval lock, lineage drawer, stale-snapshot notice, and Southridge playbook
- `tests/test_protocols_and_orchestration.py` — A2A 1.0.0 Agent Cards, stateless MCP, digest staleness, repair loop & max-2 circuit breaker, Databricks bundle/CI validation
- `tests/test_southridge.py`, `tests/test_ontology.py`, `tests/test_lakehouse.py`, `tests/test_vertical_slice.py`, `tests/test_repo_hygiene.py`

---

## Databricks Technical Specifications & Navigation Guide

This section specifies every Databricks capability verified in this repository (live Free Edition probe in [docs/free_edition_probe.md](docs/free_edition_probe.md)), how each component behaves in live vs. fallback mode, and **exactly where to navigate in the Databricks workspace UI** to inspect or operate it.

### 1. Capability & Workspace Navigation Matrix

| Capability | Technical Specification | Free Edition Status | Where to Navigate in Databricks UI |
|---|---|---|---|
| **Unified Databricks App** (`slategrey-pe-accelerator`) | 1 FastAPI/Uvicorn app (`app.yaml`, port `8000`) serving the VP UI (`/`), **AI Engineer Console (`/engineer`)**, thin REST (`/api/*`), Stateless MCP (`/mcp`, spec `2026-07-28`), and 4 A2A 1.0.0 role servers (`/a2a/<role>`). Runtime SQLite DB at `/tmp/slategrey_app.db`; outputs at `/tmp/slategrey_outputs`. | **LIVE & VERIFIED** (`RUNNING` / `ACTIVE`; `CAN_USE` on `users`; auto-stops 24h after deploy) | **Sidebar → Compute → Apps → `slategrey-pe-accelerator`** → App URL `/` (VP UI) or `/engineer` (AI Engineer Console, also linked in footer) |
| **Unity Catalog Schema & Managed Volume** | Catalog `workspace`, schema `slategrey` (prefixed `dev_<user>_slategrey` under `free` target's `mode: development`), managed volume `raw_exports` (`databricks.yml`). | **LIVE & VERIFIED** (`SHOW CATALOGS` + schema & volume deployed by bundle) | **Sidebar → Catalog → `workspace` → `dev_<your_user>_slategrey`** (expand **Volumes → `raw_exports`**, **Tables**, **Views**) |
| **Unity Catalog Metric Views & Governed SQL** | 6 UC Metric View YAML specs (`semantic/metric_views/mv_*.yaml`: `mv_revenue`, `mv_cost_of_delivery`, `mv_gross_margin`, `mv_ebitda`, `mv_top10_concentration`, `mv_pipeline_coverage`) + 12 standard/forensic SQL views (`semantic/sql/views.sql`, `semantic/sql/forensic_and_dso.sql`) including `v_governed_monthly_dso`. | **LIVE & VERIFIED** (`CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML` passed live; SQL views mirror identically in local SQLite) | **Sidebar → Catalog → `workspace` → `dev_<your_user>_slategrey` → Views**, or **Sidebar → SQL Editor** to run `SELECT * FROM mv_ebitda` |
| **Serverless Bundle Jobs (4)** | Python wheel tasks (`slategrey-jobs` entry point built from `pyproject.toml`, `environment_key: slategrey_serverless`): `01 Create Schemas & Load Ontology`, `02 Idempotent Bronze Load`, `03 Apply Semantic Layer`, `04 Run Deterministic Core & Generate Baseline`. | **DEPLOYED & VERIFIED** (4 serverless jobs provisioned by `databricks bundle deploy -t free`) | **Sidebar → Jobs & Pipelines (Workflows) → Jobs** → filter `SlateGrey` (`[dev <user>] [free] SlateGrey 01..04`) → **Run now** / **Runs** |
| **Unity AI Gateway (`system.ai.*`)** | `UnityGatewayModelAdapter.propose()` calls `<workspace>/ai-gateway/mlflow/v1/responses` (fallback `/v1/chat/completions`) targeting configurable `SLATEGREY_GATEWAY_MODEL` (default `system.ai.meta-llama-3-3-70b-instruct`), validated strictly by Pydantic schemas. **Zero LLM arithmetic**; Reconciler never calls a model. | **LIVE & VERIFIED** (11 `system.ai.*` model services discovered; live test call to `system.ai.llama-4-maverick` returned HTTP 200; deterministic offline fallback activates when unconfigured) | **Sidebar → Serving / AI Gateway** (or CLI: `databricks ai-gateway list-model-services --parent schemas/system.ai`) |
| **MLflow Tracing & Run Observability** | `src/slategrey/observability/tracing.py` (`RunTracer` / `TraceRegistry`) emits 1 trace per `run_id` covering 10 span types (`a2a.send_message`, `a2a.get_task`, `mcp.tool_call`, `model.propose`, `forensic.injection_quarantine`, `hitl.pause`, `hitl.resume`, `hitl.stale_approval`, `verifier.repair`, `verifier.circuit_breaker_failed`). | **DUAL-MODE** (Live `mlflow.set_tracking_uri("databricks")` + `mlflow.start_span()` activates automatically when `mlflow` extra + `DATABRICKS_HOST`/`DATABRICKS_TOKEN` are set; base venv uses structured MLflow-compatible JSON export + `agent_state` / `a2a_tasks` persistence) | **Live MLflow mode:** **Sidebar → Experiments → `<experiment>` → Traces tab**.<br/>**Interactive Waterfall:** App URL **`/engineer`** (Run Trace Span Waterfall).<br/>**JSON artifacts:** `outputs/<company>/trace_latest.json` & `traces/<run_id>.json` |
| **Genie & Unity Ontology APIs** | Sanitized ontology (`ontology/pe_forensic_ontology.yaml` v1.0.0: 14 entities, 9 forensic concepts, 6 KPIs, 6 signals; zero company evidence) seeded into `gold.ontology_concepts`, with optional live Unity Ontology passthrough (`SLATEGREY_UNITY_ONTOLOGY_PASSTHROUGH=1` → `/api/2.0/knowledge/pages`). | **PARTIAL ON FREE EDITION** (`/api/2.0/genie/spaces` & `/api/2.0/knowledge/pages` HTTP 200; `/api/2.0/knowledge/domains` HTTP 404 → committed YAML + `gold.ontology_concepts` active) | **Sidebar → Genie** (view/create Genie spaces backed by `mv_*` views) · **Workspace → `.bundle/.../files/ontology/pe_forensic_ontology.yaml`** |
| **Asset Bundle & Workspace Files** | Parameterized `databricks.yml` (`free` default dev target + `prod` target, zero hardcoded workspace hosts/tokens) + `.github/workflows/deploy-databricks.yml`. | **LIVE & VERIFIED** (`databricks bundle validate -t free` & `deploy -t free` passed from fresh GitHub clone) | **Sidebar → Workspace → Users → `<your-email>` → `.bundle/slategrey-pe-accelerator/free/files`** |

### 2. Enabling Live Workspace MLflow Tracing

By default, the lightweight runtime (`uv sync`) keeps zero heavy ML dependencies and exports full structured run traces to `outputs/<company>/traces/<run_id>.json`. To stream the exact same spans directly into **Databricks Experiments → Traces**:

```bash
# Install optional Databricks + MLflow SDK extras
uv sync --extra databricks

# Point tracing at your Databricks workspace
export DATABRICKS_HOST="https://<your-workspace>.cloud.databricks.com"
export DATABRICKS_TOKEN="<your-token-or-oauth-token>"
export MLFLOW_EXPERIMENT_NAME="/Users/<your-email>/slategrey-pe-accelerator"

# Run the app or orchestrator — RunTracer auto-detects mlflow_databricks_workspace
uv run slategrey serve --host 127.0.0.1 --port 8000
```

Then open **Databricks UI → Experiments → `slategrey-pe-accelerator` → Traces** to inspect per-run spans (`A2A`, `MCP`, `LLM`, `GUARDRAIL`, `HITL`, `VERIFIER`) alongside latency, inputs/outputs, and approval digest events.

### 3. Unified Databricks App Endpoint & Protocol Reference

All routes are served from the single Databricks App URL (`https://<app-host>.aws.databricksapps.com` or `http://127.0.0.1:8000` locally):

| Endpoint | Method | Purpose |
|---|---|---|
| `/` · `/engineer` | `GET` | Editorial 4-Step VP Web UI (`/`) & separate **AI Engineer Console** (`/engineer`) |
| `/api/engineering/telemetry` | `GET` | Read-only live A2A cards/tasks, orchestrator state machine, trace spans, MCP tools, digests & quarantine log |
| `/healthz` · `/api/status` | `GET` | Liveness check + protocol versions (`MCP 2026-07-28`, `A2A 1.0.0`, `ui_ready`) |
| `/api/companies` · `/api/companies/{id}/workspace` | `GET` | Company switcher state & full 4-step workspace payload |
| `/api/companies/{id}/runs/start` | `POST` | Starts A2A Profiler → Mapper run pausing at `TASK_STATE_INPUT_REQUIRED` |
| `/api/runs/{run_id}/preview` | `POST` | Deterministic Decimal **Live EBITDA Decision Impact Preview** & live SHA-256 digest |
| `/api/runs/{run_id}/approve` | `POST` | Records `ApprovedMapping vN` and resumes Reconciler → Verifier/Reporter |
| `/api/companies/{id}/baseline` · `/lineage` | `GET` | Certified KPI baseline (HTTP `403` before approval) & right-hand Lineage Drawer (`ontology` + `SQL` + `source rows`) |
| `/api/companies/{id}/memo` · `/memo.md` | `GET` | Grounded Operating Partner memo JSON & `.md` file download (HTTP `403` before approval) |
| `/api/playbook/acquisition-2` | `POST` | Runs Acquisition #2 (**Southridge Logistics**) and returns reused ontology/rules vs. new approvals needed |
| `/mcp` | `POST` | **Stateless Streamable HTTP MCP** (`tools/list`, `tools/call` across 9 governed tools; `X-MCP-Session-Mode: stateless-disabled`) |
| `/.well-known/agent-card.json` · `/a2a/{role}/.well-known/agent-card.json` | `GET` | A2A 1.0.0 Directory Card & 4 Pydantic-validated role Agent Cards (`profiler`, `mapper`, `reconciler`, `verifier_reporter`) |
| `/a2a/{role}` | `POST` | A2A 1.0.0 JSON-RPC (`SendMessage`, `GetTask`) |

---

## Databricks Free Edition Setup & Fallbacks Actually Used

Step 0 probe results are documented in [docs/free_edition_probe.md](docs/free_edition_probe.md):

| Capability | Live Free Edition Probe | Active Fallback / Posture |
|---|---|---|
| **Unity Catalog (`workspace`)** | **PASS** (`workspace` catalog + schema creation succeeded) | Local SQLite catalog mirror for offline CI/dev |
| **UC Metric Views (`WITH METRICS`)** | **PASS** (`CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML` succeeded) | Committed UC Metric View specs (`semantic/metric_views/*.yaml`) **and** identical-name standard SQL views (`semantic/sql/views.sql`) for SQLite/fallback |
| **Genie / Unity Ontology APIs** | **PARTIAL** (`/genie/spaces` & `/knowledge/pages` 200; `/knowledge/domains` 404) | Committed sanitized `ontology/pe_forensic_ontology.yaml` + `gold.ontology_concepts` table |
| **Unity AI Gateway (`system.ai.*`)** | **PASS** (11 model services listed; live call to `system.ai.llama-4-maverick` HTTP 200) | Deterministic rule-based Pydantic fallback when offline/unconfigured; **zero LLM arithmetic in both modes** |
| **MLflow Tracing** | **FALLBACK** (`mlflow` optional dependency not in base venv) | Structured JSON trace spans exported per run to `outputs/<company>/traces/` + `agent_state` |

### Deploy to Databricks Free Edition

```bash
export DATABRICKS_HOST="https://<your-workspace>.cloud.databricks.com"
databricks auth login --host "$DATABRICKS_HOST"
databricks bundle validate -t free
databricks bundle deploy -t free
```

This deploys under `workspace.slategrey`: managed volume `raw_exports`, 4 serverless jobs, and **one** Databricks App (`slategrey-pe-accelerator` via `app.yaml`) serving the React VP UI (`/`), `/mcp`, and `/a2a/<role>`. *(Free Edition apps stop automatically 24 hours after deploy; re-run `databricks bundle deploy -t free` or start the app in the workspace UI to wake it.)*

---

## Enterprise Scale Path (Beyond Free Edition)

1. **Unity Ontology Pages & Domains:** Replicate `ontology/pe_forensic_ontology.yaml` directly into Unity Ontology Domains/Pages across fund-level workspaces (already sanitized of company evidence).
2. **Genie Agents:** Bind Genie Spaces to governed UC Metric Views (`mv_revenue`, `mv_gross_margin`, `mv_ebitda`, `mv_top10_concentration`, `mv_pipeline_coverage`) and `v_governed_monthly_dso` for ad-hoc Operating Partner Q&A with guaranteed semantic consistency.
3. **Unity AI Gateway Governance:** Route all `propose()` calls through managed Unity Gateway endpoints with PII/injection guardrails, rate limits, fallback routing, and automatic Inference Tables logging every proposal envelope for audit.
4. **Registered MCP Services & Multi-PortCo Lakehouse:** Register `/mcp` in Unity Catalog as a governed MCP service, enforce row-level security / separate catalogs per portfolio company (`company_id` tenant isolation), and orchestrate Acquisitions #3..N with Delta Live Tables / Serverless Workflows.

---

## Time Spent (Honest Breakdown)

Total focused engineering time: **~6.5 hours** across four structured build phases using Antigravity (`agy` CLI) with human architectural review and verification at each gate:

| Phase | Scope | Time |
|---|---|---:|
| **Phase 1 · Foundation & Data Forensics** | Step 0 Databricks Free Edition probe, ontology design, August vertical slice, deterministic `Decimal` KPI & lineage core, Northbeam & Southridge datasets/tests | ~2.0 hrs |
| **Phase 2 · Protocols, Orchestration & Bundle** | Stateless MCP (`/mcp`), A2A 1.0.0 role servers (`/a2a/*`), Unity Gateway adapter, explicit state machine + repair circuit breaker, MLflow JSON tracing, `databricks.yml` + CI | ~1.5 hrs |
| **Phase 3 · Editorial 4-Step VP App UI** | Thin FastAPI UI endpoints (`ui_api.py`), bespoke editorial React 19 + TypeScript 4-step app, live EBITDA impact preview, lineage drawer, Acquisition #2 playbook UI | ~1.5 hrs |
| **Phase 4 · Verification, Reuse, Deck & Ship** | `$0.01` & offsetting-zero failed-control replays (which caught and hardened a real `verify_run` gap), Southridge reuse doc, prompt history, README, 7-slide deck, hygiene & live Free Edition deploy | ~1.5 hrs |

[^1]: Because model calls target a Unity Gateway model-service name (`system.ai.<model>`), the backing model can be swapped to any Databricks-hosted open-weight model or OpenAI-compatible endpoint (e.g., NVIDIA NIM) without changing orchestration.
