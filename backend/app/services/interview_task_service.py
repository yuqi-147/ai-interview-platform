"""持久化面试任务服务。
功能：提交、执行、查询和重试首题生成、答案评分与报告生成任务。"""

import json
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agent.interviewer_profiles import get_interviewer_profile, get_interviewer_profile_by_name
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.interview import Interview, InterviewQuestion, InterviewTask
from app.repositories import interview_repository
from app.services import interview_service
from app.services.entitlement_service import consume_interview_credit, restore_interview_credit
from app.services.question_bank_service import get_active_question
from app.services.resume_service import get_resume_for_user

TASK_GENERATE_QUESTION = "generate_question"
TASK_EVALUATE_ANSWER = "evaluate_answer"
TASK_GENERATE_REPORT = "generate_report"
ACTIVE_TASK_STATUSES = {"queued", "running", "retrying"}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _find_by_key(db: Session, key: str) -> InterviewTask | None:
    return db.scalar(select(InterviewTask).where(InterviewTask.idempotency_key == key))


def _create_task(
    db: Session,
    *,
    interview: Interview,
    task_type: str,
    idempotency_key: str,
    payload: dict,
    message: str,
) -> InterviewTask:
    task = InterviewTask(
        id=str(uuid4()),
        interview_id=interview.id,
        user_id=interview.user_id,
        task_type=task_type,
        idempotency_key=idempotency_key,
        input_payload=payload,
        progress_message=message,
    )
    db.add(task)
    return task


def queue_interview_creation(
    db: Session,
    *,
    user_id: int,
    interviewer_profile_code: str,
    difficulty: str,
    question_limit: int,
    resume_id: int | None,
    question_bank_item_id: int | None,
) -> tuple[Interview, InterviewTask]:
    """只做快速校验、扣权益和建任务，不在 HTTP 请求内调用模型。"""

    profile = get_interviewer_profile(interviewer_profile_code)
    if resume_id is not None:
        get_resume_for_user(db, resume_id, user_id)
    bank_snapshot: dict | None = None
    if question_bank_item_id is not None:
        bank_question = get_active_question(db, question_bank_item_id)
        if (
            bank_question.interviewer_profile_code != interviewer_profile_code
            or bank_question.difficulty != difficulty
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="题库题目与所选岗位或难度不一致",
            )
        bank_snapshot = {
            "content": bank_question.content,
            "competency": bank_question.competency,
            "rubric": "；".join(json.loads(bank_question.answer_outline)),
        }

    try:
        credit_debited = consume_interview_credit(db, user_id)
        interview = interview_repository.create_interview(
            db,
            user_id=user_id,
            resume_id=resume_id,
            question_bank_item_id=question_bank_item_id,
            target_role=profile.name,
            difficulty=difficulty,
            question_limit=question_limit,
        )
        db.flush()
        task = _create_task(
            db,
            interview=interview,
            task_type=TASK_GENERATE_QUESTION,
            idempotency_key=f"interview:{interview.id}:question:1",
            payload={
                "interviewer_profile_code": interviewer_profile_code,
                "bank_question": bank_snapshot,
                "credit_debited": credit_debited,
                "credit_restored": False,
            },
            message="正在等待生成首题",
        )
        db.commit()
        db.refresh(interview)
        db.refresh(task)
        return interview, task
    except Exception:
        db.rollback()
        raise


def queue_answer_evaluation(
    db: Session,
    *,
    interview_id: int,
    user_id: int,
    question_id: int,
    content: str,
) -> tuple[Interview, InterviewTask]:
    """持久化答案内容并提交评分任务；双击提交返回同一个任务。"""

    key = f"interview:{interview_id}:answer:{question_id}"
    existing = _find_by_key(db, key)
    if existing is not None:
        if existing.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
        return (
            interview_service.get_interview(db, interview_id=interview_id, user_id=user_id),
            existing,
        )

    interview = interview_service.get_interview(db, interview_id=interview_id, user_id=user_id)
    if interview.status != "in_progress":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="当前面试不能继续答题")
    question = interview_repository.get_question(interview, question_id)
    if question is None or question != interview_service._current_question(interview):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="只能回答当前题目")

    interview_service._stop_active_clock(interview)
    interview.status = "evaluating"
    task = _create_task(
        db,
        interview=interview,
        task_type=TASK_EVALUATE_ANSWER,
        idempotency_key=key,
        payload={"question_id": question_id, "content": content},
        message="正在等待 AI 评分",
    )
    db.commit()
    db.refresh(task)
    return interview_service.get_interview(db, interview_id=interview_id, user_id=user_id), task


