"""管理员题库管理接口。
功能：题目增删改、审核上下架、筛选、使用统计及 Excel/CSV 批量导入。
"""

import csv
import io
import json
import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.agent.interviewer_profiles import get_interviewer_profile
from app.api.dependencies.auth import CurrentAdmin, DbSession
from app.models.interview import Interview
from app.models.question_bank import QuestionBankItem
from app.schemas.admin_question_bank import (
    AdminQuestionDraft,
    AdminQuestionPage,
    AdminQuestionResponse,
    AdminQuestionUpdate,
    QuestionImportError,
    QuestionImportResult,
)

router = APIRouter(prefix="/admin/question-bank", tags=["admin-question-bank"])
MAX_IMPORT_BYTES = 2 * 1024 * 1024
MAX_IMPORT_ROWS = 500
HEADER_ALIASES = {
    "题目编码": "code",
    "岗位编码": "interviewer_profile_code",
    "难度": "difficulty",
    "题型": "question_type",
    "能力标签": "competency",
    "题目内容": "content",
    "参考答案要点": "answer_outline",
    "审核状态": "review_status",
    "是否上架": "is_active",
}


def _response(item: QuestionBankItem, usage_count: int = 0) -> AdminQuestionResponse:
    return AdminQuestionResponse(
        id=item.id,
        code=item.code,
        interviewer_profile_code=item.interviewer_profile_code,
        target_role=item.target_role,
        difficulty=item.difficulty,
        question_type=item.question_type,
        competency=item.competency,
        content=item.content,
        answer_outline=json.loads(item.answer_outline),
        source=item.source,
        review_status=item.review_status,
        is_active=item.is_active,
        usage_count=usage_count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _profile_name(code: str) -> str:
    return get_interviewer_profile(code).name


@router.get("", response_model=AdminQuestionPage)
def list_managed_questions(
    _: CurrentAdmin,
    db: DbSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=120),
    profile_code: str | None = Query(default=None, max_length=50),
    difficulty: str | None = Query(default=None, pattern="^(junior|middle|senior)$"),
    question_type: str | None = Query(
        default=None, pattern="^(fundamentals|project|scenario|behavioral)$"
    ),
    is_active: bool | None = None,
    review_status: str | None = Query(default=None, pattern="^(pending|approved|rejected)$"),
) -> AdminQuestionPage:
    usage = (
        select(
            Interview.question_bank_item_id.label("question_id"),
            func.count(Interview.id).label("usage_count"),
        )
        .where(Interview.question_bank_item_id.is_not(None))
        .group_by(Interview.question_bank_item_id)
        .subquery()
    )
    statement = select(QuestionBankItem, func.coalesce(usage.c.usage_count, 0)).outerjoin(
        usage, usage.c.question_id == QuestionBankItem.id
    )
    conditions = []
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        conditions.append(
            or_(
                QuestionBankItem.code.ilike(pattern),
                QuestionBankItem.content.ilike(pattern),
                QuestionBankItem.competency.ilike(pattern),
            )
        )
    if profile_code:
        conditions.append(QuestionBankItem.interviewer_profile_code == profile_code)
    if difficulty:
        conditions.append(QuestionBankItem.difficulty == difficulty)
    if question_type:
        conditions.append(QuestionBankItem.question_type == question_type)
    if is_active is not None:
        conditions.append(QuestionBankItem.is_active.is_(is_active))
    if review_status:
        conditions.append(QuestionBankItem.review_status == review_status)
    statement = statement.where(*conditions)
    total = db.scalar(
        select(func.count(QuestionBankItem.id)).where(*conditions)
    ) or 0
    rows = db.execute(
        statement.order_by(desc(QuestionBankItem.updated_at)).offset(offset).limit(limit)
    ).all()
    return AdminQuestionPage(
        items=[_response(item, int(count)) for item, count in rows],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("", response_model=AdminQuestionResponse, status_code=status.HTTP_201_CREATED)
def create_managed_question(
    payload: AdminQuestionDraft, _: CurrentAdmin, db: DbSession
) -> AdminQuestionResponse:
    item = QuestionBankItem(
        **payload.model_dump(exclude={"answer_outline"}),
        target_role=_profile_name(payload.interviewer_profile_code),
        answer_outline=json.dumps(payload.answer_outline, ensure_ascii=False),
        source="manual",
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="题目编码已存在") from exc
    db.refresh(item)
    return _response(item)


@router.patch("/{question_id}", response_model=AdminQuestionResponse)
def update_managed_question(
    question_id: int,
    payload: AdminQuestionUpdate,
    _: CurrentAdmin,
    db: DbSession,
) -> AdminQuestionResponse:
    item = db.get(QuestionBankItem, question_id)
    if item is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=422, detail="至少提供一个需要修改的字段")
    next_review = values.get("review_status", item.review_status)
    next_active = values.get("is_active", item.is_active)
    if next_review != "approved" and next_active:
        raise HTTPException(status_code=422, detail="只有已审核题目可以上架")
    if "interviewer_profile_code" in values:
        item.target_role = _profile_name(values["interviewer_profile_code"])
    if "answer_outline" in values:
        values["answer_outline"] = json.dumps(values["answer_outline"], ensure_ascii=False)
    for field, value in values.items():
        setattr(item, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="题目编码已存在") from exc
    db.refresh(item)
    usage_count = db.scalar(
        select(func.count(Interview.id)).where(Interview.question_bank_item_id == item.id)
    ) or 0
    return _response(item, usage_count)


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_managed_question(
    question_id: int, _: CurrentAdmin, db: DbSession
):
    item = db.get(QuestionBankItem, question_id)
    if item is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    db.delete(item)
    db.commit()
    return None


