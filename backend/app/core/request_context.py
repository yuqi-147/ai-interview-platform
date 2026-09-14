"""请求关联上下文。
功能：在 API、Celery 和 LLM 调用之间传递不包含业务隐私的请求关联 ID。"""

import re
from contextvars import ContextVar, Token
from uuid import uuid4

from structlog.contextvars import bind_contextvars, clear_contextvars

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def normalize_request_id(value: str | None) -> str:
    """仅接受日志和响应头都安全的短 ID；其他输入直接替换。"""

    normalized = (value or "").strip()
    if _REQUEST_ID_PATTERN.fullmatch(normalized):
        return normalized
    return uuid4().hex


def get_request_id() -> str | None:
    return _request_id.get()


def bind_request_id(value: str | None = None, **fields: object) -> tuple[str, Token]:
    """绑定关联 ID，并同步到 structlog 上下文。"""

    request_id = normalize_request_id(value)
    token = _request_id.set(request_id)
    bind_contextvars(request_id=request_id, **fields)
    return request_id, token


def reset_request_context(token: Token | None = None) -> None:
    if token is not None:
        _request_id.reset(token)
    else:
        _request_id.set(None)
    clear_contextvars()
