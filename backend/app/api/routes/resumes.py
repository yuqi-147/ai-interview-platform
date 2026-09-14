"""简历接口。
功能：上传私有简历、后台解析文本、用户主动触发 AI 分析，并提供本人查询。"""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Response, UploadFile, status

from app.api.dependencies.auth import CurrentUser, DbSession
from app.core.config import get_settings
from app.schemas.resume import ResumeFileAccessResponse, ResumePreviewResponse, ResumeResponse
from app.services.resume_service import (
    create_resume,
    delete_resume,
    get_resume_for_user,
    list_resumes_for_user,
    request_resume_analysis,
    to_response,
)
from app.services.storage_service import create_private_download_url, read_private_file
from app.tasks.resume_tasks import analyze_resume_task, parse_resume_task

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: Annotated[UploadFile, File(description="PDF、DOCX、TXT 或图片简历")],
    current_user: CurrentUser,
    db: DbSession,
) -> ResumeResponse:
    """上传链路：鉴权 -> 私有存储 -> queued 记录 -> 后台文本解析。"""

    resume = await create_resume(db, current_user.id, file)
    parse_resume_task.delay(resume.id)
    return to_response(resume)


@router.get("", response_model=list[ResumeResponse])
def list_resumes(current_user: CurrentUser, db: DbSession) -> list[ResumeResponse]:
    """返回当前用户的简历及其分析状态。"""

    return [to_response(item) for item in list_resumes_for_user(db, current_user.id)]


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_resume(resume_id: int, current_user: CurrentUser, db: DbSession) -> Response:
    """删除当前用户自己的简历文件和记录。"""

    delete_resume(db, resume_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{resume_id}", response_model=ResumeResponse)
def get_resume(resume_id: int, current_user: CurrentUser, db: DbSession) -> ResumeResponse:
    """返回一份属于当前用户的简历。"""

    return to_response(get_resume_for_user(db, resume_id, current_user.id))


@router.get("/{resume_id}/preview", response_model=ResumePreviewResponse)
def preview_resume(
    resume_id: int, current_user: CurrentUser, db: DbSession
) -> ResumePreviewResponse:
    """返回本人简历的文本预览，避免同名文件无法辨认。"""

    resume = get_resume_for_user(db, resume_id, current_user.id)
    raw_text = resume.raw_text or ""
    preview_limit = 50_000
    return ResumePreviewResponse(
        id=resume.id,
        original_filename=resume.original_filename,
        parse_status=resume.parse_status,
        parse_method=resume.parse_method,
        text=raw_text[:preview_limit],
        truncated=len(raw_text) > preview_limit,
        error_message=resume.error_message,
    )


@router.get("/{resume_id}/file-access", response_model=ResumeFileAccessResponse)
def get_resume_file_access(
    resume_id: int, current_user: CurrentUser, db: DbSession
) -> ResumeFileAccessResponse:
    """对象存储返回短期签名 URL；本地模式返回鉴权下载接口。"""

    resume = get_resume_for_user(db, resume_id, current_user.id)
    url, expires = create_private_download_url(resume.storage_key, resume.storage_backend)
    if url is None:
        url = f"{get_settings().api_v1_prefix}/resumes/{resume.id}/file"
        expires = 0
    return ResumeFileAccessResponse(url=url, expires_in_seconds=expires)


@router.get("/{resume_id}/file")
def download_resume_file(
    resume_id: int, current_user: CurrentUser, db: DbSession
) -> Response:
    """经本人鉴权代理下载原文件，适用于本地存储或不暴露签名 URL 的场景。"""

    resume = get_resume_for_user(db, resume_id, current_user.id)
    content = read_private_file(resume.storage_key, resume.storage_backend)
    filename = quote(resume.original_filename)
    return Response(
        content=content,
        media_type=resume.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/{resume_id}/analysis", response_model=ResumeResponse, status_code=status.HTTP_202_ACCEPTED
)
def request_analysis(resume_id: int, current_user: CurrentUser, db: DbSession) -> ResumeResponse:
    """用户点击后才调用模型，避免上传简历即消耗额度。"""

    resume = request_resume_analysis(db, resume_id, current_user.id)
    if resume.analysis_status == "processing":
        analyze_resume_task.delay(resume.id)
    return to_response(resume)
