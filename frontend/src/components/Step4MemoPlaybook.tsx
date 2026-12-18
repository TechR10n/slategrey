import { useState } from 'react'
import { api } from '../api/client'
import type {
  CompanyStatus,
  MemoPayload,
  PlaybookReuseReport,
} from '../types/workspace'

interface Step4MemoPlaybookProps {
  company: CompanyStatus
  memo: MemoPayload
  playbookReport: PlaybookReuseReport | null
  runningPlaybook: boolean
  playbookError: string | null
  onRunAcquisition2: () => void
  onOpenSouthridgeReview: () => void
}

export function Step4MemoPlaybook({
  company,
  memo,
  playbookReport,
  runningPlaybook,
  playbookError,
  onRunAcquisition2,
  onOpenSouthridgeReview,
}: Step4MemoPlaybookProps) {
  const [copied, setCopied] = useState(false)

  const handleCopyMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(memo.markdown)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      // clipboard unavailable
    }
  }

  return (
    <div>
      <div className="section-header">
        <div>
          <div className="section-kicker">Step 04 · Executive Briefing &amp; Playbook Reuse</div>
          <h1 className="section-title">Operating Partner Memo &amp; Next Acquisition</h1>
          <p className="section-subtitle">
            Source-grounded post-close briefing memo citing exclusively verified Gold KPIs,
            accounting definitions, and invoice-level lineage—ready for Operating Partner
            distribution or replay across Acquisition #2.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <button type="button" className="btn-secondary" onClick={handleCopyMarkdown}>
            {copied ? 'Copied Markdown' : 'Copy Markdown'}
          </button>
          <a
            className="btn-primary"
            href={api.memoDownloadUrl(company.company_id)}
            download={`${company.company_id}_operating_partner_memo.md`}
          >
            Export Markdown (.md)
          </a>
        </div>
      </div>

      {/* Operating Partner Memo Document */}
      <article className="memo-sheet">
        <div className="section-kicker" style={{ color: 'var(--slate-deep)' }}>
          Memorandum · Slate Grey Capital Portfolio Operations
        </div>
        <h2 style={{ fontSize: 28, marginTop: 4 }}>{memo.headline}</h2>

        <div className="memo-meta-bar">
          <span>
            <strong>Portfolio Company:</strong> {company.display_name}
          </span>
          <span>
            <strong>Approved Mapping:</strong> v{memo.mapping_version}
          </span>
          <span>
            <strong>Signed By:</strong> {memo.approved_by}
          </span>
          <span>
            <strong>Timestamp:</strong> <span className="mono">{memo.approved_at}</span>
          </span>
          <span>
            <strong>Digest:</strong> <span className="mono">{memo.approval_digest.slice(0, 16)}…</span>
          </span>
        </div>

        <h3 style={{ fontSize: 19, marginBottom: 8 }}>Executive KPI Summary</h3>
        <ul className="memo-list">
          {memo.executive_bullets.map((bullet, idx) => (
            <li key={idx} className="num">
              {bullet}
            </li>
          ))}
        </ul>

        <h3 style={{ fontSize: 19, marginBottom: 8 }}>Controller &amp; Governance Review Items</h3>
        <ul className="memo-list">
          {memo.controller_review_items.map((item, idx) => (
            <li key={idx} className="num">
              {item}
            </li>
          ))}
        </ul>

        <div
          style={{
            paddingTop: 16,
            borderTop: '1px solid var(--rule-hairline)',
            fontSize: 12.5,
            color: 'var(--ink-muted)',
            display: 'flex',
            flexDirection: 'column',
            gap: 6,
          }}
        >
          <div>
            <strong>Grounded Sources:</strong>{' '}
            {memo.cited_gold_tables.map((t) => (
              <span key={t} className="mono" style={{ marginRight: 8 }}>
                {t}
              </span>
            ))}
            · Lineage artifact: <span className="mono">{memo.cited_lineage_artifact}</span>
          </div>
          <div>
            <strong>Cited Ontology Concepts:</strong>{' '}
            <span className="mono">{memo.cited_concept_ids.join(', ')}</span>
          </div>
        </div>
      </article>

      {/* Run Playbook on Acquisition #2 (Southridge Logistics) */}
      <section className="subsection">
        <div className="subsection-header">
          <div>
            <h2 className="subsection-title">Repeatable Acquisition Playbook</h2>
            <p className="section-subtitle" style={{ marginTop: 4 }}>
              Apply Slate Grey Capital&apos;s firm-wide forensic ontology and KPI definitions to
              Acquisition #2 without modifying rules or sharing tenant evidence across companies.
            </p>
          </div>
          <button
            type="button"
            className="btn-primary accent"
            disabled={runningPlaybook}
            onClick={onRunAcquisition2}
          >
            {runningPlaybook
              ? 'Running Playbook on Southridge…'
              : 'Run Playbook on Acquisition #2 (Southridge Logistics)'}
          </button>
        </div>

        {playbookError && (
          <div className="quiet-notice accent">
            <div className="quiet-notice-body">{playbookError}</div>
          </div>
        )}

        {playbookReport && (
          <div>
            <div className="quiet-notice ok">
              <div>
                <div className="quiet-notice-title">
                  Southridge Logistics Triage &amp; Mapping Proposal Ready (Pending VP Sign-Off)
                </div>
                <div className="quiet-notice-body">
                  Reused <strong>{playbookReport.reused_forensic_concept_count} forensic concepts</strong>{' '}
                  and <strong>{playbookReport.reused_kpi_count} canonical KPI definitions</strong>{' '}
                  with zero code changes. Company-specific account mappings, customer merges, and
                  commercial policy choices are paused for independent VP approval.
                </div>
              </div>
              <button
                type="button"
                className="btn-primary"
                onClick={onOpenSouthridgeReview}
              >
                Review &amp; Approve Southridge (Step 2) →
              </button>
            </div>

            <div className="playbook-grid">
              <div className="playbook-col">
                <div className="section-kicker" style={{ color: 'var(--status-ok)' }}>
                  Reused Automatically · Zero Code Changes
                </div>
                <h3 style={{ fontSize: 20, marginBottom: 12 }}>
                  Firm-Wide Ontology Concepts &amp; Rules ({playbookReport.reused_concepts.length})
                </h3>
                <div className="table-wrap">
                  <table className="editorial-table">
                    <thead>
                      <tr>
                        <th>Concept</th>
                        <th>Observed on Southridge Logistics</th>
                      </tr>
                    </thead>
                    <tbody>
                      {playbookReport.reused_concepts.map((rc) => (
                        <tr key={rc.concept_id}>
                          <td>
                            <div style={{ fontWeight: 500 }}>{rc.name}</div>
                            <div className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                              {rc.concept_id}
                            </div>
                          </td>
                          <td style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>
                            {rc.outcome_on_southridge}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="playbook-col new-approvals">
                <div className="section-kicker">Requires Independent Human Sign-Off</div>
                <h3 style={{ fontSize: 20, marginBottom: 12 }}>
                  Southridge-Specific Mappings &amp; Policies
                </h3>
                {playbookReport.new_approvals_required.map((req) => (
                  <div
                    key={req.area}
                    style={{
                      paddingBottom: 16,
                      marginBottom: 16,
                      borderBottom: '1px solid var(--rule-hairline)',
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'baseline',
                        marginBottom: 4,
                      }}
                    >
                      <strong style={{ fontFamily: 'var(--font-serif)', fontSize: 16 }}>
                        {req.area}
                      </strong>
                      <span
                        className="mono"
                        style={{ fontSize: 11.5, color: 'var(--accent-burnt)' }}
                      >
                        {req.count_label}
                      </span>
                    </div>
                    <p style={{ margin: '0 0 8px', fontSize: 13, color: 'var(--ink-secondary)' }}>
                      {req.summary}
                    </p>
                    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5 }}>
                      {req.items.map((item, idx) => (
                        <li key={idx} style={{ marginBottom: 3 }}>
                          {item}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  )
}
