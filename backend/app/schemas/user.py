"""用户中心 Schema。
功能：定义资料、密码、学习统计和账号注销接口契约。
"""

from pydantic import BaseModel, Field


class UpdateProfileRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    confirmation: str = Field(pattern="^DELETE$")


class UserLearningStatsResponse(BaseModel):
    completed_interviews: int
    total_answers: int
    average_score: int | None
    best_score: int | None
    active_seconds: int
    resume_count: int
    paid_order_count: int
    purchased_credits: int
