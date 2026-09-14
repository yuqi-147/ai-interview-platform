"""订单权益履约服务。
功能：由 Outbox Consumer 为已支付订单幂等发放面试次数。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.order import Order
from app.models.outbox import OutboxEvent
from app.repositories.entitlement_repository import grant_order_credits
from app.services.entitlement_service import TRIAL_INTERVIEW_BENEFIT


def fulfill_paid_order(db: Session, event: OutboxEvent) -> bool:
    """校验支付订单并写入一次权益到账流水，返回本次是否首次发放。"""

    if event.event_type != "order.paid":
        raise ValueError(f"不支持的 Outbox 事件类型: {event.event_type}")
    order = db.scalar(select(Order).where(Order.order_no == event.aggregate_id))
    if order is None:
        raise ValueError("订单不存在，无法履约")
    if order.status != "paid":
        raise ValueError("订单尚未支付，不能发放权益")
    return grant_order_credits(
        db,
        user_id=order.user_id,
        benefit_code=TRIAL_INTERVIEW_BENEFIT,
        order_no=order.order_no,
        credits=order.credits,
    )
