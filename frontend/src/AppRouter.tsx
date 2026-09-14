/** 功能：以 URL 为单一页面状态，提供认证守卫及可刷新恢复的业务路由。 */
import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useNavigate, useParams } from 'react-router'
import { AdminManagementPage } from './components/AdminManagementPage'
import { AppShell } from './components/AppShell'
import { HomePage } from './components/HomePage'
import { GrowthCenterPage } from './components/GrowthCenterPage'
import { InterviewHistoryPage } from './components/InterviewHistoryPage'
import { InterviewRoom } from './components/InterviewRoom'
import { LoginPage } from './components/LoginPage'
import { OrdersPage } from './components/OrdersPage'
import { PasswordResetPage } from './components/PasswordResetPage'
import { QuestionBankPage } from './components/QuestionBankPage'
import { QuestionBankStudyPage } from './components/QuestionBankStudyPage'
import { ReportView } from './components/ReportView'
import { SharedReportPage } from './components/SharedReportPage'
import { UserCenterPage } from './components/UserCenterPage'
import { ApiError, analyzeResume, completeInterview, createInterview, createOrder, getCurrentUser, getEntitlements, getInterview, getInterviewerProfiles, getInterviewReport, getInterviewTask, getLatestInterviewTask, getOrders, getPackages, getResume, getResumePreview, getResumes, login, mockPayOrder, pauseInterview, practiceWrongQuestion, register, resumeInterview, retryInterviewTask, streamInterviewTask, submitAnswer, uploadResume } from './lib/api'
import { clearAuthSession, loadAuthSession, saveAuthSession } from './lib/auth-session'
import type { AnswerResponse, AuthSession, Entitlement, InterviewHistoryItem, InterviewReport, InterviewResponse, InterviewTask, Order, Package, QuestionBankItem, Resume, ResumePreview, InterviewerProfile } from './types/api'

function errorMessage(error: unknown): string { return error instanceof ApiError ? error.message : '网络连接异常，请稍后重试。' }
function creditOf(entitlements: Entitlement[]): number { return entitlements.find((item) => item.benefit_code === 'trial_interview')?.remaining_credits ?? 0 }
function unlimitedOf(entitlements: Entitlement[]): boolean { return entitlements.find((item) => item.benefit_code === 'trial_interview')?.unlimited ?? false }

interface DetailProps { token: string; interview: InterviewResponse | null; report: InterviewReport | null; feedback: AnswerResponse | null; task: InterviewTask | null; loading: boolean; error: string | null; onLoad: (id: number, includeReport: boolean) => Promise<void>; onAnswer: (content: string) => Promise<void>; onComplete: () => Promise<void>; onPause: (paused: boolean) => Promise<void>; onRetryTask: () => Promise<void> }
function RouteLoading({ label }: { label: string }) { return <main className="route-loading"><span className="loading-mark">◈</span><p>{label}</p></main> }
function InterviewRoute(props: DetailProps) {
  const { id } = useParams(); const interviewId = Number(id)
  useEffect(() => { if (Number.isInteger(interviewId) && props.interview?.id !== interviewId) void props.onLoad(interviewId, false) }, [interviewId, props.token])
  if (!Number.isInteger(interviewId) || !props.interview || props.interview.id !== interviewId) return <RouteLoading label="正在恢复面试进度…" />
  return <InterviewRoom interview={props.interview} feedback={props.feedback} task={props.task} loading={props.loading} error={props.error} onAnswer={props.onAnswer} onComplete={props.onComplete} onPause={() => props.onPause(true)} onResume={() => props.onPause(false)} onRetryTask={props.onRetryTask} onBack={() => history.back()} />
}
function ReportRoute(props: DetailProps) {
  const { id } = useParams(); const interviewId = Number(id)
  useEffect(() => { if (Number.isInteger(interviewId) && (props.interview?.id !== interviewId || props.report?.interview_id !== interviewId)) void props.onLoad(interviewId, true) }, [interviewId, props.token])
  if (!Number.isInteger(interviewId) || !props.interview || !props.report || props.interview.id !== interviewId || props.report.interview_id !== interviewId) return <RouteLoading label="正在载入面试报告…" />
  return <ReportView token={props.token} interview={props.interview} report={props.report} onBack={() => history.back()} />
}

