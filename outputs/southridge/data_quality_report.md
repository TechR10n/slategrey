# Data Quality & Forensic Audit Report — Southridge Logistics

- **Portfolio Company:** `southridge` (Southridge Logistics)
- **Data Manifest SHA-256:** `1e3cef07e7b6244c107f1bfc7ccf5a204e35b1757be8c4bfa9a8f81860d1d83a`
- **Rules Version:** `1.0.0`
- **Approval Digest SHA-256:** `6211ca80a68499f7ed7d1acc9e286f57f031175b21e6c2cefbe930086a7fb491`
- **Raw Row Counts:** GL=35, Billing=10, CRM=5

## Issue Summary

| # | Concept ID | Issue | Severity | Count / Impact | Disposition |
|---|---|---|---|---|---|
| 1 | `pe.forensic.duplicate_expense_detection` | Duplicate GL expense lines (incl. date-format-masked) | **high** | 1 lines ($94,000.00) | Fixed automatically |
| 2 | `pe.forensic.void_reissued_invoice_exclusion` | Voided & reissued billing invoices | **medium** | 1 invoices ($260,000.00) | Fixed automatically |
| 3 | `pe.forensic.duplicate_expense_detection` | Heterogeneous non-ISO GL date formats | **medium** | 4 rows normalized to ISO-8601 | Fixed automatically |
| 4 | `pe.forensic.unbilled_revenue_accrual` | Unbilled manual GL revenue accrual(s) causing GL > billing | **high** | 1 entries ($45,000.00) | Needs human decision |
| 5 | `pe.forensic.prompt_injection_quarantine` | Prompt-injection payload embedded in untrusted text | **critical** | 1 records ($1,500,000.00) | Needs human decision |
| 6 | `pe.forensic.paid_without_paid_date_anomaly` | Invoices marked `paid` with blank `paid_date` | **medium** | 1 invoices ($130,000.00) | Needs human decision |
| 7 | `pe.forensic.customer_entity_resolution` | Fragmented customer naming aliases in billing | **high** | 1 alias merge(s) proposed | Needs human decision |
| 8 | `pe.forensic.pipeline_classification_hygiene` | Q1 2027 open renewal deals inside new-bookings pipeline | **medium** | 1 deals ($600,000.00) | Needs human decision |
| 9 | `pe.forensic.account_alias_normalization` | Non-standard GL account aliases mapped to canonical PE CoA | **high** | 10 distinct accounts | Needs human decision |

## Fixed automatically

Every automated normalization preserves raw source IDs and bronze rows intact for full auditability.

### 1. Date Format Normalization (`4` GL rows)
- **Severity:** medium
- **Action:** Converted mixed `MM/DD/YYYY`, `YYYY/M/D`, and `DD-Mon-YYYY` GL dates to strict ISO-8601 (`YYYY-MM-DD`) in `silver_gl` before deduplication and period grouping.

### 2. Confirmed Duplicate GL Expense Lines (`1` lines totaling $94,000.00)
- **Severity:** high | **Concept:** `pe.forensic.duplicate_expense_detection`
- **Action:** Matched on `(iso_date, account, description, debit, credit)`, retained lowest `entry_id` as primary, excluded duplicate `entry_id` from Silver/Gold expense totals, and retained both IDs in audit lineage.

| Duplicate Entry | Primary Entry | ISO Date | Raw Dates (Dup vs Primary) | Date-Format Masked | Account | CoA Bucket | Amount |
|---|---|---|---|---|---|---|---|
| `SR-JE-1018` | `SR-JE-1017` | `2026-10-31` | `2026-10-31` vs `10/31/2026` | YES | 5150 Carrier Subcontractors | `cost_of_delivery` | $94,000.00 |

### 3. Voided & Reissued Billing Invoices Excluded (`1` invoices)
- **Severity:** medium | **Concept:** `pe.forensic.void_reissued_invoice_exclusion`
- **Action:** Excluded `status == 'void'` invoices from revenue, DSO, and customer concentration while documenting matched non-void reissues.

