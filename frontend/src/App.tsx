import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import {
  Activity,
  ArrowUpRight,
  BookOpen,
  Bot,
  Clock3,
  FileText,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Plus,
  Send,
  Settings,
  ShieldCheck,
  Sparkles,
  Workflow,
  X,
} from 'lucide-react'

import {
  checkHealth,
  checkSession,
  login,
  logout,
  startResearch,
  resumeResearch,
  getHistory,
  getResearch,
  getReportPdfUrl,
  type ResearchResponse,
  type HistoryItem,
} from './api'
import './App.css'

type Page =
  | 'Overview'
  | 'Research Workspace'
  | 'Agent Activity'
  | 'Human Review'
  | 'Reports'
  | 'History'

type ApprovalDecision = 'approve' | 'reject'

const navigation = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Research Workspace', icon: FlaskConical },
  { label: 'Agent Activity', icon: Workflow },
  { label: 'Human Review', icon: ShieldCheck },
  { label: 'Reports', icon: FileText },
  { label: 'History', icon: Clock3 },
] as const

function App() {
  const [activePage, setActivePage] = useState<Page>('Overview')
  const [topic, setTopic] = useState('')
  const [instructions, setInstructions] = useState('')
  const [notice, setNotice] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const [apiConnected, setApiConnected] = useState(false)
  const [apiChecking, setApiChecking] = useState(true)

  const [researchResult, setResearchResult] =
    useState<ResearchResponse | null>(null)

  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isReviewing, setIsReviewing] = useState(false)
  const [approvalFeedback, setApprovalFeedback] = useState('')

  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyError, setHistoryError] = useState('')

  const [activityThreadId, setActivityThreadId] = useState('')
  const [activityResult, setActivityResult] =
    useState<ResearchResponse | null>(null)
  const [activityLoading, setActivityLoading] = useState(false)
  const [activityError, setActivityError] = useState('')

  const [reviewLoading, setReviewLoading] = useState(false)
  const [reviewError, setReviewError] = useState('')

  const [authChecking, setAuthChecking] = useState(true)
  const [authenticated, setAuthenticated] = useState(false)
  const [password, setPassword] = useState('')
  const [loginError, setLoginError] = useState('')
  const [isLoggingIn, setIsLoggingIn] = useState(false)
  const [isLoggingOut, setIsLoggingOut] = useState(false)

  // Verify FastAPI connection.
  useEffect(() => {
    let active = true

    const verifyConnection = async () => {
      try {
        const result = await checkHealth()

        if (active) {
          setApiConnected(result.status === 'ok')
        }
      } catch {
        if (active) {
          setApiConnected(false)
        }
      } finally {
        if (active) {
          setApiChecking(false)
        }
      }
    }

    verifyConnection()

    return () => {
      active = false
    }
  }, [])
  // Verify the user's login session.
  useEffect(() => {
    let active = true

    const verifyLoginSession = async () => {
      try {
        const result = await checkSession()

        if (active) {
          setAuthenticated(result.authenticated)
        }
      } catch {
        if (active) {
          setAuthenticated(false)
        }
      } finally {
        if (active) {
          setAuthChecking(false)
        }
      }
    }

    verifyLoginSession()

    return () => {
      active = false
    }
  }, [])

  // Load saved research sessions when a data page is opened.
  useEffect(() => {
    if (
      !authenticated ||
      (activePage !== 'Overview' &&
      activePage !== 'History' &&
      activePage !== 'Reports' &&
      activePage !== 'Agent Activity')
    ) {
      return
    }

    let active = true

    const loadHistory = async () => {
      try {
        setHistoryLoading(true)
        setHistoryError('')

        const result = await getHistory(50)

        if (active) {
          setHistoryItems(result.items)
        }
      } catch (error) {
        if (active) {
          setHistoryError(
            error instanceof Error
              ? error.message
              : 'Unable to load research history.',
          )
        }
      } finally {
        if (active) {
          setHistoryLoading(false)
        }
      }
    }

    loadHistory()

    return () => {
      active = false
    }
  }, [activePage, authenticated])
  // Restore pending approval requests from saved LangGraph checkpoints.
  useEffect(() => {
    if (
      !authenticated ||
      activePage !== 'Human Review' ||
      researchResult?.waiting_for_review
    ) {
      return
    }

    let active = true

    const restorePendingReview = async () => {
      try {
        setReviewLoading(true)
        setReviewError('')

        const history = await getHistory(50)

        if (!active) return

        setHistoryItems(history.items)

        const likelyPending = history.items.filter((item) =>
          /human_review|tool_approval|review|approval|pending|waiting/i.test(
            item.status,
          ),
        )

        const candidates = [
          researchResult?.thread_id,
          ...likelyPending.map((item) => item.thread_id),
          ...(likelyPending.length === 0
            ? history.items.map((item) => item.thread_id)
            : []),
        ].filter(
          (threadId, index, items): threadId is string =>
            Boolean(threadId) && items.indexOf(threadId) === index,
        )

        for (const threadId of candidates) {
          const result = await getResearch(threadId)

          if (!active) return

          if (result.waiting_for_review && result.pending_interrupt) {
            setResearchResult(result)
            setActivityThreadId(result.thread_id)
            setApprovalFeedback('')
            return
          }
        }
      } catch (error) {
        if (active) {
          setReviewError(
            error instanceof Error
              ? error.message
              : 'Unable to restore pending approval.',
          )
        }
      } finally {
        if (active) {
          setReviewLoading(false)
        }
      }
    }

    restorePendingReview()

    return () => {
      active = false
    }
    }, [
      activePage,
      authenticated,
      researchResult?.waiting_for_review,
      researchResult?.thread_id,
    ])
  // Derive the default activity workflow without setting state in an effect.
  const effectiveActivityThreadId =
    activityThreadId ||
    researchResult?.thread_id ||
    historyItems[0]?.thread_id ||
    ''

  // Load the selected workflow's actual state and activity log.
  useEffect(() => {
    if (
      !authenticated ||
      activePage !== 'Agent Activity' ||
      !effectiveActivityThreadId
    ) {
      return
    }

    let active = true

    const loadActivity = async () => {
      try {
        setActivityLoading(true)
        setActivityError('')

        const result = await getResearch(effectiveActivityThreadId)

        if (active) {
          setActivityResult(result)
        }
      } catch (error) {
        if (active) {
          setActivityResult(null)
          setActivityError(
            error instanceof Error
              ? error.message
              : 'Unable to load agent activity.',
          )
        }
      } finally {
        if (active) {
          setActivityLoading(false)
        }
      }
    }

    loadActivity()

    return () => {
      active = false
    }
  }, [activePage, authenticated, effectiveActivityThreadId])

  const openPage = (page: Page) => {
    setActivePage(page)
    setSidebarOpen(false)
    setNotice('')
  }

  const handleLogin = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setLoginError('')

    if (!password.trim()) {
      setLoginError('Please enter the demo password.')
      return
    }

    try {
      setIsLoggingIn(true)
      const result = await login(password)

      if (result.authenticated) {
        setAuthenticated(true)
        setPassword('')
      } else {
        setLoginError('Login was not successful.')
      }
    } catch (error) {
      setLoginError(
        error instanceof Error ? error.message : 'Unable to log in.',
      )
    } finally {
      setIsLoggingIn(false)
    }
  }

  const handleLogout = async () => {
    try {
      setIsLoggingOut(true)
      await logout()
    } catch (error) {
      setNotice(
        error instanceof Error ? error.message : 'Unable to log out.',
      )
      return
    } finally {
      setIsLoggingOut(false)
    }

    setAuthenticated(false)
    setPassword('')
    setLoginError('')
    setResearchResult(null)
    setHistoryItems([])
    setActivityResult(null)
    setActivityThreadId('')
    setActivePage('Overview')
  }


  const handleResearchSubmit = async (
    event: FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault()

    if (!topic.trim()) {
      setNotice('Please enter a research topic first.')
      return
    }

    if (topic.trim().length < 3) {
      setNotice('Research topic must contain at least 3 characters.')
      return
    }

    if (!apiConnected) {
      setNotice('Backend is unavailable. Please check the FastAPI server.')
      return
    }

    try {
      setIsSubmitting(true)
      setNotice('')
      setResearchResult(null)
      setApprovalFeedback('')

      const result = await startResearch(
        topic.trim(),
        instructions.trim(),
      )

      setResearchResult(result)
      setActivityThreadId(result.thread_id)
      setActivityResult(null)
      setNotice('Research workflow started successfully.')

      const history = await getHistory(50)
      setHistoryItems(history.items)
    } catch (error) {
      setNotice(
        error instanceof Error
          ? error.message
          : 'Unable to start research.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

    const handleApproval = async (decision: ApprovalDecision) => {
      if (!researchResult) {
        setNotice('No active research workflow found.')
        return
      }

     const pending = researchResult.pending_interrupt

      if (!researchResult.waiting_for_review || !pending) {
        setNotice('There is no pending approval for this workflow.')
        return
      }

      if (
        decision === 'reject' &&
        pending.type === 'human_review' &&
        !approvalFeedback.trim()
      ) {
        setNotice('Please provide feedback before rejecting the draft.')
        return
      }

      try {
        setIsReviewing(true)
        setNotice('')

       const result = await resumeResearch(
          researchResult.thread_id,
          decision,
          approvalFeedback.trim(),
      )

        setResearchResult(result)
        setActivityThreadId(result.thread_id)
        setApprovalFeedback('')

        if (result.waiting_for_review && result.pending_interrupt) {
          setNotice(
            result.pending_interrupt.type === 'tool_approval'
            ? 'Workflow is waiting for research tool approval.'
            : 'Workflow is waiting for draft review.',
          )
        } else {
          setNotice('Workflow resumed successfully.')
        }

      // Refresh history without keeping the approval button loading.
      getHistory(50)
        .then((history) => setHistoryItems(history.items))
        .catch((error) => console.error('History refresh failed:', error))

    } catch (error) {
      setNotice(
        error instanceof Error
          ? error.message
          : 'Unable to process the approval decision.',
      )
    } finally {
      setIsReviewing(false)
    }
  }

const renderOverview = () => {
  const completedCount = historyItems.filter(
    (item) => item.has_final,
  ).length

  const activeCount = historyItems.filter(
    (item) => !item.has_final,
  ).length

  return (
    <>
      <section className="welcome-section">
        <div>
          <div className="eyebrow">
            <Sparkles size={15} />
            MULTI-AGENT RESEARCH SYSTEM
          </div>

          <h2>Your research, intelligently coordinated.</h2>

          <p>
            Manage academic research workflows, monitor AI agents and review
            research outputs in one workspace.
          </p>

          <button
            className="primary-button"
            onClick={() => openPage('Research Workspace')}
          >
            <Plus size={17} />
            Start new research
          </button>
        </div>

        <div className="welcome-art" aria-hidden="true">
          <div className="art-orbit orbit-one" />
          <div className="art-orbit orbit-two" />

          <div className="art-core">
            <Workflow size={48} />
          </div>

          <div className="art-node node-one">
            <Bot size={19} />
          </div>

          <div className="art-node node-two">
            <BookOpen size={19} />
          </div>

          <div className="art-node node-three">
            <Sparkles size={19} />
          </div>
        </div>
      </section>

      <div className="section-heading">
        <div>
          <h3>Workspace overview</h3>
          <p>Your research system at a glance</p>
        </div>

        <span className="status-pill">
          <span className="status-dot" />

          {apiChecking
            ? 'Checking backend...'
            : apiConnected
              ? 'Backend connected'
              : 'Backend unavailable'}
        </span>
      </div>

      <section className="metric-grid">
        <MetricCard
          icon={<FlaskConical size={19} />}
          label="Research projects"
          value={historyLoading ? '...' : String(historyItems.length)}
          note="Saved research sessions"
        />

        <MetricCard
          icon={<Bot size={19} />}
          label="Active workflows"
          value={historyLoading ? '...' : String(activeCount)}
          note="Sessions without a final report"
        />

        <MetricCard
          icon={<ShieldCheck size={19} />}
          label="Pending approvals"
          value={researchResult?.waiting_for_review ? '1' : '0'}
          note="Current browser session"
        />

        <MetricCard
          icon={<FileText size={19} />}
          label="Reports generated"
          value={historyLoading ? '...' : String(completedCount)}
          note="Completed reports available"
        />
      </section>

      {historyError && (
        <div className="notice-message" role="alert">
          Unable to load overview statistics: {historyError}
        </div>
      )}

      <section className="content-grid">
        <div className="panel workflow-panel">
          <div className="panel-heading">
            <div>
              <h3>Research workflow</h3>
              <p>How your multi-agent system works</p>
            </div>

            <Workflow size={20} className="heading-icon" />
          </div>

          <div className="workflow-list">
            <WorkflowStep
              number="01"
              title="Research planning"
              description="The supervisor organizes the research task."
            />

            <WorkflowStep
              number="02"
              title="Source discovery"
              description="Research agents gather relevant academic sources."
            />

            <WorkflowStep
              number="03"
              title="Analysis & synthesis"
              description="Findings are analyzed and summarized."
            />

            <WorkflowStep
              number="04"
              title="Human review"
              description="You review and approve the research output."
            />

            <WorkflowStep
              number="05"
              title="Final report"
              description="The system prepares the final research report."
            />
          </div>
        </div>

        <div className="panel quick-panel">
          <div className="panel-heading">
            <div>
              <h3>Quick access</h3>
              <p>Go directly to a workspace</p>
            </div>

            <ArrowUpRight size={19} className="heading-icon" />
          </div>

          <QuickLink
            icon={<FlaskConical size={19} />}
            title="Research workspace"
            description="Create a new research task"
            onClick={() => openPage('Research Workspace')}
          />

          <QuickLink
            icon={<Activity size={19} />}
            title="Agent activity"
            description="Monitor workflow execution"
            onClick={() => openPage('Agent Activity')}
          />

          <QuickLink
            icon={<ShieldCheck size={19} />}
            title="Human review"
            description="Review pending decisions"
            onClick={() => openPage('Human Review')}
          />

          <QuickLink
            icon={<FileText size={19} />}
            title="Research reports"
            description="Access generated reports"
            onClick={() => openPage('Reports')}
          />
        </div>
      </section>
    </>
  )
}

const renderResearchWorkspace = () => (
  <section className="workspace-layout">
    <div className="page-intro">
      <div className="eyebrow">
        <FlaskConical size={15} />
        RESEARCH WORKSPACE
      </div>

      <h2>Start a research task</h2>

      <p>
        Describe your academic research topic and provide any additional
        instructions for the multi-agent workflow.
      </p>
    </div>

    <form className="panel research-form" onSubmit={handleResearchSubmit}>
      <div className="form-title">
        <div className="form-icon">
          <Sparkles size={20} />
        </div>

        <div>
          <h3>Research configuration</h3>
          <p>Define the objective for your research agents.</p>
        </div>
      </div>

      <label htmlFor="research-topic">Research topic</label>

      <input
        id="research-topic"
        value={topic}
        onChange={(event) => setTopic(event.target.value)}
        placeholder="e.g. Applications of generative AI in education"
        minLength={3}
        maxLength={500}
        required
      />

      <label htmlFor="research-instructions">
        Additional instructions <span>(optional)</span>
      </label>

      <textarea
        id="research-instructions"
        rows={5}
        value={instructions}
        onChange={(event) => setInstructions(event.target.value)}
        placeholder="Specify research objectives, scope, preferred sources or other requirements..."
        maxLength={5000}
      />

      <div className="form-footer">
        <span>
          <ShieldCheck size={15} />
          Human approval checkpoints are part of the workflow.
        </span>

        <button
          className="primary-button"
          type="submit"
          disabled={isSubmitting || apiChecking || !apiConnected}
        >
          <Send size={16} />

          {isSubmitting ? 'Starting research...' : 'Start research'}
        </button>
      </div>

      {notice && (
        <div className="notice-message" role="status">
          {notice}
        </div>
      )}

      {researchResult && (
        <div className="info-note research-result">
          <ShieldCheck size={20} />

          <div>
            <strong>Research workflow created</strong>

            <p>Thread ID: {researchResult.thread_id}</p>

            <p>
              Workflow status:{' '}
              {researchResult.waiting_for_review
                ? 'Waiting for human approval'
                : String(researchResult.state.status ?? 'Processing or completed')}
            </p>

            {researchResult.pending_interrupt && (
              <p>
                Approval stage:{' '}
                {researchResult.pending_interrupt.type === 'tool_approval'
                  ? 'Research tool approval'
                  : 'Draft report review'}
              </p>
            )}

            {researchResult.waiting_for_review && (
              <button
                className="primary-button"
                type="button"
                onClick={() => openPage('Human Review')}
              >
                Open human review
                <ArrowUpRight size={16} />
              </button>
            )}
          </div>
        </div>
      )}
    </form>

    <div className="info-note">
      <BookOpen size={19} />

      <div>
        <strong>What happens next?</strong>

        <p>
          The supervisor agent coordinates the workflow. Research agents
          gather information after tool approval, and a second review
          checkpoint allows you to approve the draft report.
        </p>
      </div>
    </div>
  </section>
)

const renderHumanReview = () => {
  const pending = researchResult?.pending_interrupt
  if (reviewLoading) {
    return (
      <section className="empty-page panel">
        <div className="empty-icon">
          <ShieldCheck size={28} />
        </div>

        <h2>Restoring pending review...</h2>

        <p>
          Checking saved research workflows for approval requests.
        </p>
      </section>
    )
  }

  if (reviewError) {
    return (
      <section className="empty-page panel">
        <div className="empty-icon">
          <ShieldCheck size={28} />
        </div>

        <h2>Unable to restore review</h2>

        <p>{reviewError}</p>
      </section>
    )
  }

  if (!researchResult) {
    return renderEmptyPage(
      <ShieldCheck size={28} />,
      'Human review center',
      'Start a research task first. Its pending approval request will appear here.',
    )
  }

  if (!researchResult.waiting_for_review || !pending) {
    return (
      <section className="empty-page panel">
        <div className="empty-icon">
          <ShieldCheck size={28} />
        </div>

        <h2>No pending approval</h2>

        <p>
          The current research workflow does not have an outstanding
          human approval request.
        </p>

        <p className="thread-id">
          Thread ID: {researchResult.thread_id}
        </p>
<button
          className="primary-button"
          onClick={() => openPage('Research Workspace')}
        >
          <Plus size={16} />
          Start new research
        </button>
      </section>
    )
  }

  const isToolApproval = pending.type === 'tool_approval'
  const questions = pending.research_questions
  const plannedTools = pending.planned_tools

  return (
    <section className="workspace-layout">
      <div className="page-intro">
        <div className="eyebrow">
          <ShieldCheck size={15} />
          HUMAN REVIEW
        </div>

        <h2>Review approval request</h2>

        <p>
          Review the workflow details before allowing the next
          stage to continue.
        </p>
      </div>

      <div className="panel research-form">
        <div className="form-title">
          <div className="form-icon">
            <ShieldCheck size={20} />
          </div>

          <div>
            <h3>
              {isToolApproval
                ? 'Research tool approval'
                : 'Draft report review'}
            </h3>

            <p>
              {isToolApproval
                ? 'The research agent is requesting permission to execute its planned tools.'
                : 'Review the generated draft before finalizing the report.'}
            </p>
          </div>
        </div>

        <label>Research topic</label>
        <p>{String(pending.topic ?? '')}</p>

        <label>Thread ID</label>
        <p className="thread-id">{researchResult.thread_id}</p>

        {isToolApproval ? (
          <>
            <label>Research questions</label>

            <div className="info-note">
              {Array.isArray(questions) && questions.length > 0 ? (
                <ul>
                  {questions.map((question, index) => (
                    <li key={index}>{String(question)}</li>
                  ))}
                </ul>
              ) : (
                <p>No research questions supplied.</p>
              )}
            </div>

            <label>Planned tools</label>

            <div className="info-note">
              <pre className="approval-json">
                {JSON.stringify(plannedTools ?? [], null, 2)}
              </pre>
            </div>
          </>
        ) : (
          <>
            <label>Draft report</label>

            <div className="info-note">
              <pre className="approval-json">
                {String(
                  pending.draft_report ?? 'No draft report supplied.',
                )}
              </pre>
            </div>

            <label>Revision count</label>
            <p>{String(pending.revision_count ?? 0)}</p>
          </>
        )}

        <label htmlFor="approval-feedback">
          Feedback {isToolApproval
            ? '(optional)'
            : '(required when rejecting)'}
        </label>

        <textarea
          id="approval-feedback"
          rows={4}
          value={approvalFeedback}
          onChange={(event) => setApprovalFeedback(event.target.value)}
          placeholder="Enter feedback if you want to reject this request..."
          maxLength={5000}
        />

        <div className="form-footer">
          <span>
            <ShieldCheck size={15} />
            {isToolApproval
              ? 'Approval allows the planned research tools to execute.'
              : 'Approval allows the draft to proceed toward finalization.'}
          </span>

          <div className="approval-actions">
            <button
              className="secondary-button"
              type="button"
              disabled={isReviewing}
              onClick={() => handleApproval('reject')}
            >
              Reject
            </button>

            <button
              className="primary-button"
              type="button"
              disabled={isReviewing}
              onClick={() => handleApproval('approve')}
            >
              {isReviewing ? 'Processing...' : 'Approve'}
            </button>
          </div>
        </div>

        {notice && (
          <div className="notice-message" role="status">
            {notice}
          </div>
        )}
      </div>
    </section>
  )
}

const renderHistory = () => (
  <section className="workspace-layout">
    <div className="page-intro">
      <div className="eyebrow">
        <Clock3 size={15} />
        RESEARCH HISTORY
      </div>

      <h2>Research history</h2>

      <p>
        View your previous and currently saved research workflows.
      </p>
    </div>

    <div className="panel history-panel">
      <div className="panel-heading">
        <div>
          <h3>Research sessions</h3>
          <p>
            {historyItems.length} session(s) retrieved from the backend
          </p>
        </div>

        <Clock3 size={20} className="heading-icon" />
      </div>

      {historyLoading && <p>Loading research history...</p>}

      {historyError && (
        <div className="notice-message" role="alert">
          {historyError}
        </div>
      )}

      {!historyLoading && !historyError && historyItems.length === 0 && (
        <p>No research sessions found.</p>
      )}

      <div className="history-list">
        {historyItems.map((item) => (
          <div className="history-card" key={item.thread_id}>
            <div>
              <h3>{item.topic}</h3>

              <p className="history-status">
                Status: {item.status.replaceAll('_', ' ')}
              </p>

              <p className="history-date">
                Updated: {new Date(item.updated_at).toLocaleString()}
              </p>

              <p className="thread-id">
                Thread: {item.thread_id}
              </p>
            </div>

            <div className="history-actions">
              <span className="status-pill">
                {item.has_final
                  ? 'Final report available'
                  : 'In progress'}
              </span>

              {item.has_final && (
                <a
                  className="secondary-button history-link"
                  href={getReportPdfUrl(item.thread_id)}
                  target="_blank"
                  rel="noreferrer"
                >
                  <FileText size={15} />
                  Download PDF
                </a>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  </section>
)

const renderReports = () => {
  const reports = historyItems.filter((item) => item.has_final)

  return (
    <section className="workspace-layout">
      <div className="page-intro">
        <div className="eyebrow">
          <FileText size={15} />
          RESEARCH REPORTS
        </div>

        <h2>Research reports</h2>

        <p>
          Access PDF reports generated by completed research workflows.
        </p>
      </div>

      <div className="panel history-panel">
        <div className="panel-heading">
          <div>
            <h3>Generated reports</h3>
            <p>{reports.length} report(s) available</p>
          </div>

          <FileText size={20} className="heading-icon" />
        </div>

        {historyLoading && <p>Loading reports...</p>}

        {historyError && (
          <div className="notice-message" role="alert">
            {historyError}
          </div>
        )}

        {!historyLoading && !historyError && reports.length === 0 && (
          <p>No final reports are available yet.</p>
        )}

        <div className="history-list">
          {reports.map((item) => (
            <div className="history-card" key={item.thread_id}>
              <div>
                <h3>{item.topic}</h3>

                <p className="history-date">
                  Updated: {new Date(item.updated_at).toLocaleString()}
                </p>

                <p className="thread-id">
                  Thread: {item.thread_id}
                </p>
              </div>

              <a
                className="primary-button history-link"
                href={getReportPdfUrl(item.thread_id)}
                target="_blank"
                rel="noreferrer"
              >
                <FileText size={15} />
                Open PDF
              </a>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

const renderAgentActivity = () => {
  const state = activityResult?.state
  const rawActivity = state?.activity_log
  const activityEntries = Array.isArray(rawActivity)
    ? rawActivity
    : []

  const metadata =
    state?.metadata && typeof state.metadata === 'object'
      ? (state.metadata as Record<string, unknown>)
      : {}

  const workflowStatus = String(state?.status ?? 'Unknown')

  const agentStatus =
    state?.agent_status && typeof state.agent_status === 'object'
      ? (state.agent_status as Record<string, unknown>)
      : {}

  return (
    <section className="workspace-layout">
      <div className="page-intro">
        <div className="eyebrow">
          <Activity size={15} />
          AGENT ACTIVITY
        </div>

        <h2>Agent activity</h2>

        <p>
          Inspect the actual execution events and status recorded by
          your LangGraph research workflow.
        </p>
      </div>

      <div className="panel history-panel">
        <div className="panel-heading">
          <div>
            <h3>Select research workflow</h3>
            <p>Choose a saved session to inspect its execution log.</p>
          </div>

          <Workflow size={20} className="heading-icon" />
        </div>

        <select
          className="activity-select"
          value={effectiveActivityThreadId}
          onChange={(event) => {
            setActivityThreadId(event.target.value)
            setActivityResult(null)
            setActivityError('')
          }}
        >
          <option value="">Select a research session</option>

          {historyItems.map((item) => (
            <option key={item.thread_id} value={item.thread_id}>
              {item.topic} â€” {item.status.replaceAll('_', ' ')}
            </option>
          ))}
        </select>

        {historyLoading && <p>Loading available workflows...</p>}

        {historyError && (
          <div className="notice-message" role="alert">
            {historyError}
          </div>
        )}

        {activityLoading && <p>Loading workflow activity...</p>}

        {activityError && (
          <div className="notice-message" role="alert">
            {activityError}
          </div>
        )}

        {!effectiveActivityThreadId && !historyLoading && (
          <p>No research session is available to inspect.</p>
        )}

        {activityResult && (
          <div className="activity-details">
            <div className="activity-summary">
              <div>
                <span>Workflow status</span>
                <strong>{workflowStatus.replaceAll('_', ' ')}</strong>
              </div>

              <div>
                <span>Activity events</span>
                <strong>{activityEntries.length}</strong>
              </div>

              <div>
                <span>Model provider</span>
                <strong>
                  {String(metadata.llm_provider ?? 'Not recorded')}
                </strong>
              </div>

              <div>
                <span>Model</span>
                <strong>{String(metadata.model ?? 'Not recorded')}</strong>
              </div>
            </div>

            <div className="panel-heading">
              <div>
                <h3>Agent status</h3>
                <p>Recorded agent execution states</p>
              </div>
            </div>

            {Object.keys(agentStatus).length > 0 ? (
              <div className="agent-status-list">
                {Object.entries(agentStatus).map(([agent, status]) => (
                  <div className="agent-status-item" key={agent}>
                    <strong>{agent.replaceAll('_', ' ')}</strong>
                    <span>{String(status)}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p>No individual agent status was recorded.</p>
            )}

            <div className="panel-heading">
              <div>
                <h3>Execution log</h3>
                <p>Events returned by the backend activity log</p>
              </div>
            </div>

            {activityEntries.length > 0 ? (
              <div className="activity-log">
                {activityEntries.map((entry, index) => (
                  <div className="activity-log-item" key={index}>
                    <span className="activity-log-marker" />

                    <div>
                      <strong>
                        {typeof entry === 'object' && entry !== null
                          ? String(
                            (entry as Record<string, unknown>).event ??
                            (entry as Record<string, unknown>).message ??
                            (entry as Record<string, unknown>).step ??
                            `Activity event ${index + 1}`,
                          )
                          : String(entry)}
                      </strong>

                      {typeof entry === 'object' && entry !== null && (
                        <pre>{JSON.stringify(entry, null, 2)}</pre>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p>No activity events were recorded for this workflow.</p>
            )}

            <p className="thread-id">
              Thread ID: {activityResult.thread_id}
            </p>
          </div>
        )}
      </div>
    </section>
  )
}

const renderEmptyPage = (
  icon: ReactNode,
  title: string,
  description: string,
) => (
  <section className="empty-page panel">
    <div className="empty-icon">{icon}</div>

    <h2>{title}</h2>

    <p>{description}</p>

    <span className="status-pill">
      <span className="status-dot" />
      Waiting for backend integration
    </span>
  </section>
)

const renderPage = () => {
  switch (activePage) {
    case 'Overview':
      return renderOverview()

    case 'Research Workspace':
      return renderResearchWorkspace()

    case 'Agent Activity':
      return renderAgentActivity()

    case 'Human Review':
      return renderHumanReview()

    case 'Reports':
      return renderReports()

    case 'History':
      return renderHistory()
  }
}

  if (authChecking) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <div className="brand-mark">
            <Workflow size={24} />
          </div>
          <h1>ResearchSphere AI</h1>
          <p>Checking secure demo session...</p>
        </section>
      </main>
    )
  }

  if (!authenticated) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <div className="auth-brand">
            <div className="brand-mark">
              <Workflow size={24} />
            </div>
            <span>RESEARCHSPHERE AI</span>
          </div>

          <div className="auth-icon">
            <ShieldCheck size={28} />
          </div>

          <h1>Welcome back</h1>
          <p>Enter the demo password to access the research workspace.</p>

          <form className="auth-form" onSubmit={handleLogin}>
            <label htmlFor="demo-password">Demo password</label>

            <input
              id="demo-password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />

            <button
              className="primary-button"
              type="submit"
              disabled={isLoggingIn}
            >
              {isLoggingIn ? 'Signing in...' : 'Access workspace'}
            </button>

            {loginError && (
              <div className="notice-message" role="alert">
                {loginError}
              </div>
            )}
          </form>

          <p className="auth-footnote">Protected research demo</p>
        </section>
      </main>
    )
  }

return (
  <div className="app-shell">
    {sidebarOpen && (
      <button
        className="mobile-overlay"
        aria-label="Close navigation"
        onClick={() => setSidebarOpen(false)}
      />
    )}

    <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <div className="brand">
        <div className="brand-mark">
          <Workflow size={23} />
        </div>

        <div>
          <h1>
            Research<span>Sphere AI</span>
          </h1>
          <p>MULTI-AGENT RESEARCH</p>
        </div>

        <button
          className="close-sidebar"
          aria-label="Close menu"
          onClick={() => setSidebarOpen(false)}
        >
          <X size={19} />
        </button>
      </div>

      <div className="nav-label">WORKSPACE</div>

      <nav className="navigation">
        {navigation.map(({ label, icon: Icon }) => (
          <button
            key={label}
            className={`nav-item ${activePage === label ? 'active' : ''}`}
            onClick={() => openPage(label)}
          >
            <Icon size={19} />
            <span>{label}</span>

            {activePage === label && (
              <span className="active-indicator" />
            )}
          </button>
        ))}
      </nav>

      <div className="sidebar-bottom">
        <div className="system-card">
          <div className="system-card-top">
            <span className="system-indicator" />
            <span>System status</span>
          </div>

          <strong>
            {apiChecking
              ? 'Checking connection...'
              : apiConnected
                ? 'Backend connected'
                : 'Backend unavailable'}
          </strong>

          <p>
            {apiConnected
              ? 'FastAPI service is responding.'
              : 'Unable to reach the API service.'}
          </p>
        </div>

        <button
          className="nav-item settings-item"
          onClick={() =>
            setNotice('Settings will be added in a later step.')
          }
        >
          <Settings size={19} />
          <span>Settings</span>
        </button>

        <div className="sidebar-version">
          ResearchSphere AI <span>v1.0</span>
        </div>
      </div>
    </aside>

    <main className="main-area">
      <header className="topbar">
        <div className="topbar-left">
          <button
            className="menu-button"
            aria-label="Open navigation"
            onClick={() => setSidebarOpen(true)}
          >
            <Menu size={21} />
          </button>

          <div className="breadcrumb">
            <span>Workspace</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{activePage}</strong>
          </div>
        </div>

        <div className="topbar-right">
          <div className="connection-label">
            <span className="status-dot" />

            {apiChecking
              ? 'Checking API'
              : apiConnected
                ? 'API connected'
                : 'API disconnected'}
          </div>
<button
   className="logout-button"
   type="button"
   onClick={handleLogout}
   disabled={isLoggingOut}
>
   {isLoggingOut ? 'Logging out...' : 'Log out'}
</button>
          <div className="avatar">RS</div>
        </div>
      </header>

      <div className="page-content">
        {notice &&
          activePage !== 'Research Workspace' &&
          activePage !== 'Human Review' && (
            <div className="notice-message global-notice" role="status">
              {notice}

              <button
                aria-label="Dismiss"
                onClick={() => setNotice('')}
              >
                <X size={16} />
              </button>
            </div>
          )}

        {renderPage()}
      </div>

      <footer className="app-footer">
        <span>ResearchSphere AI | Multi-Agent Research Studio</span>
        <span>Powered by LangGraph</span>
      </footer>
    </main>
  </div>
)
}

function MetricCard({
  icon,
  label,
  value,
  note,
}: {
  icon: ReactNode
  label: string
  value: string
  note: string
}) {
  return (
    <div className="panel metric-card">
      <div className="metric-top">
        <div className="metric-icon">{icon}</div>
        <span className="metric-placeholder">LIVE DATA</span>
      </div>

      <div className="metric-value">{value}</div>

      <h3>{label}</h3>

      <p>{note}</p>
    </div>
  )
}

function WorkflowStep({
  number,
  title,
  description,
}: {
  number: string
  title: string
  description: string
}) {
  return (
    <div className="workflow-step">
      <div className="step-number">{number}</div>

      <div className="step-copy">
        <strong>{title}</strong>
        <p>{description}</p>
      </div>

      <div className="step-arrow">
        <ArrowUpRight size={16} />
      </div>
    </div>
  )
}

function QuickLink({
  icon,
  title,
  description,
  onClick,
}: {
  icon: ReactNode
  title: string
  description: string
  onClick: () => void
}) {
  return (
    <button className="quick-link" onClick={onClick}>
      <div className="quick-link-icon">{icon}</div>

      <div className="quick-link-copy">
        <strong>{title}</strong>
        <p>{description}</p>
      </div>

      <ArrowUpRight size={17} className="quick-arrow" />
    </button>
  )
}

export default App



