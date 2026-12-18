# Slate Grey Capital — PE Day-1 Portfolio Accelerator

Clean, ontology-grounded **Day-1 Quality of Earnings (QoE) & KPI Baseline Accelerator** built for **Slate Grey Capital** on **Databricks Free Edition**, covering Acquisition #1 (**Northbeam Services**) and Acquisition #2 (**Southridge Logistics**) inside **one** unified Databricks App serving an editorial 4-step VP web UI (`/`), Stateless MCP (`/mcp`), and A2A 1.0.0 role servers (`/a2a/<role>`).

> **Core Invariant:** *Models propose, deterministic code validates. LLMs never compute KPIs, totals, or adjusting journal entries.*

---

## Try It Now (Pitch Deck · Local 30-Second Backup · Live Databricks Deploy)

- **Executive Pitch & Architecture Deck (PDF):** [docs/deck.pdf](docs/deck.pdf) *(inline-viewable on GitHub; also available as [docs/deck.md](docs/deck.md) & [docs/deck.html](docs/deck.html))*

### Option A — Run Locally on Your Machine in 30 Seconds (Zero Databricks Setup Required)

```bash
git clone https://github.com/TechR10n/slategrey.git
cd slategrey
uv sync --extra dev
uv run slategrey serve --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000 in your browser
```

### Option B — Deploy Live to Your Own Databricks Workspace (2 Commands)

*(Databricks Apps enforce workspace OAuth and cannot be exposed anonymously; deploying to your own Databricks Free Edition or enterprise workspace takes ~60 seconds.)*

```bash
databricks auth login --host "https://<your-workspace>.cloud.databricks.com"
databricks bundle deploy -t free && databricks bundle run slategrey_app -t free
```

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

**Governance, Verification & Presentation Artifacts:**
- **Verification & Failed-Control Replay Report:** [outputs/verification.md](outputs/verification.md)
- **Sanitized PE & Forensic Ontology:** [ontology/pe_forensic_ontology.yaml](ontology/pe_forensic_ontology.yaml)
- **Acquisition #2 Reuse Analysis:** [docs/reuse.md](docs/reuse.md)
- **Databricks Free Edition Capability Probe:** [docs/free_edition_probe.md](docs/free_edition_probe.md)
- **Executive Presentation Deck (7 Slides):** [docs/deck.pdf](docs/deck.pdf) (PDF) · [docs/deck.md](docs/deck.md) (Marp Markdown) · [docs/deck.html](docs/deck.html) (standalone editorial HTML deck)
- **Prompt Evolution & Runtime Prompts:** [prompts/build/](prompts/build/) (incl. [v1 → v2 Mapper Evolution](prompts/build/mapper_prompt_v1_vs_v2.md)) · [prompts/runtime/](prompts/runtime/)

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
| **VP Web UI** | `/` + `/api/*` (same FastAPI app) | Thin editorial 4-step React UI: Ingest & Triage → Review & Approve Mapping (live EBITDA preview) → Reconciled KPI Baseline & Lineage Drawer → Operating Partner Memo & Acquisition #2 Playbook. |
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
4. **0:50–1:00 · Step 4 (Operating Partner Memo & Acquisition #2):** Advance to Step 4, export the grounded Markdown memo, and click **Run Playbook on Acquisition #2 (Southridge Logistics)** to see all 9 forensic concepts & 6 KPIs reused with zero code changes while Southridge's 10 logistics GL accounts, `Summit Retail → Summit Retail Corp.`, and `$2.0M` bookings target pause for fresh VP sign-off.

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
