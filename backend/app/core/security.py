"""认证安全模块。
功能：使用 Argon2 处理密码散列，签发和验证 JWT Access Token。"""

from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hash = PasswordHash.recommended()
JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(subject: str, auth_version: int = 0) -> str:
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    return jwt.encode(
        {"sub": subject, "ver": auth_version, "exp": expires_at},
        settings.secret_key,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> tuple[str, int]:
    settings = get_settings()
    payload = jwt.decode(token, settings.secret_key, algorithms=[JWT_ALGORITHM])
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise jwt.InvalidTokenError("Missing subject")
    auth_version = payload.get("ver", 0)
    if not isinstance(auth_version, int):
        raise jwt.InvalidTokenError("Invalid auth version")
    return subject, auth_version
