import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { EngineeringTelemetry, TraceSpanItem } from '../types/workspace'

interface EngineerConsoleProps {
  onBackToVp: () => void
}

function SpanWaterfallRow({
  span,
  maxDurationMs,
}: {
  span: TraceSpanItem
  maxDurationMs: number
}) {
  const [open, setOpen] = useState(false)
  const pct = Math.max(4, Math.min(100, (span.duration_ms / Math.max(maxDurationMs, 0.1)) * 100))

  return (
    <div className="finding-row">
      <button
        type="button"
        className="span-row-btn"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <span className={`span-type-tag type-${span.span_type.toLowerCase()}`}>
          {span.span_type}
        </span>
        <span className="mono" style={{ fontWeight: 500 }}>
          {span.name}
        </span>
        <span className="span-bar-track">
          <span
            className={`span-bar-fill ${span.status === 'ERROR' ? 'err' : ''}`}
            style={{ width: `${pct}%` }}
          />
        </span>
        <span className="num mono" style={{ textAlign: 'right' }}>
          {span.duration_ms.toFixed(2)} ms
        </span>
        <span
          className="mono"
          style={{
            textAlign: 'right',
            color: span.status === 'ERROR' ? 'var(--status-crit)' : 'var(--status-ok)',
          }}
        >
          {span.status}
        </span>
      </button>

      {open && (
        <div className="finding-detail">
          <div className="eng-json-grid">
            <div>
              <div className="drawer-section-label">Inputs</div>
              <pre className="sql-block">{JSON.stringify(span.inputs, null, 2)}</pre>
            </div>
            <div>
              <div className="drawer-section-label">Outputs &amp; Attributes</div>
              <pre className="sql-block">
                {JSON.stringify(
                  {
                    outputs: span.outputs,
                    attributes: span.attributes,
                    ...(span.error ? { error: span.error } : {}),
                  },
                  null,
                  2,
                )}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export function EngineerConsole({ onBackToVp }: EngineerConsoleProps) {
  const [telemetry, setTelemetry] = useState<EngineeringTelemetry | null>(null)
  const [selectedRunId, setSelectedRunId] = useState<string>('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [mcpProbeOutput, setMcpProbeOutput] = useState<{
    title: string
    protocolVersion: string | null
    sessionMode: string | null
    body: unknown
  } | null>(null)
  const [probing, setProbing] = useState(false)

  const loadTelemetry = useCallback(async (runId?: string) => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.getEngineeringTelemetry(runId || undefined)
      setTelemetry(data)
      if (data.selected_run_id) {
        setSelectedRunId(data.selected_run_id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load engineering telemetry')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadTelemetry()
  }, [loadTelemetry])

  const handleRunMcpProbe = async (
    title: string,
    method: string,
    params: Record<string, unknown> = {},
  ) => {
    setProbing(true)
    try {
      const res = await api.probeMcp(method, params)
      setMcpProbeOutput({ title, ...res })
    } catch (err) {
      setMcpProbeOutput({
        title,
        protocolVersion: null,
        sessionMode: null,
        body: { error: err instanceof Error ? err.message : 'MCP probe failed' },
      })
    } finally {
      setProbing(false)
    }
  }

  const stateIndex = telemetry
    ? telemetry.state_machine.ordered_states.indexOf(telemetry.state_machine.current_state)
    : -1
  const maxSpanDuration = telemetry?.trace?.spans.length
    ? Math.max(...telemetry.trace.spans.map((s) => s.duration_ms), 0.1)
    : 1

  return (
    <div className="app-shell">
      <header className="masthead">
        <div className="container">
          <div className="masthead-top">
            <div className="brand-mark">
              <span className="brand-kicker">
                Slate Grey Capital · Engineer Dashboard (/engineer)
              </span>
              <span className="brand-title">
                Genie Ontology · A2A 1.0.0 · Stateless MCP · Unity AI Gateway · Traces
              </span>
            </div>
            <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => void loadTelemetry(selectedRunId)}
              >
                Refresh Telemetry
              </button>
              <button type="button" className="btn-primary" onClick={onBackToVp}>
                ← Back to VP QoE App
              </button>
            </div>
          </div>

          {telemetry && (
            <div className="context-strip">
              <div className="context-meta">
                <span>
                  <strong>MCP:</strong>{' '}
                  <span className="mono">
                    {telemetry.protocols.mcp.protocol_version} ({telemetry.protocols.mcp.session_mode})
                  </span>
                </span>
                <span className="context-sep">·</span>
                <span>
                  <strong>A2A:</strong>{' '}
                  <span className="mono">v{telemetry.protocols.a2a.protocol_version} (4 roles)</span>
                </span>
                <span className="context-sep">·</span>
                <span>
                  <strong>Unity Gateway:</strong>{' '}
                  <span className="mono">
                    {telemetry.protocols.model_gateway.model_service} [{telemetry.protocols.model_gateway.mode}]
                  </span>
                </span>
                <span className="context-sep">·</span>
                <span>
                  <strong>Genie Ontology:</strong>{' '}
                  <span className="mono">
                    {telemetry.protocols.ontology.genie_ontology?.live_connected
                      ? `${telemetry.protocols.ontology.genie_ontology.published_page_count} Published Pages (${telemetry.protocols.ontology.genie_ontology.mapped_concept_count}/${telemetry.protocols.ontology.counts.total} concepts)`
                      : `v${telemetry.protocols.ontology.version} (${telemetry.protocols.ontology.counts.total} concepts · YAML fallback)`}
                  </span>
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <label htmlFor="eng-run-select" className="switcher-label">
                  Inspect Run
                </label>
                <select
                  id="eng-run-select"
                  className="editorial-select mono"
                  value={selectedRunId}
                  onChange={(e) => {
                    setSelectedRunId(e.target.value)
                    void loadTelemetry(e.target.value)
                  }}
                >
                  {telemetry.runs.length === 0 ? (
                    <option value="">No live runs yet (showing baseline trace)</option>
                  ) : (
                    telemetry.runs.map((r) => (
                      <option key={r.run_id} value={r.run_id}>
                        {r.run_id} · {r.company_id} ({r.state})
                      </option>
                    ))
                  )}
                </select>
              </div>
            </div>
          )}
        </div>
      </header>

      <main className="main-content">
        <div className="container">
          {loading ? (
            <div className="state-panel">
              <div className="section-kicker">Loading Telemetry</div>
              <h2>Querying live lakehouse state, A2A tasks &amp; trace spans…</h2>
            </div>
          ) : error || !telemetry ? (
            <div className="state-panel">
              <div className="section-kicker">Telemetry Error</div>
              <h2>Unable to load engineering telemetry</h2>
              <p>{error}</p>
              {error?.toLowerCase().includes('not found') && (
                <p style={{ fontSize: 13, color: 'var(--ink-muted)' }}>
                  If you are running locally, restart your{' '}
                  <span className="mono">uvicorn</span> server (or run with{' '}
                  <span className="mono">--reload</span>) so the backend loads the{' '}
                  <span className="mono">/api/engineering/telemetry</span> route.
                </p>
              )}
              <button type="button" className="btn-primary" onClick={() => void loadTelemetry()}>
                Retry
              </button>
            </div>
          ) : (
            <>
              {/* 1. Explicit Orchestrator State Machine */}
              <section>
                <div className="subsection-header" style={{ marginTop: 0 }}>
                  <h2 className="subsection-title">1. Explicit Orchestrator State Machine</h2>
                  <span className="subsection-meta mono">
                    State: {telemetry.state_machine.current_state} · Repair Retries:{' '}
                    {telemetry.state_machine.retry_count} / 2 (Circuit Breaker)
                  </span>
                </div>

                <div className="state-track">
                  {telemetry.state_machine.ordered_states.map((st, idx) => {
                    const isCurrent = st === telemetry.state_machine.current_state
                    const isReached = stateIndex >= 0 && idx <= stateIndex
                    return (
                      <div
                        key={st}
                        className={`state-node ${isCurrent ? 'current' : isReached ? 'reached' : ''}`}
                      >
                        <div className="mono" style={{ fontSize: 11 }}>
                          0{idx + 1}
                        </div>
                        <div className="state-node-name">{st}</div>
                      </div>
                    )
                  })}
                </div>

                {telemetry.state_machine.last_error && (
                  <div className="quiet-notice accent" style={{ marginTop: 12 }}>
                    <div className="quiet-notice-body mono">
                      Last Error: {telemetry.state_machine.last_error}
                    </div>
                  </div>
                )}
              </section>

              {/* 2. A2A 1.0.0 Role Directory & Persisted Tasks */}
              <section className="subsection">
                <div className="subsection-header">
                  <h2 className="subsection-title">
                    2. A2A 1.0.0 Role Servers &amp; Persisted Task Ledger
                  </h2>
                  <a
                    href={telemetry.protocols.a2a.directory_card_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-text mono"
                  >
                    Open /.well-known/agent-card.json ↗
                  </a>
                </div>

                <div className="eng-role-grid">
                  {telemetry.protocols.a2a.roles.map((r) => (
                    <article key={r.role} className="eng-role-card">
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'baseline',
                          marginBottom: 4,
                        }}
                      >
                        <strong style={{ fontFamily: 'var(--font-serif)', fontSize: 17 }}>
                          {r.card.name}
                        </strong>
                        <span className="mono" style={{ fontSize: 11.5, color: 'var(--accent-burnt)' }}>
                          {r.task_count} task(s)
                        </span>
                      </div>
                      <div className="mono" style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                        POST {r.endpoint}
                        {r.role === 'reconciler' ? ' · 0 LLM' : ''}
                      </div>
                      <p style={{ fontSize: 12.5, color: 'var(--ink-secondary)', margin: '8px 0' }}>
                        {r.card.description}
                      </p>
                      <div style={{ marginTop: 8 }}>
                        <a
                          href={r.card_url}
                          target="_blank"
                          rel="noreferrer"
                          className="btn-text mono"
                          style={{ fontSize: 11.5 }}
                        >
                          Agent Card JSON ↗
                        </a>
                      </div>
                    </article>
                  ))}
                </div>

                <div className="table-wrap" style={{ marginTop: 18 }}>
                  <table className="editorial-table">
                    <thead>
                      <tr>
                        <th>Task ID</th>
                        <th>Role</th>
                        <th>A2A TaskState</th>
                        <th>Model Execution</th>
                        <th>Transitions</th>
                        <th>Status Message</th>
                      </tr>
                    </thead>
                    <tbody>
                      {telemetry.a2a_tasks.length === 0 ? (
                        <tr>
                          <td colSpan={6} style={{ color: 'var(--ink-muted)' }}>
                            No live A2A tasks recorded for this run yet. Open the VP App to trigger
                            Profiler → Mapper → Reconciler → Verifier/Reporter.
                          </td>
                        </tr>
                      ) : (
                        telemetry.a2a_tasks.map((t) => (
                          <tr key={t.task_id}>
                            <td className="mono">{t.task_id}</td>
                            <td className="mono">{t.role}</td>
                            <td className="mono" style={{ fontWeight: 500 }}>
                              {t.state}
                            </td>
                            <td className="mono">{t.model_mode || '—'}</td>
                            <td className="num">{t.history.length}</td>
                            <td style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>
                              {t.message}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </section>

              {/* 3. Genie / Unity Ontology Knowledge Page Coverage */}
              {telemetry.protocols.ontology.genie_ontology && (
                <section className="subsection" id="genie-ontology-coverage">
                  <div className="subsection-header">
                    <h2 className="subsection-title">
                      3. Genie / Unity Ontology Coverage (Published Knowledge Pages)
                    </h2>
                    <span className="subsection-meta mono">
                      source={telemetry.protocols.ontology.genie_ontology.source}
                      {telemetry.protocols.ontology.genie_ontology.domain
                        ? ` · ${telemetry.protocols.ontology.genie_ontology.domain}`
                        : ''}
                    </span>
                  </div>

                  <div className="eng-role-grid" style={{ marginBottom: 18 }}>
                    <article className="eng-role-card">
                      <div className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                        ONTOLOGY SOURCE
                      </div>
                      <div
                        style={{
                          fontSize: 17,
                          fontWeight: 700,
                          marginTop: 4,
                          color: telemetry.protocols.ontology.genie_ontology.live_connected
                            ? 'var(--status-ok)'
                            : 'var(--slate-deep)',
                        }}
                      >
                        {telemetry.protocols.ontology.genie_ontology.live_connected
                          ? 'Databricks Genie Ontology (Live)'
                          : 'Committed YAML (Offline)'}
                      </div>
                      <p style={{ fontSize: 12, color: 'var(--ink-secondary)', margin: '6px 0 0' }}>
                        Agents query <span className="mono">/api/2.0/knowledge/pages</span> via
                        stateless MCP <span className="mono">ontology_lookup</span>.
                      </p>
                    </article>

                    <article className="eng-role-card">
                      <div className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                        PUBLISHED KNOWLEDGE PAGES
                      </div>
                      <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4 }} className="num">
                        {telemetry.protocols.ontology.genie_ontology.published_page_count} /{' '}
                        {telemetry.protocols.ontology.genie_ontology.total_spec_pages}
                      </div>
                      <p style={{ fontSize: 12, color: 'var(--ink-secondary)', margin: '6px 0 0' }}>
                        6 KPIs · 9 Forensic Controls · 2 Domain &amp; Signal References
                      </p>
                    </article>

                    <article className="eng-role-card">
                      <div className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                        CONCEPT COVERAGE
                      </div>
                      <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4 }} className="num">
                        {telemetry.protocols.ontology.genie_ontology.live_connected
                          ? `${telemetry.protocols.ontology.genie_ontology.mapped_concept_count} / ${telemetry.protocols.ontology.genie_ontology.total_concept_count} (${telemetry.protocols.ontology.genie_ontology.coverage_pct}%)`
                          : `${telemetry.protocols.ontology.counts.total} / ${telemetry.protocols.ontology.counts.total} (Local)`}
                      </div>
                      <p style={{ fontSize: 12, color: 'var(--ink-secondary)', margin: '6px 0 0' }}>
                        14 Entities · 9 Controls · 6 KPIs · 6 Antipattern Signals
                      </p>
                    </article>

                    <article className="eng-role-card">
                      <div className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                        GOVERNANCE BOUNDARY
                      </div>
                      <div style={{ fontSize: 17, fontWeight: 700, marginTop: 4 }}>
                        Zero Company Evidence
                      </div>
                      <p style={{ fontSize: 12, color: 'var(--ink-secondary)', margin: '6px 0 0' }}>
                        Reusable PE rules only in Genie Ontology; PortCo financials stay in
                        tenant-isolated Delta tables.
                      </p>
                    </article>
                  </div>

                  <div className="table-wrap">
                    <table className="editorial-table">
                      <thead>
                        <tr>
                          <th>Knowledge Page Title</th>
                          <th>Category</th>
                          <th>Mapped Concept ID(s)</th>
                          <th>State</th>
                          <th>Databricks Resource</th>
                          <th>MCP Lookup</th>
                        </tr>
                      </thead>
                      <tbody>
                        {telemetry.protocols.ontology.genie_ontology.pages.map((pg) => (
                          <tr key={pg.display_name}>
                            <td style={{ fontWeight: 500 }}>{pg.display_name}</td>
                            <td>
                              <span className="mono" style={{ fontSize: 11.5 }}>
                                {pg.category}
                              </span>
                            </td>
                            <td className="mono" style={{ fontSize: 11.5 }}>
                              {pg.concept_ids.length <= 2
                                ? pg.concept_ids.join(', ')
                                : `${pg.concept_ids[0]} (+${pg.concept_ids.length - 1} more)`}
                            </td>
                            <td>
                              <span
                                className="mono"
                                style={{
                                  fontSize: 11,
                                  fontWeight: 600,
                                  color:
                                    pg.state === 'PUBLISHED'
                                      ? 'var(--status-ok)'
                                      : 'var(--ink-muted)',
                                }}
                              >
                                {pg.state}
                              </span>
                            </td>
                            <td className="mono" style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                              {pg.page_name || 'offline_yaml'}
                            </td>
                            <td>
                              <button
                                type="button"
                                className="btn-text mono"
                                style={{ fontSize: 11.5 }}
                                disabled={probing}
                                onClick={() =>
                                  void handleRunMcpProbe(
                                    `POST /mcp -> ontology_lookup(${pg.concept_ids[0]})`,
                                    'tools/call',
                                    {
                                      name: 'ontology_lookup',
                                      arguments: { concept_id: pg.concept_ids[0] },
                                    },
                                  )
                                }
                              >
                                Probe ↗
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {/* 4. Trace Span Waterfall (MLflow / JSON) */}
              <section className="subsection">
                <div className="subsection-header">
                  <h2 className="subsection-title">
                    4. Run Trace Span Waterfall (MLflow / JSON Observability)
                  </h2>
                  {telemetry.trace && (
                    <span className="subsection-meta mono">
                      trace_id={telemetry.trace.trace_id} · backend={telemetry.trace.tracing_backend} ·{' '}
                      {telemetry.trace.span_count} spans · {telemetry.trace.total_duration_ms} ms
                    </span>
                  )}
                </div>

                {!telemetry.trace || telemetry.trace.spans.length === 0 ? (
                  <p style={{ color: 'var(--ink-muted)' }}>No trace spans available yet.</p>
                ) : (
                  <div className="finding-list">
                    {telemetry.trace.spans.map((sp) => (
                      <SpanWaterfallRow
                        key={sp.span_id}
                        span={sp}
                        maxDurationMs={maxSpanDuration}
                      />
                    ))}
                  </div>
                )}
              </section>

              {/* 5. Stateless MCP Tool Catalog + Live Interactive Probe */}
              <section className="subsection">
                <div className="subsection-header">
                  <h2 className="subsection-title">
                    5. Stateless MCP Server ({telemetry.protocols.mcp.endpoint})
                  </h2>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    <button
                      type="button"
                      className="btn-secondary"
                      disabled={probing}
                      onClick={() => void handleRunMcpProbe('POST /mcp -> tools/list', 'tools/list')}
                    >
                      Live Probe: tools/list
                    </button>
                    <button
                      type="button"
                      className="btn-secondary"
                      disabled={probing}
                      onClick={() =>
                        void handleRunMcpProbe('POST /mcp -> ontology_lookup', 'tools/call', {
                          name: 'ontology_lookup',
                          arguments: { concept_id: 'pe.forensic.unbilled_revenue_accrual' },
                        })
                      }
                    >
                      Live Probe: ontology_lookup
                    </button>
                  </div>
                </div>

                {mcpProbeOutput && (
                  <div className="bridge-sheet" style={{ marginBottom: 16 }}>
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        marginBottom: 8,
                        fontSize: 12.5,
                      }}
                    >
                      <strong className="mono">{mcpProbeOutput.title}</strong>
                      <span className="mono" style={{ color: 'var(--status-ok)' }}>
                        MCP-Protocol-Version: {mcpProbeOutput.protocolVersion} · X-MCP-Session-Mode:{' '}
                        {mcpProbeOutput.sessionMode}
                      </span>
                    </div>
                    <pre className="sql-block" style={{ maxHeight: 240, overflow: 'auto' }}>
                      {JSON.stringify(mcpProbeOutput.body, null, 2)}
                    </pre>
                  </div>
                )}

                <div className="table-wrap">
                  <table className="editorial-table">
                    <thead>
                      <tr>
                        <th>Tool Name</th>
                        <th>Required Arguments</th>
                        <th>Description</th>
                      </tr>
                    </thead>
                    <tbody>
                      {telemetry.protocols.mcp.tools.map((tool) => {
                        const req = ((tool.inputSchema.required as string[]) || []).join(', ') || 'none'
                        return (
                          <tr key={tool.name}>
                            <td className="mono" style={{ fontWeight: 500 }}>
                              {tool.name}
                            </td>
                            <td className="mono">{req}</td>
                            <td style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>
                              {tool.description}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </section>

              {/* 6. Approval Digest Ledger & Quarantine Audit Log */}
              <section className="subsection">
                <div className="subsection-header">
                  <h2 className="subsection-title">
                    6. Approval Digest Ledger &amp; Prompt-Injection Quarantine Log
                  </h2>
                  <span className="subsection-meta">
                    Cryptographic SHA-256 governance &amp; pre-LLM guardrail audit
                  </span>
                </div>

                <div className="table-wrap" style={{ marginBottom: 24 }}>
                  <table className="editorial-table">
                    <thead>
                      <tr>
                        <th>Run ID</th>
                        <th>Company</th>
                        <th>Ver</th>
                        <th>Status</th>
                        <th>Approver</th>
                        <th>Approval Digest (SHA-256)</th>
                        <th>Manifest SHA-256</th>
                      </tr>
                    </thead>
                    <tbody>
                      {telemetry.mapping_versions.length === 0 ? (
                        <tr>
                          <td colSpan={7} style={{ color: 'var(--ink-muted)' }}>
                            No mapping versions persisted yet.
                          </td>
                        </tr>
                      ) : (
                        telemetry.mapping_versions.map((mv) => (
                          <tr key={`${mv.run_id}-${mv.mapping_version}`}>
                            <td className="mono">{mv.run_id}</td>
                            <td>{mv.company_id}</td>
                            <td className="mono">v{mv.mapping_version}</td>
                            <td className="mono" style={{ fontWeight: 500 }}>
                              {mv.status}
                            </td>
                            <td>{mv.approved_by || '—'}</td>
                            <td className="mono">{mv.approval_digest.slice(0, 20)}…</td>
                            <td className="mono">{mv.data_manifest_sha256.slice(0, 16)}…</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>

                <div className="drawer-section-label">
                  Quarantined Untrusted Records (silver_quarantine)
                </div>
                <div className="table-wrap">
                  <table className="editorial-table">
                    <thead>
                      <tr>
                        <th>Company</th>
                        <th>Source</th>
                        <th>Record ID</th>
                        <th>Concept ID</th>
                        <th>Matched Pattern</th>
                        <th>Raw Text SHA-256</th>
                      </tr>
                    </thead>
                    <tbody>
                      {telemetry.quarantine_log.length === 0 ? (
                        <tr>
                          <td colSpan={6} style={{ color: 'var(--ink-muted)' }}>
                            No quarantined records written to silver_quarantine yet (approve a run to
                            materialize silver tables).
                          </td>
                        </tr>
                      ) : (
                        telemetry.quarantine_log.map((q) => (
                          <tr key={`${q.company_id}-${q.record_id}`}>
                            <td>{q.company_id}</td>
                            <td className="mono">{q.source_system}</td>
                            <td className="mono" style={{ fontWeight: 500 }}>
                              {q.record_id}
                            </td>
                            <td className="mono">{q.rule_concept_id}</td>
                            <td className="mono">{q.matched_pattern}</td>
                            <td className="mono">{q.raw_text_sha256.slice(0, 20)}…</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </div>
      </main>

      <footer className="footer-bar">
        <div className="container footer-inner">
          <span>Slate Grey Capital · AI Engineer &amp; Protocol Console</span>
          <button type="button" className="btn-text" onClick={onBackToVp}>
            Return to Executive VP QoE View
          </button>
        </div>
      </footer>
    </div>
  )
}
