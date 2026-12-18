-- Slate Grey Capital — Semantic Layer Standard SQL Views (Fallback for Free Edition)
-- Identical view names to UC Metric View specs in semantic/metric_views/*.yaml.
-- Compatible with both Databricks SQL and local SQLite verification.

DROP VIEW IF EXISTS mv_revenue;
CREATE VIEW mv_revenue AS
-- concept_id: pe.kpi.monthly_revenue | display_name: Monthly Invoiced Revenue
SELECT
    company_id,
    invoice_period AS period,
    ROUND(SUM(CAST(amount_dec AS REAL)), 2) AS revenue_usd,
    COUNT(invoice_id) AS invoice_count
FROM silver_billing
WHERE is_void = 0
GROUP BY company_id, invoice_period;

DROP VIEW IF EXISTS mv_cost_of_delivery;
CREATE VIEW mv_cost_of_delivery AS
-- concept_id: pe.entity.coa_bucket (cost_of_delivery) | display_name: Monthly Cost of Delivery
SELECT
    company_id,
    period,
    ROUND(SUM(CAST(debit_dec AS REAL) - CAST(credit_dec AS REAL)), 2) AS cost_of_delivery_usd
FROM silver_gl
WHERE is_duplicate = 0
  AND coa_bucket = 'cost_of_delivery'
GROUP BY company_id, period;

DROP VIEW IF EXISTS mv_gross_margin;
CREATE VIEW mv_gross_margin AS
-- concept_id: pe.kpi.gross_margin_pct | display_name: Monthly Gross Margin %
SELECT
    company_id,
    period,
    ROUND(CAST(revenue_dec AS REAL), 2) AS revenue_usd,
    ROUND(CAST(cost_of_delivery_dec AS REAL), 2) AS cost_of_delivery_usd,
    ROUND(CAST(revenue_dec AS REAL) - CAST(cost_of_delivery_dec AS REAL), 2) AS gross_profit_usd,
    ROUND(
        100.0 * (CAST(revenue_dec AS REAL) - CAST(cost_of_delivery_dec AS REAL))
        / NULLIF(CAST(revenue_dec AS REAL), 0),
        2
    ) AS gross_margin_pct
FROM gold_monthly_pnl_base;

DROP VIEW IF EXISTS mv_ebitda;
CREATE VIEW mv_ebitda AS
-- concept_id: pe.kpi.ebitda | display_name: Monthly & TTM EBITDA
SELECT
    company_id,
    period,
    ROUND(
        CAST(revenue_dec AS REAL)
        - CAST(cost_of_delivery_dec AS REAL)
        - CAST(opex_dec AS REAL),
        2
    ) AS ebitda_usd,
    ROUND(
        100.0 * (
            CAST(revenue_dec AS REAL)
            - CAST(cost_of_delivery_dec AS REAL)
            - CAST(opex_dec AS REAL)
        ) / NULLIF(CAST(revenue_dec AS REAL), 0),
        2
    ) AS ebitda_margin_pct
FROM gold_monthly_pnl_base;

DROP VIEW IF EXISTS mv_top10_concentration;
CREATE VIEW mv_top10_concentration AS
-- concept_id: pe.kpi.top10_customer_concentration | display_name: Top-10 Customer Concentration %
SELECT
    company_id,
    ROUND(
        SUM(CASE WHEN revenue_rank <= 10 THEN CAST(customer_revenue_dec AS REAL) ELSE 0 END),
        2
    ) AS top10_revenue_usd,
    ROUND(SUM(CAST(customer_revenue_dec AS REAL)), 2) AS total_revenue_usd,
    ROUND(
        100.0 * SUM(CASE WHEN revenue_rank <= 10 THEN CAST(customer_revenue_dec AS REAL) ELSE 0 END)
        / NULLIF(SUM(CAST(customer_revenue_dec AS REAL)), 0),
        2
    ) AS top10_concentration_pct
FROM gold_customer_revenue_ranked
GROUP BY company_id;

DROP VIEW IF EXISTS mv_pipeline_coverage;
CREATE VIEW mv_pipeline_coverage AS
-- concept_id: pe.kpi.pipeline_coverage | display_name: Q1 2027 Pipeline Coverage
SELECT
    company_id,
    ROUND(SUM(CAST(amount_dec AS REAL)), 2) AS open_pipeline_all_usd,
    ROUND(
        SUM(CASE WHEN is_renewal_flagged = 0 THEN CAST(amount_dec AS REAL) ELSE 0 END),
        2
    ) AS open_pipeline_net_new_usd,
    ROUND(
        SUM(CAST(amount_dec AS REAL))
        / NULLIF(MAX(CAST(bookings_target_dec AS REAL)), 0),
        2
    ) AS coverage_all_x,
    ROUND(
        SUM(CASE WHEN is_renewal_flagged = 0 THEN CAST(amount_dec AS REAL) ELSE 0 END)
        / NULLIF(MAX(CAST(bookings_target_dec AS REAL)), 0),
        2
    ) AS coverage_net_new_x
FROM silver_crm
WHERE is_quarantined = 0
  AND in_q1_2027_open = 1
GROUP BY company_id;
