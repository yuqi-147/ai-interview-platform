"""面试官配置 Schema。
功能：定义预置专业面试官目录的对外展示结构，供岗位选择页调用。"""

from pydantic import BaseModel


class InterviewerProfileResponse(BaseModel):
    """一个可供用户选择的专业面试官。"""

    code: str
    name: str
    description: str
    competencies: list[str]
