/** 功能：集中定义 FastAPI 面试接口的前端数据契约。 */
export interface AuthToken { access_token: string; token_type: string }
export interface AuthenticatedUser { id: number; email: string; display_name: string; role: string; is_active: boolean }
export interface AuthSession { accessToken: string; user: AuthenticatedUser }
export interface PasswordResetRequestResult { message: string; debug_reset_token: string | null }
export interface MessageResult { message: string }
export interface UserLearningStats { completed_interviews: number; total_answers: number; average_score: number | null; best_score: number | null; active_seconds: number; resume_count: number; paid_order_count: number; purchased_credits: number }
export interface InterviewerProfile { code: string; name: string; description: string; competencies: string[] }
export interface Entitlement { benefit_code: string; remaining_credits: number; unlimited: boolean; expires_at: string | null }
export interface Package { code: string; name: string; amount_cents: number; credits: number; description: string; is_active: boolean; created_at: string; updated_at: string }
export interface AdminDashboard { registered_user_count: number; paid_order_count: number; paid_order_amount_cents: number }
export interface AdminUser { id: number; email: string; display_name: string; role: 'user' | 'admin'; is_active: boolean; created_at: string }
export interface AdminOrder extends Order { user_id: number; user_email: string; user_display_name: string }
export interface AdminPage<T> { items: T[]; total: number; offset: number; limit: number }
export type QuestionDifficulty = 'junior' | 'middle' | 'senior'
export type QuestionType = 'fundamentals' | 'project' | 'scenario' | 'behavioral'
export type QuestionReviewStatus = 'pending' | 'approved' | 'rejected'
export interface AdminQuestionDraft { code: string; interviewer_profile_code: string; difficulty: QuestionDifficulty; question_type: QuestionType; competency: string; content: string; answer_outline: string[]; review_status: QuestionReviewStatus; is_active: boolean }
export interface AdminQuestion extends AdminQuestionDraft { id: number; target_role: string; source: 'manual' | 'import' | 'ai'; usage_count: number; created_at: string; updated_at: string }
export interface QuestionImportResult { imported_count: number; updated_count: number; skipped_count: number; errors: Array<{ row: number; message: string }> }
export interface PackageDraft { code: string; name: string; amount_cents: number; credits: number; description: string; is_active?: boolean }
export interface PackageUpdate { name?: string; amount_cents?: number; credits?: number; description?: string; is_active?: boolean }
export interface Order { order_no: string; package_code: string; amount_cents: number; credits: number; status: 'pending' | 'paid'; paid_at: string | null; created_at: string }
export interface InterviewQuestion { id: number; sequence_no: number; content: string; competency: string; difficulty: 'junior' | 'middle' | 'senior' }
export interface InterviewResponse { id: number; interviewer_profile_code: string; target_role: string; difficulty: 'junior' | 'middle' | 'senior'; question_limit: number; question_bank_item_id: number | null; status: string; elapsed_seconds: number; current_question: InterviewQuestion | null; created_at: string }
export interface AnswerResponse { question_id: number; score: number; feedback: string; initial_score: number; review_status: 'not_required' | 'reviewed' | 'unavailable'; review_score: number | null; review_reason: string | null; next_question: InterviewQuestion | null; next_difficulty: 'junior' | 'middle' | 'senior' | null; interview_status: string }
export type InterviewTaskType = 'generate_question' | 'evaluate_answer' | 'generate_report'
export type InterviewTaskStatus = 'queued' | 'running' | 'retrying' | 'succeeded' | 'failed'
export interface InterviewTask { id: string; interview_id: number; task_type: InterviewTaskType; status: InterviewTaskStatus; progress_message: string; attempt: number; max_attempts: number; error_message: string | null; result: Record<string, unknown> | null; created_at: string; updated_at: string }
export interface InterviewTaskSubmission { interview: InterviewResponse; task: InterviewTask }
export interface CompetencyScore { competency: string; score: number }
export interface InterviewReport { interview_id: number; overall_score: number; summary: string; strengths: string[]; improvement_plan: string[]; competency_scores: CompetencyScore[]; elapsed_seconds: number; created_at: string }
export interface ReportShareDraft { expires_in_days: number; show_competency_scores: boolean; show_strengths: boolean; show_improvement_plan: boolean }
export interface ReportShare { id: number; token_prefix: string; expires_at: string; show_competency_scores: boolean; show_strengths: boolean; show_improvement_plan: boolean; is_active: boolean; view_count: number; last_viewed_at: string | null; created_at: string }
export interface ReportShareCreated extends ReportShare { share_path: string }
export interface SharedReport { target_role: string; difficulty: string; overall_score: number; summary: string; elapsed_seconds: number; report_created_at: string; expires_at: string; competency_scores: CompetencyScore[] | null; strengths: string[] | null; improvement_plan: string[] | null }
export interface InterviewHistoryItem { id: number; interviewer_profile_code: string; target_role: string; difficulty: string; status: string; question_limit: number; resume_id: number | null; question_bank_item_id: number | null; answered_question_count: number; overall_score: number | null; created_at: string; completed_at: string | null }
export interface InterviewHistoryPage { items: InterviewHistoryItem[]; total: number; offset: number; limit: number }
export interface InterviewAnswerDetail { question_id: number; sequence_no: number; question: string; competency: string; difficulty: 'junior' | 'middle' | 'senior'; answer: string | null; score: number | null; feedback: string | null; initial_score: number | null; initial_feedback: string | null; review_status: 'not_required' | 'reviewed' | 'unavailable' | null; review_score: number | null; review_feedback: string | null; review_reason: string | null; is_wrong: boolean; practice_count: number; best_practice_score: number | null; mastered: boolean }
export interface InterviewHistoryDetail { id: number; interviewer_profile_code: string; target_role: string; difficulty: string; status: string; question_limit: number; resume_id: number | null; question_bank_item_id: number | null; resume_filename: string | null; answered_question_count: number; overall_score: number | null; elapsed_seconds: number; has_report: boolean; created_at: string; completed_at: string | null; questions: InterviewAnswerDetail[] }
export interface QuestionBankItem { id: number; code: string; interviewer_profile_code: string; target_role: string; difficulty: QuestionDifficulty; question_type: QuestionType; competency: string; content: string; answer_outline: string[]; created_at: string }
export interface QuestionBankPage { items: QuestionBankItem[]; total: number; offset: number; limit: number }
export interface GrowthOverview { completed_interviews: number; average_score: number | null; best_score: number | null; latest_score: number | null; score_change: number | null }
export interface GrowthScorePoint { interview_id: number; target_role: string; difficulty: string; score: number; completed_at: string }
export interface GrowthCompetencyPoint { interview_id: number; score: number; completed_at: string }
export interface GrowthCompetencyTrend { competency: string; average_score: number; latest_score: number; previous_score: number | null; change: number | null; sample_count: number; points: GrowthCompetencyPoint[] }
export interface GrowthWeakness { competency: string; average_score: number; latest_score: number; occurrences: number; target_role: string; suggestion: string }
export interface GrowthRecommendation { interviewer_profile_code: string; target_role: string; competency: string; question_type: QuestionBankItem['question_type']; difficulty: QuestionBankItem['difficulty']; reason: string }
export interface GrowthReportSnapshot { interview_id: number; target_role: string; difficulty: string; overall_score: number; summary: string; strengths: string[]; improvement_plan: string[]; competency_scores: CompetencyScore[]; completed_at: string }
export interface GrowthCenter { overview: GrowthOverview; score_trend: GrowthScorePoint[]; competency_trends: GrowthCompetencyTrend[]; weaknesses: GrowthWeakness[]; recommendation: GrowthRecommendation; reports: GrowthReportSnapshot[] }
export interface ResumeAnalysis { candidate_summary: string; skills: string[]; project_highlights: string[]; improvement_suggestions: string[]; recommended_profile_codes: string[] }
export interface Resume { id: number; original_filename: string; content_type: string; file_size: number; storage_backend: string; parse_status: string; parse_method: 'native_text' | 'ocr' | null; text_preview: string | null; error_message: string | null; analysis_status: string; analysis: ResumeAnalysis | null; analysis_error_message: string | null; created_at: string; updated_at: string }
export interface ResumePreview { id: number; original_filename: string; parse_status: string; parse_method: 'native_text' | 'ocr' | null; text: string; truncated: boolean; error_message: string | null }
