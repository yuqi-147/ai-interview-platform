"""简历接口 Schema。
功能：定义上传、查询与 AI 智能分析结果对前端公开的安全响应字段。"""

from datetime import datetime

from pydantic import BaseModel, Field


class ResumeAnalysis(BaseModel):
    """简历智能分析的结构化结果，不返回原始完整简历。"""

    candidate_summary: str = Field(max_length=1000)
    skills: list[str] = Field(max_length=20)
    project_highlights: list[str] = Field(max_length=6)
    improvement_suggestions: list[str] = Field(max_length=6)
    recommended_profile_codes: list[str] = Field(max_length=3)


class ResumeResponse(BaseModel):
    id: int
    original_filename: str
    content_type: str
    file_size: int
    storage_backend: str
    parse_status: str
    parse_method: str | None
    text_preview: str | None
    error_message: str | None
    analysis_status: str
    analysis: ResumeAnalysis | None
    analysis_error_message: str | None
    created_at: datetime
    updated_at: datetime


class ResumePreviewResponse(BaseModel):
    """只向简历所有者返回已提取文本，用于确认所选文件。"""

    id: int
    original_filename: str
    parse_status: str
    parse_method: str | None
    text: str
    truncated: bool
    error_message: str | None


class ResumeFileAccessResponse(BaseModel):
    """对象存储短期 URL；本地模式返回需要鉴权的 API 文件地址。"""

    url: str
    expires_in_seconds: int
