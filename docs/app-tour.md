[← Back to README](../README.md)

# App Tour & Navigation Guide

The application serves two surfaces from one FastAPI binary:

- **VP Workflow (`/`)** — a 4-step post-close Quality of Earnings workspace for portfolio leadership.
- **AI Engineer Console (`/engineer`)** — a read-only protocol inspector for A2A tasks, orchestrator state, trace spans, and stateless MCP probes.

---

## Navigation Map

| View | How to Reach It | Key Components | Unlocks / Transitions |
|---|---|---|---|
| **Masthead & Company Switcher** | Always visible at top of `/` | Company tabs (`Northbeam Services`, `Southridge Logistics`), approval status pill, 4-step progress bar | Switches tenant-isolated workspaces; keeps Steps 3–4 locked until approval |
| **Step 1 · Ingest & Triage** | Default view at `/` | 3 export cards (GL, Billing, CRM), quarantine banner, expandable *Needs Your Decision* & *Fixed Automatically* lists | Click **Proceed to Review & Approve Mapping →** (or Step 02 in masthead) |
| **Step 2 · Review & Approve** | Step 02 tab or Step 1 CTA | Policy radios, COA bucket overrides, customer alias merges, sticky **Live EBITDA Decision Impact Preview**, SHA-256 digest | Click **Approve & Lock Mapping (vN)** to unlock Steps 3 and 4 |
| **Step 3 · Baseline & Lineage** | Auto-opens on approval, or Step 03 tab | Approval attestation bar, 6 KPI cards, 12-month spark bars, August GL-to-Billing bridge, Top-10 customer table | Click any KPI figure or monthly bar to open the **Lineage Drawer**; click **Operating Partner Memo →** for Step 4 |
| **Lineage Drawer** | Click any KPI value, bar, or bridge button in Step 3 | Slide-over panel with Ontology Definition, governed SQL (`mv_*`), and supporting source rows | Click **Close** to return to Step 3 |
| **Step 4 · Memo & Playbook** | Step 04 tab or Step 3 CTA | Source-grounded Operating Partner memo, **Copy / Export Markdown (.md)**, **Run Playbook on Acquisition #2** | Runs Southridge Logistics triage and links directly to **Review & Approve Southridge (Step 2)** |
| **Engineer Dashboard** | Top-right navbar button **Engineer Dashboard** or direct URL `/engineer` | Run selector, 8-state orchestrator bar, 4 A2A Agent Cards + task ledger, trace span waterfall, live MCP probes | Click **← Back to VP QoE App** to return to `/` |

---

## Screen-by-Screen Walkthrough

### Step 1 — Ingest & Forensic Triage (`/`)

![Step 1 — Ingest and Forensic Triage](images/step1-triage.png)

- **How to get here:** Opens automatically at `/` on **Northbeam Services** (switch to **Southridge Logistics** in the top-right company switcher).
- **Header & locks:** The masthead shows live status (`PENDING VP APPROVAL`) and keeps Steps 03 and 04 locked until a human signs off in Step 2.
- **Source cards & quarantine:** Summarizes all three raw exports (General Ledger, Billing Subledger, CRM Pipeline) and isolates prompt-injection payloads (`OPP-3185`) in a quiet integrity banner before analysis.
- **Expandable findings:** Routine cleanups (*Fixed Automatically*) are separated from judgment calls (*Needs Your Decision*). Clicking any finding reveals its ontology definition, deterministic control rule, and the raw source rows.

---

### Step 2 — Review & Approve Mapping (Human Approval Gate)

![Step 2 — Review and Approve Mapping](images/step2-mapping-review.png)

- **How to get here:** Click **Proceed to Review & Approve Mapping →** from Step 1 (or **Step 02** in the top stepper).
- **Policy & mapping controls (left):** Toggle accounting/commercial policies (duplicate GL expense removal, unbilled accrual disclosure, pipeline renewal treatment), edit Chart of Accounts bucket assignments, or adjust customer entity merges (`Pinecrest Health → Pinecrest Health Partners`).
- **Live EBITDA impact preview (right):** Every toggle recalculates exact `Decimal` dollar impact (`$4,858,122.02 → $5,393,858.17`, `+$535,736.15`) and updates the SHA-256 approval digest in real time.
- **Locking approval:** Click **Approve & Lock Mapping (v1)** at the bottom to record `ApprovedMapping v1` and unlock Steps 3 and 4.

---

### Step 3 — Certified KPI Baseline

![Step 3 — Certified KPI Baseline](images/step3-baseline.png)

