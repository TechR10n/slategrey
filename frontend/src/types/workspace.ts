export interface CompanySummary {
  company_id: string
  display_name: string
  acquisition_label: string
  sector: string
  period_label: string
  state: string
  has_approved_baseline: boolean
  is_stale_or_blocked: boolean
}

export interface StaleNotice {
  label: string
  detail: string
  blocked_run_id: string
  blocked_state: string
}

export interface CompanyStatus {
  company_id: string
  display_name: string
  acquisition_label: string
  sector: string
  period_label: string
  pull_date: string
  has_run: boolean
  run_id: string | null
  state: string
  last_error?: string | null
  can_access_baseline: boolean
  is_stale_or_blocked: boolean
  stale_notice: StaleNotice | null
}

export interface OntologyConcept {
  concept_id: string
  name: string
  definition: string
  deterministic_rule?: string
  formula?: string
  version?: string
  severity?: string
  system_of_record?: string
}

export interface ExportSummaryItem {
  key: string
  title: string
  filename: string
  row_count: number
  plain_summary: string
  control_note: string
}

export interface FindingColumn {
  key: string
  label: string
  align?: 'left' | 'right'
}

export interface TriageFinding {
  finding_id: string
  title: string
  severity: 'critical' | 'high' | 'medium' | 'low' | string
  impact_display: string
  count: number
  summary: string
  ontology: OntologyConcept
  columns: FindingColumn[]
  raw_rows: Record<string, string>[]
  total_row_count: number
}

export interface QuarantineNoticeItem {
  record_id: string
  source_system: string
  account: string
  stage: string
  close_date: string
  amount: string
  matched_rule: string
  sha256_prefix: string
  redacted_note: string
  ontology: OntologyConcept
}

export interface TriagePayload {
  exports_summary: ExportSummaryItem[]
  fixed_automatically: TriageFinding[]
  needs_decision: TriageFinding[]
  quarantine_notice: QuarantineNoticeItem[]
}

export interface BucketOption {
  value: string
  label: string
}

export interface AccountMappingItem {
  raw_account: string
  proposed_bucket: string
  current_bucket: string
  row_count: number
  activity_usd: string
  confidence: number
  rationale: string
}

export interface CustomerMergeItem {
  raw_customer: string
  canonical_customer: string
  raw_invoice_count: number
  raw_revenue_usd: string
  canonical_revenue_usd: string
  combined_revenue_usd: string
  confidence: number
  rationale: string
}

export interface PolicyControlOption {
  value: string
  label: string
  impact_summary: string
}

export interface PolicyControl {
  policy_key: string
  title: string
  current_value: string
  ontology: OntologyConcept
  options: PolicyControlOption[]
}

export interface EbitdaWaterfallStep {
  id: string
  label: string
  delta_display: string
  is_total: boolean
  active?: boolean
  note: string
}

export interface ImpactPreview {
  approval_digest: string
  data_manifest_sha256: string
  rules_version: string
  validation_warnings: string[]
  raw_unadjusted_ebitda: string
  resulting_revenue: string
  resulting_gross_margin_pct: string
  resulting_ebitda: string
  resulting_ebitda_margin_pct: string
  pro_forma_ebitda_if_accrual_substantiated: string
  pro_forma_ebitda_margin_pct: string
  latest_period_label: string
  resulting_dso_days: string
  dso_excl_null_paid: string
  dso_incl_null_paid: string
  dso_delta_days: string
  resulting_top10_pct: string
  unmerged_top10_pct: string
  pipeline_target_usd: string
  pipeline_all_open_usd: string
  pipeline_all_open_x: string
  pipeline_net_new_usd: string
  pipeline_net_new_x: string
  pipeline_reported_policy: string
  pipeline_reported_x: string
  pipeline_alternate_policy: string
  pipeline_alternate_x: string
  pipeline_alternate_usd: string
  ebitda_waterfall: EbitdaWaterfallStep[]
}

