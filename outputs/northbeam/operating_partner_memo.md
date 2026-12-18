# Day-1 Verified KPI Baseline — Northbeam Services

- **Model Adapter Mode:** `offline_deterministic` (`system.ai.databricks-meta-llama-3-3-70b-instruct`, endpoint=`offline_deterministic`)
- **Cited Gold Tables:** `gold_kpis`, `gold_reconciliation`, `lineage`, `approved_mappings`, `ontology_concepts`
- **Cited Lineage Artifact:** `lineage.csv`

## Executive KPI Summary (Verified Gold Layer)

- TTM Revenue (pe.kpi.monthly_revenue): $30263450.00 sourced from gold_kpis / mv_revenue.
- TTM Gross Margin % (pe.kpi.gross_margin_pct): 38.41% sourced from gold_kpis / mv_gross_margin.
- TTM EBITDA (pe.kpi.ebitda): $5393858.17 (17.82%) sourced from gold_kpis / mv_ebitda.
- Latest Month DSO (pe.kpi.dso): 57.34 days sourced from gold_kpis / v_governed_monthly_dso.
- Top-10 Customer Concentration (pe.kpi.top10_customer_concentration): 52.20% sourced from gold_kpis / mv_top10_concentration.
- Q1 2027 Pipeline Coverage (pe.kpi.pipeline_coverage): 1.82x reported policy (both 2.30x and 1.82x preserved in gold_kpis / mv_pipeline_coverage).

## Controller & Governance Review Items

- Controller SOW review required (pe.forensic.unbilled_revenue_accrual): 2026-08 entry JE-70443 ($186400.00) disclosed separately in gold_reconciliation; no automatic adjusting entry posted.
- Prompt-injection quarantine (pe.forensic.prompt_injection_quarantine): OPP-3185 excluded from KPIs and logged in silver_quarantine.
- As-of DSO policy sensitivity (pe.forensic.paid_without_paid_date_anomaly): invoices INV-10686, INV-10698 have status=paid with blank paid_date; sensitivity disclosed in gold_kpis.

## Grounded Ontology Concept IDs

`pe.forensic.duplicate_expense_detection`, `pe.forensic.prompt_injection_quarantine`, `pe.forensic.revenue_recognition_tie_out`, `pe.forensic.unbilled_revenue_accrual`, `pe.kpi.dso`, `pe.kpi.ebitda`, `pe.kpi.gross_margin_pct`, `pe.kpi.monthly_revenue`, `pe.kpi.pipeline_coverage`, `pe.kpi.top10_customer_concentration`
