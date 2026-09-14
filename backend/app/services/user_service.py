"""用户中心业务服务。
功能：修改资料和密码、统计学习数据，并安全匿名化注销账号。
"""

import secrets
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.entitlement import Entitlement, EntitlementTransaction
from app.models.interview import Interview, InterviewAnswer, InterviewQuestion, InterviewReport
from app.models.order import Order
from app.models.password_reset import PasswordResetToken
from app.models.resume import Resume
from app.models.user import User
from app.schemas.user import UserLearningStatsResponse
from app.services.storage_service import delete_private_file


def update_profile(db: Session, user: User, display_name: str) -> User:
    normalized = display_name.strip()
    if not normalized:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="用户名不能为空",
        )
    user.display_name = normalized
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前密码错误")
    if verify_password(new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="新密码不能与当前密码相同",
        )
    user.password_hash = hash_password(new_password)
    user.auth_version += 1
    db.commit()


def learning_stats(db: Session, user_id: int) -> UserLearningStatsResponse:
    completed = db.scalar(select(func.count(Interview.id)).where(
        Interview.user_id == user_id, Interview.status == "completed"
    )) or 0
    total_answers = db.scalar(
        select(func.count(InterviewAnswer.id))
        .join(InterviewQuestion, InterviewQuestion.id == InterviewAnswer.question_id)
        .join(Interview, Interview.id == InterviewQuestion.interview_id)
        .where(Interview.user_id == user_id)
    ) or 0
    score_summary = db.execute(
        select(func.avg(InterviewReport.overall_score), func.max(InterviewReport.overall_score))
        .join(Interview, Interview.id == InterviewReport.interview_id)
        .where(Interview.user_id == user_id)
    ).one()
    active_seconds = db.scalar(
        select(func.sum(Interview.active_seconds)).where(Interview.user_id == user_id)
    ) or 0
    resume_count = db.scalar(select(func.count(Resume.id)).where(Resume.user_id == user_id)) or 0
    paid_summary = db.execute(
        select(func.count(Order.id), func.sum(Order.credits)).where(
            Order.user_id == user_id, Order.status == "paid"
        )
    ).one()
    return UserLearningStatsResponse(
        completed_interviews=completed,
        total_answers=total_answers,
        average_score=round(score_summary[0]) if score_summary[0] is not None else None,
        best_score=score_summary[1],
        active_seconds=active_seconds,
        resume_count=resume_count,
        paid_order_count=paid_summary[0] or 0,
        purchased_credits=paid_summary[1] or 0,
    )


def deactivate_account(
    db: Session, user: User, current_password: str, confirmation: str
) -> None:
    if user.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="管理员账号不能自助注销，请先由其他管理员调整角色",
        )
    if confirmation != "DELETE":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="注销确认文字错误")
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前密码错误")

    resumes = list(db.scalars(select(Resume).where(Resume.user_id == user.id)))
    for resume in resumes:
        delete_private_file(resume.storage_key, resume.storage_backend)
    db.execute(delete(Interview).where(Interview.user_id == user.id))
    db.execute(delete(Resume).where(Resume.user_id == user.id))
    db.execute(delete(EntitlementTransaction).where(EntitlementTransaction.user_id == user.id))
    db.execute(delete(Entitlement).where(Entitlement.user_id == user.id))
    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    user.email = f"deleted-{user.id}-{uuid4().hex}@invalid.local"
    user.display_name = "已注销用户"
    user.password_hash = hash_password(secrets.token_urlsafe(32))
    user.auth_version += 1
    user.role = "user"
    user.is_active = False
    db.commit()