export interface MappingReviewPayload {
  run_id: string
  mapping_version: number
  approval_status: string
  approved_by: string | null
  approved_at: string | null
  approval_digest: string
  data_manifest_sha256: string
  rules_version: string
  allowed_buckets: BucketOption[]
  account_ontology: OntologyConcept
  customer_ontology: OntologyConcept
  approved_mapping_ontology: OntologyConcept
  account_mappings: AccountMappingItem[]
  customer_merges: CustomerMergeItem[]
  distinct_customers: string[]
  policy: Record<string, string>
  policy_controls: PolicyControl[]
  impact_preview: ImpactPreview
}

export interface KpiCardItem {
  kpi_id: string
  label: string
  value_display: string
  secondary_display: string
  alternate_value?: string
  alternate_label?: string
  period: string
  click_period: string
  source_label: string
  concept_id: string
  ontology_name: string
  ontology_definition: string
  formula: string
  frequency: string
  system_of_record: string
}

export interface MonthlySeriesRow {
  period: string
  label: string
  days_in_month: number
  revenue: number
  revenue_display: string
  cost_of_delivery_display: string
  gross_profit_display: string
  gross_margin_pct: number
  gross_margin_display: string
  opex_display: string
  ebitda: number
  ebitda_display: string
  ebitda_margin_display: string
  ar_month_end_display: string
  dso_days: number
  dso_display: string
  dso_sensitivity_display: string
}

export interface GlBridgeEntry {
  entry_id: string
  iso_date: string
  account: string
  description: string
  amount_display: string
}

export interface GlBridgePeriod {
  period: string
  label: string
  gl_revenue_display: string
  billing_revenue_display: string
  gross_difference_display: string
  matched_invoice_count: number
  explained_manual_display: string
  unexplained_residual_display: string
  has_manual_accrual: boolean
}

export interface GlBillingBridge {
  highlighted_period: string
  highlighted_period_label: string
  gl_revenue_display: string
  billing_revenue_display: string
  gross_difference_display: string
  matched_invoice_count: number
  matched_invoiced_total_display: string
  explained_manual_total_display: string
  unexplained_invoiced_residual_display: string
  accounting_posture: string
  decision_summary: string
  explained_manual_entries: GlBridgeEntry[]
  all_periods: GlBridgePeriod[]
}

export interface Top10CustomerRow {
  rank: number
  canonical_customer: string
  revenue_display: string
  share_display: string
  share_pct: number
}

export interface BaselinePayload {
  snapshot_meta: {
    run_id: string
    mapping_version: number
    approved_by: string | null
    approved_at: string | null
    approval_digest: string
    period_label: string
    lineage_row_count: number
  }
  kpis: KpiCardItem[]
  monthly_series: MonthlySeriesRow[]
  ttm_totals: {
    revenue_display: string
    cost_of_delivery_display: string
    gross_profit_display: string
    gross_margin_display: string
    opex_display: string
    ebitda_display: string
    ebitda_margin_display: string
  }
  gl_billing_bridge: GlBillingBridge
  top10_customers: Top10CustomerRow[]
  top10_summary: {
    resolved_pct: string
    unmerged_pct: string
    top10_revenue_display: string
    total_revenue_display: string
  }
  pipeline_summary: {
    target_display: string
    reported_policy: string
    reported_usd_display: string
    reported_coverage_display: string
    all_open_usd_display: string
    all_open_coverage_display: string
    net_new_usd_display: string
    net_new_coverage_display: string
    quarantined_ids: string[]
    renewal_count: number
    renewal_total_display: string
  }
}

export interface MemoPayload {
  headline: string
  executive_bullets: string[]
  controller_review_items: string[]
  cited_gold_tables: string[]
  cited_concept_ids: string[]
  cited_lineage_artifact: string
  markdown: string
  approved_by: string | null
  approved_at: string | null
  mapping_version: number
  approval_digest: string
  model_mode: string
}

export interface WorkspacePayload {
  company: CompanyStatus
  triage: TriagePayload | null
  mapping_review: MappingReviewPayload | null
  baseline: BaselinePayload | null
  memo: MemoPayload | null
}

