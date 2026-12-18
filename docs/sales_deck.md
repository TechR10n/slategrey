---
marp: true
theme: default
paginate: true
backgroundColor: "#f8f6f1"
color: "#17191c"
---

# Turn Every Post-Close Spreadsheet Fire Drill Into a Certified KPI Baseline
### Databricks PE Post-Close Portfolio Accelerator — Executive Sales Overview

When a private equity firm acquires a new portfolio company, leadership waits weeks for trustworthy revenue, EBITDA, cash collection, and pipeline numbers. Our Databricks PE Post-Close Accelerator delivers an audit-ready Quality of Earnings baseline in days—with full Controller sign-off and instant drill-down to every source invoice.

- **$535,736** in hidden duplicate expenses caught on Acquisition #1 (Northbeam Services), lifting TTM EBITDA cleanly to **$5.39M**.
- **$0.00** unexplained revenue error across all 12 months—isolating a **$186,400** unbilled accrual for Controller review instead of guessing.
- **100%** of forensic checks reused with zero rework on Acquisition #2 (Southridge Logistics).

---

## Why Post-Close Portfolio Reporting Breaks Down After Every Acquisition

1. **Hidden Earnings & Cash Distortions:** Inconsistent date formats hide duplicate vendor bills. Voided invoices inflate sales. Paid bills missing payment dates skew working-capital DSO.
2. **Unreconciled Revenue & Risk Blind Spots:** Accounting ledgers disagree with customer billing due to manual accruals. One major client spelled two ways understates concentration risk. Existing-customer renewals sit inside "new sales" pipeline.
3. **Zero Repeatability or Audit Trail:** Manual Excel models break the moment a Controller updates a file, forcing analysts to rebuild formulas from scratch on every new deal.

---

## Northbeam's Data Problems — And How Our Accelerator Resolves Them

| Northbeam Data Problem | Business Impact | Handling | How What We Built Resolves It |
|---|---|---|---|
| **5 duplicate expenses** hidden behind mixed dates (274 non-standard dates) | Understated EBITDA by **$535,736** | Fixed Auto | Standardizes every date before matching duplicates, removes repeated costs cleanly (EBITDA → **$5.39M**), and retains both entry IDs for audit review. |
| **2 voided & reissued invoices** in billing history | Would overstate sales & AR by **$174,400** | Fixed Auto | Excludes void invoices from revenue, DSO, and concentration while linking each void to its replacement invoice. |
| **August ledger exceeds billing** by $186,400 (`JE-70443`) | **$186,400** cut-off dispute | VP / Controller | Matches all 35 August invoices 1-for-1 (**$0.00** unexplained gap), isolates the unbilled accrual separately for SOW review, and **never** books an automatic adjustment. |
| **Customer name drift** (`Pinecrest Health` vs `Partners`) | Masked **2.98%** concentration risk | VP Sign-Off | Proposes a 1-to-1 merge for VP approval, revealing true Top-10 concentration (**52.20%** vs. 49.22%) without double-counting revenue. |
| **5 Q1 renewals** in new-bookings pipeline + **tampered CRM note** ($2.4M) | Inflated raw coverage to **2.98x** ($10.45M / $3.5M) vs **1.82x** net-new | Quarantine + Policy | Automatically quarantines the suspicious $2.4M deal ($10.45M → $8.05M = **2.30x**); lets the VP choose **2.30x** (all open) or **1.82x** ($6.36M net-new) with both figures visible. |
| **2 paid invoices** missing payment dates + **32 non-standard GL accounts** | DSO uncertainty (**$74,250**) | VP Sign-Off | Maps all 32 accounts into standard PE P&L lines for VP edit/approval and discloses exact Nov DSO under both policies (**57.34** vs. **58.16** days). |

---

## Four Calm Steps — Designed for a VP of Operations, Not Engineers

1. **Ingest & Triage:** Plain-English summary of GL, billing, and CRM files separating routine fixes from judgment calls—expanding to exact raw source rows.
2. **Review & Lock:** Edit account mappings, customer merges, or policies and watch a **Live EBITDA Impact Preview** update to the penny. Final KPIs remain locked until your VP signs off.
3. **Certified Baseline:** Board-ready 12-month Revenue, Gross Margin, EBITDA, DSO, Top-10, Pipeline, and GL-to-billing bridge. Click any number to inspect supporting invoices and ledger entries.
4. **Memo & Replay:** Export an Operating Partner memo in one click, then replay the exact same playbook on Acquisition #2.

> **Powered by Open, Governed Databricks Standards:** Firm-wide PE rules live in **Databricks Genie Ontology** (17 published Knowledge Pages + a live Genie Space), agents access governed tools over **Stateless MCP**, and isolated **A2A 1.0.0** specialist roles pause for VP sign-off—so every future acquisition reuses the exact same rules with zero black-box AI math. Even a **$0.01** post-approval invoice edit—or two offsetting errors that cancel to zero—automatically pauses publication and keeps your last approved baseline intact.

---

## Build Once on Deal #1 — Reuse Across Every Future Acquisition

- **Proven on Acquisition #2 (Southridge Logistics):** All 9 forensic checks and all 6 KPI definitions ran untouched—immediately catching a $94k duplicate expense, a $45k unbilled accrual, a void invoice, and a $1.5M tampered CRM deal, while keeping Southridge's data completely isolated and gated for fresh Controller approval.
- **Multi-Stage Portfolio Value:**
  - **Weeks 1–2:** Certified Post-Close QoE baseline
  - **Days 30–90:** Automated monthly close bridges & working-capital visibility
  - **Portfolio-Wide:** One standard KPI lens across every acquisition for board packs and exit-ready data rooms

---

## Low-Risk 2-Week Pilot — Why Partner With Us

- **Week 1 · Deploy & Triage:** Stand up inside your Databricks workspace (data never leaves your environment), ingest PortCo #1 exports, and review every finding.
- **Week 2 · Certify & Scale:** Guide Controller sign-off, deliver the certified KPI baseline + Operating Partner memo, and hand over the repeatable playbook for Acquisition #2.
- **Why Us:** Already working (not slideware)—live Databricks App, **Genie Ontology Knowledge Pages**, **Stateless MCP**, **A2A 1.0.0** role isolation, and free Databricks AI Gateway models, paired with finance-first audit discipline and zero black-box AI math.

- **Try Live / Repo:** `https://github.com/TechR10n/slategrey`
- **Engineering Architecture Deck:** `https://github.com/TechR10n/slategrey/blob/main/docs/engineering_deck.pdf`
