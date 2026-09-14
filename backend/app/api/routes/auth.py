"""认证接口。
功能：提供注册和登录 HTTP 端点，成功后返回 JWT Access Token。"""

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies.auth import DbSession
from app.core.config import get_settings
from app.core.security import create_access_token
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetRequestResponse,
    RegisterRequest,
    TokenResponse,
)
from app.services.auth_service import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidPasswordResetTokenError,
    authenticate_user,
    confirm_password_reset,
    register_user,
    request_password_reset,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DbSession) -> TokenResponse:
    try:
        user = register_user(db, payload)
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该邮箱已注册") from exc
    return TokenResponse(access_token=create_access_token(str(user.id), user.auth_version))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    try:
        user = authenticate_user(db, str(payload.email), payload.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="邮箱或密码错误"
        ) from exc
    return TokenResponse(access_token=create_access_token(str(user.id), user.auth_version))


@router.post("/password-reset/request", response_model=PasswordResetRequestResponse)
def request_reset(
    payload: PasswordResetRequest, db: DbSession
) -> PasswordResetRequestResponse:
    """发送一次性重置链接；固定响应文案避免泄露邮箱是否已注册。"""

    token = request_password_reset(db, str(payload.email))
    debug_token = token if token and get_settings().environment != "production" else None
    return PasswordResetRequestResponse(
        message="如果该邮箱已注册，重置链接已发送，请检查邮箱。",
        debug_reset_token=debug_token,
    )


@router.post("/password-reset/confirm", response_model=MessageResponse)
def confirm_reset(
    payload: PasswordResetConfirmRequest, db: DbSession
) -> MessageResponse:
    """校验一次性令牌并替换密码，成功后旧登录凭证全部失效。"""

    try:
        confirm_password_reset(db, payload.token, payload.new_password)
    except InvalidPasswordResetTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="重置链接无效或已过期，请重新申请",
        ) from exc
    return MessageResponse(message="密码已重置，请使用新密码登录。")
