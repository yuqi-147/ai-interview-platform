"""Outbox 数据访问。
功能：在业务事务内创建可去重的待投递事件，后续由 Worker 发布到队列。"""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.core.request_context import get_request_id
from app.models.outbox import OutboxEvent


def add_event(
    db: Session,
    *,
    event_key: str,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    payload: dict[str, object],
) -> OutboxEvent:
    """写入待投递事件；event_key 由调用方保证业务幂等。"""

    event = OutboxEvent(
        event_key=event_key,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        correlation_id=get_request_id() or uuid4().hex,
        payload_json=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
    )
    db.add(event)
    return event


def claim_event(
    db: Session,
    event_id: int,
    *,
    processing_timeout_seconds: int,
) -> OutboxEvent | None:
    """以 compare-and-set 方式领取一条待处理或已超时的事件。"""

    now = datetime.now(UTC)
    stale_before = now - timedelta(seconds=processing_timeout_seconds)
    eligible = or_(
        and_(OutboxEvent.status == "pending", OutboxEvent.available_at <= now),
        and_(
            OutboxEvent.status == "processing",
            OutboxEvent.processing_started_at.is_not(None),
            OutboxEvent.processing_started_at <= stale_before,
        ),
    )
    claimed = db.execute(
        update(OutboxEvent)
        .where(OutboxEvent.id == event_id, eligible)
        .values(
            status="processing",
            attempts=OutboxEvent.attempts + 1,
            processing_started_at=now,
            last_error=None,
        )
    ).rowcount
    if not claimed:
        db.rollback()
        return None
    db.commit()
    return db.get(OutboxEvent, event_id)


def mark_published(db: Session, event: OutboxEvent) -> None:
    event.status = "published"
    event.published_at = datetime.now(UTC)
    event.processing_started_at = None
    event.last_error = None


def mark_delivery_failed(
    db: Session,
    event: OutboxEvent,
    *,
    error: Exception,
    max_attempts: int,
    retry_after_seconds: int,
) -> bool:
    """记录失败并返回是否仍应由 Celery 自动重试。"""

    event.last_error = str(error)[:500]
    event.processing_started_at = None
    if event.attempts >= max_attempts:
        event.status = "failed"
        db.commit()
        return False
    event.status = "pending"
    event.available_at = datetime.now(UTC) + timedelta(seconds=retry_after_seconds)
    db.commit()
    return True


def list_recoverable_event_ids(
    db: Session,
    *,
    processing_timeout_seconds: int,
    limit: int,
) -> list[int]:
    """找出到期待投递事件和 Worker 中断遗留的超时领取事件。"""

    now = datetime.now(UTC)
    stale_before = now - timedelta(seconds=processing_timeout_seconds)
    eligible = or_(
        and_(OutboxEvent.status == "pending", OutboxEvent.available_at <= now),
        and_(
            OutboxEvent.status == "processing",
            OutboxEvent.processing_started_at.is_not(None),
            OutboxEvent.processing_started_at <= stale_before,
        ),
    )
    return list(
        db.scalars(
            select(OutboxEvent.id).where(eligible).order_by(OutboxEvent.id).limit(limit)
        )
    )


def list_recoverable_events(
    db: Session,
    *,
    processing_timeout_seconds: int,
    limit: int,
) -> list[tuple[int, str]]:
    """返回待补偿事件及其原始关联 ID，供延迟投递恢复请求链路。"""

    event_ids = list_recoverable_event_ids(
        db,
        processing_timeout_seconds=processing_timeout_seconds,
        limit=limit,
    )
    if not event_ids:
        return []
    rows = db.execute(
        select(OutboxEvent.id, OutboxEvent.correlation_id).where(OutboxEvent.id.in_(event_ids))
    ).all()
    correlations = {event_id: correlation_id for event_id, correlation_id in rows}
    return [(event_id, correlations.get(event_id) or uuid4().hex) for event_id in event_ids]


def requeue_event(db: Session, event: OutboxEvent) -> None:
    """由运营人员补偿重投终态失败事件。"""

    event.status = "pending"
    event.attempts = 0
    event.available_at = datetime.now(UTC)
    event.processing_started_at = None
    event.last_error = None
    db.commit()
