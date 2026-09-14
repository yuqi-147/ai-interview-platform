"""认证业务服务。
功能：完成注册、登录、试用权益发放以及一次性密码找回流程。"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from app.repositories import entitlement_repository, user_repository
from app.schemas.auth import RegisterRequest
from app.services.email_service import send_password_reset_email

TRIAL_INTERVIEW_CREDITS = 3


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InvalidPasswordResetTokenError(Exception):
    pass


def register_user(db: Session, payload: RegisterRequest) -> User:
    # 注册流程：创建账号 -> flush 获取 user_id -> 发放试用权益 -> 同一事务提交。
    user = User(
        email=str(payload.email).lower(),
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
    )
    user_repository.add(db, user)
    try:
        db.flush()
        entitlement_repository.grant_trial_interview(db, user.id, TRIAL_INTERVIEW_CREDITS)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise EmailAlreadyRegisteredError from exc
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    # 登录流程：按邮箱查询 -> 校验账号状态 -> 校验密码散列。
    user = user_repository.get_by_email(db, email)
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError
    return user


def request_password_reset(db: Session, email: str) -> str | None:
    """签发一次性令牌；无论邮箱是否存在，对外响应都保持一致。"""

    user = user_repository.get_by_email(db, email)
    if user is None or not user.is_active:
        return None
    now = datetime.now(UTC)
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    token = secrets.token_urlsafe(32)
    db.add(PasswordResetToken(
        user_id=user.id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=now + timedelta(minutes=get_settings().password_reset_expire_minutes),
    ))
    db.commit()
    send_password_reset_email(user.email, token)
    return token


def confirm_password_reset(db: Session, token: str, new_password: str) -> None:
    now = datetime.now(UTC)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    record = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used_at.is_(None),
        )
    )
    if record is None:
        raise InvalidPasswordResetTokenError
    comparison_now = now if record.expires_at.tzinfo else now.replace(tzinfo=None)
    if record.expires_at < comparison_now or not record.user.is_active:
        raise InvalidPasswordResetTokenError
    record.user.password_hash = hash_password(new_password)
    record.user.auth_version += 1
    record.used_at = now
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == record.user_id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.commit()
