"""运行时配置测试。"""

from app.core.config import BACKEND_DIR, Settings


def test_relative_sqlite_database_url_is_resolved_from_backend_directory() -> None:
    settings = Settings(database_url="sqlite:///./data/test.db")

    assert settings.database_url == "sqlite:///" + (BACKEND_DIR / "data" / "test.db").as_posix()


def test_qwen_client_defaults_are_available() -> None:
    settings = Settings(database_url="sqlite:///./data/test.db")

    assert settings.qwen_base_url.endswith("/compatible-mode/v1")
    assert settings.qwen_timeout_seconds == 120.0
    assert settings.qwen_max_retries == 0
