"""管理员运营接口。
功能：保护经营指标与套餐管理能力，普通用户无法访问。"""

import logging

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.api.dependencies.auth import CurrentAdmin, DbSession
from app.models.order import Order
from app.models.outbox import OutboxEvent
from app.models.package import Package
from app.models.user import User
from app.schemas.admin import (
    AdminDashboardResponse,
    AdminOrderPageResponse,
    AdminOrderResponse,
    AdminOutboxEventPageResponse,
    AdminOutboxEventResponse,
    AdminUserPageResponse,
    AdminUserResponse,
    UpdateAdminUserRequest,
)
from app.schemas.package import CreatePackageRequest, PackageResponse, UpdatePackageRequest
from app.services.package_catalog import list_packages

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/dashboard", response_model=AdminDashboardResponse)
def dashboard(_: CurrentAdmin, db: DbSession) -> AdminDashboardResponse:
    """返回已注册用户数与成功支付订单的累计交易额。"""

    user_count = db.scalar(select(func.count(User.id))) or 0
    paid_order_count = db.scalar(select(func.count(Order.id)).where(Order.status == "paid")) or 0
    paid_amount = db.scalar(
        select(func.coalesce(func.sum(Order.amount_cents), 0)).where(Order.status == "paid")
    )
    return AdminDashboardResponse(
        registered_user_count=user_count,
        paid_order_count=paid_order_count,
        paid_order_amount_cents=paid_amount or 0,
    )


@router.get("/users", response_model=AdminUserPageResponse)
def managed_users(
    _: CurrentAdmin,
    db: DbSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=120),
    role: str | None = Query(default=None, pattern="^(user|admin)$"),
    is_active: bool | None = None,
) -> AdminUserPageResponse:
    """按注册时间返回用户，供运营人员查看账号状态。"""

    statement = select(User)
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(
            or_(User.email.ilike(pattern), User.display_name.ilike(pattern))
        )
    if role:
        statement = statement.where(User.role == role)
    if is_active is not None:
        statement = statement.where(User.is_active.is_(is_active))
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    users = db.scalars(statement.order_by(desc(User.created_at)).offset(offset).limit(limit)).all()
    return AdminUserPageResponse(
        items=[AdminUserResponse.model_validate(user) for user in users],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.patch("/users/{user_id}", response_model=AdminUserResponse)
def update_managed_user(
    user_id: int,
    payload: UpdateAdminUserRequest,
    current_admin: CurrentAdmin,
    db: DbSession,
) -> AdminUserResponse:
    """启用、禁用或调整用户角色，并守护最后一个管理员账号。"""

    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "至少提供一个需要修改的用户字段")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "用户不存在")
    next_role = values.get("role", user.role)
    next_active = values.get("is_active", user.is_active)
    if user.id == current_admin.id and (next_role != "admin" or not next_active):
        raise HTTPException(409, "不能禁用或降级当前登录的管理员")
    removing_active_admin = user.role == "admin" and user.is_active and (
        next_role != "admin" or not next_active
    )
    if removing_active_admin:
        active_admin_count = db.scalar(
            select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))
        ) or 0
        if active_admin_count <= 1:
            raise HTTPException(409, "至少保留一名有效管理员")
    for field, value in values.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return AdminUserResponse.model_validate(user)


@router.get("/orders", response_model=AdminOrderPageResponse)
def managed_orders(
    _: CurrentAdmin,
    db: DbSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(pending|paid)$"),
    package_code: str | None = Query(default=None, max_length=64),
) -> AdminOrderPageResponse:
    """返回全站最近订单及归属用户，便于运营核对交易。"""

    statement = select(Order).join(User)
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(
            or_(
                Order.order_no.ilike(pattern),
                User.email.ilike(pattern),
                User.display_name.ilike(pattern),
            )
        )
    if status_filter:
        statement = statement.where(Order.status == status_filter)
    if package_code:
        statement = statement.where(Order.package_code == package_code)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    orders = db.scalars(
        statement.options(joinedload(Order.user)).order_by(desc(Order.created_at)).offset(offset).limit(limit)
    ).all()
    items = [
        AdminOrderResponse(
            order_no=order.order_no,
            package_code=order.package_code,
            amount_cents=order.amount_cents,
            credits=order.credits,
            status=order.status,
            created_at=order.created_at,
            paid_at=order.paid_at,
            user_id=order.user_id,
            user_email=order.user.email,
            user_display_name=order.user.display_name,
        )
        for order in orders
    ]
    return AdminOrderPageResponse(items=items, total=total, offset=offset, limit=limit)


@router.get("/packages", response_model=list[PackageResponse])
def managed_packages(_: CurrentAdmin, db: DbSession) -> list[PackageResponse]:
    packages = list_packages(db, include_inactive=True)
    return [PackageResponse.model_validate(item) for item in packages]


@router.post("/packages", response_model=PackageResponse, status_code=status.HTTP_201_CREATED)
def create_package(
    payload: CreatePackageRequest, _: CurrentAdmin, db: DbSession
) -> PackageResponse:
    package = Package(**payload.model_dump())
    db.add(package)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "套餐编码已存在") from exc
    db.refresh(package)
    return PackageResponse.model_validate(package)


@router.patch("/packages/{package_code}", response_model=PackageResponse)
def update_package(
    package_code: str, payload: UpdatePackageRequest, _: CurrentAdmin, db: DbSession
) -> PackageResponse:
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "至少提供一个需要修改的套餐字段")
    package = db.scalar(select(Package).where(Package.code == package_code))
    if package is None:
        raise HTTPException(404, "套餐不存在")
    for field, value in values.items():
        setattr(package, field, value)
    db.commit()
    db.refresh(package)
    return PackageResponse.model_validate(package)


@router.get("/outbox", response_model=AdminOutboxEventPageResponse)
def managed_outbox_events(
    _: CurrentAdmin,
    db: DbSession,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(
        default=None, alias="status", pattern="^(pending|processing|published|failed)$"
    ),
) -> AdminOutboxEventPageResponse:
    """查看支付权益履约事件，定位延迟、失败和已补偿记录。"""

    statement = select(OutboxEvent)
    if status_filter:
        statement = statement.where(OutboxEvent.status == status_filter)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    events = db.scalars(
        statement.order_by(desc(OutboxEvent.id)).offset(offset).limit(limit)
    ).all()
    return AdminOutboxEventPageResponse(
        items=[AdminOutboxEventResponse.model_validate(event) for event in events],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.post("/outbox/{event_id}/retry", response_model=AdminOutboxEventResponse)
def retry_outbox_event(
    event_id: int, _: CurrentAdmin, db: DbSession
) -> AdminOutboxEventResponse:
    """手动补偿重投失败事件；已完成事件禁止重放。"""

    event = db.get(OutboxEvent, event_id)
    if event is None:
        raise HTTPException(404, "Outbox 事件不存在")
    if event.status == "published":
        raise HTTPException(409, "已完成事件无需重投")
    if event.status != "failed":
        raise HTTPException(409, "事件仍由自动重试或对账任务处理，暂不允许人工重投")

    from app.repositories.outbox_repository import requeue_event
    from app.tasks.outbox_tasks import deliver_outbox_event

    requeue_event(db, event)
    try:
        deliver_outbox_event.delay(event.id)
    except Exception:
        logger.exception("Outbox event %s could not be re-enqueued", event.id)
    db.refresh(event)
    return AdminOutboxEventResponse.model_validate(event)
