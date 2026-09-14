"""FastAPI 可观测性中间件。
功能：建立请求上下文、输出完成日志、返回请求 ID，并记录 HTTP 指标。"""

import time

import sentry_sdk
import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.metrics import HTTP_DURATION, HTTP_REQUESTS
from app.core.request_context import bind_request_id, reset_request_context

logger = structlog.get_logger(__name__)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id, token = bind_request_id(
            request.headers.get("X-Request-ID"),
            http_method=request.method,
        )
        sentry_sdk.set_tag("request_id", request_id)
        started_at = time.perf_counter()
        status_code = 500
        route_path = "unmatched"
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        except Exception:
            logger.exception("http_request_failed", path=request.url.path, status_code=500)
            raise
        finally:
            route = request.scope.get("route")
            route_path = getattr(route, "path", route_path)
            duration = time.perf_counter() - started_at
            if route_path != "/metrics":
                HTTP_REQUESTS.labels(
                    method=request.method,
                    route=route_path,
                    status=str(status_code),
                ).inc()
                HTTP_DURATION.labels(method=request.method, route=route_path).observe(duration)
                logger.info(
                    "http_request_completed",
                    route=route_path,
                    status_code=status_code,
                    duration_ms=round(duration * 1000, 2),
                )
            reset_request_context(token)
