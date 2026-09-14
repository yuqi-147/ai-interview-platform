"""FastAPI 应用入口。
功能：创建应用实例，注册 CORS、中间件、健康检查和版本化业务路由,并在开发环境初始化数据表。"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

import app.models  # noqa: F401 - register SQLAlchemy models before create_all
from app.api.router import api_router
from app.api.routes.health import router as health_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.observability import ObservabilityMiddleware
from app.core.sentry import init_sentry
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.services.admin_service import ensure_configured_admin
from app.services.package_catalog import seed_default_packages
from app.services.question_bank_service import seed_default_questions


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 开发启动流程：先注册全部模型，再创建尚不存在的数据表。
    if get_settings().environment != "production":
        Base.metadata.create_all(bind=engine)
    # 生产与开发均可通过环境变量安全地创建首位管理员；未配置则不执行任何操作。
    db = SessionLocal()
    try:
        seed_default_packages(db)
        seed_default_questions(db)
        ensure_configured_admin(db)
    finally:
        db.close()
    yield


settings = get_settings()
configure_logging(settings.log_level, settings.log_format)
init_sentry(settings)
app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="基于 FastAPI 与 LangGraph 的多 Agent 智能面试平台。",
    lifespan=lifespan,
)
app.add_middleware(ObservabilityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    """Prometheus 拉取端点；不包含用户输入和请求级高基数标签。"""

    if not settings.metrics_enabled:
        return Response(status_code=404)
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(health_router)
app.include_router(api_router, prefix=settings.api_v1_prefix)
