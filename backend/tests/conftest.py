"""测试环境隔离。
功能：在导入应用前切换到本次 pytest 会话专用的临时 SQLite，避免污染开发数据。"""

import os
import shutil
import tempfile
from pathlib import Path
from uuid import uuid4

TEST_DATABASE_PATH = Path(tempfile.gettempdir()) / f"interview_compass_test_{uuid4().hex}.db"
TEST_UPLOAD_PATH = Path(tempfile.gettempdir()) / f"interview_compass_uploads_{uuid4().hex}"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATABASE_PATH.as_posix()}"
os.environ["UPLOAD_DIR"] = str(TEST_UPLOAD_PATH)
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["ENVIRONMENT"] = "test"


def pytest_sessionfinish() -> None:
    """清理由本测试会话创建且名称唯一的数据库和上传文件。"""

    from app.db.session import engine

    engine.dispose()
    for suffix in ("", "-shm", "-wal"):
        path = Path(f"{TEST_DATABASE_PATH}{suffix}")
        if path.exists():
            path.unlink()
    if TEST_UPLOAD_PATH.exists():
        shutil.rmtree(TEST_UPLOAD_PATH)
