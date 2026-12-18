# KPI Baseline — Southridge Logistics

- **Portfolio Company:** `southridge` (Southridge Logistics)
- **Mapping Status:** `awaiting_approval` | **Approval Digest:** `6211ca80a68499f7ed7d1acc9e286f57f031175b21e6c2cefbe930086a7fb491`
- **Period Covered:** `2026-09` through `2026-11` (3 months)
- **Calculation Engine:** Deterministic Python `Decimal` (zero LLM arithmetic; every figure traced to `lineage.csv`)

## Executive Summary (TTM & Point-in-Time KPIs)

| KPI | Ontology Concept ID | Frequency | Baseline Value | Notes & Policy Basis |
|---|---|---|---|---|
| **TTM Revenue** | `pe.kpi.monthly_revenue` | TTM (sum of 3 months) | **$1,800,000.00** | Billing system of record (non-void); monthly sum = $1,800,000.00 |
| **TTM Gross Margin %** | `pe.kpi.gross_margin_pct` | TTM | **46.44%** | Gross Profit $836,000.00 / Revenue $1,800,000.00 (CoD $964,000.00) |
| **TTM EBITDA** | `pe.kpi.ebitda` | TTM | **$424,000.00 (23.56%)** | Excludes D&A and Interest; OpEx $412,000.00 after removing 1 dup GL lines |
| **Latest Month DSO (`2026-11`)** | `pe.kpi.dso` | Monthly | **38.77 days** | AR $840,000.00 / Rev $650,000.00 x 30d (sensitivity incl. blank-`paid_date` paid invoices: 44.77 days) |
| **Top-10 Customer Concentration** | `pe.kpi.top10_customer_concentration` | Once (TTM) | **100.00%** | Top-10 resolved revenue $1,800,000.00 / $1,800,000.00 (unmerged raw: 100.00%) |
| **Q1 2027 Pipeline Coverage (Reported Policy: `exclude_quarantined_and_renewals`)** | `pe.kpi.pipeline_coverage` | Once (Q1 2027) | **1.00x** | Reported: $2,000,000.00 / $2,000,000.00. Both variants shown below. |

## Monthly KPI Series (Revenue, Gross Margin %, EBITDA, DSO)

| Period | Days | Monthly Revenue | Cost of Delivery | Gross Margin % | OpEx | EBITDA | EBITDA % | Month-End AR | DSO (Days) | DSO Sensitivity (Incl. Null Paid Date) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `2026-09` | 30 | $550,000.00 | $305,000.00 | 44.55% | $135,000.00 | $110,000.00 | 20.00% | $420,000.00 | 22.91 | 30.00 |
| `2026-10` | 31 | $600,000.00 | $322,000.00 | 46.33% | $137,000.00 | $141,000.00 | 23.50% | $600,000.00 | 31.00 | 37.72 |
| `2026-11` | 30 | $650,000.00 | $337,000.00 | 48.15% | $140,000.00 | $173,000.00 | 26.62% | $840,000.00 | 38.77 | 44.77 |
| **TTM / Total** | — | **$1,800,000.00** | **$964,000.00** | **46.44%** | **$412,000.00** | **$424,000.00** | **23.56%** | — | — | — |

## Monthly GL-to-Billing Revenue Reconciliation

Invoice IDs are parsed strictly from GL descriptions (`Invoice <ID>`) and matched on `(invoice_id, period, amount)` including multiplicity (never by amount alone). No automatic accounting adjustment is posted.

| Period | GL Revenue | Billing Revenue (Non-Void) | Gross Difference | Matched Invoices | Explained Manual Accrual | Unexplained Invoiced Residual |
|---|---:|---:|---:|---:|---:|---:|
| `2026-09` | $550,000.00 | $550,000.00 | $0.00 | 3 ($550,000.00) | $0.00 | $0.00 |
| `2026-10` | $645,000.00 | $600,000.00 | $45,000.00 | 3 ($600,000.00) | `SR-JE-1015` ($45,000.00) | $0.00 |
| `2026-11` | $650,000.00 | $650,000.00 | $0.00 | 3 ($650,000.00) | $0.00 | $0.00 |

### Controller Decision Note (`2026-10` Variance)
- **Finding:** In 2026-10, GL revenue ($645,000.00) exceeds non-void billing ($600,000.00) by $45,000.00. All 3 invoiced GL lines match non-void billing invoices 1-for-1 on (invoice_id, period, amount) with $0.00 unexplained invoiced residual. The entire $45,000.00 gross difference is isolated to manual unbilled accrual entry SR-JE-1015 ($45,000.00: Manual JE - accrue Summit peak surcharge (pending addendum)). Yes — you may use the invoiced figure ($600,000.00) for the approved invoiced-revenue baseline while keeping the $45,000.00 gross difference and unbilled accrual visibly disclosed pending controller SOW review.
- **Accounting Posture:** NO AUTOMATIC ACCOUNTING ADJUSTMENT POSTED; NO REVENUE RECOGNITION ASSERTED. Controller review of signed SOW / ASC 606 delivery evidence is required before deciding whether the manual unbilled accrual belongs in recognized revenue. Under the approved KPI policy (billing is system of record for invoiced revenue), report the verified invoiced baseline and present the unbilled accrual separately.

## Top-10 Customer Concentration (Reported Once — Full Period)

- **Canonical Resolved Top-10 Concentration:** **100.00%** ($1,800,000.00 / $1,800,000.00)
- **Unmerged Raw Top-10 Concentration (for comparison):** 100.00%

| Rank | Canonical Customer | TTM Invoiced Revenue | Share of Total |
|---:|---|---:|---:|
| 1 | Summit Retail Corp. | $780,000.00 | 43.33% |
| 2 | Cascade Cold Chain | $580,000.00 | 32.22% |
| 3 | Piedmont Hardware | $290,000.00 | 16.11% |
| 4 | Blue Ridge Grocers | $150,000.00 | 8.33% |

## Q1 2027 Pipeline Coverage (Reported Once)

- **Q1 2027 New Bookings Target:** $2,000,000.00
- **Quarantined Opportunities Excluded from Both Policies:** `SR-OPP-104` ($1,500,000.00)
- **Flagged Q1 2027 Renewal Opportunities:** 1 deals totaling $600,000.00

| Policy Variant | Open Q1 2027 Pipeline | Target | Coverage Ratio | Active Policy? |
|---|---:|---:|---:|---|
| `exclude_quarantined_only` (excludes only quarantined injection record) | $2,600,000.00 | $2,000,000.00 | **1.30x** | no |
| `exclude_quarantined_and_renewals` (also excludes 1 Q1 2027 renewals) | $2,000,000.00 | $2,000,000.00 | **1.00x** | YES |

## Source Row Lineage Verification

Every KPI above is backed by deterministic source-row provenance written to `lineage.csv` (75 total lineage rows):

| KPI ID | Lineage Row Count | Source Systems |
|---|---:|---|
| `dso` | 9 | `billing_invoices` |
| `ebitda` | 27 | `billing_invoices`, `gl_export` |
| `gross_margin_pct` | 18 | `billing_invoices`, `gl_export` |
| `monthly_revenue` | 9 | `billing_invoices` |
| `pipeline_coverage` | 3 | `crm_opportunities` |
| `top10_customer_concentration` | 9 | `billing_invoices` |
