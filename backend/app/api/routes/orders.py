"""套餐订单接口。
功能：公开套餐、创建待支付订单、模拟支付回调和读取本人订单；模拟回调仅用于开发。"""

import logging
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.api.dependencies.auth import CurrentUser, DbSession
from app.core.config import get_settings
from app.models.order import Order
from app.repositories import outbox_repository
from app.schemas.package import PackageResponse
from app.services.package_catalog import get_package, list_packages

router = APIRouter(prefix="/orders", tags=["orders"])
logger = logging.getLogger(__name__)


class CreateOrderRequest(BaseModel):
    package_code: str = Field(min_length=1, max_length=64)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_no: str
    package_code: str
    amount_cents: int
    credits: int
    status: str
    paid_at: datetime | None
    created_at: datetime


@router.get("/packages", response_model=list[PackageResponse])
def packages(db: DbSession) -> list[PackageResponse]:
    return [PackageResponse.model_validate(item) for item in list_packages(db)]


def _order_no(user_id: int, idempotency_key: str | None) -> str:
    """为可重试的创建请求生成稳定订单号，其他请求保持随机订单号。"""

    if idempotency_key is None:
        return "IC" + uuid4().hex[:20].upper()
    digest = sha256(f"{user_id}:{idempotency_key}".encode()).hexdigest()[:20].upper()
    return "IC" + digest


def _enqueue_outbox_delivery(event_id: int) -> None:
    """事务提交后再发消息；Broker 短暂不可用时由定时对账任务兜底。"""

    try:
        from app.tasks.outbox_tasks import deliver_outbox_event

        deliver_outbox_event.delay(event_id)
    except Exception:
        # 支付状态和 Outbox 已提交，不能因 Redis 暂时不可用而向客户端报支付失败。
        logger.exception(
            "Outbox event %s could not be enqueued; waiting for reconciliation", event_id
        )


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create(
    payload: CreateOrderRequest,
    current_user: CurrentUser,
    db: DbSession,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """创建待支付订单；带请求键的重试始终返回同一笔订单。"""

    try:
        package = get_package(db, payload.package_code)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    normalized_key = idempotency_key.strip() if idempotency_key else None
    if idempotency_key is not None and not normalized_key:
        raise HTTPException(422, "Idempotency-Key 不能为空")
    if normalized_key is not None and len(normalized_key) > 128:
        raise HTTPException(422, "Idempotency-Key 不能超过 128 个字符")

    order_no = _order_no(current_user.id, normalized_key)
    existing = db.scalar(
        select(Order).where(Order.order_no == order_no, Order.user_id == current_user.id)
    )
    if existing is not None:
        if existing.package_code != package.code:
            raise HTTPException(409, "Idempotency-Key 已用于另一套餐订单")
        return existing
    order = Order(
        user_id=current_user.id,
        order_no=order_no,
        package_code=package.code,
        amount_cents=package.amount_cents,
        credits=package.credits,
    )
    db.add(order)
    try:
        db.commit()
    except IntegrityError:
        # 两个并发请求可能同时越过首次查询。唯一订单号是最终防线。
        db.rollback()
        existing = db.scalar(
            select(Order).where(Order.order_no == order_no, Order.user_id == current_user.id)
        )
        if existing is None:
            raise
        if existing.package_code != package.code:
            raise HTTPException(409, "Idempotency-Key 已用于另一套餐订单") from None
        return existing
    db.refresh(order)
    return order


@router.post("/{order_no}/mock-pay", response_model=OrderResponse)
def mock_pay(order_no: str, current_user: CurrentUser, db: DbSession):
    """开发环境模拟支付；生产环境禁止用该接口直接增加权益。"""

    if get_settings().environment == "production":
        raise HTTPException(404, "开发环境模拟支付接口不可用")
    order = db.scalar(
        select(Order).where(Order.order_no == order_no, Order.user_id == current_user.id)
    )
    if order is None:
        raise HTTPException(404, "订单不存在")
    if order.status == "paid":
        return order
    updated = db.execute(
        update(Order)
        .where(Order.id == order.id, Order.status == "pending")
        .values(status="paid", paid_at=datetime.now(UTC))
    ).rowcount
    if updated:
        event = outbox_repository.add_event(
            db,
            event_key=f"order.paid:{order.order_no}",
            event_type="order.paid",
            aggregate_type="order",
            aggregate_id=order.order_no,
            payload={
                "order_no": order.order_no,
                "user_id": current_user.id,
                "package_code": order.package_code,
                "credits": order.credits,
            },
        )
        db.commit()
        db.refresh(order)
        # 只有数据库提交成功后才能投递；否则 Worker 可能读到不存在的订单事件。
        _enqueue_outbox_delivery(event.id)
    else:
        # 并发回调中，另一请求可能已将订单改为 paid。重新读取数据库，
        # 避免向调用方返回进程内旧的 pending 状态。
        db.refresh(order)
    return order


@router.get("", response_model=list[OrderResponse])
def history(current_user: CurrentUser, db: DbSession):
    return list(
        db.scalars(
            select(Order).where(Order.user_id == current_user.id).order_by(Order.id.desc())
        ).all()
    )
