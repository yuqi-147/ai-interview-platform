/** 功能：应用根编排层，管理认证会话、工作台数据和面试/报告视图切换。 */
import { useEffect, useState } from 'react'
import { DashboardPage } from './components/DashboardPage'
import { AdminPage } from './components/AdminPage'
import { InterviewRoom } from './components/InterviewRoom'
import { LoginPage } from './components/LoginPage'
import { ReportView } from './components/ReportView'
import { ApiError, analyzeResume, completeInterview, createInterview, createOrder, getCurrentUser, getEntitlements, getInterview, getInterviewHistory, getInterviewerProfiles, getInterviewReport, getOrders, getPackages, getResume, getResumes, login, mockPayOrder, pauseInterview, register, resumeInterview, submitAnswer, uploadResume } from './lib/api'
import { clearAuthSession, loadAuthSession, saveAuthSession } from './lib/auth-session'
import type { AnswerResponse, AuthSession, Entitlement, InterviewerProfile, InterviewHistoryItem, InterviewReport, InterviewResponse, Order, Package, Resume } from './types/api'

type Screen = 'dashboard' | 'admin' | 'interview' | 'report'
function errorMessage(error: unknown): string { return error instanceof ApiError ? error.message : '网络连接异常，请稍后重试。' }

export default function App() {
  const [session, setSession] = useState<AuthSession | null>(null)
  const [screen, setScreen] = useState<Screen>('dashboard')
  const [profiles, setProfiles] = useState<InterviewerProfile[]>([])
  const [entitlements, setEntitlements] = useState<Entitlement[]>([])
  const [packages, setPackages] = useState<Package[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [history, setHistory] = useState<InterviewHistoryItem[]>([])
  const [resumes, setResumes] = useState<Resume[]>([])
  const [interview, setInterview] = useState<InterviewResponse | null>(null)
  const [report, setReport] = useState<InterviewReport | null>(null)
  const [feedback, setFeedback] = useState<AnswerResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => { const saved = loadAuthSession(); if (saved) { setSession(saved); void refresh(saved.accessToken) } }, [])
  useEffect(() => {
    if (!session || !resumes.some((item) => item.parse_status === 'queued' || item.parse_status === 'processing' || item.analysis_status === 'processing')) return
    const timer = window.setInterval(() => { void refresh(session.accessToken) }, 1500)
    return () => window.clearInterval(timer)
  }, [session, resumes])

  async function refresh(token: string): Promise<void> {
    setLoading(true); setError(null)
    try { const [nextProfiles, nextEntitlements, nextHistory, nextResumes, nextPackages, nextOrders] = await Promise.all([getInterviewerProfiles(), getEntitlements(token), getInterviewHistory(token), getResumes(token), getPackages(), getOrders(token)]); setProfiles(nextProfiles); setEntitlements(nextEntitlements); setHistory(nextHistory); setResumes(nextResumes); setPackages(nextPackages); setOrders(nextOrders) }
    catch (caught) { if (caught instanceof ApiError && caught.status === 401) logout(); setError(errorMessage(caught)) }
    finally { setLoading(false) }
  }

  async function establish(token: string): Promise<void> { const user = await getCurrentUser(token); const next = { accessToken: token, user }; saveAuthSession(next); setSession(next); await refresh(token) }
  async function handleLogin(email: string, password: string): Promise<void> { setLoading(true); setError(null); try { await establish((await login(email, password)).access_token) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  async function handleRegister(email: string, password: string, name: string): Promise<void> { setLoading(true); setError(null); try { await establish((await register(email, password, name)).access_token) } catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) } }
  function logout(): void { clearAuthSession(); setSession(null); setScreen('dashboard'); setInterview(null); setReport(null); setFeedback(null) }

  async function start(code: string, difficulty: InterviewResponse['difficulty'], limit: number, resumeId?: number): Promise<void> {
    if (!session) return
    setLoading(true); setError(null)
    try { const next = await createInterview(session.accessToken, code, difficulty, limit, resumeId); setInterview(next.interview); setFeedback(null); setScreen('interview'); await refresh(session.accessToken) }
    catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) }
  }
  async function upload(file: File): Promise<Resume> {
    if (!session) throw new Error('登录会话已失效')
    setLoading(true); setError(null)
    try { const next = await uploadResume(session.accessToken, file); await refresh(session.accessToken); return await getResume(session.accessToken, next.id) }
    catch (caught) { setError(errorMessage(caught)); throw caught } finally { setLoading(false) }
  }
  async function analyze(id: number): Promise<void> {
    if (!session) return
    setLoading(true); setError(null)
    try { await analyzeResume(session.accessToken, id); await refresh(session.accessToken) }
    catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) }
  }
  async function purchase(packageCode: string): Promise<void> {
    if (!session) return
    setLoading(true); setError(null)
    try {
      const idempotencyKey = globalThis.crypto?.randomUUID?.() ?? `checkout-${Date.now()}-${Math.random().toString(36).slice(2)}`
      const order = await createOrder(session.accessToken, packageCode, idempotencyKey)
      if (order.status === 'pending') await mockPayOrder(session.accessToken, order.order_no)
      await refresh(session.accessToken)
    }
    catch (caught) {
      const message = errorMessage(caught)
      await refresh(session.accessToken)
      setError(message)
    }
    finally { setLoading(false) }
  }
  async function answer(content: string): Promise<void> {
    if (!session || !interview?.current_question) return
    setLoading(true); setError(null)
    try { const response = await submitAnswer(session.accessToken, interview.id, interview.current_question.id, content); setInterview(response.interview); if (response.task.status === 'succeeded' && response.task.result) setFeedback(response.task.result as unknown as AnswerResponse); await refresh(session.accessToken) }
    catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) }
  }
  async function setPaused(paused: boolean): Promise<void> {
    if (!session || !interview) return
    setLoading(true); setError(null)
    try { setInterview(await (paused ? pauseInterview(session.accessToken, interview.id) : resumeInterview(session.accessToken, interview.id))); await refresh(session.accessToken) }
    catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) }
  }
  async function complete(): Promise<void> {
    if (!session || !interview) return
    setLoading(true); setError(null)
    try { const response = await completeInterview(session.accessToken, interview.id); setInterview(response.interview); if (response.task.status === 'succeeded') { setReport(await getInterviewReport(session.accessToken, interview.id)); setScreen('report') } await refresh(session.accessToken) }
    catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) }
  }
  async function open(item: InterviewHistoryItem): Promise<void> {
    if (!session) return
    setLoading(true); setError(null)
    try { const next = await getInterview(session.accessToken, item.id); setInterview(next); setFeedback(null); if (item.status === 'completed') { setReport(await getInterviewReport(session.accessToken, item.id)); setScreen('report') } else if (item.status === 'in_progress' || item.status === 'paused' || item.status === 'ready_to_complete') setScreen('interview'); else setError('该面试未能正常开始，请创建一场新的模拟面试。') }
    catch (caught) { setError(errorMessage(caught)) } finally { setLoading(false) }
  }
  function back(): void { setScreen('dashboard'); setFeedback(null); if (session) void refresh(session.accessToken) }

  if (!session) return <LoginPage loading={loading} error={error} onLogin={handleLogin} onRegister={handleRegister} />
  if (screen === 'admin' && session.user.role === 'admin') return <AdminPage token={session.accessToken} onBack={back} />
  if (screen === 'interview' && interview) return <InterviewRoom interview={interview} feedback={feedback} task={null} loading={loading} error={error} onAnswer={answer} onComplete={complete} onPause={() => setPaused(true)} onResume={() => setPaused(false)} onRetryTask={async () => {}} onBack={back} />
  if (screen === 'report' && interview && report) return <ReportView interview={interview} report={report} onBack={back} />
  return <DashboardPage userName={session.user.display_name} profiles={profiles} entitlements={entitlements} packages={packages} orders={orders} history={history} resumes={resumes} loading={loading} error={error} isAdmin={session.user.role === 'admin'} onStart={start} onPurchase={purchase} onOpenAdmin={() => setScreen('admin')} onOpen={open} onUploadResume={upload} onAnalyzeResume={analyze} onLogout={logout} />
}
