"""面试报告导出与限时分享接口。"""

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from app.api.dependencies.auth import CurrentUser, DbSession
from app.models.interview import Interview
from app.models.report_share import ReportShare
from app.schemas.interview import CompetencyScore
from app.schemas.report_share import (
    ReportShareCreated,
    ReportShareCreateRequest,
    ReportShareItem,
    SharedReportResponse,
)
from app.services.interview_service import get_interview
from app.services.report_pdf_service import build_report_pdf

router = APIRouter(tags=["report-sharing"])


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _competency_scores(interview: Interview) -> list[CompetencyScore]:
    grouped: dict[str, list[int]] = {}
    for question in interview.questions:
        if question.answer is not None:
            grouped.setdefault(question.competency, []).append(question.answer.score)
    return [
        CompetencyScore(competency=name, score=round(sum(scores) / len(scores)))
        for name, scores in grouped.items()
    ]


def _share_item(share: ReportShare) -> ReportShareItem:
    effective_active = share.is_active and share.expires_at > _utc_now()
    return ReportShareItem(
        id=share.id,
        token_prefix=share.token_prefix,
        expires_at=share.expires_at,
        show_competency_scores=share.show_competency_scores,
        show_strengths=share.show_strengths,
        show_improvement_plan=share.show_improvement_plan,
        is_active=effective_active,
        view_count=share.view_count,
        last_viewed_at=share.last_viewed_at,
        created_at=share.created_at,
    )


def _shared_report(interview: Interview, share: ReportShare | None = None) -> SharedReportResponse:
    if interview.report is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="面试报告尚未生成")
    return SharedReportResponse(
        target_role=interview.target_role,
        difficulty=interview.difficulty,
        overall_score=interview.report.overall_score,
        summary=interview.report.summary,
        elapsed_seconds=interview.active_seconds,
        report_created_at=interview.report.created_at,
        expires_at=share.expires_at if share else _utc_now() + timedelta(minutes=5),
        competency_scores=(
            _competency_scores(interview)
            if share is None or share.show_competency_scores
            else None
        ),
        strengths=(
            json.loads(interview.report.strengths)
            if share is None or share.show_strengths
            else None
        ),
        improvement_plan=(
            json.loads(interview.report.improvement_plan)
            if share is None or share.show_improvement_plan
            else None
        ),
    )


def _get_valid_share(db: DbSession, token: str) -> ReportShare:
    if len(token) < 32 or len(token) > 128:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="分享链接不存在")
    share = db.scalar(select(ReportShare).where(ReportShare.token_hash == _hash_token(token)))
    if share is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="分享链接不存在")
    if not share.is_active or share.expires_at <= _utc_now():
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="分享链接已失效或已被撤销")
    return share


def _pdf_response(payload: bytes, filename: str) -> Response:
    disposition = f"attachment; filename*=UTF-8''{quote(filename)}"
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={
            "Content-Disposition": disposition,
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/interviews/{interview_id}/report.pdf")
def export_private_report(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> Response:
    """所有者导出完整报告；原有本人鉴权边界保持不变。"""

    interview = get_interview(db, interview_id=interview_id, user_id=current_user.id)
    data = _shared_report(interview)
    return _pdf_response(
        build_report_pdf(data, shared=False), f"面试报告-{interview.target_role}.pdf"
    )


@router.post(
    "/interviews/{interview_id}/report-shares",
    response_model=ReportShareCreated,
    status_code=status.HTTP_201_CREATED,
)
def create_report_share(
    interview_id: int,
    payload: ReportShareCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> ReportShareCreated:
    interview = get_interview(db, interview_id=interview_id, user_id=current_user.id)
    if interview.report is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="面试报告尚未生成")
    token = secrets.token_urlsafe(32)
    share = ReportShare(
        interview_id=interview.id,
        user_id=current_user.id,
        token_hash=_hash_token(token),
        token_prefix=token[:8],
        expires_at=_utc_now() + timedelta(days=payload.expires_in_days),
        show_competency_scores=payload.show_competency_scores,
        show_strengths=payload.show_strengths,
        show_improvement_plan=payload.show_improvement_plan,
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return ReportShareCreated(**_share_item(share).model_dump(), share_path=f"/share/{token}")


@router.get("/interviews/{interview_id}/report-shares", response_model=list[ReportShareItem])
def list_report_shares(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> list[ReportShareItem]:
    get_interview(db, interview_id=interview_id, user_id=current_user.id)
    shares = db.scalars(
        select(ReportShare)
        .where(
            ReportShare.interview_id == interview_id,
            ReportShare.user_id == current_user.id,
        )
        .order_by(ReportShare.created_at.desc())
    ).all()
    return [_share_item(item) for item in shares]


@router.delete(
    "/interviews/{interview_id}/report-shares/{share_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_report_share(
    interview_id: int,
    share_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    get_interview(db, interview_id=interview_id, user_id=current_user.id)
    share = db.scalar(
        select(ReportShare).where(
            ReportShare.id == share_id,
            ReportShare.interview_id == interview_id,
            ReportShare.user_id == current_user.id,
        )
    )
    if share is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="分享记录不存在")
    share.is_active = False
    share.revoked_at = _utc_now()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/shared-reports/{token}", response_model=SharedReportResponse)
def read_shared_report(token: str, response: Response, db: DbSession) -> SharedReportResponse:
    share = _get_valid_share(db, token)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    share.view_count += 1
    share.last_viewed_at = _utc_now()
    data = _shared_report(share.interview, share)
    db.commit()
    return data


@router.get("/shared-reports/{token}/report.pdf")
def export_shared_report(token: str, db: DbSession) -> Response:
    share = _get_valid_share(db, token)
    data = _shared_report(share.interview, share)
    share.view_count += 1
    share.last_viewed_at = _utc_now()
    db.commit()
    return _pdf_response(build_report_pdf(data, shared=True), f"面试报告-{data.target_role}.pdf")
