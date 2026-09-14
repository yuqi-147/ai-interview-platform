"""UTC 时间工具测试。"""

from datetime import UTC, datetime, timedelta

from app.core.time import elapsed_seconds_since


def test_elapsed_seconds_supports_timezone_aware_postgres_values() -> None:
    started_at = datetime(2026, 9, 3, 16, 0, tzinfo=UTC)

    assert elapsed_seconds_since(started_at, now=started_at + timedelta(seconds=65)) == 65


def test_elapsed_seconds_supports_timezone_naive_sqlite_values() -> None:
    started_at = datetime(2026, 9, 3, 16, 0)

    assert elapsed_seconds_since(started_at, now=started_at + timedelta(seconds=42)) == 42


def test_elapsed_seconds_never_returns_negative_duration() -> None:
    started_at = datetime(2026, 9, 3, 16, 0, tzinfo=UTC)

    assert elapsed_seconds_since(started_at, now=started_at - timedelta(seconds=1)) == 0
