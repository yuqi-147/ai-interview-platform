"""用户接口。
功能：提供当前用户资料、密码、学习统计和账号注销能力。"""

from fastapi import APIRouter, Response, status

from app.api.dependencies.auth import CurrentUser, DbSession
from app.schemas.auth import MessageResponse, UserResponse
from app.schemas.user import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    UpdateProfileRequest,
    UserLearningStatsResponse,
)
from app.services.user_service import (
    change_password,
    deactivate_account,
    learning_stats,
    update_profile,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
def get_me(current_user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
def patch_me(
    payload: UpdateProfileRequest, current_user: CurrentUser, db: DbSession
) -> UserResponse:
    return UserResponse.model_validate(
        update_profile(db, current_user, payload.display_name)
    )


@router.post("/me/password", response_model=MessageResponse)
def update_password(
    payload: ChangePasswordRequest, current_user: CurrentUser, db: DbSession
) -> MessageResponse:
    change_password(db, current_user, payload.current_password, payload.new_password)
    return MessageResponse(message="密码修改成功，请重新登录。")


@router.get("/me/stats", response_model=UserLearningStatsResponse)
def get_learning_stats(
    current_user: CurrentUser, db: DbSession
) -> UserLearningStatsResponse:
    return learning_stats(db, current_user.id)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(
    payload: DeleteAccountRequest, current_user: CurrentUser, db: DbSession
) -> Response:
    deactivate_account(
        db,
        current_user,
        payload.current_password,
        payload.confirmation,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
