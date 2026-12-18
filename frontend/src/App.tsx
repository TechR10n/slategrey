import { useCallback, useEffect, useState } from 'react'
import { api } from './api/client'
import { EngineerConsole } from './components/EngineerConsole'
import { LineageDrawer } from './components/LineageDrawer'
import { Masthead, type StepNumber } from './components/Masthead'
import { Step1Triage } from './components/Step1Triage'
import { Step2MappingReview } from './components/Step2MappingReview'
import { Step3Baseline } from './components/Step3Baseline'
import { Step4MemoPlaybook } from './components/Step4MemoPlaybook'
import type {
  CompanySummary,
  LineagePayload,
  PlaybookReuseReport,
  WorkspacePayload,
} from './types/workspace'

function detectInitialEngineerView(): boolean {
  const path = window.location.pathname.toLowerCase()
  const params = new URLSearchParams(window.location.search)
  return path.startsWith('/engineer') || params.get('view') === 'engineer'
}

export function App() {
  const [engineerMode, setEngineerMode] = useState<boolean>(detectInitialEngineerView)
  const [companies, setCompanies] = useState<CompanySummary[]>([])
  const [activeCompanyId, setActiveCompanyId] = useState<string>('northbeam')
  const [workspace, setWorkspace] = useState<WorkspacePayload | null>(null)
  const [activeStep, setActiveStep] = useState<StepNumber>(1)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [startingRun, setStartingRun] = useState(false)
  const [approving, setApproving] = useState(false)
  const [approvalFeedback, setApprovalFeedback] = useState<string | null>(null)

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [lineageLoading, setLineageLoading] = useState(false)
  const [lineageError, setLineageError] = useState<string | null>(null)
  const [lineageData, setLineageData] = useState<LineagePayload | null>(null)

  const [playbookReport, setPlaybookReport] = useState<PlaybookReuseReport | null>(null)
  const [runningPlaybook, setRunningPlaybook] = useState(false)
  const [playbookError, setPlaybookError] = useState<string | null>(null)

  const refreshCompanies = useCallback(async () => {
    try {
      const res = await api.listCompanies()
      setCompanies(res.companies)
    } catch {
      // ignore secondary refresh error; primary workspace error handles UX
    }
  }, [])

  const loadCompanyWorkspace = useCallback(
    async (companyId: string, preferredStep?: StepNumber) => {
      setLoading(true)
      setError(null)
      setApprovalFeedback(null)
      try {
        // Auto-initialize Acquisition #1 (Northbeam) on first visit; leave Acquisition #2 clean until initiated
        const autoStart = companyId === 'northbeam'
        const [ws, list] = await Promise.all([
          api.getWorkspace(companyId, autoStart),
          api.listCompanies(),
        ])
        setWorkspace(ws)
        setCompanies(list.companies)

        if (preferredStep) {
          const canAccess = ws.company.can_access_baseline
          if ((preferredStep === 3 || preferredStep === 4) && !canAccess) {
            setActiveStep(ws.company.has_run ? 2 : 1)
          } else {
            setActiveStep(preferredStep)
          }
        } else {
          setActiveStep(1)
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to load portfolio workspace')
      } finally {
        setLoading(false)
      }
    },
    [],
  )

  useEffect(() => {
    void loadCompanyWorkspace('northbeam', 1)
  }, [loadCompanyWorkspace])

  useEffect(() => {
    const onPopState = () => {
      setEngineerMode(detectInitialEngineerView())
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const handleSelectCompany = (companyId: string) => {
    if (companyId === activeCompanyId) return
    setActiveCompanyId(companyId)
    setDrawerOpen(false)
    void loadCompanyWorkspace(companyId, 1)
  }

  const handleSelectStep = (step: StepNumber) => {
    if (!workspace) return
    if ((step === 3 || step === 4) && !workspace.company.can_access_baseline) return
    if (step > 1 && !workspace.company.has_run) return
    setActiveStep(step)
  }

  const handleStartCompanyRun = async (goToStep: StepNumber = 1) => {
    setStartingRun(true)
    setError(null)
    try {
      const ws = await api.startCompanyRun(activeCompanyId)
      setWorkspace(ws)
      await refreshCompanies()
      setActiveStep(goToStep)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to initiate post-close onboarding triage')
    } finally {
      setStartingRun(false)
    }
  }

  const handleApproveMapping = async (
    approver: string,
    payload: {
      account_buckets: Record<string, string>
      customer_aliases: Record<string, string>
      policy: Record<string, string>
    },
  ) => {
    if (!workspace?.mapping_review) return
    setApproving(true)
    setApprovalFeedback(null)
    try {
      const res = await api.approveMapping(workspace.mapping_review.run_id, {
        approver,
        ...payload,
      })
      setWorkspace(res.workspace)
      await refreshCompanies()
      if (res.approved) {
        setActiveStep(3)
      } else {
        setApprovalFeedback(
          res.message || 'Verification flagged an issue with the edited mapping. Please review and re-approve.',
        )
      }
    } catch (err) {
      setApprovalFeedback(
        err instanceof Error ? err.message : 'Approval could not be completed.',
      )
    } finally {
      setApproving(false)
    }
  }

  const handleInspectLineage = async (kpiId: string, period?: string) => {
    setDrawerOpen(true)
    setLineageLoading(true)
    setLineageError(null)
    setLineageData(null)
    try {
      const data = await api.getLineage(activeCompanyId, kpiId, period)
      setLineageData(data)
    } catch (err) {
      setLineageError(err instanceof Error ? err.message : 'Unable to load lineage records')
    } finally {
      setLineageLoading(false)
    }
  }

  const handleRunAcquisition2 = async () => {
    setRunningPlaybook(true)
    setPlaybookError(null)
    try {
      const report = await api.runAcquisition2Playbook()
      setPlaybookReport(report)
      await refreshCompanies()
    } catch (err) {
      setPlaybookError(
        err instanceof Error ? err.message : 'Unable to run Acquisition #2 playbook',
      )
    } finally {
      setRunningPlaybook(false)
    }
  }

  const handleOpenSouthridgeReview = () => {
    setActiveCompanyId('southridge')
    setDrawerOpen(false)
    void loadCompanyWorkspace('southridge', 2)
  }

  const handleOpenEngineerConsole = () => {
    window.history.pushState({}, '', '/engineer')
    setEngineerMode(true)
  }

  const handleBackToVp = () => {
    window.history.pushState({}, '', '/')
    setEngineerMode(false)
    void loadCompanyWorkspace(activeCompanyId, activeStep)
  }

  if (engineerMode) {
    return <EngineerConsole onBackToVp={handleBackToVp} />
  }

  return (
    <div className="app-shell">
      <Masthead
        companies={companies}
        activeCompanyId={activeCompanyId}
        companyStatus={workspace?.company ?? null}
        activeStep={activeStep}
        onSelectCompany={handleSelectCompany}
        onSelectStep={handleSelectStep}
      />

      <main className="main-content">
        <div className="container">
          {loading ? (
            <div className="state-panel">
              <div className="section-kicker">Preparing Briefing</div>
              <h2>Loading portfolio company workspace…</h2>
              <p>
                Profiling source exports and reconciling raw general ledger, billing, and CRM
                pipeline records.
              </p>
            </div>
          ) : error ? (
            <div className="state-panel">
              <div className="section-kicker">Workspace Unavailable</div>
              <h2>Unable to load {activeCompanyId}</h2>
              <p>{error}</p>
              <button
                type="button"
                className="btn-primary"
                onClick={() => void loadCompanyWorkspace(activeCompanyId, activeStep)}
              >
                Retry Loading
              </button>
            </div>
          ) : !workspace || !workspace.company.has_run ? (
            <div className="state-panel">
              <div className="section-kicker">
                {workspace?.company.acquisition_label ?? 'Portfolio Onboarding'}
              </div>
              <h2>{workspace?.company.display_name ?? 'Portfolio Company'} — Ready for Post-Close Triage</h2>
              <p>
                Raw general ledger, billing subledger, and CRM pipeline exports for{' '}
                <strong>{workspace?.company.display_name}</strong> ({workspace?.company.period_label})
                are staged and tenant-isolated. Run Slate Grey Capital&apos;s forensic ontology
                playbook to triage data quality issues and prepare the mapping proposal for VP
                sign-off.
              </p>
              <button
                type="button"
                className="btn-primary accent"
                disabled={startingRun}
                onClick={() => void handleStartCompanyRun(1)}
              >
                {startingRun
                  ? 'Running Forensic Triage…'
                  : `Begin Post-Close Triage for ${workspace?.company.display_name}`}
              </button>
            </div>
          ) : (
            <>
              {activeStep === 1 && workspace.triage && (
                <Step1Triage
                  company={workspace.company}
                  triage={workspace.triage}
                  onProceedToReview={() => setActiveStep(2)}
                />
              )}

              {activeStep === 2 && workspace.mapping_review && (
                <Step2MappingReview
                  company={workspace.company}
                  review={workspace.mapping_review}
                  onApproved={handleApproveMapping}
                  approving={approving}
                  approvalFeedback={approvalFeedback}
                  onStartNewRevision={() => void handleStartCompanyRun(2)}
                />
              )}

              {activeStep === 3 && workspace.baseline && (
                <Step3Baseline
                  company={workspace.company}
                  baseline={workspace.baseline}
                  onInspectLineage={(kpiId, period) => void handleInspectLineage(kpiId, period)}
                  onProceedToMemo={() => setActiveStep(4)}
                  onReviewBlockedRun={() => setActiveStep(2)}
                />
              )}

              {activeStep === 4 && workspace.memo && (
                <Step4MemoPlaybook
                  company={workspace.company}
                  memo={workspace.memo}
                  playbookReport={playbookReport}
                  runningPlaybook={runningPlaybook}
                  playbookError={playbookError}
                  onRunAcquisition2={() => void handleRunAcquisition2()}
                  onOpenSouthridgeReview={handleOpenSouthridgeReview}
                />
              )}
            </>
          )}
        </div>
      </main>

      <footer className="footer-bar">
        <div className="container footer-inner">
          <span>Slate Grey Capital · Post-Close Portfolio Quality of Earnings</span>
          <div style={{ display: 'flex', gap: 18, alignItems: 'center' }}>
            <span>Penny-Exact Accounting · Executive Sign-Off Required · Full Invoice Audit Trail</span>
            <button
              type="button"
              className="btn-text"
              style={{ fontSize: 12, color: 'var(--ink-muted)' }}
              onClick={handleOpenEngineerConsole}
            >
              AI Engineer Console
            </button>
          </div>
        </div>
      </footer>

      <LineageDrawer
        open={drawerOpen}
        loading={lineageLoading}
        error={lineageError}
        lineage={lineageData}
        onClose={() => setDrawerOpen(false)}
      />
    </div>
  )
}

export default App
