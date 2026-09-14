"""权益接口。
功能：返回当前用户可使用的面试训练权益。"""

from fastapi import APIRouter

from app.api.dependencies.auth import CurrentUser, DbSession
from app.schemas.entitlement import EntitlementResponse
from app.services.entitlement_service import TRIAL_INTERVIEW_BENEFIT, list_user_entitlements

router = APIRouter(prefix="/entitlements", tags=["entitlements"])


@router.get("/me", response_model=list[EntitlementResponse])
def list_my_entitlements(current_user: CurrentUser, db: DbSession) -> list[EntitlementResponse]:
    entitlements = list_user_entitlements(db, current_user.id)
    responses = [
        EntitlementResponse(
            benefit_code=item.benefit_code,
            remaining_credits=item.remaining_credits,
            unlimited=current_user.role == "admin"
            and item.benefit_code == TRIAL_INTERVIEW_BENEFIT,
            expires_at=item.expires_at,
        )
        for item in entitlements
    ]
    if current_user.role == "admin" and not any(
        item.benefit_code == TRIAL_INTERVIEW_BENEFIT for item in responses
    ):
        responses.append(
            EntitlementResponse(
                benefit_code=TRIAL_INTERVIEW_BENEFIT,
                remaining_credits=0,
                unlimited=True,
                expires_at=None,
            )
        )
    return responses
