"""可观测性测试。
功能：验证请求关联、Prometheus 暴露和 LLM Token 采集不改变业务返回。"""

from types import SimpleNamespace

from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.core.celery_observability import add_task_context
from app.core.request_context import bind_request_id, reset_request_context
from app.llm import qwen_client
from app.main import app


def test_request_id_is_preserved_and_metrics_are_exposed() -> None:
    with TestClient(app) as client:
        response = client.get("/health", headers={"X-Request-ID": "test-request-123"})
        metrics = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "test-request-123"
    assert metrics.status_code == 200
    assert metrics.headers["content-type"].startswith("text/plain")
    assert "ai_http_requests_total" in metrics.text


def test_invalid_request_id_is_replaced() -> None:
    with TestClient(app) as client:
        response = client.get("/health", headers={"X-Request-ID": "unsafe request id\nvalue"})

    request_id = response.headers["X-Request-ID"]
    assert request_id != "unsafe request id\nvalue"
    assert len(request_id) == 32


def test_celery_publish_header_inherits_request_id() -> None:
    _, token = bind_request_id("api-request-456")
    try:
        headers: dict[str, object] = {}
        add_task_context(headers=headers)
    finally:
        reset_request_context(token)

    assert headers["request_id"] == "api-request-456"
    assert isinstance(headers["published_at_epoch"], float)


def test_llm_usage_and_duration_are_recorded(monkeypatch) -> None:
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"score": 88}'))],
        usage=SimpleNamespace(prompt_tokens=120, completion_tokens=15),
    )
    create_calls: list[dict[str, object]] = []

    class FakeOpenAI:
        def __init__(self, **_: object) -> None:
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create),
            )

        @staticmethod
        def create(**kwargs: object) -> object:
            create_calls.append(kwargs)
            return completion

    monkeypatch.setattr(qwen_client, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(
        qwen_client,
        "get_settings",
        lambda: SimpleNamespace(
            qwen_api_key="test-key",
            qwen_base_url="https://example.invalid/v1",
            qwen_timeout_seconds=3,
            qwen_max_retries=0,
            qwen_model="test-model",
        ),
    )
    labels = {"operation": "evaluate_answer", "model": "test-model", "status": "success"}
    before = REGISTRY.get_sample_value("ai_llm_requests_total", labels) or 0

    result = qwen_client.chat_json("system", "private answer", operation="evaluate_answer")

    after = REGISTRY.get_sample_value("ai_llm_requests_total", labels) or 0
    assert result == {"score": 88}
    assert after == before + 1
    assert create_calls[0]["model"] == "test-model"
    assert (
        REGISTRY.get_sample_value(
            "ai_llm_tokens_total",
            {"operation": "evaluate_answer", "model": "test-model", "type": "prompt"},
        )
        or 0
    ) >= 120
