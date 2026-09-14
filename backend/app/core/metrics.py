"""Prometheus 指标定义。
功能：采集 HTTP、LLM、Celery 与 Outbox 的低基数运行指标。"""

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "ai_http_requests_total",
    "HTTP requests handled by the API",
    ("method", "route", "status"),
)
HTTP_DURATION = Histogram(
    "ai_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ("method", "route"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)

LLM_REQUESTS = Counter(
    "ai_llm_requests_total",
    "LLM calls by operation, model and status",
    ("operation", "model", "status"),
)
LLM_DURATION = Histogram(
    "ai_llm_request_duration_seconds",
    "LLM call duration in seconds",
    ("operation", "model"),
    buckets=(0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 40, 80, 120),
)
LLM_TOKENS = Counter(
    "ai_llm_tokens_total",
    "LLM token usage",
    ("operation", "model", "type"),
)

CELERY_TASKS = Counter(
    "ai_celery_tasks_total",
    "Celery task executions by task name and final state",
    ("task_name", "status"),
)
CELERY_DURATION = Histogram(
    "ai_celery_task_duration_seconds",
    "Celery task execution duration in seconds",
    ("task_name",),
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 240),
)
CELERY_QUEUE_WAIT = Histogram(
    "ai_celery_task_queue_wait_seconds",
    "Time between task publication and execution",
    ("task_name",),
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300),
)
CELERY_RETRIES = Counter(
    "ai_celery_task_retries_total",
    "Celery task retries",
    ("task_name",),
)
CELERY_IN_PROGRESS = Gauge(
    "ai_celery_tasks_in_progress",
    "Celery tasks currently executing",
    ("task_name",),
)

OUTBOX_DELIVERIES = Counter(
    "ai_outbox_deliveries_total",
    "Outbox delivery attempts by event type and status",
    ("event_type", "status"),
)
OUTBOX_RECONCILED = Counter(
    "ai_outbox_reconciled_events_total",
    "Outbox events re-enqueued by reconciliation",
)


def observe_llm_call(
    *,
    operation: str,
    model: str,
    status: str,
    duration_seconds: float,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> None:
    LLM_REQUESTS.labels(operation=operation, model=model, status=status).inc()
    LLM_DURATION.labels(operation=operation, model=model).observe(duration_seconds)
    if prompt_tokens:
        LLM_TOKENS.labels(operation=operation, model=model, type="prompt").inc(prompt_tokens)
    if completion_tokens:
        LLM_TOKENS.labels(operation=operation, model=model, type="completion").inc(
            completion_tokens
        )
