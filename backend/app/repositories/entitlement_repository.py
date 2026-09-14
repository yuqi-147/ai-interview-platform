"""权益仓储。
功能：创建试用面试权益并查询用户拥有的权益列表。"""

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entitlement import Entitlement, EntitlementTransaction


def grant_trial_interview(db: Session, user_id: int, credits: int) -> Entitlement:
    entitlement = Entitlement(
        user_id=user_id,
        benefit_code="trial_interview",
        remaining_credits=credits,
    )
    db.add(entitlement)
    record_transaction(
        db,
        user_id=user_id,
        benefit_code="trial_interview",
        delta_credits=credits,
        balance_after=credits,
        source_type="trial_grant",
    )
    return entitlement


def try_consume_credit(db: Session, *, user_id: int, benefit_code: str) -> bool:
    """原子扣减一项有效权益，避免并发创建面试时透支次数。"""

    statement = (
        update(Entitlement)
        .where(
            Entitlement.user_id == user_id,
            Entitlement.benefit_code == benefit_code,
            Entitlement.remaining_credits > 0,
            or_(Entitlement.expires_at.is_(None), Entitlement.expires_at > func.now()),
        )
        .values(
            remaining_credits=Entitlement.remaining_credits - 1,
            updated_at=func.now(),
        )
    )
    return bool(db.execute(statement).rowcount)


def restore_credit(db: Session, *, user_id: int, benefit_code: str) -> None:
    """在模型首题生成失败时恢复已经提交的权益扣减。"""

    statement = (
        update(Entitlement)
        .where(Entitlement.user_id == user_id, Entitlement.benefit_code == benefit_code)
        .values(
            remaining_credits=Entitlement.remaining_credits + 1,
            updated_at=func.now(),
        )
    )
    db.execute(statement)


def get_remaining_credits(db: Session, *, user_id: int, benefit_code: str) -> int:
    """读取当前事务内的权益余额，供流水记录保存变更后的快照。"""

    remaining = db.scalar(
        select(Entitlement.remaining_credits).where(
            Entitlement.user_id == user_id,
            Entitlement.benefit_code == benefit_code,
        )
    )
    if remaining is None:
        raise ValueError("权益账户不存在")
    return remaining


def record_transaction(
    db: Session,
    *,
    user_id: int,
    benefit_code: str,
    delta_credits: int,
    balance_after: int,
    source_type: str,
    source_ref: str | None = None,
) -> EntitlementTransaction:
    """记录一次权益变动；必须与余额更新处于同一数据库事务。"""

    transaction = EntitlementTransaction(
        user_id=user_id,
        benefit_code=benefit_code,
        delta_credits=delta_credits,
        balance_after=balance_after,
        source_type=source_type,
        source_ref=source_ref,
    )
    db.add(transaction)
    return transaction


def grant_order_credits(
    db: Session,
    *,
    user_id: int,
    benefit_code: str,
    order_no: str,
    credits: int,
) -> bool:
    """以订单号作为幂等键增加权益。

    先写入带唯一约束的权益流水，再原子增加余额。两个操作由同一事务提交；
    Worker 重投时唯一约束会让整个重复事务回滚，因此不会重复加次数。
    """

    transaction = record_transaction(
        db,
        user_id=user_id,
        benefit_code=benefit_code,
        delta_credits=credits,
        balance_after=0,
        source_type="order_paid",
        source_ref=order_no,
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return False

    updated = db.execute(
        update(Entitlement)
        .where(Entitlement.user_id == user_id, Entitlement.benefit_code == benefit_code)
        .values(
            remaining_credits=Entitlement.remaining_credits + credits,
            updated_at=func.now(),
        )
    ).rowcount
    if not updated:
        raise ValueError("权益账户不存在")
    transaction.balance_after = get_remaining_credits(
        db, user_id=user_id, benefit_code=benefit_code
    )
    return True


def list_for_user(db: Session, user_id: int) -> list[Entitlement]:
    return list(
        db.scalars(
            select(Entitlement)
            .where(Entitlement.user_id == user_id)
            .order_by(Entitlement.benefit_code)
        ).all()
    )
