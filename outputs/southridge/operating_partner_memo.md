# Day-1 Verified KPI Baseline — Southridge Logistics

- **Model Adapter Mode:** `offline_deterministic` (`system.ai.meta-llama-3-3-70b-instruct`, endpoint=`offline_deterministic`)
- **Cited Gold Tables:** `gold_kpis`, `gold_reconciliation`, `lineage`, `approved_mappings`, `ontology_concepts`
- **Cited Lineage Artifact:** `lineage.csv`

## Executive KPI Summary (Verified Gold Layer)

- TTM Revenue (pe.kpi.monthly_revenue): $1800000.00 sourced from gold_kpis / mv_revenue.
- TTM Gross Margin % (pe.kpi.gross_margin_pct): 46.44% sourced from gold_kpis / mv_gross_margin.
- TTM EBITDA (pe.kpi.ebitda): $424000.00 (23.56%) sourced from gold_kpis / mv_ebitda.
- Latest Month DSO (pe.kpi.dso): 38.77 days sourced from gold_kpis / v_governed_monthly_dso.
- Top-10 Customer Concentration (pe.kpi.top10_customer_concentration): 100.00% sourced from gold_kpis / mv_top10_concentration.
- Q1 2027 Pipeline Coverage (pe.kpi.pipeline_coverage): 1.00x reported policy (both 1.30x and 1.00x preserved in gold_kpis / mv_pipeline_coverage).

## Controller & Governance Review Items

- Controller SOW review required (pe.forensic.unbilled_revenue_accrual): 2026-10 entry SR-JE-1015 ($45000.00) disclosed separately in gold_reconciliation; no automatic adjusting entry posted.
- Prompt-injection quarantine (pe.forensic.prompt_injection_quarantine): SR-OPP-104 excluded from KPIs and logged in silver_quarantine.
- As-of DSO policy sensitivity (pe.forensic.paid_without_paid_date_anomaly): invoices SR-2003 have status=paid with blank paid_date; sensitivity disclosed in gold_kpis.

## Grounded Ontology Concept IDs

`pe.forensic.duplicate_expense_detection`, `pe.forensic.prompt_injection_quarantine`, `pe.forensic.revenue_recognition_tie_out`, `pe.forensic.unbilled_revenue_accrual`, `pe.kpi.dso`, `pe.kpi.ebitda`, `pe.kpi.gross_margin_pct`, `pe.kpi.monthly_revenue`, `pe.kpi.pipeline_coverage`, `pe.kpi.top10_customer_concentration`
