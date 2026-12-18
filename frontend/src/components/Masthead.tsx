import type { CompanyStatus, CompanySummary } from '../types/workspace'

export type StepNumber = 1 | 2 | 3 | 4

interface MastheadProps {
  companies: CompanySummary[]
  activeCompanyId: string
  companyStatus: CompanyStatus | null
  activeStep: StepNumber
  onSelectCompany: (companyId: string) => void
  onSelectStep: (step: StepNumber) => void
  onOpenEngineerConsole: () => void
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

type StepVisualState = 'completed' | 'active' | 'ready' | 'locked'

function getStepState(
  stepNum: StepNumber,
  activeStep: StepNumber,
  hasRun: boolean,
  canAccessBaseline: boolean,
): StepVisualState {
  const locked = (stepNum === 3 || stepNum === 4) && !canAccessBaseline
  if (locked || (!hasRun && stepNum > 1)) {
    return 'locked'
  }
  if (stepNum === activeStep) {
    return 'active'
  }
  if (stepNum < activeStep || (canAccessBaseline && stepNum <= 2)) {
    return 'completed'
  }
  return 'ready'
}

function getStepStatusText(
  stepNum: StepNumber,
  state: StepVisualState,
  canAccessBaseline: boolean,
): string {
  if (state === 'completed') {
    if (stepNum === 2 && canAccessBaseline) return 'Approved'
    if (stepNum === 3) return 'Verified'
    return 'Done'
  }
  if (state === 'active') {
    if (stepNum === 1) return 'In Progress'
    if (stepNum === 2) return 'Decision Gate'
    if (stepNum === 3) return 'Certified'
    return 'Final Step'
  }
  if (state === 'ready') {
    return stepNum === 4 ? 'Final Step →' : 'Next →'
  }
  return 'Unlocks at Step 02'
}

export function Masthead({
  companies,
  activeCompanyId,
  companyStatus,
  activeStep,
  onSelectCompany,
  onSelectStep,
  onOpenEngineerConsole,
}: MastheadProps) {
  const statusInfo = humanStatusLabel(companyStatus)
  const canAccessBaseline = Boolean(companyStatus?.can_access_baseline)
  const hasRun = Boolean(companyStatus?.has_run)

  const progressPct = !hasRun
    ? 12
    : activeStep === 1
      ? 25
      : activeStep === 2
        ? 50
        : activeStep === 3
          ? 75
          : 100

  return (
    <header className="masthead">
      <div className="container">
        <div className="masthead-top">
          <div className="brand-mark">
            <span className="brand-kicker">Slate Grey Capital · Portfolio Operations</span>
            <span className="brand-title">Post-Close Quality of Earnings &amp; KPI Baseline</span>
          </div>

          <div className="masthead-controls">
            <div className="company-switcher" role="tablist" aria-label="Switch Company">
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

            <button
              type="button"
              className="engineer-nav-btn"
              onClick={onOpenEngineerConsole}
            >
              <span className="engineer-nav-dot" aria-hidden="true" />
              Engineer Dashboard
            </button>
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

        <div className="stepper-progress-track" aria-hidden="true">
          <div
            className={`stepper-progress-fill step-${activeStep}`}
            style={{ width: `${progressPct}%` }}
          />
        </div>

        <nav className="stepper" aria-label="Onboarding Workflow Steps">
          {STEPS.map((s) => {
            const state = getStepState(s.num, activeStep, hasRun, canAccessBaseline)
            const locked = state === 'locked'
            const statusText = getStepStatusText(s.num, state, canAccessBaseline)
            return (
              <button
                key={s.num}
                type="button"
                className={`step-btn step-num-${s.num} is-${state}`}
                disabled={locked}
                onClick={() => onSelectStep(s.num)}
                title={
                  locked
                    ? 'Complete Step 2 (Approve & Lock Mapping) to unlock the certified KPI baseline and memo.'
                    : s.label
                }
              >
                <span className="step-kicker">
                  <span className="step-kicker-left">
                    <span className="step-badge" aria-hidden="true">
                      {state === 'completed' ? '✓' : `0${s.num}`}
                    </span>
                    <span className="step-label-num">Step 0{s.num}</span>
                  </span>
                  <span className="step-pill">{statusText}</span>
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
