import { useEffect } from 'react'
import type { LineagePayload } from '../types/workspace'

interface LineageDrawerProps {
  open: boolean
  loading: boolean
  error: string | null
  lineage: LineagePayload | null
  onClose: () => void
}

export function LineageDrawer({
  open,
  loading,
  error,
  lineage,
  onClose,
}: LineageDrawerProps) {
  useEffect(() => {
    if (!open) return
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} aria-hidden="true" />
      <aside
        className="lineage-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="KPI Lineage and Audit Trail"
      >
        <div className="drawer-header">
          <div>
            <div className="section-kicker" style={{ marginBottom: 4 }}>
              Lineage &amp; Source Provenance
            </div>
            <h2 style={{ fontSize: 22 }}>
              {lineage ? `${lineage.ontology.name} · ${lineage.period_label}` : 'Loading Lineage…'}
            </h2>
            {lineage && (
              <div style={{ fontSize: 12, color: 'var(--ink-muted)', marginTop: 4 }}>
                {lineage.display_name} · <span className="mono">{lineage.ontology.concept_id}</span>
              </div>
            )}
          </div>
          <button type="button" className="btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>

        <div className="drawer-body">
          {loading && <p style={{ color: 'var(--ink-secondary)' }}>Loading verified source rows…</p>}

          {error && (
            <div className="quiet-notice accent">
              <div className="quiet-notice-body">{error}</div>
            </div>
          )}

          {!loading && !error && lineage && (
            <>
              <section className="drawer-section">
                <div className="drawer-section-label">Ontology Definition</div>
                <p style={{ margin: '0 0 8px', color: 'var(--ink-primary)' }}>
                  {lineage.ontology.definition}
                </p>
                {lineage.ontology.formula && (
                  <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginBottom: 4 }}>
                    <strong>Formula / Rule:</strong> {lineage.ontology.formula}
                  </div>
                )}
                {lineage.ontology.system_of_record && (
                  <div style={{ fontSize: 12.5, color: 'var(--ink-muted)' }}>
                    <strong>System of Record:</strong> {lineage.ontology.system_of_record} ·{' '}
                    <strong>Version:</strong> {lineage.ontology.version || '1.0.0'}
                  </div>
                )}
              </section>

              <section className="drawer-section">
                <div className="drawer-section-label">
                  Governed SQL ({lineage.view_name})
                </div>
                <pre className="sql-block">{lineage.sql}</pre>
              </section>

              <section className="drawer-section">
                <div className="drawer-section-label">
                  Supporting Source Rows ({lineage.summary.total_rows.toLocaleString()} total · Net{' '}
                  <span className="num">{lineage.summary.net_signed_amount}</span>)
                </div>

                {lineage.rows.length === 0 ? (
                  <p style={{ color: 'var(--ink-muted)' }}>
                    No source lineage rows found for this selection.
                  </p>
                ) : (
                  <div className="table-wrap">
                    <table className="editorial-table">
                      <thead>
                        <tr>
                          <th>Period</th>
                          <th>Source ID</th>
                          <th>Role</th>
                          <th className="right">Signed Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {lineage.rows.map((r, idx) => (
                          <tr key={`${r.source_record_id}-${r.role}-${idx}`}>
                            <td className="mono">{r.period}</td>
                            <td>
                              <div className="mono">{r.source_record_id}</div>
                              <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                                {r.detail}
                              </div>
                            </td>
                            <td style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
                              {r.role.replace(/_/g, ' ')}
                            </td>
                            <td className="right num mono">{r.signed_amount}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {lineage.summary.truncated && (
                  <p className="export-note" style={{ marginTop: 10 }}>
                    Displaying first {lineage.summary.returned_rows} of{' '}
                    {lineage.summary.total_rows.toLocaleString()} source rows. Full provenance is
                    retained in <span className="mono">lineage.csv</span>.
                  </p>
                )}
              </section>
            </>
          )}
        </div>
      </aside>
    </>
  )
}
