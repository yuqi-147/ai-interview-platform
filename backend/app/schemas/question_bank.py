"""题库接口 Schema。
功能：定义岗位、难度和题型筛选后的分页题目结构。"""

from datetime import datetime

from pydantic import BaseModel


class QuestionBankItemResponse(BaseModel):
    id: int
    code: str
    interviewer_profile_code: str
    target_role: str
    difficulty: str
    question_type: str
    competency: str
    content: str
    answer_outline: list[str]
    created_at: datetime


class QuestionBankPageResponse(BaseModel):
    items: list[QuestionBankItemResponse]
    total: int
    offset: int
    limit: int
