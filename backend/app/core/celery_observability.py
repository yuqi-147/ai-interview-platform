"""Celery 可观测性钩子。
功能：传播请求 ID，记录排队/执行指标，并为单进程 Worker 暴露 Prometheus 端口。"""

import time

import structlog
from celery.signals import (
    before_task_publish,
    task_failure,
    task_postrun,
    task_prerun,
    task_retry,
    worker_ready,
)
from prometheus_client import start_http_server

from app.core.config import get_settings
from app.core.metrics import (
    CELERY_DURATION,
    CELERY_IN_PROGRESS,
    CELERY_QUEUE_WAIT,
    CELERY_RETRIES,
    CELERY_TASKS,
)
from app.core.request_context import bind_request_id, get_request_id, reset_request_context

logger = structlog.get_logger(__name__)
_started_at: dict[str, float] = {}
_metric_server_started = False


@before_task_publish.connect
def add_task_context(headers: dict | None = None, **_: object) -> None:
    if headers is None:
        return
    request_id = get_request_id()
    if request_id:
        headers.setdefault("request_id", request_id)
    headers["published_at_epoch"] = time.time()


@task_prerun.connect
def task_started(task_id: str, task: object, **_: object) -> None:
    task_name = str(getattr(task, "name", "unknown"))
    request = getattr(task, "request", None)
    headers = getattr(request, "headers", None) or {}
    bind_request_id(headers.get("request_id"), task_id=task_id, task_name=task_name)
    started_at = time.perf_counter()
    _started_at[task_id] = started_at
    CELERY_IN_PROGRESS.labels(task_name=task_name).inc()
    published_at = headers.get("published_at_epoch")
    if isinstance(published_at, int | float):
        CELERY_QUEUE_WAIT.labels(task_name=task_name).observe(max(0.0, time.time() - published_at))
    logger.info("celery_task_started")


@task_postrun.connect
def task_finished(task_id: str, task: object, state: str | None = None, **_: object) -> None:
    task_name = str(getattr(task, "name", "unknown"))
    duration = time.perf_counter() - _started_at.pop(task_id, time.perf_counter())
    normalized_state = (state or "unknown").lower()
    CELERY_TASKS.labels(task_name=task_name, status=normalized_state).inc()
    CELERY_DURATION.labels(task_name=task_name).observe(max(0.0, duration))
    CELERY_IN_PROGRESS.labels(task_name=task_name).dec()
    logger.info(
        "celery_task_finished",
        status=normalized_state,
        duration_ms=round(duration * 1000, 2),
    )
    reset_request_context()


@task_retry.connect
def task_retried(sender: object, reason: object | None = None, **_: object) -> None:
    task_name = str(getattr(sender, "name", "unknown"))
    CELERY_RETRIES.labels(task_name=task_name).inc()
    logger.warning("celery_task_retrying", reason_type=type(reason).__name__)


@task_failure.connect
def task_failed(sender: object, exception: BaseException | None = None, **_: object) -> None:
    logger.error(
        "celery_task_failed",
        task_name=str(getattr(sender, "name", "unknown")),
        error_type=type(exception).__name__,
    )


@worker_ready.connect
def expose_worker_metrics(**_: object) -> None:
    global _metric_server_started
    settings = get_settings()
    if not settings.metrics_enabled or _metric_server_started:
        return
    start_http_server(settings.celery_metrics_port)
    _metric_server_started = True
    logger.info("celery_metrics_server_started", port=settings.celery_metrics_port)
