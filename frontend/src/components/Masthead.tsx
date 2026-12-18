import type { CompanyStatus, CompanySummary } from '../types/workspace'

export type StepNumber = 1 | 2 | 3 | 4

interface MastheadProps {
  companies: CompanySummary[]
  activeCompanyId: string
  companyStatus: CompanyStatus | null
  activeStep: StepNumber
  onSelectCompany: (companyId: string) => void
  onSelectStep: (step: StepNumber) => void
}

const STEPS: { num: StepNumber; label: string }[] = [
  { num: 1, label: 'Ingest & Triage' },
  { num: 2, label: 'Review & Approve Mapping' },
  { num: 3, label: 'Reconciled KPI Baseline & Lineage' },
  { num: 4, label: 'Operating Partner Memo & Next Acquisition' },
]

function humanStatusLabel(status: CompanyStatus | null): { text: string; tone: 'pending' | 'approved' | 'idle' } {
  if (!status || !status.has_run) {
    return { text: 'Ready for Post-Close Onboarding', tone: 'idle' }
  }
  if (status.is_stale_or_blocked) {
    return { text: 'Approved Snapshot · Newer Run Pending', tone: 'pending' }
  }
  if (status.can_access_baseline && status.state === 'REPORTED') {
    return { text: 'Certified Baseline Locked', tone: 'approved' }
  }
  return { text: 'Pending VP Approval', tone: 'pending' }
}

export function Masthead({
  companies,
  activeCompanyId,
  companyStatus,
  activeStep,
  onSelectCompany,
  onSelectStep,
}: MastheadProps) {
  const statusInfo = humanStatusLabel(companyStatus)
  const canAccessBaseline = Boolean(companyStatus?.can_access_baseline)
  const hasRun = Boolean(companyStatus?.has_run)

  return (
    <header className="masthead">
      <div className="container">
        <div className="masthead-top">
          <div className="brand-mark">
            <span className="brand-kicker">Slate Grey Capital · Portfolio Operations</span>
            <span className="brand-title">Post-Close Quality of Earnings &amp; KPI Baseline</span>
          </div>

          <div className="company-switcher-wrap">
            <span className="switcher-label">Portfolio Company</span>
            <div className="company-switcher" role="tablist" aria-label="Portfolio Company">
              {companies.map((c) => (
                <button
                  key={c.company_id}
                  type="button"
                  role="tab"
                  aria-selected={c.company_id === activeCompanyId}
                  className={`company-tab ${c.company_id === activeCompanyId ? 'active' : ''}`}
                  onClick={() => onSelectCompany(c.company_id)}
                >
                  <span>{c.display_name}</span>
                  <span className="company-tab-sub">{c.acquisition_label}</span>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="context-strip">
          <div className="context-meta">
            <span>
              <strong>{companyStatus?.display_name ?? 'Portfolio Company'}</strong>
            </span>
            {companyStatus && (
              <>
                <span className="context-sep">·</span>
                <span>{companyStatus.sector}</span>
                <span className="context-sep">·</span>
                <span>Period: {companyStatus.period_label}</span>
                <span className="context-sep">·</span>
                <span>Data Pull: {companyStatus.pull_date}</span>
              </>
            )}
          </div>
          <span className="status-tag">
            <span className={`status-dot ${statusInfo.tone}`} />
            {statusInfo.text}
          </span>
        </div>

        <nav className="stepper" aria-label="Onboarding Workflow Steps">
          {STEPS.map((s) => {
            const locked = (s.num === 3 || s.num === 4) && !canAccessBaseline
            const disabled = locked || (!hasRun && s.num > 1)
            return (
              <button
                key={s.num}
                type="button"
                className={`step-btn ${activeStep === s.num ? 'active' : ''}`}
                disabled={disabled}
                onClick={() => onSelectStep(s.num)}
                title={
                  locked
                    ? 'Complete Step 2 (Approve & Lock Mapping) to unlock the certified KPI baseline and memo.'
                    : s.label
                }
              >
                <span className="step-kicker">
                  <span>Step 0{s.num}</span>
                  {locked && <span className="step-lock">Locked · Approval Required</span>}
                </span>
                <span className="step-name">{s.label}</span>
              </button>
            )
          })}
        </nav>
      </div>
    </header>
  )
}
