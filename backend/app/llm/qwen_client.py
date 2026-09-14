"""通义千问兼容客户端。
功能：使用官方 OpenAI 兼容端点执行 JSON 对话调用，不在日志或异常中暴露 API Key。"""

import json
import time
from typing import Any

import structlog
from openai import OpenAI, OpenAIError

from app.core.config import get_settings
from app.core.metrics import observe_llm_call

logger = structlog.get_logger(__name__)


class ModelProviderError(RuntimeError):
    """大模型未配置、调用超时或输出不合规时的统一异常。"""


def chat_json(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None = None,
    max_tokens: int | None = None,
    operation: str = "unknown",
) -> dict[str, Any]:
    """调用通义千问并解析 JSON 对象。

    官方兼容端点：/compatible-mode/v1/chat/completions。
    """

    settings = get_settings()
    selected_model = model or settings.qwen_model
    started_at = time.perf_counter()
    if not settings.qwen_api_key:
        observe_llm_call(
            operation=operation,
            model=selected_model,
            status="configuration_error",
            duration_seconds=time.perf_counter() - started_at,
        )
        raise ModelProviderError("QWEN_API_KEY 未配置")
    client = OpenAI(
        api_key=settings.qwen_api_key,
        base_url=settings.qwen_base_url,
        timeout=settings.qwen_timeout_seconds,
        max_retries=settings.qwen_max_retries,
    )
    try:
        request_options: dict[str, Any] = {
            "model": selected_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.35,
        }
        if max_tokens is not None:
            request_options["max_tokens"] = max_tokens
        completion = client.chat.completions.create(
            **request_options,
        )
        content = completion.choices[0].message.content or ""
        normalized = (
            content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        )
        parsed = json.loads(normalized)
        if not isinstance(parsed, dict):
            raise ValueError("模型响应不是 JSON 对象")
        usage = getattr(completion, "usage", None)
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        duration_seconds = time.perf_counter() - started_at
        observe_llm_call(
            operation=operation,
            model=selected_model,
            status="success",
            duration_seconds=duration_seconds,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        logger.info(
            "llm_call_completed",
            operation=operation,
            model=selected_model,
            status="success",
            duration_ms=round(duration_seconds * 1000, 2),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        return parsed
    except (OpenAIError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
        duration_seconds = time.perf_counter() - started_at
        status = "provider_error" if isinstance(exc, OpenAIError) else "invalid_response"
        observe_llm_call(
            operation=operation,
            model=selected_model,
            status=status,
            duration_seconds=duration_seconds,
        )
        logger.warning(
            "llm_call_failed",
            operation=operation,
            model=selected_model,
            status=status,
            duration_ms=round(duration_seconds * 1000, 2),
            error_type=type(exc).__name__,
        )
        raise ModelProviderError("通义千问调用失败或未返回合法 JSON") from exc