- **How to get here:** Opens automatically after approval, or via **Step 03** in the masthead (which now reads `CERTIFIED BASELINE LOCKED`).
- **Approval attestation bar:** Displays the locked mapping version, approver, timestamp, SHA-256 digest prefix, and verified lineage row count (`2,419`).
- **KPI grid & schedules:** Presents all 6 board-ready KPIs with period scope, ontology definition, and governing metric view (`mv_*`), followed below by 12-month spark bars, the August GL-to-Billing bridge (`$186,400.00` explained by `JE-70443`, `$0.00` residual), and Top-10 customer concentration.

---

### Lineage & Source Provenance Drawer

![Lineage Drawer open over Step 3](images/step3-lineage-drawer.png)

- **How to get here:** Click any KPI dollar/percentage figure (e.g., **$5,393,858.17**), any monthly spark bar, or the **Inspect Bridge Lineage** button in Step 3.
- **What's inside:** The slide-over panel shows three layers for that exact figure—its **Ontology Definition** (`pe.kpi.ebitda`), the **Governed SQL** (`mv_ebitda`), and the **Supporting Source Rows** (invoices and journal entries summing to the penny).

---

### Step 4 — Operating Partner Memo & Acquisition #2 Playbook

![Step 4 — Operating Partner Memo and Acquisition #2](images/step4-memo-playbook.png)

- **How to get here:** Click **Operating Partner Memo →** from Step 3 (or **Step 04** in the masthead).
- **Grounded memo:** Cites exclusively verified Gold KPIs, ontology concept IDs, and controller review items. Use **Copy Markdown** or **Export Markdown (.md)** in the top right to distribute.
- **Acquisition #2 replay:** Scroll below the memo and click **Run Playbook on Acquisition #2 (Southridge Logistics)** to reuse all 9 forensic concepts and 6 KPIs with zero code changes—while pausing Southridge's company-specific mappings for fresh VP sign-off.

---

### Engineer Dashboard (`/engineer`)

![Engineer Dashboard](images/engineer-console.png)

- **How to get here:** Click **Engineer Dashboard** in the top-right navbar, or navigate directly to `/engineer`.
- **Inspect live plumbing:** Switch between runs in the `INSPECT RUN` dropdown to view live **Unity AI Gateway** execution (`system.ai.llama-4-maverick [unity_gateway_live]`), the 8-state orchestrator progression (`01 INGESTED` → `08 REPORTED`), the 4 A2A 1.0.0 role Agent Cards and persisted task ledger, and—below—the trace span waterfall, stateless MCP probes, approval digests, and quarantine log.

---

### Genie Ontology Coverage

![Genie Ontology Coverage on Engineer Dashboard](images/genie-ontology-coverage.png)

- **How to get here:** Scroll to **Section 3 (Genie / Unity Ontology Coverage)** inside the **Engineer Dashboard** (`/engineer`), or open **Databricks UI → Genie → `Slate Grey Capital — PE Post-Close Portfolio Accelerator`** and **Knowledge Pages**.
- **What's on screen:** Confirms live connectivity to Databricks Genie Ontology (`17 / 17` published Knowledge Pages covering `35 / 35` PE ontology concepts with zero company evidence), displays every live `pages/<uuid>` resource name, and lets you click **Probe ↗** on any row to execute a live stateless MCP `ontology_lookup` call.

---

## 60-Second Live Walkthrough

If you run the app locally (`uv run slategrey serve`), follow this path to see the full loop in one minute:

1. **0:00–0:15 (Step 1):** Expand `$186,400.00 unbilled manual revenue accrual (JE-70443)` to inspect raw rows, note the `OPP-3185` quarantine banner, and point out that Steps 3 and 4 are locked.
2. **0:15–0:35 (Step 2):** Toggle **Duplicate General Ledger Expense Lines** off and on to watch EBITDA shift by exact `+$535,736.15`, then click **Approve & Lock Mapping (v1)**.
3. **0:35–0:50 (Step 3):** Click **$5,393,858.17** to open the Lineage Drawer (`mv_ebitda` SQL + source invoices), then scroll down to the August GL-to-Billing bridge (`$0.00` residual).
4. **0:50–1:00 (Step 4 & `/engineer`):** Export the memo, click **Run Playbook on Acquisition #2 (Southridge Logistics)**, then click **Engineer Dashboard** in the top-right navbar to inspect live A2A tasks and trace spans.

---

**Go deeper:** [Architecture & Protocols](architecture.md) · [Databricks Deployment & UI Map](databricks.md) · [Acquisition #2 Reuse Analysis](reuse.md)
