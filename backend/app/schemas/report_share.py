"""报告分享接口契约。"""

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.interview import CompetencyScore


class ReportShareCreateRequest(BaseModel):
    expires_in_days: int = Field(default=7, ge=1, le=90)
    show_competency_scores: bool = True
    show_strengths: bool = True
    show_improvement_plan: bool = True


class ReportShareItem(BaseModel):
    id: int
    token_prefix: str
    expires_at: datetime
    show_competency_scores: bool
    show_strengths: bool
    show_improvement_plan: bool
    is_active: bool
    view_count: int
    last_viewed_at: datetime | None
    created_at: datetime


class ReportShareCreated(ReportShareItem):
    share_path: str


class SharedReportResponse(BaseModel):
    target_role: str
    difficulty: str
    overall_score: int
    summary: str
    elapsed_seconds: int
    report_created_at: datetime
    expires_at: datetime
    competency_scores: list[CompetencyScore] | None
    strengths: list[str] | None
    improvement_plan: list[str] | None
