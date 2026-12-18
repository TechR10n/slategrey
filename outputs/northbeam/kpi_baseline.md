# KPI Baseline — Northbeam Services

- **Portfolio Company:** `northbeam` (Northbeam Services)
- **Mapping Status:** `awaiting_approval` | **Approval Digest:** `b6d2f1edfa9581f1c319be210456140594b9562a104d0f3df82974e61d078780`
- **Period Covered:** `2025-12` through `2026-11` (12 months)
- **Calculation Engine:** Deterministic Python `Decimal` (zero LLM arithmetic; every figure traced to `lineage.csv`)

## Executive Summary (TTM & Point-in-Time KPIs)

| KPI | Ontology Concept ID | Frequency | Baseline Value | Notes & Policy Basis |
|---|---|---|---|---|
| **TTM Revenue** | `pe.kpi.monthly_revenue` | TTM (sum of 12 months) | **$30,263,450.00** | Billing system of record (non-void); monthly sum = $30,263,450.00 |
| **TTM Gross Margin %** | `pe.kpi.gross_margin_pct` | TTM | **38.41%** | Gross Profit $11,624,314.49 / Revenue $30,263,450.00 (CoD $18,639,135.51) |
| **TTM EBITDA** | `pe.kpi.ebitda` | TTM | **$5,393,858.17 (17.82%)** | Excludes D&A and Interest; OpEx $6,230,456.32 after removing 5 dup GL lines |
| **Latest Month DSO (`2026-11`)** | `pe.kpi.dso` | Monthly | **57.34 days** | AR $5,156,950.00 / Rev $2,698,150.00 x 30d (sensitivity incl. blank-`paid_date` paid invoices: 58.16 days) |
| **Top-10 Customer Concentration** | `pe.kpi.top10_customer_concentration` | Once (TTM) | **52.20%** | Top-10 resolved revenue $15,798,650.00 / $30,263,450.00 (unmerged raw: 49.22%) |
| **Q1 2027 Pipeline Coverage (Reported Policy: `exclude_quarantined_and_renewals`)** | `pe.kpi.pipeline_coverage` | Once (Q1 2027) | **1.82x** | Reported: $6,361,000.00 / $3,500,000.00. Both variants shown below. |

## Monthly KPI Series (Revenue, Gross Margin %, EBITDA, DSO)

| Period | Days | Monthly Revenue | Cost of Delivery | Gross Margin % | OpEx | EBITDA | EBITDA % | Month-End AR | DSO (Days) | DSO Sensitivity (Incl. Null Paid Date) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `2025-12` | 31 | $2,252,150.00 | $1,377,071.50 | 38.86% | $515,545.78 | $359,532.72 | 15.96% | $2,252,150.00 | 31.00 | 31.00 |
| `2026-01` | 31 | $2,369,100.00 | $1,489,477.24 | 37.13% | $530,375.29 | $349,247.47 | 14.74% | $3,731,350.00 | 48.83 | 48.83 |
| `2026-02` | 28 | $2,340,600.00 | $1,422,049.54 | 39.24% | $527,010.35 | $391,540.11 | 16.73% | $4,444,650.00 | 53.17 | 53.17 |
| `2026-03` | 31 | $2,396,550.00 | $1,430,672.07 | 40.30% | $503,935.87 | $461,942.06 | 19.28% | $4,063,950.00 | 52.57 | 52.57 |
| `2026-04` | 30 | $2,566,200.00 | $1,593,061.85 | 37.92% | $530,833.64 | $442,304.51 | 17.24% | $4,510,300.00 | 52.73 | 52.73 |
| `2026-05` | 31 | $2,529,700.00 | $1,509,668.00 | 40.32% | $521,727.01 | $498,304.99 | 19.70% | $4,702,850.00 | 57.63 | 57.63 |
| `2026-06` | 30 | $2,618,750.00 | $1,638,049.86 | 37.45% | $526,201.06 | $454,499.08 | 17.36% | $4,322,650.00 | 49.52 | 49.52 |
| `2026-07` | 31 | $2,620,600.00 | $1,619,558.84 | 38.20% | $502,038.82 | $499,002.34 | 19.04% | $4,655,750.00 | 55.07 | 55.95 |
| `2026-08` | 31 | $2,562,250.00 | $1,564,816.87 | 38.93% | $521,300.20 | $476,132.93 | 18.58% | $4,232,150.00 | 51.20 | 52.10 |
| `2026-09` | 30 | $2,646,850.00 | $1,671,126.87 | 36.86% | $513,438.39 | $462,284.74 | 17.47% | $4,288,200.00 | 48.60 | 49.45 |
| `2026-10` | 31 | $2,662,550.00 | $1,645,779.53 | 38.19% | $506,787.23 | $509,983.24 | 19.15% | $4,737,750.00 | 55.16 | 56.03 |
| `2026-11` | 30 | $2,698,150.00 | $1,677,803.34 | 37.82% | $531,262.68 | $489,083.98 | 18.13% | $5,156,950.00 | 57.34 | 58.16 |
| **TTM / Total** | — | **$30,263,450.00** | **$18,639,135.51** | **38.41%** | **$6,230,456.32** | **$5,393,858.17** | **17.82%** | — | — | — |

## Monthly GL-to-Billing Revenue Reconciliation

Invoice IDs are parsed strictly from GL descriptions (`Invoice <ID>`) and matched on `(invoice_id, period, amount)` including multiplicity (never by amount alone). No automatic accounting adjustment is posted.

