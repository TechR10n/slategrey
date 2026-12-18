import { useState } from 'react'
import type { BaselinePayload, CompanyStatus, MonthlySeriesRow } from '../types/workspace'

interface Step3BaselineProps {
  company: CompanyStatus
  baseline: BaselinePayload
  onInspectLineage: (kpiId: string, period?: string) => void
  onProceedToMemo: () => void
  onReviewBlockedRun: () => void
}

function EditorialSparkBars({
  rows,
  accessor,
  formatter,
  kpiId,
  onInspect,
}: {
  rows: MonthlySeriesRow[]
  accessor: (r: MonthlySeriesRow) => number
  formatter: (r: MonthlySeriesRow) => string
  kpiId: string
  onInspect: (kpiId: string, period?: string) => void
}) {
  const values = rows.map(accessor)
  const maxVal = Math.max(...values, 1)
  const minVal = Math.min(...values, 0)
  const base = minVal < 0 ? minVal : 0
  const span = Math.max(maxVal - base, 0.0001)
  const barWidth = 100 / Math.max(rows.length, 1)

  return (
    <svg
      viewBox="0 0 100 44"
      width="100%"
      height="54"
      role="img"
      aria-label={`${kpiId} monthly trend`}
      style={{ display: 'block', overflow: 'visible' }}
    >
      <line x1="0" y1="42" x2="100" y2="42" stroke="#94a3b8" strokeWidth="0.6" />
      {rows.map((r, i) => {
        const val = accessor(r)
        const h = Math.max(2, ((val - base) / span) * 36)
        const x = i * barWidth + barWidth * 0.14
        const w = barWidth * 0.72
        const y = 42 - h
        const isLatest = i === rows.length - 1
        return (
          <g
            key={r.period}
            style={{ cursor: 'pointer' }}
            onClick={() => onInspect(kpiId, r.period)}
          >
            <title>
              {r.label}: {formatter(r)} (click for lineage)
            </title>
            <rect
              x={x}
              y={y}
              width={w}
              height={h}
              fill={isLatest ? '#e84e24' : '#1b5aa6'}
              opacity={isLatest ? 0.96 : 0.82}
            />
          </g>
        )
      })}
    </svg>
  )
}

