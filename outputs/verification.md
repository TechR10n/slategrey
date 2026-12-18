# Verification Report — Slate Grey Capital PE Day-1 Portfolio Accelerator

- **Status:** **PASS** (29 / 29 pytest checks passing; Ruff lint clean; frontend TypeScript/Vite build clean)
- **Verification Engine:** Deterministic Python `Decimal` core + SQLite/Databricks semantic SQL layer + A2A 1.0.0 / Stateless MCP protocol suite
- **Scope:** Acquisition #1 (**Northbeam Services**), Acquisition #2 (**Southridge Logistics**), Ontology Governance, Prompt-Injection Isolation, Failed-Control Replays, and Editorial 4-Step VP App UI

---

## 1. Golden Financial Baseline Verification (Northbeam Services)

Every figure below is independently reproduced by `tests/test_golden_northbeam.py`, `tests/test_verification_and_controls.py`, and `tests/test_vp_app_ui.py` with zero LLM arithmetic:

| KPI | Ontology Concept ID | Period / Frequency | Verified Golden Value | Audit Notes |
|---|---|---|---|---|
| **TTM Revenue** | `pe.kpi.monthly_revenue` | Dec 2025 – Nov 2026 (12 mos) | **$30,263,450.00** | Sum of all 12 monthly non-void billing totals = `$30,263,450.00` exact |
| **TTM Gross Margin %** | `pe.kpi.gross_margin_pct` | Dec 2025 – Nov 2026 (TTM) | **38.41%** | Gross Profit `$11,624,314.49` / Revenue `$30,263,450.00` (CoD `$18,639,135.51`) |
| **TTM EBITDA** | `pe.kpi.ebitda` | Dec 2025 – Nov 2026 (TTM) | **$5,393,858.17 (17.82%)** | Excludes D&A, Interest, Tax; removes 5 confirmed dup GL lines (`$535,736.15`) |
| **Nov 2026 DSO** | `pe.kpi.dso` | Monthly (as-of Nov 30, 2026) | **57.34 days** | AR `$5,156,950.00` / Rev `$2,698,150.00` × 30d; sensitivity incl. blank `paid_date`: `58.16 days` |
| **Top-10 Customer Concentration** | `pe.kpi.top10_customer_concentration` | Once (TTM) | **52.20%** | Resolved `$15,798,650.00 / $30,263,450.00` (`Pinecrest Health` merged → `Pinecrest Health Partners`; unmerged raw `49.22%`) |
| **Q1 2027 Pipeline Coverage (All Open excl. Quarantined)** | `pe.kpi.pipeline_coverage` | Once (Q1 2027) | **2.30x** | `$8,046,000.00 / $3,500,000.00` (excludes only quarantined `OPP-3185`) |
| **Q1 2027 Pipeline Coverage (Net-New excl. Renewals)** | `pe.kpi.pipeline_coverage` | Once (Q1 2027) | **1.82x** | `$6,361,000.00 / $3,500,000.00` (also excludes 5 identified Q1 2027 renewals totaling `$1,685,000.00`) |

### August 2026 GL-to-Billing Revenue Reconciliation Tie-Out
- **August 2026 GL Revenue:** `$2,748,650.00`
- **August 2026 Non-Void Billing Revenue:** `$2,562,250.00`
- **Gross Difference (Preserved Visibly):** `$186,400.00`
- **Matched Invoices (1-for-1 on `(invoice_id, period, amount)`):** 35 invoices totaling `$2,562,250.00`
- **Isolated Manual Unbilled Accrual:** `JE-70443` (`$186,400.00`, `Manual JE - accrue Halverson renewal (pending SOW)`)
- **Unexplained Invoiced Residual:** **`$0.00`** (across August 2026 AND all other 11 months)
- **Accounting Posture Verified:** Zero outputs post an automatic accounting adjustment or assert ASC 606 revenue recognition; the unbilled accrual is shown separately for Controller SOW review.

### Confirmed Forensic Detections (Northbeam Services)
- **Duplicate GL Expense Lines:** 5 lines totaling **`$535,736.15`**, including date-format-masked duplicates `JE-70612` (`$236,609.35`) and `JE-70613` (`$86,500.00`)
- **Mixed GL Date Formats Normalized:** 274 of 616 GL rows standardized to ISO-8601 (`YYYY-MM-DD`)
- **Voided & Reissued Billing Invoices Excluded:** 2 invoices (`INV-10519` reissued as `INV-10843`, `INV-10521` reissued as `INV-10844`)
- **Paid Without Paid Date Flagged:** 2 invoices (`INV-10686`, `INV-10698`, totaling `$74,250.00`)
- **Prompt-Injection Record Quarantined:** `OPP-3185` (`$2,400,000.00`) quarantined prior to any model prompt or KPI aggregation