export default function AppRouter() {
  const navigate = useNavigate()
  const [session, setSession] = useState<AuthSession | null>(null)
  const [profiles, setProfiles] = useState<InterviewerProfile[]>([])
  const [entitlements, setEntitlements] = useState<Entitlement[]>([])
  const [packages, setPackages] = useState<Package[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [resumes, setResumes] = useState<Resume[]>([])
  const [interview, setInterview] = useState<InterviewResponse | null>(null)
  const [report, setReport] = useState<InterviewReport | null>(null)
  const [feedback, setFeedback] = useState<AnswerResponse | null>(null)
  const [task, setTask] = useState<InterviewTask | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { const saved = loadAuthSession(); if (saved) { setSession(saved); void refresh(saved.accessToken) } }, [])
  useEffect(() => { if (!session || !resumes.some((item) => item.parse_status === 'queued' || item.parse_status === 'processing' || item.analysis_status === 'processing')) return; const timer = window.setInterval(() => { void refreshResumes(session.accessToken) }, 1500); return () => window.clearInterval(timer) }, [session, resumes])
  useEffect(() => {
    if (!session || !task || !['queued', 'running', 'retrying'].includes(task.status)) return
    const controller = new AbortController()
    let cancelled = false
    let terminal = false
    let reconnectTimer: number | undefined
    const applyTask = async (next: InterviewTask) => {
      if (cancelled) return
      setTask(next)
      if (next.status === 'succeeded') { terminal = true; await settleSucceededTask(next) }
      if (next.status === 'failed') terminal = true
    }
    const connect = async () => {
      try {
        await streamInterviewTask(session.accessToken, task.interview_id, task.id, applyTask, controller.signal)
      } catch (caught) {
        if (cancelled || controller.signal.aborted) return
        try {
          await applyTask(await getInterviewTask(session.accessToken, task.interview_id, task.id))
        } catch (fallbackError) {
          if (!cancelled) setError(errorMessage(fallbackError ?? caught))
        }
      }
      if (!cancelled && !terminal) reconnectTimer = window.setTimeout(() => { void connect() }, 1500)
    }
    void connect()
    return () => { cancelled = true; controller.abort(); if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer) }
  }, [session?.accessToken, task?.id])

  async function refresh(token: string, showLoading = true): Promise<void> { if (showLoading) { setLoading(true); setError(null) } try { const [nextProfiles, nextEntitlements, nextResumes, nextPackages, nextOrders] = await Promise.all([getInterviewerProfiles(), getEntitlements(token), getResumes(token), getPackages(), getOrders(token)]); setProfiles(nextProfiles); setEntitlements(nextEntitlements); setResumes(nextResumes); setPackages(nextPackages); setOrders(nextOrders) } catch (caught) { if (caught instanceof ApiError && caught.status === 401) logout(); setError(errorMessage(caught)) } finally { if (showLoading) setLoading(false) } }
  async function refreshResumes(token: string): Promise<void> { try { setResumes(await getResumes(token)) } catch (caught) { if (caught instanceof ApiError && caught.status === 401) logout(); else setError(errorMessage(caught)) } }
  async function establish(token: string): Promise<void> { const user = await getCurrentUser(token); const next = { accessToken: token, user }; saveAuthSession(next); setSession(next); await refresh(token); navigate('/', { replace: true }) }
  async function handleLogin(email: string, password: string): Promise<void> { setLoading(true); setError(null); try { await establish((await login(email, password)).access_token) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function handleRegister(email: string, password: string, name: string): Promise<void> { setLoading(true); setError(null); try { await establish((await register(email, password, name)).access_token) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  function logout(): void { clearAuthSession(); setSession(null); setInterview(null); setReport(null); setFeedback(null); setTask(null); navigate('/login', { replace: true }) }
  function updateSessionUser(user: AuthSession['user']): void { if (!session) return; const next = { ...session, user }; saveAuthSession(next); setSession(next) }

  async function start(code: string, difficulty: InterviewResponse['difficulty'], limit: number, resumeId?: number): Promise<void> { if (!session) return; setLoading(true); setError(null); try { const next = await createInterview(session.accessToken, code, difficulty, limit, resumeId); setInterview(next.interview); setTask(next.task); setFeedback(null); await refresh(session.accessToken); navigate(`/interviews/${next.interview.id}`) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function startFromQuestionBank(item: QuestionBankItem, limit: number): Promise<void> { if (!session) throw new Error('登录会话已失效'); const next = await createInterview(session.accessToken, item.interviewer_profile_code, item.difficulty, limit, undefined, item.id); setInterview(next.interview); setTask(next.task); setFeedback(null); await refresh(session.accessToken, false); navigate(`/interviews/${next.interview.id}`) }
  async function upload(file: File): Promise<Resume> { if (!session) throw new Error('登录会话已失效'); setLoading(true); setError(null); try { const next = await uploadResume(session.accessToken, file); await refresh(session.accessToken); return await getResume(session.accessToken, next.id) } catch (caught) { setError(errorMessage(caught)); throw caught } finally { setLoading(false) } }
  async function analyze(id: number): Promise<void> { if (!session) return; setLoading(true); setError(null); try { await analyzeResume(session.accessToken, id); await refresh(session.accessToken) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function previewResume(id: number): Promise<ResumePreview> { if (!session) throw new Error('登录会话已失效'); return getResumePreview(session.accessToken, id) }
  async function purchase(packageCode: string): Promise<void> { if (!session) return; setLoading(true); setError(null); try { const idempotencyKey = globalThis.crypto?.randomUUID?.() ?? `checkout-${Date.now()}-${Math.random().toString(36).slice(2)}`; const order = await createOrder(session.accessToken, packageCode, idempotencyKey); if (order.status === 'pending') await mockPayOrder(session.accessToken, order.order_no); await refresh(session.accessToken) } catch (caught) { const message = errorMessage(caught); await refresh(session.accessToken); setError(message) } finally { setLoading(false) } }
  async function loadDetail(id: number, includeReport: boolean): Promise<void> { if (!session) return; setLoading(true); setError(null); try { const next = await getInterview(session.accessToken, id); setInterview(next); setFeedback(null); try { const latest = await getLatestInterviewTask(session.accessToken, id); setTask(latest); if (latest.task_type === 'evaluate_answer' && latest.status === 'succeeded' && latest.result) setFeedback(latest.result as unknown as AnswerResponse) } catch (taskError) { if (!(taskError instanceof ApiError && taskError.status === 404)) throw taskError; setTask(null) } if (includeReport && next.status === 'completed') setReport(await getInterviewReport(session.accessToken, id)); else setReport(null) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function settleSucceededTask(completedTask: InterviewTask): Promise<void> { if (!session) return; const nextInterview = await getInterview(session.accessToken, completedTask.interview_id); setInterview(nextInterview); if (completedTask.task_type === 'evaluate_answer' && completedTask.result) setFeedback(completedTask.result as unknown as AnswerResponse); if (completedTask.task_type === 'generate_report') { const nextReport = await getInterviewReport(session.accessToken, completedTask.interview_id); setReport(nextReport); navigate(`/reports/${completedTask.interview_id}`, { replace: true }) } await refresh(session.accessToken, false) }
  async function answer(content: string): Promise<void> { if (!session || !interview?.current_question) return; setLoading(true); setError(null); try { const response = await submitAnswer(session.accessToken, interview.id, interview.current_question.id, content); setInterview(response.interview); setTask(response.task); setFeedback(null); if (response.task.status === 'succeeded') await settleSucceededTask(response.task) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function setPaused(paused: boolean): Promise<void> { if (!session || !interview) return; setLoading(true); setError(null); try { setInterview(await (paused ? pauseInterview(session.accessToken, interview.id) : resumeInterview(session.accessToken, interview.id))); await refresh(session.accessToken) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function complete(): Promise<void> { if (!session || !interview) return; setLoading(true); setError(null); try { const response = await completeInterview(session.accessToken, interview.id); setInterview(response.interview); setTask(response.task); if (response.task.status === 'succeeded') await settleSucceededTask(response.task) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function retryCurrentTask(): Promise<void> { if (!session || !task) return; setLoading(true); setError(null); try { const next = await retryInterviewTask(session.accessToken, task.interview_id, task.id); setTask(next); setInterview(await getInterview(session.accessToken, task.interview_id)); if (next.status === 'succeeded') await settleSucceededTask(next) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  function open(item: InterviewHistoryItem): void { if (item.status === 'completed') navigate(`/reports/${item.id}`); else if (['generating', 'in_progress', 'evaluating', 'paused', 'ready_to_complete', 'report_generating', 'failed', 'answer_failed', 'report_failed'].includes(item.status)) navigate(`/interviews/${item.id}`); else setError('该面试状态异常，请稍后重试。') }
  async function retry(item: InterviewHistoryItem): Promise<void> { if (!session) throw new Error('登录会话已失效'); const next = await createInterview(session.accessToken, item.interviewer_profile_code, item.difficulty as InterviewResponse['difficulty'], item.question_limit, item.resume_id ?? undefined, item.question_bank_item_id ?? undefined); setInterview(next.interview); setTask(next.task); setFeedback(null); await refresh(session.accessToken, false); navigate(`/interviews/${next.interview.id}`) }
  async function practiceWrong(interviewId: number, questionId: number): Promise<void> { if (!session) throw new Error('登录会话已失效'); const key = globalThis.crypto?.randomUUID?.() ?? `wrong-${Date.now()}-${questionId}`; const next = await practiceWrongQuestion(session.accessToken, interviewId, questionId, 3, key); setInterview(next.interview); setTask(next.task); setFeedback(null); await refresh(session.accessToken, false); navigate(`/interviews/${next.interview.id}`) }

  if (!session) return <Routes><Route path="/login" element={<LoginPage loading={loading} error={error} onLogin={handleLogin} onRegister={handleRegister} />} /><Route path="/reset-password" element={<PasswordResetPage />} /><Route path="/share/:token" element={<SharedReportPage />} /><Route path="*" element={<Navigate to="/login" replace />} /></Routes>
  const shell = (page: React.ReactNode) => <AppShell userName={session.user.display_name} credit={creditOf(entitlements)} unlimited={unlimitedOf(entitlements)} isAdmin={session.user.role === 'admin'} onLogout={logout}>{page}</AppShell>
  const detailProps: DetailProps = { token: session.accessToken, interview, report, feedback, task, loading, error, onLoad: loadDetail, onAnswer: answer, onComplete: complete, onPause: setPaused, onRetryTask: retryCurrentTask }
  return <Routes>
    <Route path="/" element={shell(<HomePage profiles={profiles} entitlements={entitlements} resumes={resumes} loading={loading} error={error} onStart={start} onUploadResume={upload} onAnalyzeResume={analyze} onPreviewResume={previewResume} />)} />
    <Route path="/question-bank" element={<Navigate to="/question-bank/study" replace />} />
    <Route path="/question-bank/study" element={shell(<QuestionBankStudyPage token={session.accessToken} profiles={profiles} />)} />
    <Route path="/question-bank/mock" element={shell(<QuestionBankPage token={session.accessToken} profiles={profiles} unlimited={unlimitedOf(entitlements)} onStart={startFromQuestionBank} onOpenAiMode={() => navigate('/')} />)} />
    <Route path="/interviews" element={shell(<InterviewHistoryPage token={session.accessToken} unlimited={unlimitedOf(entitlements)} onContinue={open} onReport={(id) => navigate(`/reports/${id}`)} onRetry={retry} onPracticeWrong={practiceWrong} />)} />
    <Route path="/growth" element={shell(<GrowthCenterPage token={session.accessToken} onStartFirst={() => navigate('/')} onReport={(id) => navigate(`/reports/${id}`)} onPractice={(recommendation) => navigate(`/question-bank/mock?profile_code=${encodeURIComponent(recommendation.interviewer_profile_code)}&difficulty=${recommendation.difficulty}&question_type=${recommendation.question_type}&keyword=${encodeURIComponent(recommendation.competency)}`)} />)} />
    <Route path="/orders" element={shell(<OrdersPage packages={packages} orders={orders} loading={loading} onPurchase={purchase} />)} />
    <Route path="/account" element={shell(<UserCenterPage token={session.accessToken} user={session.user} entitlements={entitlements} onProfileUpdated={updateSessionUser} onResumeDeleted={(id) => setResumes((items) => items.filter((item) => item.id !== id))} onLogout={logout} onAccountDeleted={logout} />)} />
    <Route path="/interviews/:id" element={<InterviewRoute {...detailProps} />} />
    <Route path="/reports/:id" element={<ReportRoute {...detailProps} />} />
    <Route path="/share/:token" element={<SharedReportPage />} />
    <Route path="/admin" element={session.user.role === 'admin' ? <AdminManagementPage section="overview" token={session.accessToken} onBack={() => navigate('/')} /> : <Navigate to="/" replace />} />
    <Route path="/admin/packages" element={session.user.role === 'admin' ? <AdminManagementPage section="packages" token={session.accessToken} onBack={() => navigate('/')} /> : <Navigate to="/" replace />} />
    <Route path="/admin/question-bank" element={session.user.role === 'admin' ? <AdminManagementPage section="questions" token={session.accessToken} onBack={() => navigate('/')} /> : <Navigate to="/" replace />} />
    <Route path="/admin/users" element={session.user.role === 'admin' ? <AdminManagementPage section="users" token={session.accessToken} onBack={() => navigate('/')} /> : <Navigate to="/" replace />} />
    <Route path="/admin/orders" element={session.user.role === 'admin' ? <AdminManagementPage section="orders" token={session.accessToken} onBack={() => navigate('/')} /> : <Navigate to="/" replace />} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
}
