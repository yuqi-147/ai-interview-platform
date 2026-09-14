"""简历后台任务。
功能：由 Celery Worker 使用独立数据库会话执行文本解析和 AI 分析。"""

from app.db.session import SessionLocal
from app.services.resume_service import analyze_resume, parse_resume
from app.workers.celery_app import celery_app


@celery_app.task(name="resume.parse")
def parse_resume_task(resume_id: int) -> None:
    """执行文件文本提取；Worker 重启不影响已入队任务。"""

    db = SessionLocal()
    try:
        parse_resume(db, resume_id)
    finally:
        db.close()


@celery_app.task(
    name="resume.analyze",
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={"max_retries": 3},
)
def analyze_resume_task(resume_id: int) -> None:
    """执行模型分析，避免阻塞用户 API；网络短暂异常会自动重试。"""

    db = SessionLocal()
    try:
        analyze_resume(db, resume_id)
    finally:
        db.close()