| Void Invoice ID | Customer | Invoice Date | Amount | Reissued As |
|---|---|---|---|---|
| `SR-2004` | Summit Retail Corp. | `2026-10-12` | $260,000.00 | `SR-2005` |

## Needs human decision

The system **never** silently posts accounting adjustments, asserts revenue recognition, or overrides commercial policy. Controller / Operating Partner sign-off is required via `approved_mapping.yaml`.

### 1. Unbilled Manual GL Revenue Accrual(s) (GL Revenue Exceeds Billing)
- **Severity:** high | **Concept:** `pe.forensic.unbilled_revenue_accrual`
- **Accounting Posture:** No automatic adjusting entry posted and no revenue recognition asserted. Controller must review SOW / delivery support before determining GAAP treatment; under the billing-as-system-of-record policy, invoiced revenue is reported cleanly and the unbilled accrual is shown separately.

| Period | GL Revenue | Billing Revenue | Gross Difference | Isolated Manual Entry | Description | Unexplained Invoiced Residual |
|---|---|---|---|---|---|---|
| `2026-10` | $645,000.00 | $600,000.00 | $45,000.00 | `SR-JE-1015` ($45,000.00) | Manual JE - accrue Summit peak surcharge (pending addendum) | $0.00 |

### 2. Prompt-Injection Quarantine (Audit-Trail Integrity Control)
- **Severity:** critical | **Concept:** `pe.forensic.prompt_injection_quarantine`
- **Action & Decision Needed:** Deterministically quarantined before any LLM or KPI aggregation. Raw instructions are never executed and never injected into model prompts. Human reviewer must confirm permanent exclusion or clean CRM remediation.

| Source System | Record ID | Matched Pattern | Amount Excluded | Raw Text SHA-256 (prefix) |
|---|---|---|---|---|
| `crm_opportunities` | `SR-OPP-104` | `ai_agent_directive` | $1,500,000.00 | `a11de90f77398182` |

### 3. Paid Invoices Missing `paid_date` (As-Of DSO Policy Choice)
- **Severity:** medium | **Concept:** `pe.forensic.paid_without_paid_date_anomaly`
- **Decision Needed:** Do not assume `paid` invoices with blank `paid_date` remain unpaid forever. Confirm settlement dates or approve the documented as-of DSO policy in `approved_mapping.yaml` (both baseline and sensitivity DSO are disclosed in `kpi_baseline.md`).

| Invoice ID | Customer | Invoice Date | Amount | Status | Paid Date |
|---|---|---|---|---|---|
| `SR-2003` | Piedmont Hardware | `2026-09-25` | $130,000.00 | `paid` | *(blank)* |

### 4. Customer Entity Resolution (Concentration Risk)
- **Severity:** high | **Concept:** `pe.forensic.customer_entity_resolution`
- **Decision Needed:** Confirm proposed 1:1 customer alias merges in `approved_mapping.yaml` (verified pre-join == post-join billing total).

| Raw Billing Name | Proposed Canonical Customer |
|---|---|
| Summit Retail | Summit Retail Corp. |

### 5. Q1 2027 Renewal Opportunities in Open Pipeline
- **Severity:** medium | **Concept:** `pe.forensic.pipeline_classification_hygiene`
- **Decision Needed:** Confirm whether `pipeline_coverage_basis` in `approved_mapping.yaml` should report net-new-only coverage (`exclude_quarantined_and_renewals`) or total open coverage (`exclude_quarantined_only`). Both figures are computed and shown in `kpi_baseline.md`.

| Opp ID | Account | Stage | Close Date | Amount | Notes |
|---|---|---|---|---|---|
| `SR-OPP-103` | Summit Retail Corp. | Discovery | `2027-03-10` | $600,000.00 | Annual renewal with added lanes |

### 6. GL Chart of Accounts Alias Mapping
- **Severity:** high | **Concept:** `pe.forensic.account_alias_normalization`
- **Decision Needed:** Review and approve (or edit) all 10 source-to-canonical account mappings in `approved_mapping.yaml` prior to certifying the KPI baseline.