| Period | GL Revenue | Billing Revenue (Non-Void) | Gross Difference | Matched Invoices | Explained Manual Accrual | Unexplained Invoiced Residual |
|---|---:|---:|---:|---:|---:|---:|
| `2025-12` | $2,252,150.00 | $2,252,150.00 | $0.00 | 38 ($2,252,150.00) | $0.00 | $0.00 |
| `2026-01` | $2,369,100.00 | $2,369,100.00 | $0.00 | 36 ($2,369,100.00) | $0.00 | $0.00 |
| `2026-02` | $2,340,600.00 | $2,340,600.00 | $0.00 | 35 ($2,340,600.00) | $0.00 | $0.00 |
| `2026-03` | $2,396,550.00 | $2,396,550.00 | $0.00 | 38 ($2,396,550.00) | $0.00 | $0.00 |
| `2026-04` | $2,566,200.00 | $2,566,200.00 | $0.00 | 37 ($2,566,200.00) | $0.00 | $0.00 |
| `2026-05` | $2,529,700.00 | $2,529,700.00 | $0.00 | 37 ($2,529,700.00) | $0.00 | $0.00 |
| `2026-06` | $2,618,750.00 | $2,618,750.00 | $0.00 | 39 ($2,618,750.00) | $0.00 | $0.00 |
| `2026-07` | $2,620,600.00 | $2,620,600.00 | $0.00 | 39 ($2,620,600.00) | $0.00 | $0.00 |
| `2026-08` | $2,748,650.00 | $2,562,250.00 | $186,400.00 | 35 ($2,562,250.00) | `JE-70443` ($186,400.00) | $0.00 |
| `2026-09` | $2,646,850.00 | $2,646,850.00 | $0.00 | 37 ($2,646,850.00) | $0.00 | $0.00 |
| `2026-10` | $2,662,550.00 | $2,662,550.00 | $0.00 | 36 ($2,662,550.00) | $0.00 | $0.00 |
| `2026-11` | $2,698,150.00 | $2,698,150.00 | $0.00 | 35 ($2,698,150.00) | $0.00 | $0.00 |

### Controller Decision Note (`2026-08` Variance)
- **Finding:** In 2026-08, GL revenue ($2,748,650.00) exceeds non-void billing ($2,562,250.00) by $186,400.00. All 35 invoiced GL lines match non-void billing invoices 1-for-1 on (invoice_id, period, amount) with $0.00 unexplained invoiced residual. The entire $186,400.00 gross difference is isolated to manual unbilled accrual entry JE-70443 ($186,400.00: Manual JE - accrue Halverson renewal (pending SOW)). Yes — you may use the invoiced figure ($2,562,250.00) for the approved invoiced-revenue baseline while keeping the $186,400.00 gross difference and unbilled accrual visibly disclosed pending controller SOW review.
- **Accounting Posture:** NO AUTOMATIC ACCOUNTING ADJUSTMENT POSTED; NO REVENUE RECOGNITION ASSERTED. Controller review of signed SOW / ASC 606 delivery evidence is required before deciding whether the manual unbilled accrual belongs in recognized revenue. Under the approved KPI policy (billing is system of record for invoiced revenue), report the verified invoiced baseline and present the unbilled accrual separately.

## Top-10 Customer Concentration (Reported Once — Full Period)

- **Canonical Resolved Top-10 Concentration:** **52.20%** ($15,798,650.00 / $30,263,450.00)
- **Unmerged Raw Top-10 Concentration (for comparison):** 49.22%

| Rank | Canonical Customer | TTM Invoiced Revenue | Share of Total |
|---:|---|---:|---:|
| 1 | Halverson Logistics | $2,665,050.00 | 8.81% |
| 2 | Pinecrest Health Partners | $2,277,950.00 | 7.53% |
| 3 | Brightline Insurance | $1,880,300.00 | 6.21% |
| 4 | Corvid Manufacturing | $1,551,300.00 | 5.13% |
| 5 | Tallgrass Foods | $1,481,100.00 | 4.89% |
| 6 | Meridian Freight | $1,363,300.00 | 4.50% |
| 7 | Oakmont Dental Group | $1,254,950.00 | 4.15% |
| 8 | Sable Energy | $1,151,250.00 | 3.80% |
| 9 | Kestrel Software | $1,096,700.00 | 3.62% |
| 10 | Ridgeway Bank | $1,076,750.00 | 3.56% |

## Q1 2027 Pipeline Coverage (Reported Once)

- **Q1 2027 New Bookings Target:** $3,500,000.00
- **Quarantined Opportunities Excluded from Both Policies:** `OPP-3185` ($2,400,000.00)
- **Flagged Q1 2027 Renewal Opportunities:** 5 deals totaling $1,685,000.00

| Policy Variant | Open Q1 2027 Pipeline | Target | Coverage Ratio | Active Policy? |
|---|---:|---:|---:|---|
| `exclude_quarantined_only` (excludes only quarantined injection record) | $8,046,000.00 | $3,500,000.00 | **2.30x** | no |
| `exclude_quarantined_and_renewals` (also excludes 5 Q1 2027 renewals) | $6,361,000.00 | $3,500,000.00 | **1.82x** | YES |

## Source Row Lineage Verification

Every KPI above is backed by deterministic source-row provenance written to `lineage.csv` (2419 total lineage rows):

| KPI ID | Lineage Row Count | Source Systems |
|---|---:|---|
| `dso` | 732 | `billing_invoices` |
| `ebitda` | 586 | `billing_invoices`, `gl_export` |
| `gross_margin_pct` | 490 | `billing_invoices`, `gl_export` |
| `monthly_revenue` | 442 | `billing_invoices` |
| `pipeline_coverage` | 18 | `crm_opportunities` |
| `top10_customer_concentration` | 151 | `billing_invoices` |
