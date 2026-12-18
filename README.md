# Slate Grey Capital — PE Post-Close Portfolio Accelerator

A 4-step Quality of Earnings web application on Databricks that turns messy post-close General Ledger, Billing, and CRM exports into a human-approved, audit-traced KPI baseline—and replays the same rules across subsequent acquisitions without rewriting code.

> **Core rule:** AI proposes account mappings and drafts narratives; deterministic `Decimal` accounting code calculates every dollar, verifies every tie-out, and locks publication behind explicit human sign-off.

![Certified KPI Baseline with Lineage Drawer open](docs/images/step3-lineage-drawer.png)
*Step 3 — Certified KPI Baseline for Northbeam Services with the right-hand Lineage Drawer showing the ontology definition, governed SQL (`mv_ebitda`), and supporting source invoices. See all 7 screens—including live **Genie Ontology Coverage**—in the **[App Tour & Screenshots Guide](docs/app-tour.md)**.*

---

## Why This Architecture Works

Most AI analytics demos wire a single prompt to raw CSVs and hope the math holds. This accelerator separates **meaning**, **tools**, and **agent roles** across three open, governed Databricks standards:

- **Databricks Genie Ontology (17 Published Knowledge Pages · 35 Concepts)** — Reusable PE KPIs and forensic controls live as governed Knowledge Pages (`/api/2.0/knowledge/pages`) with zero company evidence, powering both the **Slate Grey Genie Space** and live agent lookups across Acquisition #1, #2, and #N.
- **Stateless MCP (`2026-07-28`, Zero Sessions)** — Every agent accesses ontology definitions, profiling, deterministic `Decimal` KPI calculation, and row-level lineage exclusively through 9 stateless HTTP tools on `/mcp`—horizontally scalable, replayable, and auditable.
- **A2A `1.0.0` Role Isolation + Live Unity AI Gateway** — Four isolated A2A role servers (`profiler`, `mapper`, `reconciler` [0 LLM], `verifier_reporter`) call free Databricks AI Gateway models (`system.ai.llama-4-maverick` with fallback) strictly for structured proposals, halting at `TASK_STATE_INPUT_REQUIRED` until a VP locks the SHA-256 approval digest.

*Inspect all three live in **[Engineer Dashboard (`/engineer`)](docs/app-tour.md#genie-ontology-coverage)** or read **[docs/architecture.md](docs/architecture.md)**.*

---

## How It Works

1. **Ingest & Triage** — Separates routine cleanups (*Fixed Automatically*) from accounting/commercial judgment calls (*Needs Your Decision*), quarantines prompt-injection payloads, and keeps Steps 3–4 locked.
2. **Review & Approve Mapping** — Lets a VP or Controller edit COA groupings, customer merges, and policies while previewing exact EBITDA dollar impact and a live SHA-256 approval digest before locking sign-off.
3. **Certified KPI Baseline & Lineage** — Unlocks board-ready Revenue, Gross Margin, EBITDA, DSO, Top-10 Concentration, Pipeline Coverage, and a GL-to-billing bridge where clicking any number opens its SQL and source rows.
4. **Operating Partner Memo & Repeatability** — Exports a grounded executive memo and replays the same ontology and controls on **Acquisition #2 (Southridge Logistics)** with strict tenant isolation.

*See screen-by-screen screenshots, UI components, and the 60-second walkthrough in **[docs/app-tour.md](docs/app-tour.md)**.*

---

## Quickstart

Run locally in 30 seconds (no Databricks account required):

```bash
git clone https://github.com/TechR10n/slategrey.git
cd slategrey
uv sync --extra dev
uv run slategrey serve --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** for the VP workspace, or **http://127.0.0.1:8000/engineer** for the AI Engineer & Protocol Console.

Deploying to your own Databricks workspace takes two commands (`databricks auth login` + `databricks bundle deploy -t free`) — see **[Databricks Deployment & Workspace Guide](docs/databricks.md)**.

---

## Verified Results (Northbeam Services · Dec 2025 – Nov 2026)

| KPI | Verified Figure | Key Reconciliation Detail |
|---|---:|---|
| **TTM Revenue** | **$30,263,450.00** | 12-month non-void billing sum; `$0.00` unexplained residual across all 12 months |
| **TTM Gross Margin %** | **38.41%** | Gross Profit `$11,624,314.49` / Revenue `$30,263,450.00` |
| **TTM EBITDA** | **$5,393,858.17 (17.82%)** | Removes 5 confirmed duplicate GL expense lines (`$535,736.15`) |
| **Nov 2026 DSO** | **57.34 days** | Sensitivity including 2 paid invoices missing `paid_date`: `58.16 days` |
| **Top-10 Concentration** | **52.20%** | After resolving `Pinecrest Health → Pinecrest Health Partners` (raw `49.22%`) |
| **Q1 2027 Pipeline Coverage** | **1.82x** / **2.30x** | `1.82x` net-new excl. 5 Q1 renewals; `2.30x` excl. quarantined `OPP-3185` only |
| **Aug 2026 GL-to-Billing Bridge** | **$186,400.00 diff / $0.00 residual** | Isolated to manual unbilled accrual `JE-70443` disclosed separately |

Inspect all committed outputs for **Acquisition #1 (Northbeam)** and **Acquisition #2 (Southridge)** in **[docs/verification.md](docs/verification.md#committed-deliverables)**.

---

## Explore Deeper

| Topic | Start Here | What's Inside |
|---|---|---|
| **App Tour & Navigation** | **[docs/app-tour.md](docs/app-tour.md)** | Screenshots of all 4 steps, Lineage Drawer, `/engineer` console, navigation map, and 60-second demo script |
| **Architecture & Protocols** | **[docs/architecture.md](docs/architecture.md)** | System diagram, ontology core, A2A 1.0.0 role servers, stateless MCP, Unity AI Gateway, SHA-256 governance, and HTTP endpoints |
| **Databricks & Workspace UI** | **[docs/databricks.md](docs/databricks.md)** | 2-command bundle deploy, Unity Catalog Metric Views, where to click in Databricks UI, live MLflow tracing, and enterprise scale path |
| **Tests, Controls & Outputs** | **[docs/verification.md](docs/verification.md)** | Running the 29-test suite, failed-control replays, committed Northbeam/Southridge deliverables, and build breakdown |
| **Acquisition #2 Reuse** | **[docs/reuse.md](docs/reuse.md)** | Exact breakdown of what transferred to Southridge Logistics unchanged vs. what paused for VP approval |
| **Decks & R&D History** | **[Sales Deck (PDF)](docs/sales_deck.pdf)** · **[Architecture Deck (PDF)](docs/engineering_deck.pdf)** | Plus the **[Engineering Lab Notebook (PDF)](docs/engineering_lab_notebook.pdf)** and **[Prompts & Trace Catalog](prompts/README.md)** |
