import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/client'
import type { CompanyStatus, ImpactPreview, MappingReviewPayload } from '../types/workspace'

interface Step2MappingReviewProps {
  company: CompanyStatus
  review: MappingReviewPayload
  onApproved: (approver: string, payload: {
    account_buckets: Record<string, string>
    customer_aliases: Record<string, string>
    policy: Record<string, string>
  }) => Promise<void>
  approving: boolean
  approvalFeedback: string | null
  onStartNewRevision?: () => void
}

export function Step2MappingReview({
  company,
  review,
  onApproved,
  approving,
  approvalFeedback,
  onStartNewRevision,
}: Step2MappingReviewProps) {
  const [accountBuckets, setAccountBuckets] = useState<Record<string, string>>(() =>
    Object.fromEntries(review.account_mappings.map((m) => [m.raw_account, m.current_bucket])),
  )
  const [customerAliases, setCustomerAliases] = useState<Record<string, string>>(() =>
    Object.fromEntries(review.customer_merges.map((m) => [m.raw_customer, m.canonical_customer])),
  )
  const [policy, setPolicy] = useState<Record<string, string>>(() => ({ ...review.policy }))
  const [preview, setPreview] = useState<ImpactPreview>(review.impact_preview)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)
  const [approver, setApprover] = useState(
    review.approved_by || 'VP of Account Quality & Due Diligence',
  )

  const [acctFilter, setAcctFilter] = useState('')
  const [bucketFilter, setBucketFilter] = useState('all')
  const [newAliasRaw, setNewAliasRaw] = useState('')
  const [newAliasCanon, setNewAliasCanon] = useState('')

  // Reset local draft state when switching company or run
  const prevRunKey = useRef(`${review.run_id}:${review.mapping_version}`)
  useEffect(() => {
    const key = `${review.run_id}:${review.mapping_version}`
    if (prevRunKey.current !== key) {
      prevRunKey.current = key
      setAccountBuckets(
        Object.fromEntries(review.account_mappings.map((m) => [m.raw_account, m.current_bucket])),
      )
      setCustomerAliases(
        Object.fromEntries(review.customer_merges.map((m) => [m.raw_customer, m.canonical_customer])),
      )
      setPolicy({ ...review.policy })
      setPreview(review.impact_preview)
      setApprover(review.approved_by || 'VP of Account Quality & Due Diligence')
      setPreviewError(null)
    }
  }, [review])

  // Fetch deterministic preview from backend whenever user edits accounts, aliases, or policies
  const isFirstRender = useRef(true)
  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false
      return
    }
    let cancelled = false
    const timer = window.setTimeout(async () => {
      setPreviewLoading(true)
      setPreviewError(null)
      try {
        const res = await api.previewMapping(review.run_id, {
          account_buckets: accountBuckets,
          customer_aliases: customerAliases,
          policy,
        })
        if (!cancelled) {
          setPreview(res)
        }
      } catch (err) {
        if (!cancelled) {
          setPreviewError(err instanceof Error ? err.message : 'Unable to compute preview')
        }
      } finally {
        if (!cancelled) {
          setPreviewLoading(false)
        }
      }
    }, 160)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [review.run_id, accountBuckets, customerAliases, policy])

  const filteredAccounts = useMemo(() => {
    const q = acctFilter.trim().toLowerCase()
    return review.account_mappings.filter((item) => {
      const current = accountBuckets[item.raw_account] ?? item.current_bucket
      if (bucketFilter !== 'all' && current !== bucketFilter) {
        return false
      }
      if (q && !item.raw_account.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [review.account_mappings, accountBuckets, acctFilter, bucketFilter])

  const editedAccountCount = useMemo(
    () =>
      review.account_mappings.filter(
        (m) => (accountBuckets[m.raw_account] ?? m.current_bucket) !== m.proposed_bucket,
      ).length,
    [review.account_mappings, accountBuckets],
  )

  const handleAddAlias = () => {
    if (!newAliasRaw || !newAliasCanon || newAliasRaw === newAliasCanon) return
    setCustomerAliases((prev) => ({ ...prev, [newAliasRaw]: newAliasCanon }))
    setNewAliasRaw('')
    setNewAliasCanon('')
  }

  const handleRemoveAlias = (rawCustomer: string) => {
    setCustomerAliases((prev) => {
      const next = { ...prev }
      delete next[rawCustomer]
      return next
    })
  }

  const handleResetToProposed = () => {
    setAccountBuckets(
      Object.fromEntries(review.account_mappings.map((m) => [m.raw_account, m.proposed_bucket])),
    )
    setCustomerAliases(
      Object.fromEntries(review.customer_merges.map((m) => [m.raw_customer, m.canonical_customer])),
    )
    setPolicy({ ...review.policy })
  }

  const handleSubmitApproval = async () => {
    if (!approver.trim()) return
    await onApproved(approver.trim(), {
      account_buckets: accountBuckets,
      customer_aliases: customerAliases,
      policy,
    })
  }

  const isLockedApproved = review.approval_status === 'approved' && !company.is_stale_or_blocked

  return (
    <div>
      <div className="section-header">
        <div>
          <div className="section-kicker">Step 02 · Human Approval Gate</div>
          <h1 className="section-title">{company.display_name} — Review &amp; Approve Mapping</h1>
          <p className="section-subtitle">
            Review or edit source account classifications, customer entity merges, and accounting
            policies before locking <span className="mono">ApprovedMapping v{review.mapping_version}</span>.
            Steps 3 and 4 remain sealed until sign-off is recorded.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button type="button" className="btn-secondary" onClick={handleResetToProposed}>
            Reset Edits
          </button>
          {isLockedApproved && onStartNewRevision && (
            <button type="button" className="btn-secondary" onClick={onStartNewRevision}>
              Start New Revision
            </button>
          )}
        </div>
      </div>

      {isLockedApproved && (
        <div className="quiet-notice ok">
          <div>
            <div className="quiet-notice-title">
              ApprovedMapping v{review.mapping_version} Locked · Signed by {review.approved_by}
            </div>
            <div className="quiet-notice-body">
              Approved at <span className="mono">{review.approved_at}</span> · Digest{' '}
              <span className="mono">{review.approval_digest.slice(0, 20)}…</span>. You may inspect
              Steps 3 and 4 or adjust parameters below and lock an updated approval.
            </div>
          </div>
        </div>
      )}

      {approvalFeedback && (
        <div className="quiet-notice accent">
          <div>
            <div className="quiet-notice-title">Verification Gate Blocked Publication</div>
            <div className="quiet-notice-body">{approvalFeedback}</div>
          </div>
        </div>
      )}

      <div className="review-layout">
        {/* Left Column: Policy Toggles, Customer Merges, Editable CoA Table */}
        <div>
          {/* 1. Accounting & Commercial Policy Toggles */}
          <section>
            <div className="subsection-header">
              <h2 className="subsection-title">1. Accounting &amp; Commercial Policy Decisions</h2>
              <span className="subsection-meta">Each policy is bound to its ontology definition</span>
            </div>

            {review.policy_controls.map((ctrl) => (
              <div key={ctrl.policy_key} className="policy-block">
                <h3 className="policy-title">{ctrl.title}</h3>
                <p className="policy-def">
                  <strong>{ctrl.ontology.name}</strong>{' '}
                  <span className="mono">({ctrl.ontology.concept_id})</span> —{' '}
                  {ctrl.ontology.definition}
                </p>

                <div className="radio-stack">
                  {ctrl.options.map((opt) => {
                    const selected = (policy[ctrl.policy_key] ?? ctrl.current_value) === opt.value
                    return (
                      <label
                        key={opt.value}
                        className={`radio-option ${selected ? 'selected' : ''}`}
                      >
                        <input
                          type="radio"
                          name={ctrl.policy_key}
                          value={opt.value}
                          checked={selected}
                          onChange={() =>
                            setPolicy((prev) => ({ ...prev, [ctrl.policy_key]: opt.value }))
                          }
                        />
                        <span>
                          <span className="radio-label">{opt.label}</span>
                          <span className="radio-impact num">{opt.impact_summary}</span>
                        </span>
                      </label>
                    )
                  })}
                </div>
              </div>
            ))}
          </section>

          {/* 2. Customer Entity Merges (Editable) */}
          <section className="subsection">
            <div className="subsection-header">
              <h2 className="subsection-title">2. Customer Entity Merges (1:1 Crosswalk)</h2>
              <span className="subsection-meta">
                {Object.keys(customerAliases).length} active merge(s)
              </span>
            </div>
            <p className="policy-def">
              <strong>{review.customer_ontology.name}</strong>{' '}
              <span className="mono">({review.customer_ontology.concept_id})</span> —{' '}
              {review.customer_ontology.definition}
            </p>

            <div className="table-wrap">
              <table className="editorial-table">
                <thead>
                  <tr>
                    <th>Source Billing Name</th>
                    <th>Canonical Customer</th>
                    <th className="right">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.keys(customerAliases).length === 0 ? (
                    <tr>
                      <td colSpan={3} style={{ color: 'var(--ink-muted)' }}>
                        No customer alias merges active. Top-10 concentration will use unmerged billing names (
                        {preview.unmerged_top10_pct}).
                      </td>
                    </tr>
                  ) : (
                    Object.entries(customerAliases).map(([rawCust, canonCust]) => (
                      <tr key={rawCust}>
                        <td>{rawCust}</td>
                        <td>
                          <select
                            aria-label={`Canonical customer for ${rawCust}`}
                            className="editorial-select"
                            value={canonCust}
                            onChange={(e) =>
                              setCustomerAliases((prev) => ({
                                ...prev,
                                [rawCust]: e.target.value,
                              }))
                            }
                          >
                            {review.distinct_customers.map((c) => (
                              <option key={c} value={c}>
                                {c}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="right">
                          <button
                            type="button"
                            className="btn-text"
                            onClick={() => handleRemoveAlias(rawCust)}
                          >
                            Remove merge
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Add custom 1:1 customer alias */}
            <div className="filter-bar" style={{ marginTop: 12 }}>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <select
                  aria-label="Add source billing alias"
                  className="editorial-select"
                  value={newAliasRaw}
                  onChange={(e) => setNewAliasRaw(e.target.value)}
                >
                  <option value="">Select source customer alias…</option>
                  {review.distinct_customers
                    .filter((c) => !(c in customerAliases))
                    .map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                </select>
                <span style={{ color: 'var(--ink-muted)' }}>→</span>
                <select
                  aria-label="Select canonical customer target"
                  className="editorial-select"
                  value={newAliasCanon}
                  onChange={(e) => setNewAliasCanon(e.target.value)}
                >
                  <option value="">Select canonical customer…</option>
                  {review.distinct_customers
                    .filter((c) => c !== newAliasRaw)
                    .map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                </select>
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={!newAliasRaw || !newAliasCanon || newAliasRaw === newAliasCanon}
                  onClick={handleAddAlias}
                >
                  Add Merge
                </button>
              </div>
            </div>
          </section>

          {/* 3. Source GL Account -> Canonical PE Bucket Mapping (Editable) */}
          <section className="subsection">
            <div className="subsection-header">
              <h2 className="subsection-title">3. Chart of Accounts Mapping</h2>
              <span className="subsection-meta">
                {review.account_mappings.length} source accounts · {editedAccountCount} modified
              </span>
            </div>
            <p className="policy-def">
              <strong>{review.account_ontology.name}</strong>{' '}
              <span className="mono">({review.account_ontology.concept_id})</span> —{' '}
              {review.account_ontology.definition}
            </p>

            <div className="filter-bar">
              <input
                type="search"
                className="editorial-input"
                placeholder="Filter source GL account…"
                value={acctFilter}
                onChange={(e) => setAcctFilter(e.target.value)}
                style={{ minWidth: 240 }}
              />
              <select
                aria-label="Filter by canonical bucket"
                className="editorial-select"
                value={bucketFilter}
                onChange={(e) => setBucketFilter(e.target.value)}
              >
                <option value="all">All Canonical Buckets</option>
                {review.allowed_buckets.map((b) => (
                  <option key={b.value} value={b.value}>
                    {b.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="table-wrap">
              <table className="editorial-table">
                <thead>
                  <tr>
                    <th>Source GL Account</th>
                    <th className="right">Lines</th>
                    <th className="right">Ledger Activity</th>
                    <th>Canonical PE Bucket</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredAccounts.map((item) => {
                    const current = accountBuckets[item.raw_account] ?? item.current_bucket
                    const isEdited = current !== item.proposed_bucket
                    return (
                      <tr key={item.raw_account} className={isEdited ? 'highlight-row' : undefined}>
                        <td>
                          <div>{item.raw_account}</div>
                          {isEdited && (
                            <div style={{ fontSize: 11.5, color: 'var(--accent-burnt)' }}>
                              Edited from proposed: {item.proposed_bucket}
                            </div>
                          )}
                        </td>
                        <td className="right num">{item.row_count}</td>
                        <td className="right num">{item.activity_usd}</td>
                        <td>
                          <select
                            aria-label={`Bucket for ${item.raw_account}`}
                            className="editorial-select"
                            value={current}
                            onChange={(e) =>
                              setAccountBuckets((prev) => ({
                                ...prev,
                                [item.raw_account]: e.target.value,
                              }))
                            }
                          >
                            {review.allowed_buckets.map((b) => (
                              <option key={b.value} value={b.value}>
                                {b.label}
                              </option>
                            ))}
                          </select>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>

        {/* Right Sticky Rail: Live EBITDA Decision Impact Preview & Approval Lock */}
        <aside className="impact-rail" aria-label="Live EBITDA Decision Impact Preview">
          <h2 className="impact-rail-title">Live EBITDA Decision Impact Preview</h2>
          <p className="impact-rail-sub">
            {previewLoading
              ? 'Recalculating exact figures…'
              : 'Exact dollar impact per policy toggle and account edit.'}
          </p>

          {previewError && (
            <div className="quiet-notice accent" style={{ padding: '10px 12px', marginBottom: 12 }}>
              <div className="quiet-notice-body">{previewError}</div>
            </div>
          )}

          {preview.validation_warnings.length > 0 && (
            <div className="quiet-notice accent" style={{ padding: '10px 12px', marginBottom: 12 }}>
              <div>
                <div className="quiet-notice-title">Tie-Out Warning</div>
                {preview.validation_warnings.map((w, i) => (
                  <div key={i} className="quiet-notice-body">
                    {w}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            {preview.ebitda_waterfall.map((step) => (
              <div key={step.id} className={`waterfall-row ${step.is_total ? 'total' : ''}`}>
                <div>
                  <div>{step.label}</div>
                  <div className="waterfall-note">{step.note}</div>
                </div>
                <div
                  className={`waterfall-val num ${
                    step.delta_display.startsWith('+')
                      ? 'positive'
                      : step.delta_display.startsWith('-')
                        ? 'accent'
                        : ''
                  }`}
                >
                  {step.delta_display}
                </div>
              </div>
            ))}
          </div>

          <div className="rail-mini-grid">
            <div>
              <div className="rail-mini-label">Gross Margin</div>
              <div className="rail-mini-val num">{preview.resulting_gross_margin_pct}</div>
            </div>
            <div>
              <div className="rail-mini-label">{preview.latest_period_label} DSO</div>
              <div className="rail-mini-val num">{preview.resulting_dso_days}</div>
            </div>
            <div>
              <div className="rail-mini-label">Top-10 Share</div>
              <div className="rail-mini-val num">{preview.resulting_top10_pct}</div>
            </div>
            <div>
              <div className="rail-mini-label">Pipeline Coverage</div>
              <div className="rail-mini-val num">
                {preview.pipeline_reported_x}{' '}
                <span style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
                  (alt {preview.pipeline_alternate_x})
                </span>
              </div>
            </div>
          </div>

          {/* Cryptographic Approval Binding */}
          <div className="digest-box">
            <div className="digest-label">Approval Digest Binding (SHA-256)</div>
            <div style={{ color: 'var(--ink-secondary)', marginBottom: 6 }}>
              Sign-off binds <strong>ApprovedMapping v{review.mapping_version}</strong> to the exact
              digest of <span className="mono">(data_manifest, mapping, rules, policy)</span>. Any
              later change invalidates approval automatically.
            </div>
            <div className="digest-hash mono">{preview.approval_digest}</div>
            <div style={{ marginTop: 6, color: 'var(--ink-muted)' }}>
              Manifest: <span className="mono">{preview.data_manifest_sha256.slice(0, 16)}…</span> ·
              Rules: <span className="mono">v{preview.rules_version}</span>
            </div>
          </div>

          <div style={{ marginBottom: 14 }}>
            <label
              htmlFor="approver-input"
              style={{
                display: 'block',
                fontSize: 11.5,
                fontWeight: 600,
                textTransform: 'uppercase',
                letterSpacing: '0.06em',
                color: 'var(--ink-muted)',
                marginBottom: 6,
              }}
            >
              Approving Executive
            </label>
            <input
              id="approver-input"
              type="text"
              className="editorial-input"
              style={{ width: '100%' }}
              value={approver}
              onChange={(e) => setApprover(e.target.value)}
              placeholder="Name or title of approving VP"
            />
          </div>

          <button
            type="button"
            className="btn-primary accent"
            style={{ width: '100%', justifyContent: 'center', padding: '12px 18px' }}
            disabled={approving || !approver.trim()}
            onClick={handleSubmitApproval}
          >
            {approving
              ? 'Verifying & Locking Baseline…'
              : `Approve & Lock Mapping (v${review.mapping_version})`}
          </button>
        </aside>
      </div>
    </div>
  )
}
