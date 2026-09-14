"""Sentry 初始化与隐私过滤。
功能：可选采集 API/Celery 异常，同时阻止简历、回答和凭据进入事件。"""

from typing import Any

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

from app.core.config import Settings

_SENSITIVE_KEYS = {
    "authorization",
    "cookie",
    "password",
    "secret",
    "token",
    "api_key",
    "qwen_api_key",
    "answer",
    "prompt",
    "raw_text",
    "resume",
}


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower()
    return any(marker in normalized for marker in _SENSITIVE_KEYS)


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[Filtered]" if _is_sensitive_key(str(key)) else _scrub(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    return value


def _before_send(event: dict[str, Any], _hint: dict[str, Any]) -> dict[str, Any]:
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("data", None)
        request.pop("cookies", None)
        request["headers"] = _scrub(request.get("headers", {}))
    event["extra"] = _scrub(event.get("extra", {}))
    event["contexts"] = _scrub(event.get("contexts", {}))
    return event


def init_sentry(settings: Settings) -> None:
    """没有 DSN 时保持完全关闭，便于本地和测试环境运行。"""

    if not settings.sentry_dsn:
        return
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment or settings.environment,
        release=settings.sentry_release or settings.app_version,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        before_send=_before_send,
        integrations=[FastApiIntegration(), CeleryIntegration(), SqlalchemyIntegration()],
    )