def queue_report_generation(
    db: Session, *, interview_id: int, user_id: int
) -> tuple[Interview, InterviewTask]:
    """提交报告任务；已有报告或重复请求都不会再次调用模型。"""

    key = f"interview:{interview_id}:report"
    existing = _find_by_key(db, key)
    if existing is not None:
        if existing.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
        return (
            interview_service.get_interview(db, interview_id=interview_id, user_id=user_id),
            existing,
        )

    interview = interview_service.get_interview(db, interview_id=interview_id, user_id=user_id)
    if interview.report is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="面试报告已经生成")
    if interview.status not in {"in_progress", "ready_to_complete"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="当前面试不能生成报告")
    if not interview_service._history(interview):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="至少回答一道题后才能结束面试"
        )

    interview_service._stop_active_clock(interview)
    interview.status = "report_generating"
    task = _create_task(
        db,
        interview=interview,
        task_type=TASK_GENERATE_REPORT,
        idempotency_key=key,
        payload={},
        message="正在等待生成面试报告",
    )
    db.commit()
    db.refresh(task)
    return interview_service.get_interview(db, interview_id=interview_id, user_id=user_id), task


def queue_wrong_question_practice(
    db: Session,
    *,
    source_interview_id: int,
    source_question_id: int,
    user_id: int,
    question_limit: int,
    request_key: str,
) -> tuple[Interview, InterviewTask]:
    """复用原题和评分要点创建专项重练，重复请求不会再次扣减权益。"""

    source_interview = interview_service.get_interview(
        db, interview_id=source_interview_id, user_id=user_id
    )
    source_question = interview_repository.get_question(source_interview, source_question_id)
    if source_question is None or source_question.answer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="错题不存在")
    if source_question.answer.score >= get_settings().wrong_answer_score_threshold:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="该题未达到错题重练条件"
        )

    root_question_id = source_question.source_question_id or source_question.id
    digest = sha256(f"{user_id}:{root_question_id}:{request_key}".encode()).hexdigest()[:32]
    idempotency_key = f"wrong-practice:{digest}"
    existing = _find_by_key(db, idempotency_key)
    if existing is not None:
        return (
            interview_service.get_interview(
                db, interview_id=existing.interview_id, user_id=user_id
            ),
            existing,
        )

    profile = get_interviewer_profile_by_name(source_interview.target_role)
    credit_debited = consume_interview_credit(db, user_id)
    interview = interview_repository.create_interview(
        db,
        user_id=user_id,
        resume_id=source_interview.resume_id,
        question_bank_item_id=None,
        target_role=profile.name,
        difficulty=source_question.difficulty,
        question_limit=question_limit,
    )
    db.flush()
    task = _create_task(
        db,
        interview=interview,
        task_type=TASK_GENERATE_QUESTION,
        idempotency_key=idempotency_key,
        payload={
            "seed_question": {
                "content": source_question.content,
                "competency": source_question.competency,
                "rubric": source_question.rubric,
                "difficulty": source_question.difficulty,
                "source_question_id": root_question_id,
            },
            "credit_debited": credit_debited,
            "credit_restored": False,
        },
        message="正在准备错题专项重练",
    )
    try:
        db.commit()
    except IntegrityError:
        # 相同幂等键的并发请求由任务唯一约束裁决，失败事务中的权益扣减会一并回滚。
        db.rollback()
        existing = _find_by_key(db, idempotency_key)
        if existing is None:
            raise
        return (
            interview_service.get_interview(
                db, interview_id=existing.interview_id, user_id=user_id
            ),
            existing,
        )
    db.refresh(interview)
    db.refresh(task)
    return interview, task


def get_task_for_user(db: Session, *, task_id: str, user_id: int) -> InterviewTask:
    task = db.scalar(
        select(InterviewTask).where(InterviewTask.id == task_id, InterviewTask.user_id == user_id)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    return task


def get_latest_task_for_user(
    db: Session, *, interview_id: int, user_id: int
) -> InterviewTask:
    interview_service.get_interview(db, interview_id=interview_id, user_id=user_id)
    task = db.scalar(
        select(InterviewTask)
        .where(InterviewTask.interview_id == interview_id, InterviewTask.user_id == user_id)
        .order_by(InterviewTask.created_at.desc(), InterviewTask.id.desc())
        .limit(1)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该面试暂无后台任务")
    return task


def _question_payload(question: InterviewQuestion | None) -> dict | None:
    if question is None:
        return None
    return {
        "id": question.id,
        "sequence_no": question.sequence_no,
        "content": question.content,
        "competency": question.competency,
        "difficulty": question.difficulty,
    }


def process_generate_question(db: Session, task: InterviewTask) -> dict:
    interview = interview_service.get_interview(
        db, interview_id=task.interview_id, user_id=task.user_id
    )
    existing = db.scalar(
        select(InterviewQuestion).where(
            InterviewQuestion.interview_id == interview.id,
            InterviewQuestion.sequence_no == 1,
        )
    )
    if existing is None:
        seed = task.input_payload.get("seed_question") or task.input_payload.get("bank_question")
        if seed:
            existing = interview_repository.add_question(
                db,
                interview_id=interview.id,
                sequence_no=1,
                content=seed["content"],
                competency=seed["competency"],
                rubric=seed["rubric"],
                difficulty=seed.get("difficulty", interview.difficulty),
                source_question_id=seed.get("source_question_id"),
            )
        else:
            profile = get_interviewer_profile_by_name(interview.target_role)
            generated = interview_service.interview_workflow.generate_question(
                target_role=profile.name,
                difficulty=interview.difficulty,
                sequence_no=1,
                resume_context=interview.resume.raw_text
                if interview.resume and interview.resume.raw_text
                else "",
                previous_answers="",
                interviewer_instruction=profile.interviewer_instruction,
            )
            existing = interview_repository.add_question(
                db,
                interview_id=interview.id,
                sequence_no=1,
                content=generated.content,
                competency=generated.competency,
                rubric=generated.rubric,
                difficulty=interview.difficulty,
            )
        db.flush()
    interview.status = "in_progress"
    if interview.active_started_at is None:
        interview.active_started_at = _utcnow()
    return {"interview_status": interview.status, "current_question": _question_payload(existing)}


def process_evaluate_answer(db: Session, task: InterviewTask) -> dict:
    interview = interview_service.get_interview(
        db, interview_id=task.interview_id, user_id=task.user_id
    )
    question_id = int(task.input_payload["question_id"])
    content = str(task.input_payload["content"])
    question = interview_repository.get_question(interview, question_id)
    if question is None:
        raise RuntimeError("待评分题目不存在")
    profile = get_interviewer_profile_by_name(interview.target_role)
    answer = question.answer
    if answer is None:
        audit = interview_service.evaluate_answer_with_review(
            question=question.content,
            rubric=question.rubric,
            answer=content,
            interviewer_instruction=profile.interviewer_instruction,
        )
        evaluation = audit.final
        answer = interview_repository.add_answer(
            db,
            question_id=question.id,
            content=content,
            score=evaluation.score,
            feedback=evaluation.feedback,
            initial_score=audit.initial.score,
            initial_feedback=audit.initial.feedback,
            review_status=audit.review_status,
            review_score=evaluation.score if audit.review_status == "reviewed" else None,
            review_feedback=evaluation.feedback if audit.review_status == "reviewed" else None,
            review_reason=audit.review_reason,
        )
        db.commit()
        interview = interview_service.get_interview(
            db, interview_id=task.interview_id, user_id=task.user_id
        )
        question = interview_repository.get_question(interview, question_id)
        assert question is not None and question.answer is not None
        answer = question.answer

    next_question: InterviewQuestion | None = None
    if question.sequence_no < interview.question_limit:
        next_question = db.scalar(
            select(InterviewQuestion).where(
                InterviewQuestion.interview_id == interview.id,
                InterviewQuestion.sequence_no == question.sequence_no + 1,
            )
        )
        if next_question is None:
            decision = interview_service.interview_workflow.decide_follow_up(
                question=question.content,
                answer=answer.content,
                score=answer.score,
                feedback=answer.feedback,
                interviewer_instruction=profile.interviewer_instruction,
            )
            next_difficulty, adaptation = interview_service.adapt_question_difficulty(
                question.difficulty, answer.score
            )
            generated = interview_service.interview_workflow.generate_question(
                target_role=interview.target_role,
                difficulty=next_difficulty,
                sequence_no=question.sequence_no + 1,
                resume_context=interview.resume.raw_text
                if interview.resume and interview.resume.raw_text
                else "",
                previous_answers=interview_service._history(interview),
                interviewer_instruction=profile.interviewer_instruction,
                follow_up_instruction=f"{decision.instruction}；难度策略：{adaptation}",
            )
            next_question = interview_repository.add_question(
                db,
                interview_id=interview.id,
                sequence_no=question.sequence_no + 1,
                content=generated.content,
                competency=generated.competency,
                rubric=generated.rubric,
                difficulty=next_difficulty,
            )
            db.flush()
        interview.status = "in_progress"
        interview.active_started_at = _utcnow()
    else:
        interview.status = "ready_to_complete"
        interview.active_started_at = None
    return {
        "question_id": question.id,
        "score": answer.score,
        "feedback": answer.feedback,
        "initial_score": answer.initial_score if answer.initial_score is not None else answer.score,
        "review_status": answer.review_status,
        "review_score": answer.review_score,
        "review_reason": answer.review_reason,
        "next_question": _question_payload(next_question),
        "next_difficulty": next_question.difficulty if next_question is not None else None,
        "interview_status": interview.status,
    }


def process_generate_report(db: Session, task: InterviewTask) -> dict:
    interview = interview_service.finish_interview(
        db, interview_id=task.interview_id, user_id=task.user_id
    )
    assert interview.report is not None
    return {"interview_id": interview.id, "overall_score": interview.report.overall_score}


def process_task(db: Session, task: InterviewTask) -> dict:
    if task.task_type == TASK_GENERATE_QUESTION:
        return process_generate_question(db, task)
    if task.task_type == TASK_EVALUATE_ANSWER:
        return process_evaluate_answer(db, task)
    if task.task_type == TASK_GENERATE_REPORT:
        return process_generate_report(db, task)
    raise RuntimeError(f"不支持的面试任务类型：{task.task_type}")


def mark_task_running(db: Session, task: InterviewTask, attempt: int) -> None:
    task.status = "running"
    task.attempt = attempt
    task.started_at = task.started_at or _utcnow()
    task.progress_message = {
        TASK_GENERATE_QUESTION: "AI 正在生成首题",
        TASK_EVALUATE_ANSWER: "AI 正在评分并准备下一题",
        TASK_GENERATE_REPORT: "AI 正在生成面试报告",
    }[task.task_type]
    task.error_message = None
    db.commit()


def mark_task_retrying(db: Session, task: InterviewTask, error: Exception) -> None:
    task.status = "retrying"
    task.progress_message = f"模型响应异常，正在进行第 {task.attempt + 1} 次尝试"
    task.error_message = str(error)[:2000]
    db.commit()


def mark_task_succeeded(db: Session, task: InterviewTask, result: dict) -> None:
    task.status = "succeeded"
    task.result_payload = result
    task.progress_message = "任务处理完成"
    task.error_message = None
    task.finished_at = _utcnow()
    db.commit()


def mark_task_failed(db: Session, task: InterviewTask, error: Exception | str) -> None:
    interview = db.get(Interview, task.interview_id)
    if interview is not None:
        if task.task_type == TASK_GENERATE_QUESTION:
            interview.status = "failed"
            payload = dict(task.input_payload)
            if payload.get("credit_debited") and not payload.get("credit_restored"):
                restore_interview_credit(db, task.user_id)
                payload["credit_restored"] = True
                task.input_payload = payload
        elif task.task_type == TASK_EVALUATE_ANSWER:
            interview.status = "answer_failed"
        elif task.task_type == TASK_GENERATE_REPORT:
            interview.status = "report_failed"
    task.status = "failed"
    task.progress_message = "任务处理失败，可手动重试"
    task.error_message = str(error)[:2000]
    task.finished_at = _utcnow()
    db.commit()


def dispatch_task(task_id: str) -> None:
    """投递 Celery；Broker 不可用时也把失败持久化，前端可见且可重试。"""

    from app.tasks.interview_tasks import execute_interview_task

    try:
        with SessionLocal() as db:
            task = db.get(InterviewTask, task_id)
            if task is None or task.status in {"succeeded", "failed"}:
                return
        async_result = execute_interview_task.delay(task_id)
        with SessionLocal() as db:
            task = db.get(InterviewTask, task_id)
            if task is not None:
                task.celery_task_id = async_result.id
                db.commit()
    except Exception as exc:
        with SessionLocal() as db:
            task = db.get(InterviewTask, task_id)
            if task is not None and task.status not in {"succeeded", "failed"}:
                mark_task_failed(db, task, f"任务队列连接失败：{exc}")


def retry_task(db: Session, *, task_id: str, user_id: int) -> InterviewTask:
    task = get_task_for_user(db, task_id=task_id, user_id=user_id)
    if task.status != "failed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="只有失败任务可以重试")
    interview = interview_service.get_interview(
        db, interview_id=task.interview_id, user_id=user_id
    )
    payload = dict(task.input_payload)
    if task.task_type == TASK_GENERATE_QUESTION:
        if payload.get("credit_debited") and payload.get("credit_restored"):
            consume_interview_credit(db, user_id)
            payload["credit_restored"] = False
        interview.status = "generating"
    elif task.task_type == TASK_EVALUATE_ANSWER:
        interview.status = "evaluating"
    else:
        interview.status = "report_generating"
    task.input_payload = payload
    task.status = "queued"
    task.attempt = 0
    task.error_message = None
    task.result_payload = None
    task.started_at = None
    task.finished_at = None
    task.progress_message = "任务已重新进入队列"
    db.commit()
    db.refresh(task)
    dispatch_task(task.id)
    db.expire_all()
    return get_task_for_user(db, task_id=task.id, user_id=user_id)
