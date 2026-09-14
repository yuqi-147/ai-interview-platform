"""简历业务服务。
功能：创建简历记录、提取 PDF/DOCX/TXT 文本、维护解析状态，并保证用户只能读取自己的简历。"""

import json
import logging
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.agent.resume_analyzer import analyze_resume_text
from app.core.config import get_settings
from app.models.resume import Resume
from app.repositories import resume_repository
from app.schemas.resume import ResumeAnalysis, ResumeResponse
from app.services.ocr_service import extract_resume_text_with_ocr
from app.services.storage_service import delete_private_file, read_private_file, save_private_resume

logger = logging.getLogger(__name__)


def _extract_text(content: bytes, suffix: str) -> str:
    if suffix == ".txt":
        return content.decode("utf-8", errors="replace")
    if suffix == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages)
    if suffix == ".docx":
        from docx import Document

        return "\n".join(paragraph.text for paragraph in Document(BytesIO(content)).paragraphs)
    if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        return ""
    raise ValueError("Unsupported resume extension")


def _extract_with_ocr_fallback(content: bytes, suffix: str) -> tuple[str, str]:
    """优先使用原生文本；文本不足时在 Worker 内离线 OCR。"""

    extracted = _extract_text(content, suffix).strip()
    visible_chars = len("".join(extracted.split()))
    if visible_chars >= get_settings().ocr_trigger_min_chars or suffix == ".txt":
        return extracted, "native_text"
    ocr_text = extract_resume_text_with_ocr(content, suffix).strip()
    if ocr_text:
        return ocr_text, "ocr"
    return extracted, "native_text"


async def create_resume(db: Session, user_id: int, upload: UploadFile) -> Resume:
    """上传流程：私有保存文件 -> 创建 queued 简历记录 -> 提交后台解析任务。"""

    stored = await save_private_resume(user_id, upload)
    resume = resume_repository.create(
        db,
        user_id=user_id,
        original_filename=upload.filename or "resume",
        storage_key=stored.storage_key,
        storage_backend=stored.storage_backend,
        content_type=stored.content_type,
        file_size=stored.file_size,
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            delete_private_file(stored.storage_key, stored.storage_backend)
        except Exception:
            logger.exception("Failed to clean orphaned resume object: %s", stored.storage_key)
        raise
    db.refresh(resume)
    return resume


def parse_resume(db: Session, resume_id: int) -> None:
    """后台解析流程：queued -> processing -> completed 或 failed。"""

    resume = resume_repository.get_by_id(db, resume_id)
    if resume is None or resume.parse_status == "completed":
        return
    resume.parse_status = "processing"
    resume.error_message = None
    db.commit()
    try:
        content = read_private_file(resume.storage_key, resume.storage_backend)
        suffix = Path(resume.original_filename).suffix.lower()
        extracted, parse_method = _extract_with_ocr_fallback(content, suffix)
        if not extracted:
            raise ValueError("未从简历中提取到可识别文本")
        resume.raw_text = extracted
        resume.parse_method = parse_method
        resume.parse_status = "completed"
        db.commit()
    except Exception:
        logger.exception("Resume parsing failed for resume_id=%s", resume_id)
        db.rollback()
        resume = resume_repository.get_by_id(db, resume_id)
        if resume is not None:
            resume.parse_status = "failed"
            resume.error_message = "简历解析失败，请确认文件未加密、图片清晰且 OCR 服务可用"
            db.commit()


def request_resume_analysis(db: Session, resume_id: int, user_id: int) -> Resume:
    """标记一次用户主动发起的分析；解析未完成时不可调用模型。"""

    resume = get_resume_for_user(db, resume_id, user_id)
    if resume.parse_status != "completed" or not resume.raw_text:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="请等待简历文本解析完成")
    if resume.analysis_status == "processing":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="简历分析正在进行中")
    if resume.analysis_status == "completed":
        return resume
    resume.analysis_status = "processing"
    resume.analysis_error_message = None
    db.commit()
    db.refresh(resume)
    return resume


def analyze_resume(db: Session, resume_id: int) -> None:
    """后台分析流程：processing -> completed 或 failed，不占用 HTTP 请求。"""

    resume = resume_repository.get_by_id(db, resume_id)
    if resume is None or resume.analysis_status != "processing" or not resume.raw_text:
        return
    try:
        analysis = analyze_resume_text(resume.raw_text)
        resume.analysis_json = analysis.model_dump_json()
        resume.analysis_status = "completed"
        resume.analysis_error_message = None
        db.commit()
    except Exception:
        db.rollback()
        resume = resume_repository.get_by_id(db, resume_id)
        if resume is not None:
            resume.analysis_status = "failed"
            resume.analysis_error_message = "简历智能分析失败，请稍后重试"
            db.commit()


def get_resume_for_user(db: Session, resume_id: int, user_id: int) -> Resume:
    resume = resume_repository.get_by_id_for_user(db, resume_id, user_id)
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="简历不存在")
    return resume


def list_resumes_for_user(db: Session, user_id: int) -> list[Resume]:
    return resume_repository.list_for_user(db, user_id)


def delete_resume(db: Session, resume_id: int, user_id: int) -> None:
    """删除本人简历记录和私有文件，历史面试保留但解除简历关联。"""

    resume = get_resume_for_user(db, resume_id, user_id)
    delete_private_file(resume.storage_key, resume.storage_backend)
    db.delete(resume)
    db.commit()


def to_response(resume: Resume) -> ResumeResponse:
    """将数据库字段转为 API 响应，并容错处理历史或损坏的 JSON 数据。"""

    analysis = None
    if resume.analysis_json:
        try:
            analysis = ResumeAnalysis.model_validate(json.loads(resume.analysis_json))
        except (TypeError, ValueError):
            analysis = None
    return ResumeResponse(
        id=resume.id,
        original_filename=resume.original_filename,
        content_type=resume.content_type,
        file_size=resume.file_size,
        storage_backend=resume.storage_backend,
        parse_status=resume.parse_status,
        parse_method=resume.parse_method,
        text_preview=resume.raw_text[:300] if resume.raw_text else None,
        error_message=resume.error_message,
        analysis_status=resume.analysis_status,
        analysis=analysis,
        analysis_error_message=resume.analysis_error_message,
        created_at=resume.created_at,
        updated_at=resume.updated_at,
    )
