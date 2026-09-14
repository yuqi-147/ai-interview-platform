/** 功能：集中封装 FastAPI 调用、JWT 鉴权头和统一 API 错误处理。 */
import type { AdminDashboard, AdminOrder, AdminPage, AdminQuestion, AdminQuestionDraft, AdminUser, AuthenticatedUser, AuthToken, Entitlement, GrowthCenter, InterviewerProfile, InterviewHistoryDetail, InterviewHistoryItem, InterviewHistoryPage, InterviewReport, InterviewResponse, InterviewTask, InterviewTaskSubmission, MessageResult, Order, Package, PackageDraft, PackageUpdate, PasswordResetRequestResult, QuestionBankPage, QuestionImportResult, QuestionReviewStatus, QuestionType, ReportShare, ReportShareCreated, ReportShareDraft, Resume, ResumePreview, SharedReport, UserLearningStats } from '../types/api'
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
export class ApiError extends Error { constructor(message: string, readonly status: number) { super(message); this.name = 'ApiError' } }
function message(payload: unknown): string { return payload && typeof payload === 'object' && typeof (payload as { detail?: unknown }).detail === 'string' ? (payload as { detail: string }).detail : '请求失败，请稍后重试。' }
async function request<T>(path: string, options: RequestInit = {}): Promise<T> { const response = await fetch(`${API_BASE_URL}${path}`, options); const payload: unknown = await response.json().catch(() => null); if (!response.ok) throw new ApiError(message(payload), response.status); return payload as T }
function headers(token: string): HeadersInit { return { Authorization: `Bearer ${token}` } }
export function login(email: string, password: string): Promise<AuthToken> { return request('/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }) }) }
export function register(email: string, password: string, displayName: string): Promise<AuthToken> { return request('/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password, display_name: displayName }) }) }
export function getCurrentUser(token: string): Promise<AuthenticatedUser> { return request('/users/me', { headers: headers(token) }) }
export function updateCurrentUser(token: string, displayName: string): Promise<AuthenticatedUser> { return request('/users/me', { method: 'PATCH', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify({ display_name: displayName }) }) }
export function changeCurrentPassword(token: string, currentPassword: string, newPassword: string): Promise<MessageResult> { return request('/users/me/password', { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) }) }
export function getUserLearningStats(token: string): Promise<UserLearningStats> { return request('/users/me/stats', { headers: headers(token) }) }
export function deactivateCurrentAccount(token: string, currentPassword: string, confirmation: string): Promise<void> { return request('/users/me', { method: 'DELETE', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: currentPassword, confirmation }) }) }
export function requestPasswordReset(email: string): Promise<PasswordResetRequestResult> { return request('/auth/password-reset/request', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email }) }) }
export function confirmPasswordReset(token: string, newPassword: string): Promise<MessageResult> { return request('/auth/password-reset/confirm', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token, new_password: newPassword }) }) }
export function getInterviewerProfiles(): Promise<InterviewerProfile[]> { return request('/interviewer-profiles') }
export function getEntitlements(token: string): Promise<Entitlement[]> { return request('/entitlements/me', { headers: headers(token) }) }
export function getPackages(): Promise<Package[]> { return request('/orders/packages') }
export function getOrders(token: string): Promise<Order[]> { return request('/orders', { headers: headers(token) }) }
export function createOrder(token: string, packageCode: string, idempotencyKey: string): Promise<Order> { return request('/orders', { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json', 'Idempotency-Key': idempotencyKey }, body: JSON.stringify({ package_code: packageCode }) }) }
export function mockPayOrder(token: string, orderNo: string): Promise<Order> { return request(`/orders/${orderNo}/mock-pay`, { method: 'POST', headers: headers(token) }) }
export function getAdminDashboard(token: string): Promise<AdminDashboard> { return request('/admin/dashboard', { headers: headers(token) }) }
function queryString(values: Record<string, string | number | boolean | undefined>): string { const params = new URLSearchParams(); Object.entries(values).forEach(([key, value]) => { if (value !== undefined && value !== '') params.set(key, String(value)) }); const query = params.toString(); return query ? `?${query}` : '' }
export function getManagedUsers(token: string, filters: { offset?: number; limit?: number; keyword?: string; role?: 'user' | 'admin'; is_active?: boolean } = {}): Promise<AdminPage<AdminUser>> { return request(`/admin/users${queryString(filters)}`, { headers: headers(token) }) }
export function updateManagedUser(token: string, userId: number, payload: { role?: 'user' | 'admin'; is_active?: boolean }): Promise<AdminUser> { return request(`/admin/users/${userId}`, { method: 'PATCH', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }) }
export function getManagedOrders(token: string, filters: { offset?: number; limit?: number; keyword?: string; status?: 'pending' | 'paid'; package_code?: string } = {}): Promise<AdminPage<AdminOrder>> { return request(`/admin/orders${queryString(filters)}`, { headers: headers(token) }) }
export function getManagedPackages(token: string): Promise<Package[]> { return request('/admin/packages', { headers: headers(token) }) }
export function createManagedPackage(token: string, payload: PackageDraft): Promise<Package> { return request('/admin/packages', { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }) }
export function updateManagedPackage(token: string, code: string, payload: PackageUpdate): Promise<Package> { return request(`/admin/packages/${code}`, { method: 'PATCH', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }) }
export function getManagedQuestions(token: string, filters: { offset?: number; limit?: number; keyword?: string; profile_code?: string; difficulty?: string; question_type?: QuestionType | ''; is_active?: boolean; review_status?: QuestionReviewStatus | '' } = {}): Promise<AdminPage<AdminQuestion>> { return request(`/admin/question-bank${queryString(filters)}`, { headers: headers(token) }) }
export function createManagedQuestion(token: string, payload: AdminQuestionDraft): Promise<AdminQuestion> { return request('/admin/question-bank', { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }) }
export function updateManagedQuestion(token: string, id: number, payload: Partial<AdminQuestionDraft>): Promise<AdminQuestion> { return request(`/admin/question-bank/${id}`, { method: 'PATCH', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }) }
export function deleteManagedQuestion(token: string, id: number): Promise<void> { return request(`/admin/question-bank/${id}`, { method: 'DELETE', headers: headers(token) }) }
export function importManagedQuestions(token: string, file: File, duplicateMode: 'skip' | 'update'): Promise<QuestionImportResult> { const body = new FormData(); body.append('file', file); return request(`/admin/question-bank/import?duplicate_mode=${duplicateMode}`, { method: 'POST', headers: headers(token), body }) }
export function getInterviewHistory(token: string): Promise<InterviewHistoryItem[]> { return request('/interviews', { headers: headers(token) }) }
export function getQuestionBank(token: string, filters: { offset?: number; limit?: number; keyword?: string; profile_code?: string; difficulty?: string; question_type?: string } = {}): Promise<QuestionBankPage> { return request(`/question-bank${queryString(filters)}`, { headers: headers(token) }) }
export function getInterviewHistoryPage(token: string, filters: { offset?: number; limit?: number; keyword?: string; status?: string; difficulty?: string } = {}): Promise<InterviewHistoryPage> { return request(`/interviews/history${queryString(filters)}`, { headers: headers(token) }) }
export function getInterviewHistoryDetail(token: string, id: number): Promise<InterviewHistoryDetail> { return request(`/interviews/${id}/history-detail`, { headers: headers(token) }) }
export function getGrowthCenter(token: string): Promise<GrowthCenter> { return request('/interviews/growth', { headers: headers(token) }) }
export function deleteInterview(token: string, id: number): Promise<void> { return request(`/interviews/${id}`, { method: 'DELETE', headers: headers(token) }) }
export function getResumes(token: string): Promise<Resume[]> { return request('/resumes', { headers: headers(token) }) }
export function getResume(token: string, id: number): Promise<Resume> { return request(`/resumes/${id}`, { headers: headers(token) }) }
export function getResumePreview(token: string, id: number): Promise<ResumePreview> { return request(`/resumes/${id}/preview`, { headers: headers(token) }) }
export function deleteResume(token: string, id: number): Promise<void> { return request(`/resumes/${id}`, { method: 'DELETE', headers: headers(token) }) }
export function uploadResume(token: string, file: File): Promise<Resume> { const body = new FormData(); body.append('file', file); return request('/resumes', { method: 'POST', headers: headers(token), body }) }
export function analyzeResume(token: string, id: number): Promise<Resume> { return request(`/resumes/${id}/analysis`, { method: 'POST', headers: headers(token) }) }
export function createInterview(token: string, code: string, difficulty: InterviewResponse['difficulty'], questionLimit: number, resumeId?: number, questionBankItemId?: number): Promise<InterviewTaskSubmission> { return request('/interviews', { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify({ interviewer_profile_code: code, difficulty, question_limit: questionLimit, resume_id: resumeId, question_bank_item_id: questionBankItemId }) }) }
export function getInterview(token: string, id: number): Promise<InterviewResponse> { return request(`/interviews/${id}`, { headers: headers(token) }) }
export function submitAnswer(token: string, interviewId: number, questionId: number, content: string): Promise<InterviewTaskSubmission> { return request(`/interviews/${interviewId}/questions/${questionId}/answers`, { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify({ content }) }) }
export function practiceWrongQuestion(token: string, interviewId: number, questionId: number, questionLimit: number, idempotencyKey: string): Promise<InterviewTaskSubmission> { return request(`/interviews/${interviewId}/questions/${questionId}/practice`, { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json', 'Idempotency-Key': idempotencyKey }, body: JSON.stringify({ question_limit: questionLimit }) }) }
export function completeInterview(token: string, id: number): Promise<InterviewTaskSubmission> { return request(`/interviews/${id}/complete`, { method: 'POST', headers: headers(token) }) }
export function getInterviewTask(token: string, interviewId: number, taskId: string): Promise<InterviewTask> { return request(`/interviews/${interviewId}/tasks/${taskId}`, { headers: headers(token) }) }
export async function streamInterviewTask(token: string, interviewId: number, taskId: string, onTask: (task: InterviewTask) => void | Promise<void>, signal: AbortSignal): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/interviews/${interviewId}/tasks/${taskId}/events`, {
    headers: { ...headers(token), Accept: 'text/event-stream' },
    signal,
  })
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null)
    throw new ApiError(message(payload), response.status)
  }
  if (!response.body) throw new ApiError('浏览器无法读取任务状态流。', 0)

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    buffer += decoder.decode(value, { stream: !done }).replaceAll('\r\n', '\n')
    let boundary = buffer.indexOf('\n\n')
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)
      const lines = block.split('\n')
      const eventName = lines.find((line) => line.startsWith('event:'))?.slice(6).trim()
      const data = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trimStart()).join('\n')
      if (eventName === 'task' && data) await onTask(JSON.parse(data) as InterviewTask)
      if (eventName === 'error' && data) throw new ApiError(message(JSON.parse(data) as unknown), 404)
      boundary = buffer.indexOf('\n\n')
    }
    if (done) return
  }
}
export function getLatestInterviewTask(token: string, interviewId: number): Promise<InterviewTask> { return request(`/interviews/${interviewId}/tasks/latest`, { headers: headers(token) }) }
export function retryInterviewTask(token: string, interviewId: number, taskId: string): Promise<InterviewTask> { return request(`/interviews/${interviewId}/tasks/${taskId}/retry`, { method: 'POST', headers: headers(token) }) }
export function getInterviewReport(token: string, id: number): Promise<InterviewReport> { return request(`/interviews/${id}/report`, { headers: headers(token) }) }
async function download(path: string, filename: string, token?: string): Promise<void> { const response = await fetch(`${API_BASE_URL}${path}`, { headers: token ? headers(token) : undefined }); if (!response.ok) { const payload: unknown = await response.json().catch(() => null); throw new ApiError(message(payload), response.status) } const blob = await response.blob(); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename; document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url) }
export function downloadInterviewReport(token: string, id: number): Promise<void> { return download(`/interviews/${id}/report.pdf`, `面试报告-${id}.pdf`, token) }
export function createReportShare(token: string, id: number, draft: ReportShareDraft): Promise<ReportShareCreated> { return request(`/interviews/${id}/report-shares`, { method: 'POST', headers: { ...headers(token), 'Content-Type': 'application/json' }, body: JSON.stringify(draft) }) }
export function getReportShares(token: string, id: number): Promise<ReportShare[]> { return request(`/interviews/${id}/report-shares`, { headers: headers(token) }) }
export function revokeReportShare(token: string, interviewId: number, shareId: number): Promise<void> { return request(`/interviews/${interviewId}/report-shares/${shareId}`, { method: 'DELETE', headers: headers(token) }) }
export function getSharedReport(shareToken: string): Promise<SharedReport> { return request(`/shared-reports/${encodeURIComponent(shareToken)}`) }
export function downloadSharedReport(shareToken: string): Promise<void> { return download(`/shared-reports/${encodeURIComponent(shareToken)}/report.pdf`, '面试报告-分享版.pdf') }

export function pauseInterview(token: string, id: number): Promise<InterviewResponse> { return request(`/interviews/${id}/pause`, { method: 'POST', headers: headers(token) }) }
export function resumeInterview(token: string, id: number): Promise<InterviewResponse> { return request(`/interviews/${id}/resume`, { method: 'POST', headers: headers(token) }) }
