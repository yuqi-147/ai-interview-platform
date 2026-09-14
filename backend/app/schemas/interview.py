"""面试接口 Schema。
功能：定义创建面试、答题、暂停、评分、能力维度和报告的对外 API 契约。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CreateInterviewRequest(BaseModel):
    interviewer_profile_code: str = Field(min_length=2, max_length=50)
    difficulty: Literal["junior", "middle", "senior"] = "middle"
    question_limit: int = Field(default=5, ge=1, le=10)
    resume_id: int | None = None
    question_bank_item_id: int | None = None


class SubmitAnswerRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10000)


class QuestionResponse(BaseModel):
    id: int
    sequence_no: int
    content: str
    competency: str
    difficulty: Literal["junior", "middle", "senior"]


class AnswerResponse(BaseModel):
    question_id: int
    score: int
    feedback: str
    next_question: QuestionResponse | None
    interview_status: str
    initial_score: int
    review_status: Literal["not_required", "reviewed", "unavailable"]
    review_score: int | None
    review_reason: str | None
    next_difficulty: Literal["junior", "middle", "senior"] | None


class InterviewResponse(BaseModel):
    id: int
    interviewer_profile_code: str
    target_role: str
    difficulty: str
    question_limit: int
    question_bank_item_id: int | None
    status: str
    elapsed_seconds: int = 0
    current_question: QuestionResponse | None
    created_at: datetime


class InterviewTaskResponse(BaseModel):
    id: str
    interview_id: int
    task_type: Literal["generate_question", "evaluate_answer", "generate_report"]
    status: Literal["queued", "running", "retrying", "succeeded", "failed"]
    progress_message: str
    attempt: int
    max_attempts: int
    error_message: str | None
    result: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class InterviewTaskSubmissionResponse(BaseModel):
    interview: InterviewResponse
    task: InterviewTaskResponse


class InterviewListItemResponse(BaseModel):
    id: int
    interviewer_profile_code: str
    target_role: str
    difficulty: str
    status: str
    question_limit: int
    resume_id: int | None
    question_bank_item_id: int | None
    answered_question_count: int
    overall_score: int | None
    created_at: datetime
    completed_at: datetime | None


class InterviewHistoryPageResponse(BaseModel):
    items: list[InterviewListItemResponse]
    total: int
    offset: int
    limit: int


class InterviewAnswerDetailResponse(BaseModel):
    question_id: int
    sequence_no: int
    question: str
    competency: str
    difficulty: Literal["junior", "middle", "senior"]
    answer: str | None
    score: int | None
    feedback: str | None
    initial_score: int | None
    initial_feedback: str | None
    review_status: str | None
    review_score: int | None
    review_feedback: str | None
    review_reason: str | None
    is_wrong: bool
    practice_count: int
    best_practice_score: int | None
    mastered: bool


class WrongQuestionPracticeRequest(BaseModel):
    question_limit: int = Field(default=3, ge=1, le=5)


class InterviewHistoryDetailResponse(BaseModel):
    id: int
    interviewer_profile_code: str
    target_role: str
    difficulty: str
    status: str
    question_limit: int
    resume_id: int | None
    question_bank_item_id: int | None
    resume_filename: str | None
    answered_question_count: int
    overall_score: int | None
    elapsed_seconds: int
    has_report: bool
    created_at: datetime
    completed_at: datetime | None
    questions: list[InterviewAnswerDetailResponse]


class CompetencyScore(BaseModel):
    competency: str
    score: int


class ReportResponse(BaseModel):
    interview_id: int
    overall_score: int
    summary: str
    strengths: list[str]
    improvement_plan: list[str]
    competency_scores: list[CompetencyScore] = Field(default_factory=list)
    elapsed_seconds: int = 0
    created_at: datetime


class GrowthOverview(BaseModel):
    completed_interviews: int
    average_score: int | None
    best_score: int | None
    latest_score: int | None
    score_change: int | None


class GrowthScorePoint(BaseModel):
    interview_id: int
    target_role: str
    difficulty: str
    score: int
    completed_at: datetime


class GrowthCompetencyPoint(BaseModel):
    interview_id: int
    score: int
    completed_at: datetime


class GrowthCompetencyTrend(BaseModel):
    competency: str
    average_score: int
    latest_score: int
    previous_score: int | None
    change: int | None
    sample_count: int
    points: list[GrowthCompetencyPoint]


class GrowthWeakness(BaseModel):
    competency: str
    average_score: int
    latest_score: int
    occurrences: int
    target_role: str
    suggestion: str


class GrowthRecommendation(BaseModel):
    interviewer_profile_code: str
    target_role: str
    competency: str
    question_type: Literal["fundamentals", "project", "scenario", "behavioral"]
    difficulty: Literal["junior", "middle", "senior"]
    reason: str


class GrowthReportSnapshot(BaseModel):
    interview_id: int
    target_role: str
    difficulty: str
    overall_score: int
    summary: str
    strengths: list[str]
    improvement_plan: list[str]
    competency_scores: list[CompetencyScore]
    completed_at: datetime


class GrowthCenterResponse(BaseModel):
    overview: GrowthOverview
    score_trend: list[GrowthScorePoint]
    competency_trends: list[GrowthCompetencyTrend]
    weaknesses: list[GrowthWeakness]
    recommendation: GrowthRecommendation
    reports: list[GrowthReportSnapshot]
