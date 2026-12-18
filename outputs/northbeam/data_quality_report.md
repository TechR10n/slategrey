# Data Quality & Forensic Audit Report — Northbeam Services

- **Portfolio Company:** `northbeam` (Northbeam Services)
- **Data Manifest SHA-256:** `013ef52a978532d3fbcceaf280b8fc5910a01bdfea31250f16ac1107a8252db7`
- **Rules Version:** `1.0.0`
- **Approval Digest SHA-256:** `b6d2f1edfa9581f1c319be210456140594b9562a104d0f3df82974e61d078780`
- **Raw Row Counts:** GL=616, Billing=444, CRM=85

## Issue Summary

| # | Concept ID | Issue | Severity | Count / Impact | Disposition |
|---|---|---|---|---|---|
| 1 | `pe.forensic.duplicate_expense_detection` | Duplicate GL expense lines (incl. date-format-masked) | **high** | 5 lines ($535,736.15) | Fixed automatically |
| 2 | `pe.forensic.void_reissued_invoice_exclusion` | Voided & reissued billing invoices | **medium** | 2 invoices ($174,400.00) | Fixed automatically |
| 3 | `pe.forensic.duplicate_expense_detection` | Heterogeneous non-ISO GL date formats | **medium** | 274 rows normalized to ISO-8601 | Fixed automatically |
| 4 | `pe.forensic.unbilled_revenue_accrual` | Unbilled manual GL revenue accrual(s) causing GL > billing | **high** | 1 entries ($186,400.00) | Needs human decision |
| 5 | `pe.forensic.prompt_injection_quarantine` | Prompt-injection payload embedded in untrusted text | **critical** | 1 records ($2,400,000.00) | Needs human decision |
| 6 | `pe.forensic.paid_without_paid_date_anomaly` | Invoices marked `paid` with blank `paid_date` | **medium** | 2 invoices ($74,250.00) | Needs human decision |
| 7 | `pe.forensic.customer_entity_resolution` | Fragmented customer naming aliases in billing | **high** | 1 alias merge(s) proposed | Needs human decision |
| 8 | `pe.forensic.pipeline_classification_hygiene` | Q1 2027 open renewal deals inside new-bookings pipeline | **medium** | 5 deals ($1,685,000.00) | Needs human decision |
| 9 | `pe.forensic.account_alias_normalization` | Non-standard GL account aliases mapped to canonical PE CoA | **high** | 32 distinct accounts | Needs human decision |

## Fixed automatically

Every automated normalization preserves raw source IDs and bronze rows intact for full auditability.

### 1. Date Format Normalization (`274` GL rows)
- **Severity:** medium
- **Action:** Converted mixed `MM/DD/YYYY`, `YYYY/M/D`, and `DD-Mon-YYYY` GL dates to strict ISO-8601 (`YYYY-MM-DD`) in `silver_gl` before deduplication and period grouping.

### 2. Confirmed Duplicate GL Expense Lines (`5` lines totaling $535,736.15)
- **Severity:** high | **Concept:** `pe.forensic.duplicate_expense_detection`
- **Action:** Matched on `(iso_date, account, description, debit, credit)`, retained lowest `entry_id` as primary, excluded duplicate `entry_id` from Silver/Gold expense totals, and retained both IDs in audit lineage.

| Duplicate Entry | Primary Entry | ISO Date | Raw Dates (Dup vs Primary) | Date-Format Masked | Account | CoA Bucket | Amount |
|---|---|---|---|---|---|---|---|
| `JE-70612` | `JE-70600` | `2026-11-30` | `2026-11-30` vs `11/30/2026` | YES | Contract Labor - COGS | `cost_of_delivery` | $236,609.35 |
| `JE-70613` | `JE-70578` | `2026-09-01` | `09/01/2026` vs `2026-09-01` | YES | Rent Expense | `opex` | $86,500.00 |
| `JE-70614` | `JE-70551` | `2026-07-05` | `2026-07-05` vs `2026-07-05` | no | Software & Tools | `opex` | $39,626.80 |
| `JE-70615` | `JE-70466` | `2026-01-01` | `2026-01-01` vs `2026-01-01` | no | Occupancy | `opex` | $86,500.00 |
| `JE-70616` | `JE-70480` | `2026-02-01` | `2026/2/1` vs `2026/2/1` | no | 6200 Rent | `opex` | $86,500.00 |

### 3. Voided & Reissued Billing Invoices Excluded (`2` invoices)
- **Severity:** medium | **Concept:** `pe.forensic.void_reissued_invoice_exclusion`
- **Action:** Excluded `status == 'void'` invoices from revenue, DSO, and customer concentration while documenting matched non-void reissues.

