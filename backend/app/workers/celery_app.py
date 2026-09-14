"""Celery 应用配置。
功能：以 Redis 作为 Broker 和结果后端，承载耗时、可重试的后台任务。"""

from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.sentry import init_sentry

settings = get_settings()
configure_logging(settings.log_level, settings.log_format)
init_sentry(settings)

# 导入即注册 Celery signals；保持显式引用以免打包工具删除副作用模块。
from app.core import celery_observability  # noqa: E402,F401

celery_app = Celery(
    "interview_compass",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks.resume_tasks", "app.tasks.interview_tasks", "app.tasks.outbox_tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    task_soft_time_limit=240,
    task_time_limit=270,
    task_always_eager=settings.celery_task_always_eager,
    task_store_eager_result=False,
    worker_hijack_root_logger=False,
    worker_send_task_events=True,
    task_send_sent_event=True,
    beat_schedule={
        "reconcile-outbox-events": {
            "task": "outbox.reconcile",
            "schedule": settings.outbox_reconcile_interval_seconds,
        }
    },
)