def _normalize_headers(headers: list[Any]) -> list[str]:
    return [
        HEADER_ALIASES.get(str(value or "").strip(), str(value or "").strip())
        for value in headers
    ]


def _read_rows(filename: str, content: bytes) -> list[dict[str, Any]]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail="CSV 文件必须使用 UTF-8 编码") from exc
        reader = csv.reader(io.StringIO(text))
        raw_rows = list(reader)
    elif suffix == ".xlsx":
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            sheet = workbook["Questions"] if "Questions" in workbook.sheetnames else workbook.active
            raw_rows = [list(row) for row in sheet.iter_rows(values_only=True)]
            workbook.close()
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Excel 文件无法读取或格式损坏") from exc
    else:
        raise HTTPException(status_code=422, detail="仅支持 .xlsx 或 .csv 文件")
    if not raw_rows:
        raise HTTPException(status_code=422, detail="导入文件没有内容")
    headers = _normalize_headers(raw_rows[0])
    required = {
        "code",
        "interviewer_profile_code",
        "difficulty",
        "question_type",
        "competency",
        "content",
        "answer_outline",
    }
    missing = required - set(headers)
    if missing:
        raise HTTPException(status_code=422, detail=f"缺少必填列：{', '.join(sorted(missing))}")
    rows = []
    for values in raw_rows[1 : MAX_IMPORT_ROWS + 1]:
        if not any(value not in (None, "") for value in values):
            continue
        rows.append(dict(zip(headers, values, strict=False)))
    if len(raw_rows) - 1 > MAX_IMPORT_ROWS:
        raise HTTPException(status_code=422, detail=f"单次最多导入 {MAX_IMPORT_ROWS} 道题")
    return rows


def _boolean(value: Any) -> bool:
    normalized = str(value if value is not None else "true").strip().lower()
    if normalized in {"true", "1", "yes", "y", "是", "上架"}:
        return True
    if normalized in {"false", "0", "no", "n", "否", "下架"}:
        return False
    raise ValueError("is_active 只能填写 true/false、是/否或上架/下架")


def _outline(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value or "").strip()
    if text.startswith("["):
        parsed = json.loads(text)
        if not isinstance(parsed, list):
            raise ValueError("answer_outline JSON 必须是字符串数组")
        return [str(item).strip() for item in parsed if str(item).strip()]
    return [item.strip() for item in re.split(r"[|\n；]", text) if item.strip()]


@router.post("/import", response_model=QuestionImportResult)
async def import_questions(
    _: CurrentAdmin,
    db: DbSession,
    file: Annotated[UploadFile, File()],
    duplicate_mode: str = Query(default="skip", pattern="^(skip|update)$"),
) -> QuestionImportResult:
    content = await file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="导入文件不能超过 2 MB")
    rows = _read_rows(file.filename or "", content)
    imported = updated = skipped = 0
    errors: list[QuestionImportError] = []
    seen_codes: set[str] = set()
    for row_number, raw in enumerate(rows, start=2):
        try:
            code = str(raw.get("code") or "").strip()
            if code in seen_codes:
                raise ValueError("文件内题目编码重复")
            seen_codes.add(code)
            review_status = str(raw.get("review_status") or "approved").strip().lower()
            is_active = _boolean(raw.get("is_active"))
            draft = AdminQuestionDraft(
                code=code,
                interviewer_profile_code=str(raw.get("interviewer_profile_code") or "").strip(),
                difficulty=str(raw.get("difficulty") or "").strip().lower(),
                question_type=str(raw.get("question_type") or "").strip().lower(),
                competency=str(raw.get("competency") or "").strip(),
                content=str(raw.get("content") or "").strip(),
                answer_outline=_outline(raw.get("answer_outline")),
                review_status=review_status,
                is_active=is_active,
            )
            target_role = _profile_name(draft.interviewer_profile_code)
            existing = db.scalar(
                select(QuestionBankItem).where(QuestionBankItem.code == draft.code)
            )
            if existing is not None and duplicate_mode == "skip":
                skipped += 1
                continue
            values = draft.model_dump(exclude={"answer_outline"})
            values.update(
                target_role=target_role,
                answer_outline=json.dumps(draft.answer_outline, ensure_ascii=False),
                source="import",
            )
            if existing is None:
                db.add(QuestionBankItem(**values))
                db.flush()
                db.commit()
                imported += 1
            else:
                for field, value in values.items():
                    setattr(existing, field, value)
                db.flush()
                db.commit()
                updated += 1
        except (HTTPException, ValidationError, ValueError, json.JSONDecodeError) as exc:
            db.rollback()
            message = exc.detail if isinstance(exc, HTTPException) else str(exc)
            errors.append(QuestionImportError(row=row_number, message=message))
    return QuestionImportResult(
        imported_count=imported,
        updated_count=updated,
        skipped_count=skipped,
        errors=errors,
    )