export interface LineageRow {
  period: string
  source_system: string
  source_record_id: string
  role: string
  signed_amount: string
  detail: string
}

export interface LineagePayload {
  company_id: string
  display_name: string
  kpi_id: string
  period: string
  period_label: string
  ontology: OntologyConcept
  view_name: string
  sql: string
  summary: {
    total_rows: number
    returned_rows: number
    truncated: boolean
    net_signed_amount: string
  }
  rows: LineageRow[]
}

export interface PlaybookReuseReport {
  company_id: string
  display_name: string
  run_id: string
  state: string
  mapping_version: number
  reused_kpi_count: number
  reused_forensic_concept_count: number
  reused_concepts: {
    concept_id: string
    name: string
    category: string
    outcome_on_southridge: string
  }[]
  new_approvals_required: {
    area: string
    concept_id: string
    count_label: string
    summary: string
    items: string[]
  }[]
}

export interface ApproveResponse {
  approved: boolean
  state: string
  mapping_version?: number
  approval_digest?: string
  message?: string
  workspace: WorkspacePayload
}

export interface TraceSpanItem {
  span_id: string
  trace_id: string
  run_id: string
  name: string
  span_type: string
  started_at: string
  ended_at: string
  duration_ms: number
  status: string
  attributes: Record<string, unknown>
  inputs: Record<string, unknown>
  outputs: Record<string, unknown>
  error?: string | null
}

export interface EngineeringTelemetry {
  protocols: {
    mcp: {
      endpoint: string
      protocol_version: string
      session_mode: string
      tools: {
        name: string
        description: string
        inputSchema: Record<string, unknown>
      }[]
    }
    a2a: {
      protocol_version: string
      directory_card_url: string
      roles: {
        role: string
        card_url: string
        endpoint: string
        task_count: number
        card: {
          name: string
          description: string
          version: string
          skills: { id: string; name: string; tags: string[] }[]
        }
      }[]
    }
    model_gateway: {
      model_service: string
      candidate_models?: string[]
      live_enabled: boolean
      mode: string
      primary_endpoint: string
      fallback_endpoint: string
    }
    ontology: {
      ontology_id: string
      version: string
      governance_boundary: Record<string, unknown>
      counts: {
        entities: number
        forensic_concepts: number
        kpis: number
        signals: number
        total: number
      }
      genie_ontology?: {
        source: string
        live_connected: boolean
        domain: string | null
        total_spec_pages: number
        published_page_count: number
        mapped_concept_count: number
        total_concept_count: number
        coverage_pct: number
        pages: {
          display_name: string
          category: string
          concept_ids: string[]
          concept_count: number
          state: string
          page_name: string | null
          update_time: string | null
        }[]
      }
    }
  }
  runs: {
    run_id: string
    company_id: string
    display_name: string
    state: string
    current_mapping_version: number
    retry_count: number
    last_error: string | null
    updated_at: string
  }[]
  selected_run_id: string | null
  state_machine: {
    ordered_states: string[]
    current_state: string
    retry_count: number
    last_error: string | null
    steps: {
      step_order: number
      agent_role: string
      status: string
      attempt: number
      detail: Record<string, unknown>
      recorded_at: string
    }[]
  }
  a2a_tasks: {
    task_id: string
    run_id: string
    role: string
    state: string
    context_id: string | null
    message: string
    model_mode: string | null
    history: { state: string; timestamp: string; message?: string }[]
    updated_at: string
  }[]
  trace: {
    trace_id: string
    run_id: string
    company_id: string
    created_at: string
    tracing_backend: string
    span_count: number
    total_duration_ms: number
    source?: string
    spans: TraceSpanItem[]
  } | null
  mapping_versions: {
    run_id: string
    mapping_version: number
    company_id: string
    status: string
    approved_by: string | null
    approved_at: string | null
    approval_digest: string
    data_manifest_sha256: string
    rules_version: string
    created_at: string
  }[]
  quarantine_log: {
    company_id: string
    source_system: string
    record_id: string
    rule_concept_id: string
    raw_text_sha256: string
    matched_pattern: string
    status: string
  }[]
}
