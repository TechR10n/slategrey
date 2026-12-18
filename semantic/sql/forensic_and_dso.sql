-- Slate Grey Capital — Governed SQL Views for Forensic Detections & As-Of DSO
-- Because DSO and forensic detections have per-entity rules and policy flags,
-- they are implemented as governed SQL views/functions rather than metric views.

DROP VIEW IF EXISTS v_forensic_duplicate_gl;
CREATE VIEW v_forensic_duplicate_gl AS
-- concept_id: pe.forensic.duplicate_expense_detection
SELECT
    company_id,
    entry_id,
    duplicate_of_entry_id,
    iso_date,
    raw_date,
    account,
    coa_bucket,
    description,
    debit_dec,
    credit_dec,
    date_format_masked
FROM silver_gl
WHERE is_duplicate = 1;

DROP VIEW IF EXISTS v_forensic_void_invoices;
CREATE VIEW v_forensic_void_invoices AS
-- concept_id: pe.forensic.void_reissued_invoice_exclusion
SELECT
    company_id,
    invoice_id,
    canonical_customer,
    invoice_date,
    amount_dec,
    reissued_as_invoice_id
FROM silver_billing
WHERE is_void = 1;

DROP VIEW IF EXISTS v_forensic_paid_without_paid_date;
CREATE VIEW v_forensic_paid_without_paid_date AS
-- concept_id: pe.forensic.paid_without_paid_date_anomaly
SELECT
    company_id,
    invoice_id,
    canonical_customer,
    invoice_date,
    amount_dec,
    status
FROM silver_billing
WHERE is_void = 0
  AND paid_without_paid_date = 1;

DROP VIEW IF EXISTS v_forensic_quarantined_crm;
CREATE VIEW v_forensic_quarantined_crm AS
-- concept_id: pe.forensic.prompt_injection_quarantine
SELECT
    company_id,
    source_system,
    record_id,
    rule_concept_id,
    raw_text_sha256,
    matched_pattern,
    status
FROM silver_quarantine;

DROP VIEW IF EXISTS v_forensic_monthly_reconciliation;
CREATE VIEW v_forensic_monthly_reconciliation AS
-- concept_id: pe.forensic.revenue_recognition_tie_out
SELECT
    company_id,
    period,
    gl_revenue,
    billing_revenue,
    gross_difference,
    matched_invoiced_total,
    matched_invoice_count,
    explained_manual_total,
    explained_manual_entry_ids,
    unexplained_invoiced_residual,
    accounting_posture
FROM gold_reconciliation;

DROP VIEW IF EXISTS v_governed_monthly_dso;
CREATE VIEW v_governed_monthly_dso AS
-- concept_id: pe.kpi.dso (per-entity as-of DSO from governed gold_kpis)
SELECT
    company_id,
    period,
    value_str AS dso_days,
    policy_variant,
    approval_digest
FROM gold_kpis
WHERE kpi_id = 'dso';
