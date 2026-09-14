"""跨数据库一致的 UTC 时间计算工具。"""

from datetime import UTC, datetime


def elapsed_seconds_since(started_at: datetime, *, now: datetime | None = None) -> int:
    """计算非负整秒，兼容 SQLite 的无时区值和 PostgreSQL 的带时区值。"""

    current = now or datetime.now(UTC)
    if started_at.tzinfo is None:
        current = current.replace(tzinfo=None)
    elif current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return max(0, int((current - started_at).total_seconds()))