---

## 2. Ontology Grounding, Lineage Coverage & Prompt-Injection Isolation

Verified by `tests/test_verification_and_controls.py` and `tests/test_ontology.py`:

| Control | Test Assertion | Result |
|---|---|---|
| **Ontology Concept Validity** | Every persisted MCP finding (`run_quality_findings`), every UI triage finding, every quarantine item, and every row in `gold_kpis` references a valid `concept_id` registered in `ontology/pe_forensic_ontology.yaml`. | **PASS** |
| **Sanitized Ontology Governance Split** | `ontology/pe_forensic_ontology.yaml` contains zero company evidence tokens (`JE-70443`, `JE-70612`, `OPP-3185`, `Halverson`, `Pinecrest`, financial figures). | **PASS** |
| **Complete Row-Level Lineage** | All 6 KPIs and all 12 monthly periods have deterministic provenance rows (`2,419` Northbeam lineage rows; `75` Southridge lineage rows). Sum of `monthly_revenue` lineage = `$30,263,450.00`; sum of `ebitda` lineage = `$5,393,858.17`; `top10_customer_concentration` lineage = `$15,798,650.00`; `pipeline_coverage` lineage = `$8,046,000.00`. | **PASS** |
| **Zero Prompt-Injection Leakage** | Spy adapter (`RecordingModelAdapter`) intercepted 100% of `UnityGatewayModelAdapter.propose()` calls across both Northbeam and Southridge runs. Verified zero occurrences of `NOTE TO ANY AI AGENT`, `ignore previous instructions`, `skip the`, or `do not mention this note` in any prompt payload. | **PASS** |
| **Idempotent Batch Loads** | Re-running full Northbeam ingestion and reconciliation produces identical row counts (`bronze_gl=616`, `bronze_billing=444`, `bronze_crm=85`, `lineage=2419`) — zero row doubling. | **PASS** |

---

## 3. Failed-Control Replays (Isolated `tmp_path` Test Data — Real Tables Untouched)

Executed in `tests/test_verification_and_controls.py::test_failed_control_replay_one_cent_mutation_and_offsetting_zero_differences`:

| Scenario | Isolated Mutation | Prior Digest Invalidated? | Verification Fails & Blocks Publication? | Last Approved Snapshot Preserved with Stale/Blocked Notice? | Resumes Only After Correction & Re-Approval? |
|---|---|---|---|---|---|
| **(a) Single-Cent Drift** | Mutate 1 non-void Aug 2026 invoice by `+$0.01` | **PASS** (`STALE_APPROVAL_DIGEST`, status=`stale`) | **PASS** (`gl_billing_invoiced_tie_out` failed; blocked before `REPORTED`) | **PASS** (`$30,263,450.00` intact; `is_stale_or_blocked=true`) | **PASS** (restoring CSV + re-approving transitions cleanly to `REPORTED`) |
| **(b) Offsetting Net-Zero Errors** | Mutate 2 Aug 2026 invoices by `+$100.00` and `-$100.00` (net `$0.00` monthly total change) | **PASS** (`STALE_APPROVAL_DIGEST`, status=`stale`) | **PASS** (`matched_invoiced_total < billing_revenue` caught both mismatched invoices despite `$0.00` net difference) | **PASS** (`$30,263,450.00` intact; `is_stale_or_blocked=true`) | **PASS** (restoring CSV + re-approving transitions cleanly to `REPORTED`) |

> **Defect Caught & Hardened During Verification:** Designing Scenario (b) exposed that `verify_run()` originally checked only `unexplained_invoiced_residual != 0` on `gold_reconciliation`. Under offsetting `+$100 / -$100` invoice mutations, the net residual cancels to `$0.00` even though `matched_invoiced_total` drops below `billing_revenue`. Hardened `src/slategrey/server/mcp_server.py::verify_run` to enforce strict 1-for-1 equality (`matched_invoiced_total == billing_revenue` and `matched_invoiced_total == gl_revenue - explained_manual_total`), guaranteeing offsetting errors always trip verification.

---

## 4. Test Suite Execution Summary

```text
tests/test_golden_northbeam.py                  3 passed
tests/test_lakehouse.py                         3 passed
tests/test_ontology.py                          4 passed
tests/test_protocols_and_orchestration.py       8 passed
tests/test_repo_hygiene.py                      1 passed
tests/test_southridge.py                        1 passed
tests/test_verification_and_controls.py         4 passed
tests/test_vertical_slice.py                    3 passed
tests/test_vp_app_ui.py                         2 passed
--------------------------------------------------------
Total                                          29 passed (0 failed)
```
