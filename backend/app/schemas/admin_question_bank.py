"""管理员题库接口契约。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Difficulty = Literal["junior", "middle", "senior"]
QuestionType = Literal["fundamentals", "project", "scenario", "behavioral"]
ReviewStatus = Literal["pending", "approved", "rejected"]


class AdminQuestionDraft(BaseModel):
    code: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    interviewer_profile_code: str = Field(min_length=2, max_length=50)
    difficulty: Difficulty
    question_type: QuestionType
    competency: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=5, max_length=3000)
    answer_outline: list[str] = Field(min_length=1, max_length=20)
    review_status: ReviewStatus = "approved"
    is_active: bool = True

    @field_validator("answer_outline")
    @classmethod
    def clean_outline(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("参考答案要点不能为空")
        return cleaned

    @model_validator(mode="after")
    def pending_cannot_publish(self):
        if self.review_status != "approved" and self.is_active:
            raise ValueError("只有已审核题目可以上架")
        return self


class AdminQuestionUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    interviewer_profile_code: str | None = Field(default=None, min_length=2, max_length=50)
    difficulty: Difficulty | None = None
    question_type: QuestionType | None = None
    competency: str | None = Field(default=None, min_length=1, max_length=100)
    content: str | None = Field(default=None, min_length=5, max_length=3000)
    answer_outline: list[str] | None = Field(default=None, min_length=1, max_length=20)
    review_status: ReviewStatus | None = None
    is_active: bool | None = None

    @field_validator("answer_outline")
    @classmethod
    def clean_optional_outline(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("参考答案要点不能为空")
        return cleaned


class AdminQuestionResponse(BaseModel):
    id: int
    code: str
    interviewer_profile_code: str
    target_role: str
    difficulty: str
    question_type: str
    competency: str
    content: str
    answer_outline: list[str]
    source: str
    review_status: str
    is_active: bool
    usage_count: int
    created_at: datetime
    updated_at: datetime


class AdminQuestionPage(BaseModel):
    items: list[AdminQuestionResponse]
    total: int
    offset: int
    limit: int


class QuestionImportError(BaseModel):
    row: int
    message: str


class QuestionImportResult(BaseModel):
    imported_count: int
    updated_count: int
    skipped_count: int
    errors: list[QuestionImportError]
