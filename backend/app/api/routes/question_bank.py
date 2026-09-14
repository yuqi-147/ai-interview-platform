"""题库接口。
功能：为登录用户提供按岗位、难度、题型和关键词筛选的题目中心。"""

import json

from fastapi import APIRouter, Query

from app.api.dependencies.auth import CurrentUser, DbSession
from app.models.question_bank import QuestionBankItem
from app.schemas.question_bank import QuestionBankItemResponse, QuestionBankPageResponse
from app.services.question_bank_service import list_questions

router = APIRouter(prefix="/question-bank", tags=["question-bank"])


def _response(item: QuestionBankItem) -> QuestionBankItemResponse:
    return QuestionBankItemResponse(
        id=item.id,
        code=item.code,
        interviewer_profile_code=item.interviewer_profile_code,
        target_role=item.target_role,
        difficulty=item.difficulty,
        question_type=item.question_type,
        competency=item.competency,
        content=item.content,
        answer_outline=json.loads(item.answer_outline),
        created_at=item.created_at,
    )


@router.get("", response_model=QuestionBankPageResponse)
def get_question_bank(
    _: CurrentUser,
    db: DbSession,
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    keyword: str | None = Query(default=None, max_length=100),
    profile_code: str | None = Query(default=None, max_length=50),
    difficulty: str | None = Query(default=None, pattern="^(junior|middle|senior)$"),
    question_type: str | None = Query(
        default=None, pattern="^(fundamentals|project|scenario|behavioral)$"
    ),
) -> QuestionBankPageResponse:
    """分页查询当前上架题目。"""

    items, total = list_questions(
        db,
        limit=limit,
        offset=offset,
        keyword=keyword.strip() if keyword else None,
        profile_code=profile_code,
        difficulty=difficulty,
        question_type=question_type,
    )
    return QuestionBankPageResponse(
        items=[_response(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )
