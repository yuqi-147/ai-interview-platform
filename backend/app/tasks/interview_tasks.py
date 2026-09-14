"""面试 Celery 任务。
功能：执行持久化任务并同步记录运行、重试、成功或失败状态。"""

from app.db.session import SessionLocal
from app.models.interview import InterviewTask
from app.services.interview_task_service import (
    mark_task_failed,
    mark_task_retrying,
    mark_task_running,
    mark_task_succeeded,
    process_task,
)
from app.workers.celery_app import celery_app


@celery_app.task(bind=True, name="interview.execute", acks_late=True)
def execute_interview_task(self, task_id: str) -> None:
    """执行一个幂等任务；数据库结果已成功时，重复消息会直接返回。"""

    with SessionLocal() as db:
        task = db.get(InterviewTask, task_id)
        if task is None or task.status in {"succeeded", "failed"}:
            return
        mark_task_running(db, task, self.request.retries + 1)
        try:
            result = process_task(db, task)
            mark_task_succeeded(db, task, result)
        except Exception as exc:
            db.rollback()
            task = db.get(InterviewTask, task_id)
            if task is None:
                raise
            if self.request.retries < task.max_attempts - 1:
                mark_task_retrying(db, task, exc)
                raise self.retry(
                    exc=exc,
                    countdown=min(30, 2 ** self.request.retries),
                    max_retries=task.max_attempts - 1,
                ) from exc
            mark_task_failed(db, task, exc)