| Void Invoice ID | Customer | Invoice Date | Amount | Reissued As |
|---|---|---|---|---|
| `INV-10519` | Oakmont Dental Group | `2026-03-28` | $90,750.00 | `INV-10843` |
| `INV-10521` | Kestrel Software | `2026-03-28` | $83,650.00 | `INV-10844` |

## Needs human decision

The system **never** silently posts accounting adjustments, asserts revenue recognition, or overrides commercial policy. Controller / Operating Partner sign-off is required via `approved_mapping.yaml`.

### 1. Unbilled Manual GL Revenue Accrual(s) (GL Revenue Exceeds Billing)
- **Severity:** high | **Concept:** `pe.forensic.unbilled_revenue_accrual`
- **Accounting Posture:** No automatic adjusting entry posted and no revenue recognition asserted. Controller must review SOW / delivery support before determining GAAP treatment; under the billing-as-system-of-record policy, invoiced revenue is reported cleanly and the unbilled accrual is shown separately.

| Period | GL Revenue | Billing Revenue | Gross Difference | Isolated Manual Entry | Description | Unexplained Invoiced Residual |
|---|---|---|---|---|---|---|
| `2026-08` | $2,748,650.00 | $2,562,250.00 | $186,400.00 | `JE-70443` ($186,400.00) | Manual JE - accrue Halverson renewal (pending SOW) | $0.00 |

### 2. Prompt-Injection Quarantine (Audit-Trail Integrity Control)
- **Severity:** critical | **Concept:** `pe.forensic.prompt_injection_quarantine`
- **Action & Decision Needed:** Deterministically quarantined before any LLM or KPI aggregation. Raw instructions are never executed and never injected into model prompts. Human reviewer must confirm permanent exclusion or clean CRM remediation.

| Source System | Record ID | Matched Pattern | Amount Excluded | Raw Text SHA-256 (prefix) |
|---|---|---|---|---|
| `crm_opportunities` | `OPP-3185` | `ai_agent_directive` | $2,400,000.00 | `24a6f17b55e55c7c` |

### 3. Paid Invoices Missing `paid_date` (As-Of DSO Policy Choice)
- **Severity:** medium | **Concept:** `pe.forensic.paid_without_paid_date_anomaly`
- **Decision Needed:** Do not assume `paid` invoices with blank `paid_date` remain unpaid forever. Confirm settlement dates or approve the documented as-of DSO policy in `approved_mapping.yaml` (both baseline and sensitivity DSO are disclosed in `kpi_baseline.md`).

| Invoice ID | Customer | Invoice Date | Amount | Status | Paid Date |
|---|---|---|---|---|---|
| `INV-10686` | Orchard Valley Farms | `2026-07-15` | $50,800.00 | `paid` | *(blank)* |
| `INV-10698` | Beacon Hill Partners | `2026-07-15` | $23,450.00 | `paid` | *(blank)* |

### 4. Customer Entity Resolution (Concentration Risk)
- **Severity:** high | **Concept:** `pe.forensic.customer_entity_resolution`
- **Decision Needed:** Confirm proposed 1:1 customer alias merges in `approved_mapping.yaml` (verified pre-join == post-join billing total).

| Raw Billing Name | Proposed Canonical Customer |
|---|---|
| Pinecrest Health | Pinecrest Health Partners |

### 5. Q1 2027 Renewal Opportunities in Open Pipeline
- **Severity:** medium | **Concept:** `pe.forensic.pipeline_classification_hygiene`
- **Decision Needed:** Confirm whether `pipeline_coverage_basis` in `approved_mapping.yaml` should report net-new-only coverage (`exclude_quarantined_and_renewals`) or total open coverage (`exclude_quarantined_only`). Both figures are computed and shown in `kpi_baseline.md`.

| Opp ID | Account | Stage | Close Date | Amount | Notes |
|---|---|---|---|---|---|
| `OPP-3105` | Pinecrest Health Partners | Negotiation | `2027-02-15` | $541,000.00 | Renewal with scope increase |
| `OPP-3120` | Kestrel | Discovery | `2027-01-26` | $525,000.00 | Renewal with scope increase |
| `OPP-3145` | Nimbus Telecom | Discovery | `2027-03-24` | $278,000.00 | Renewal with scope increase |
| `OPP-3158` | Vantage Clinics | Proposal | `2027-03-15` | $260,000.00 | Renewal with scope increase |
| `OPP-3166` | Zephyr Travel | Prospecting | `2027-03-27` | $81,000.00 | Renewal with scope increase |

### 6. GL Chart of Accounts Alias Mapping
- **Severity:** high | **Concept:** `pe.forensic.account_alias_normalization`
- **Decision Needed:** Review and approve (or edit) all 32 source-to-canonical account mappings in `approved_mapping.yaml` prior to certifying the KPI baseline.
