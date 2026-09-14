"""权益业务服务。
功能：提供权益查询及面试次数的原子扣减、失败补偿能力，
后续套餐购买只需向同一权益账户增加额度。"""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.entitlement import Entitlement
from app.models.user import User
from app.repositories import entitlement_repository

TRIAL_INTERVIEW_BENEFIT = "trial_interview"


def list_user_entitlements(db: Session, user_id: int) -> list[Entitlement]:
    """返回用户当前拥有的全部权益。"""

    return entitlement_repository.list_for_user(db, user_id)


def consume_interview_credit(db: Session, user_id: int) -> bool:
    """普通用户扣减一次权益；管理员返回未扣减标记并拥有无限次数。"""

    user = db.get(User, user_id)
    if user is not None and user.role == "admin":
        return False

    consumed = entitlement_repository.try_consume_credit(
        db,
        user_id=user_id,
        benefit_code=TRIAL_INTERVIEW_BENEFIT,
    )
    if not consumed:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="可用面试次数不足，请购买套餐后再试",
        )
    entitlement_repository.record_transaction(
        db,
        user_id=user_id,
        benefit_code=TRIAL_INTERVIEW_BENEFIT,
        delta_credits=-1,
        balance_after=entitlement_repository.get_remaining_credits(
            db, user_id=user_id, benefit_code=TRIAL_INTERVIEW_BENEFIT
        ),
        source_type="interview_consume",
    )
    return True


def restore_interview_credit(db: Session, user_id: int) -> None:
    """在首题生成失败而无法开始面试时补回一次体验权益。"""

    entitlement_repository.restore_credit(
        db,
        user_id=user_id,
        benefit_code=TRIAL_INTERVIEW_BENEFIT,
    )
    entitlement_repository.record_transaction(
        db,
        user_id=user_id,
        benefit_code=TRIAL_INTERVIEW_BENEFIT,
        delta_credits=1,
        balance_after=entitlement_repository.get_remaining_credits(
            db, user_id=user_id, benefit_code=TRIAL_INTERVIEW_BENEFIT
        ),
        source_type="interview_restore",
    )
