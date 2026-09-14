"""运行时配置模块。
功能：从 backend/.env 读取环境变量,提供数据库、跨域、对象存储、Redis 和通义千问配置。"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"
ENV_FILE = BACKEND_DIR / ".env"
DEFAULT_DATABASE_URL = "sqlite:///" + (DATA_DIR / "interview_compass.db").as_posix()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    app_name: str = "面试罗盘 Interview Compass"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "development-only-change-me-use-a-secret-of-at-least-32-chars"
    access_token_expire_minutes: int = 60
    database_url: str = DEFAULT_DATABASE_URL
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    redis_url: str = "redis://localhost:6379/0"
    celery_task_always_eager: bool = False
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"
    metrics_enabled: bool = True
    celery_metrics_port: int = 9809
    sentry_dsn: str = ""
    sentry_environment: str = ""
    sentry_release: str = ""
    sentry_traces_sample_rate: float = 0.0
    interview_sse_poll_interval_seconds: float = 0.75
    interview_sse_heartbeat_seconds: float = 15.0
    interview_sse_max_connection_seconds: float = 300.0
    evaluation_review_low_score: int = 35
    evaluation_review_high_score: int = 90
    adaptive_difficulty_down_score: int = 55
    adaptive_difficulty_up_score: int = 85
    wrong_answer_score_threshold: int = 60
    wrong_answer_mastery_score: int = 70
    outbox_max_attempts: int = 5
    outbox_retry_base_seconds: int = 5
    outbox_processing_timeout_seconds: int = 300
    outbox_reconcile_interval_seconds: int = 60
    outbox_reconcile_batch_size: int = 100
    object_storage_backend: Literal["local", "minio", "aliyun_oss"] = "local"
    object_storage_endpoint: str = "http://localhost:9000"
    object_storage_bucket: str = "ai-interview-private"
    object_storage_access_key: str = ""
    object_storage_secret_key: str = ""
    object_storage_region: str = "us-east-1"
    object_storage_auto_create_bucket: bool = True
    object_storage_presign_seconds: int = 300
    upload_dir: Path = DATA_DIR / "uploads"
    max_upload_size_mb: int = 10
    qwen_api_key: str = ""
    qwen_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qwen_timeout_seconds: float = 120.0
    qwen_max_retries: int = 0
    qwen_model: str = "qwen-plus"
    qwen_question_model: str = ""
    qwen_evaluation_model: str = ""
    qwen_review_model: str = ""
    qwen_report_model: str = ""
    ocr_enabled: bool = True
    ocr_trigger_min_chars: int = 40
    ocr_max_pages: int = 6
    ocr_render_dpi: int = 144
    admin_email: str = ""
    admin_password: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    password_reset_url: str = "http://localhost:5173/reset-password"
    password_reset_expire_minutes: int = 30

    @field_validator("sentry_traces_sample_rate")
    @classmethod
    def validate_sample_rate(cls, value: float) -> float:
        if not 0 <= value <= 1:
            raise ValueError("SENTRY_TRACES_SAMPLE_RATE 必须在 0 到 1 之间")
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def resolve_relative_sqlite_url(cls, value: str) -> str:
        """使 sqlite:///./data/*.db 始终相对 backend 目录，而非启动目录。"""

        prefix = "sqlite:///"
        if not isinstance(value, str) or not value.startswith(prefix):
            return value
        path = value.removeprefix(prefix)
        if path.startswith("./") or path.startswith("../"):
            return prefix + (BACKEND_DIR / path).resolve().as_posix()
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            normalized = value.strip()
            if normalized.startswith("["):
                parsed = json.loads(normalized)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            return [item.strip() for item in normalized.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
