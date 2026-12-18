import { useState } from 'react'
import type { CompanyStatus, TriageFinding, TriagePayload } from '../types/workspace'

interface Step1TriageProps {
  company: CompanyStatus
  triage: TriagePayload
  onProceedToReview: () => void
}

function FindingRow({ finding }: { finding: TriageFinding }) {
  const [open, setOpen] = useState(false)

  return (
    <div className="finding-row">
      <button
        type="button"
        className="finding-header"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <span className={`severity-badge ${finding.severity}`}>{finding.severity}</span>
        <div>
          <div className="finding-title">{finding.title}</div>
          <div className="finding-concept-line">
            Ontology Concept: <strong>{finding.ontology.name}</strong>{' '}
            <span className="mono">({finding.ontology.concept_id})</span>
          </div>
          <p className="finding-summary">{finding.summary}</p>
        </div>
        <div className="finding-impact num">{finding.impact_display}</div>
        <div className="finding-expand-label">
          {open ? 'Hide source rows' : `Inspect ${finding.total_row_count} rows`}
        </div>
      </button>

      {open && (
        <div className="finding-detail">
          <div className="ontology-strip">
            <strong>Definition:</strong> {finding.ontology.definition}
            {finding.ontology.deterministic_rule && (
              <>
                <br />
                <strong>Control Rule:</strong> {finding.ontology.deterministic_rule}
              </>
            )}
          </div>

          {finding.raw_rows.length === 0 ? (
            <p className="finding-summary">No source rows matched this rule in the current export.</p>
          ) : (
            <>
              <div className="table-wrap">
                <table className="editorial-table">
                  <thead>
                    <tr>
                      {finding.columns.map((col) => (
                        <th key={col.key} className={col.align === 'right' ? 'right' : undefined}>
                          {col.label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {finding.raw_rows.map((row, idx) => (
                      <tr key={idx}>
                        {finding.columns.map((col) => (
                          <td
                            key={col.key}
                            className={`${col.align === 'right' ? 'right num' : ''} ${
                              col.key.includes('id') || col.key.includes('date') ? 'mono' : ''
                            }`}
                          >
                            {row[col.key] ?? '—'}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {finding.total_row_count > finding.raw_rows.length && (
                <p className="export-note" style={{ marginTop: 10 }}>
                  Showing first {finding.raw_rows.length} of {finding.total_row_count} matching raw source rows.
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}

export function Step1Triage({ company, triage, onProceedToReview }: Step1TriageProps) {
  return (
    <div>
      <div className="section-header">
        <div>
          <div className="section-kicker">Step 01 · Ingest &amp; Forensic Triage</div>
          <h1 className="section-title">{company.display_name} — Source Data Triage</h1>
          <p className="section-subtitle">
            Automated Day-1 review of the general ledger, billing subledger, and CRM pipeline exports.
            Findings are separated into routine data normalizations resolved automatically and commercial
            or accounting judgments requiring VP sign-off.
          </p>
        </div>
        <button type="button" className="btn-primary" onClick={onProceedToReview}>
          Proceed to Review &amp; Approve Mapping →
        </button>
      </div>

      {/* Three source exports plain-English summary */}
      <div className="export-grid">
        {triage.exports_summary.map((exp) => (
          <div key={exp.key} className="export-cell">
            <div className="export-cell-head">
              <span className="export-title">{exp.title}</span>
              <span className="export-count num">{exp.row_count.toLocaleString()} rows</span>
            </div>
            <p className="export-summary">{exp.plain_summary}</p>
            <div className="export-note">{exp.control_note}</div>
          </div>
        ))}
      </div>

      {/* Quiet audit-trail quarantine notice */}
      {triage.quarantine_notice.length > 0 && (
        <div className="quiet-notice" style={{ marginTop: 24 }}>
          <div>
            <div className="quiet-notice-title">
              Audit-Trail Integrity Notice ·{' '}
              {triage.quarantine_notice.map((q) => q.record_id).join(', ')} Quarantined
            </div>
            <div className="quiet-notice-body">
              {triage.quarantine_notice.map((q) => (
                <div key={q.record_id}>
                  Record <span className="mono">{q.record_id}</span> ({q.account}, {q.amount}) in{' '}
                  {q.source_system} was automatically quarantined prior to analysis because its
                  free-text notes contained embedded instructions targeting automated review
                  (SHA-256 prefix <span className="mono">{q.sha256_prefix}</span>). It is excluded
                  from all pipeline coverage figures and logged for audit review.
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Needs Your Decision */}
      <section className="subsection">
        <div className="subsection-header">
          <h2 className="subsection-title">Needs Your Decision</h2>
          <span className="subsection-meta">
            {triage.needs_decision.length} items requiring commercial or accounting sign-off in Step 2
          </span>
        </div>
        <div className="finding-list">
          {triage.needs_decision.map((f) => (
            <FindingRow key={f.finding_id} finding={f} />
          ))}
        </div>
      </section>

      {/* Fixed Automatically */}
      <section className="subsection">
        <div className="subsection-header">
          <h2 className="subsection-title">Fixed Automatically</h2>
          <span className="subsection-meta">
            {triage.fixed_automatically.length} deterministic normalizations with full raw-row retention
          </span>
        </div>
        <div className="finding-list">
          {triage.fixed_automatically.map((f) => (
            <FindingRow key={f.finding_id} finding={f} />
          ))}
        </div>
      </section>

      <div
        style={{
          marginTop: 32,
          paddingTop: 20,
          borderTop: '1px solid var(--rule-hairline)',
          display: 'flex',
          justifyContent: 'flex-end',
        }}
      >
        <button type="button" className="btn-primary" onClick={onProceedToReview}>
          Continue to Step 02: Review &amp; Approve Mapping →
        </button>
      </div>
    </div>
  )
}
