"""Outbox 投递任务。
功能：可靠领取支付事件、幂等发放权益，并在异常时自动重试或等待运营补偿。"""

import structlog

from app.core.config import get_settings
from app.core.metrics import OUTBOX_DELIVERIES, OUTBOX_RECONCILED
from app.core.request_context import bind_request_id
from app.db.session import SessionLocal
from app.models.outbox import OutboxEvent
from app.repositories import outbox_repository
from app.services.order_fulfillment_service import fulfill_paid_order
from app.workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(bind=True, name="outbox.deliver", acks_late=True)
def deliver_outbox_event(self, event_id: int) -> None:
    """领取并履约一条事件；重复消息或已完成事件安全地直接返回。"""

    settings = get_settings()
    with SessionLocal() as db:
        event = outbox_repository.claim_event(
            db,
            event_id,
            processing_timeout_seconds=settings.outbox_processing_timeout_seconds,
        )
        if event is None:
            return
        bind_request_id(event.correlation_id, outbox_event_id=event.id, event_type=event.event_type)
        try:
            fulfill_paid_order(db, event)
            outbox_repository.mark_published(db, event)
            db.commit()
            OUTBOX_DELIVERIES.labels(event_type=event.event_type, status="published").inc()
        except Exception as exc:
            db.rollback()
            event = db.get(OutboxEvent, event_id)
            if event is None:
                raise
            retry_after_seconds = settings.outbox_retry_base_seconds * (2 ** (event.attempts - 1))
            should_retry = outbox_repository.mark_delivery_failed(
                db,
                event,
                error=exc,
                max_attempts=settings.outbox_max_attempts,
                retry_after_seconds=retry_after_seconds,
            )
            if should_retry:
                OUTBOX_DELIVERIES.labels(event_type=event.event_type, status="retrying").inc()
                raise self.retry(
                    exc=exc,
                    countdown=retry_after_seconds,
                    max_retries=settings.outbox_max_attempts - 1,
                ) from exc
            OUTBOX_DELIVERIES.labels(event_type=event.event_type, status="failed").inc()
            logger.exception("outbox_delivery_exhausted", event_id=event_id)


@celery_app.task(name="outbox.reconcile")
def reconcile_outbox_events() -> int:
    """扫描遗漏、延迟或 Worker 异常遗留的事件，并重新投递到队列。"""

    settings = get_settings()
    with SessionLocal() as db:
        events = outbox_repository.list_recoverable_events(
            db,
            processing_timeout_seconds=settings.outbox_processing_timeout_seconds,
            limit=settings.outbox_reconcile_batch_size,
        )
    for event_id, correlation_id in events:
        deliver_outbox_event.apply_async(
            args=(event_id,),
            headers={"request_id": correlation_id},
        )
    OUTBOX_RECONCILED.inc(len(events))
    return len(events)