export function Step3Baseline({
  company,
  baseline,
  onInspectLineage,
  onProceedToMemo,
  onReviewBlockedRun,
}: Step3BaselineProps) {
  const [showAllReconMonths, setShowAllReconMonths] = useState(false)
  const bridge = baseline.gl_billing_bridge
  const latest = baseline.monthly_series[baseline.monthly_series.length - 1]

  return (
    <div>
      <div className="section-header">
        <div>
          <div className="section-kicker">Step 03 · Reconciled Baseline &amp; Lineage</div>
          <h1 className="section-title">{company.display_name} — Certified KPI Baseline</h1>
          <p className="section-subtitle">
            Every figure below is calculated to the exact penny from approved mappings and traces
            back to source journal entries, invoices, or CRM opportunities. Click any number to
            inspect its accounting definition, governed SQL, and supporting source rows.
          </p>
        </div>
        <button type="button" className="btn-primary" onClick={onProceedToMemo}>
          Operating Partner Memo →
        </button>
      </div>

      {/* Quiet Stale / Newer Run Blocked Notice */}
      {company.is_stale_or_blocked && company.stale_notice && (
        <div className="quiet-notice accent">
          <div>
            <div className="quiet-notice-title">{company.stale_notice.label}</div>
            <div className="quiet-notice-body">{company.stale_notice.detail}</div>
          </div>
          <button type="button" className="btn-secondary" onClick={onReviewBlockedRun}>
            Review Pending Run
          </button>
        </div>
      )}

      {/* Approval Attestation Bar */}
      <div className="quiet-notice" style={{ marginBottom: 24 }}>
        <div className="quiet-notice-body">
          <strong>ApprovedMapping v{baseline.snapshot_meta.mapping_version}</strong> · Signed by{' '}
          <strong>{baseline.snapshot_meta.approved_by}</strong> on{' '}
          <span className="mono">{baseline.snapshot_meta.approved_at}</span> · Digest{' '}
          <span className="mono">{baseline.snapshot_meta.approval_digest.slice(0, 16)}…</span> ·{' '}
          <span className="num">{baseline.snapshot_meta.lineage_row_count.toLocaleString()}</span>{' '}
          verified lineage rows
        </div>
      </div>

      {/* 6 Executive KPI Summary Tiles */}
      <div className="kpi-grid">
        {baseline.kpis.map((kpi) => (
          <article key={kpi.kpi_id} className="kpi-tile">
            <div>
              <div className="kpi-period">{kpi.period}</div>
              <div className="kpi-name">{kpi.label}</div>
              <div className="kpi-value-row">
                <button
                  type="button"
                  className="kpi-value-btn num"
                  onClick={() => onInspectLineage(kpi.kpi_id, kpi.click_period)}
                  title="Click to inspect ontology definition, SQL, and source rows"
                >
                  {kpi.value_display}
                </button>
              </div>
              <div className="kpi-secondary num">{kpi.secondary_display}</div>
              {kpi.alternate_value && (
                <div className="kpi-alt-pill num">
                  <strong>Alternate: {kpi.alternate_value}</strong> — {kpi.alternate_label}
                </div>
              )}
            </div>

            <div className="kpi-meta-footer">
              <div>
                <strong>Definition ({kpi.ontology_name}):</strong> {kpi.ontology_definition}
              </div>
              <div>
                <strong>Source:</strong> {kpi.source_label}
              </div>
            </div>
          </article>
        ))}
      </div>

      {/* Monthly Series Small Multiples + Full 12-Month Table */}
      <section className="subsection">
        <div className="subsection-header">
          <h2 className="subsection-title">
            Monthly Operating Performance ({baseline.monthly_series[0]?.label} – {latest?.label})
          </h2>
          <span className="subsection-meta">
            Monthly cadence per target KPI specification · Click any bar or cell for lineage
          </span>
        </div>

        <div className="multiples-grid">
          <div className="multiple-panel">
            <div className="multiple-head">
              <span className="multiple-title">Monthly Revenue</span>
              <span className="multiple-latest num">{latest?.revenue_display}</span>
            </div>
            <EditorialSparkBars
              rows={baseline.monthly_series}
              accessor={(r) => r.revenue}
              formatter={(r) => r.revenue_display}
              kpiId="monthly_revenue"
              onInspect={onInspectLineage}
            />
          </div>

          <div className="multiple-panel">
            <div className="multiple-head">
              <span className="multiple-title">Gross Margin %</span>
              <span className="multiple-latest num">{latest?.gross_margin_display}</span>
            </div>
            <EditorialSparkBars
              rows={baseline.monthly_series}
              accessor={(r) => r.gross_margin_pct}
              formatter={(r) => r.gross_margin_display}
              kpiId="gross_margin_pct"
              onInspect={onInspectLineage}
            />
          </div>

          <div className="multiple-panel">
            <div className="multiple-head">
              <span className="multiple-title">Monthly EBITDA</span>
              <span className="multiple-latest num">{latest?.ebitda_display}</span>
            </div>
            <EditorialSparkBars
              rows={baseline.monthly_series}
              accessor={(r) => r.ebitda}
              formatter={(r) => r.ebitda_display}
              kpiId="ebitda"
              onInspect={onInspectLineage}
            />
          </div>

          <div className="multiple-panel">
            <div className="multiple-head">
              <span className="multiple-title">Month-End DSO</span>
              <span className="multiple-latest num">{latest?.dso_display}d</span>
            </div>
            <EditorialSparkBars
              rows={baseline.monthly_series}
              accessor={(r) => r.dso_days}
              formatter={(r) => `${r.dso_display} days`}
              kpiId="dso"
              onInspect={onInspectLineage}
            />
          </div>
        </div>

        <div className="table-wrap">
          <table className="editorial-table">
            <thead>
              <tr>
                <th>Month</th>
                <th className="right">Revenue</th>
                <th className="right">Cost of Delivery</th>
                <th className="right">Gross Margin %</th>
                <th className="right">OpEx</th>
                <th className="right">EBITDA</th>
                <th className="right">EBITDA %</th>
                <th className="right">Month-End AR</th>
                <th className="right">DSO (Days)</th>
              </tr>
            </thead>
            <tbody>
              {baseline.monthly_series.map((m) => (
                <tr key={m.period}>
                  <td>{m.label}</td>
                  <td className="right num">
                    <button
                      type="button"
                      className="clickable-num"
                      onClick={() => onInspectLineage('monthly_revenue', m.period)}
                    >
                      {m.revenue_display}
                    </button>
                  </td>
                  <td className="right num">{m.cost_of_delivery_display}</td>
                  <td className="right num">
                    <button
                      type="button"
                      className="clickable-num"
                      onClick={() => onInspectLineage('gross_margin_pct', m.period)}
                    >
                      {m.gross_margin_display}
                    </button>
                  </td>
                  <td className="right num">{m.opex_display}</td>
                  <td className="right num">
                    <button
                      type="button"
                      className="clickable-num"
                      onClick={() => onInspectLineage('ebitda', m.period)}
                    >
                      {m.ebitda_display}
                    </button>
                  </td>
                  <td className="right num">{m.ebitda_margin_display}</td>
                  <td className="right num">{m.ar_month_end_display}</td>
                  <td className="right num">
                    <button
                      type="button"
                      className="clickable-num"
                      onClick={() => onInspectLineage('dso', m.period)}
                    >
                      {m.dso_display}
                    </button>
                  </td>
                </tr>
              ))}
              <tr className="total-row">
                <td>TTM / Full Period</td>
                <td className="right num">
                  <button
                    type="button"
                    className="clickable-num"
                    onClick={() => onInspectLineage('monthly_revenue', 'TTM')}
                  >
                    {baseline.ttm_totals.revenue_display}
                  </button>
                </td>
                <td className="right num">{baseline.ttm_totals.cost_of_delivery_display}</td>
                <td className="right num">
                  <button
                    type="button"
                    className="clickable-num"
                    onClick={() => onInspectLineage('gross_margin_pct', 'TTM')}
                  >
                    {baseline.ttm_totals.gross_margin_display}
                  </button>
                </td>
                <td className="right num">{baseline.ttm_totals.opex_display}</td>
                <td className="right num">
                  <button
                    type="button"
                    className="clickable-num"
                    onClick={() => onInspectLineage('ebitda', 'TTM')}
                  >
                    {baseline.ttm_totals.ebitda_display}
                  </button>
                </td>
                <td className="right num">{baseline.ttm_totals.ebitda_margin_display}</td>
                <td className="right">—</td>
                <td className="right">—</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* GL-to-Billing Revenue Bridge */}
      <section className="subsection">
        <div className="subsection-header">
          <h2 className="subsection-title">
            General Ledger to Billing Revenue Bridge ({bridge.highlighted_period_label})
          </h2>
          <button
            type="button"
            className="btn-text"
            onClick={() => onInspectLineage('gl_billing_bridge', bridge.highlighted_period)}
          >
            Inspect {bridge.highlighted_period_label} bridge lineage
          </button>
        </div>

        <div className="bridge-sheet">
          <div className="bridge-equation">
            <div>
              <div className="bridge-item-label">{bridge.highlighted_period_label} GL Revenue</div>
              <div className="bridge-item-val num">
                <button
                  type="button"
                  className="clickable-num"
                  onClick={() => onInspectLineage('gl_billing_bridge', bridge.highlighted_period)}
                >
                  {bridge.gl_revenue_display}
                </button>
              </div>
            </div>
            <div>
              <div className="bridge-item-label">Non-Void Billing</div>
              <div className="bridge-item-val num">
                <button
                  type="button"
                  className="clickable-num"
                  onClick={() => onInspectLineage('monthly_revenue', bridge.highlighted_period)}
                >
                  {bridge.billing_revenue_display}
                </button>
              </div>
            </div>
            <div>
              <div className="bridge-item-label">Gross Difference</div>
              <div className="bridge-item-val accent num">{bridge.gross_difference_display}</div>
            </div>
            <div>
              <div className="bridge-item-label">Unbilled Accrual (Separate)</div>
              <div className="bridge-item-val num">
                {bridge.explained_manual_total_display}
                {bridge.explained_manual_entries.length > 0 && (
                  <div className="mono" style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                    {bridge.explained_manual_entries.map((e) => e.entry_id).join(', ')}
                  </div>
                )}
              </div>
            </div>
            <div>
              <div className="bridge-item-label">Unexplained Residual</div>
              <div className="bridge-item-val ok num">
                {bridge.unexplained_invoiced_residual_display}
              </div>
            </div>
          </div>

          {bridge.explained_manual_entries.length > 0 && (
            <div style={{ marginBottom: 14 }}>
              <div className="drawer-section-label">
                Disclosed Separately — Pending Controller SOW Review (No Automatic Adjusting Entry)
              </div>
              <div className="table-wrap">
                <table className="editorial-table">
                  <thead>
                    <tr>
                      <th>Entry ID</th>
                      <th>Date</th>
                      <th>GL Account</th>
                      <th>Description</th>
                      <th className="right">Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bridge.explained_manual_entries.map((entry) => (
                      <tr key={entry.entry_id}>
                        <td className="mono">{entry.entry_id}</td>
                        <td className="mono">{entry.iso_date}</td>
                        <td>{entry.account}</td>
                        <td>{entry.description}</td>
                        <td className="right num">{entry.amount_display}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <p className="finding-summary" style={{ marginBottom: 12 }}>
            <strong>Accounting Posture:</strong> Unbilled manual revenue accruals are presented
            separately from invoiced billing revenue. No automatic adjusting journal entry is posted
            and no revenue recognition is asserted pending Controller review of signed SOW support.
          </p>

          <button
            type="button"
            className="btn-text"
            onClick={() => setShowAllReconMonths((v) => !v)}
          >
            {showAllReconMonths
              ? 'Hide full period-by-period tie-out schedule'
              : `Show all ${bridge.all_periods.length} months of GL-to-billing tie-out ($0.00 unexplained residual)`}
          </button>

          {showAllReconMonths && (
            <div className="table-wrap" style={{ marginTop: 14 }}>
              <table className="editorial-table">
                <thead>
                  <tr>
                    <th>Month</th>
                    <th className="right">GL Revenue</th>
                    <th className="right">Billing Revenue</th>
                    <th className="right">Gross Diff</th>
                    <th className="right">Matched Invoices</th>
                    <th>Unbilled Accrual (Separate)</th>
                    <th className="right">Unexplained Residual</th>
                  </tr>
                </thead>
                <tbody>
                  {bridge.all_periods.map((p) => (
                    <tr key={p.period} className={p.has_manual_accrual ? 'highlight-row' : undefined}>
                      <td>{p.label}</td>
                      <td className="right num">{p.gl_revenue_display}</td>
                      <td className="right num">{p.billing_revenue_display}</td>
                      <td className="right num">{p.gross_difference_display}</td>
                      <td className="right num">{p.matched_invoice_count}</td>
                      <td className="mono">{p.explained_manual_display}</td>
                      <td className="right num">{p.unexplained_residual_display}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      {/* Top-10 Customer Concentration (Reported Once) */}
      <section className="subsection">
        <div className="subsection-header">
          <h2 className="subsection-title">Top-10 Customer Concentration (Full Period)</h2>
          <span className="subsection-meta num">
            Resolved: <strong>{baseline.top10_summary.resolved_pct}</strong> · Unmerged raw:{' '}
            {baseline.top10_summary.unmerged_pct}
          </span>
        </div>

        <div className="table-wrap">
          <table className="editorial-table">
            <thead>
              <tr>
                <th style={{ width: 64 }}>Rank</th>
                <th>Canonical Customer</th>
                <th className="right">Invoiced Revenue</th>
                <th className="right">Share of Total</th>
              </tr>
            </thead>
            <tbody>
              {baseline.top10_customers.map((c) => (
                <tr key={c.rank}>
                  <td className="num">{c.rank}</td>
                  <td>{c.canonical_customer}</td>
                  <td className="right num">
                    <button
                      type="button"
                      className="clickable-num"
                      onClick={() => onInspectLineage('top10_customer_concentration', 'TTM')}
                    >
                      {c.revenue_display}
                    </button>
                  </td>
                  <td className="right num">{c.share_display}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
