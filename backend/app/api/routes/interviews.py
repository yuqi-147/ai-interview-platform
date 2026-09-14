"""单 Agent 面试接口。
功能：创建面试、获取当前题、提交回答、结束会话与读取最终报告。"""

import asyncio
import json
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.agent.interviewer_profiles import get_interviewer_profile_by_name
from app.api.dependencies.auth import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.time import elapsed_seconds_since
from app.db.session import SessionLocal
from app.models.interview import Interview, InterviewAnswer, InterviewQuestion, InterviewTask
from app.schemas.interview import (
    CreateInterviewRequest,
    GrowthCenterResponse,
    InterviewAnswerDetailResponse,
    InterviewHistoryDetailResponse,
    InterviewHistoryPageResponse,
    InterviewListItemResponse,
    InterviewResponse,
    InterviewTaskResponse,
    InterviewTaskSubmissionResponse,
    QuestionResponse,
    ReportResponse,
    SubmitAnswerRequest,
    WrongQuestionPracticeRequest,
)
from app.services.growth_service import build_growth_center
from app.services.interview_service import (
    delete_interview,
    get_interview,
    list_interviews,
    pause_interview,
    resume_interview,
)
from app.services.interview_service import (
    list_interview_history as list_interview_history_service,
)
from app.services.interview_task_service import (
    dispatch_task,
    get_latest_task_for_user,
    get_task_for_user,
    queue_answer_evaluation,
    queue_interview_creation,
    queue_report_generation,
    queue_wrong_question_practice,
    retry_task,
)

router = APIRouter(prefix="/interviews", tags=["interviews"])


def _question_response(question: InterviewQuestion | None) -> QuestionResponse | None:
    if question is None:
        return None
    return QuestionResponse(
        id=question.id,
        sequence_no=question.sequence_no,
        content=question.content,
        competency=question.competency,
        difficulty=question.difficulty,
    )


def _interview_response(interview: Interview) -> InterviewResponse:
    profile = get_interviewer_profile_by_name(interview.target_role)
    current = next(
        (
            item
            for item in sorted(interview.questions, key=lambda row: row.sequence_no)
            if item.answer is None
        ),
        None,
    )
    return InterviewResponse(
        id=interview.id,
        interviewer_profile_code=profile.code,
        target_role=interview.target_role,
        difficulty=interview.difficulty,
        question_limit=interview.question_limit,
        question_bank_item_id=interview.question_bank_item_id,
        status=interview.status,
        elapsed_seconds=interview.active_seconds
        + (
            elapsed_seconds_since(interview.active_started_at)
            if interview.active_started_at
            else 0
        ),
        current_question=_question_response(current),
        created_at=interview.created_at,
    )


def _task_response(task) -> InterviewTaskResponse:
    return InterviewTaskResponse(
        id=task.id,
        interview_id=task.interview_id,
        task_type=task.task_type,
        status=task.status,
        progress_message=task.progress_message,
        attempt=task.attempt,
        max_attempts=task.max_attempts,
        error_message=task.error_message,
        result=task.result_payload,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _submission_response(interview: Interview, task) -> InterviewTaskSubmissionResponse:
    return InterviewTaskSubmissionResponse(
        interview=_interview_response(interview), task=_task_response(task)
    )


@router.post("", response_model=InterviewTaskSubmissionResponse, status_code=202)
def start_interview(
    payload: CreateInterviewRequest, current_user: CurrentUser, db: DbSession
) -> InterviewTaskSubmissionResponse:
    interview, task = queue_interview_creation(
        db,
        user_id=current_user.id,
        interviewer_profile_code=payload.interviewer_profile_code,
        difficulty=payload.difficulty,
        question_limit=payload.question_limit,
        resume_id=payload.resume_id,
        question_bank_item_id=payload.question_bank_item_id,
    )
    dispatch_task(task.id)
    db.expire_all()
    return _submission_response(
        get_interview(db, interview_id=interview.id, user_id=current_user.id),
        get_task_for_user(db, task_id=task.id, user_id=current_user.id),
    )


@router.post("/{interview_id}/pause", response_model=InterviewResponse)
def pause(interview_id: int, current_user: CurrentUser, db: DbSession) -> InterviewResponse:
    """暂停当前用户正在进行的面试。"""
    return _interview_response(
        pause_interview(db, interview_id=interview_id, user_id=current_user.id)
    )


@router.post("/{interview_id}/resume", response_model=InterviewResponse)
def resume(interview_id: int, current_user: CurrentUser, db: DbSession) -> InterviewResponse:
    """恢复当前用户已暂停的面试。"""
    return _interview_response(
        resume_interview(db, interview_id=interview_id, user_id=current_user.id)
    )


def _interview_list_item(interview: Interview) -> InterviewListItemResponse:
    """将会话聚合成前端工作台需要的轻量记录。"""

    profile = get_interviewer_profile_by_name(interview.target_role)
    answered_question_count = sum(
        1 for question in interview.questions if question.answer is not None
    )
    return InterviewListItemResponse(
        id=interview.id,
        interviewer_profile_code=profile.code,
        target_role=interview.target_role,
        difficulty=interview.difficulty,
        status=interview.status,
        question_limit=interview.question_limit,
        resume_id=interview.resume_id,
        question_bank_item_id=interview.question_bank_item_id,
        answered_question_count=answered_question_count,
        overall_score=interview.report.overall_score if interview.report is not None else None,
        created_at=interview.created_at,
        completed_at=interview.completed_at,
    )


@router.get("", response_model=list[InterviewListItemResponse])
def list_interview_history(
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[InterviewListItemResponse]:
    """分页读取当前用户的面试历史，供个人工作台和报告入口使用。"""

    interviews = list_interviews(db, user_id=current_user.id, limit=limit, offset=offset)
    return [_interview_list_item(interview) for interview in interviews]


@router.get("/history", response_model=InterviewHistoryPageResponse)
def get_interview_history_page(
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    keyword: str | None = Query(default=None, max_length=100),
    interview_status: str | None = Query(default=None, alias="status", max_length=32),
    difficulty: str | None = Query(default=None, pattern="^(junior|middle|senior)$"),
) -> InterviewHistoryPageResponse:
    """筛选和分页读取个人历史中心。"""

    interviews, total = list_interview_history_service(
        db,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        keyword=keyword.strip() if keyword else None,
        interview_status=interview_status,
        difficulty=difficulty,
    )
    return InterviewHistoryPageResponse(
        items=[_interview_list_item(interview) for interview in interviews],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/growth", response_model=GrowthCenterResponse)
def get_growth_center(
    current_user: CurrentUser,
    db: DbSession,
    limit: int = Query(default=50, ge=1, le=100),
) -> GrowthCenterResponse:
    """聚合当前用户的面试趋势、能力变化、薄弱项和练习建议。"""

    return build_growth_center(db, user_id=current_user.id, limit=limit)


def _elapsed_seconds(interview: Interview) -> int:
    active = interview.active_seconds
    if interview.active_started_at is not None:
        active += elapsed_seconds_since(interview.active_started_at)
    return active


@router.get("/{interview_id}/history-detail", response_model=InterviewHistoryDetailResponse)
def get_interview_history_detail(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> InterviewHistoryDetailResponse:
    """读取一场面试的全部题目、回答、单题评分和反馈。"""

    interview = get_interview(db, interview_id=interview_id, user_id=current_user.id)
    profile = get_interviewer_profile_by_name(interview.target_role)
    settings = get_settings()
    questions = []
    for question in sorted(interview.questions, key=lambda item: item.sequence_no):
        root_question_id = question.source_question_id or question.id
        practice_scores = list(
            db.scalars(
                select(InterviewAnswer.score)
                .join(InterviewQuestion, InterviewQuestion.id == InterviewAnswer.question_id)
                .where(InterviewQuestion.source_question_id == root_question_id)
            )
        )
        answer = question.answer
        questions.append(
            InterviewAnswerDetailResponse(
            question_id=question.id,
            sequence_no=question.sequence_no,
            question=question.content,
            competency=question.competency,
            difficulty=question.difficulty,
            answer=answer.content if answer else None,
            score=answer.score if answer else None,
            feedback=answer.feedback if answer else None,
            initial_score=answer.initial_score if answer else None,
            initial_feedback=answer.initial_feedback if answer else None,
            review_status=answer.review_status if answer else None,
            review_score=answer.review_score if answer else None,
            review_feedback=answer.review_feedback if answer else None,
            review_reason=answer.review_reason if answer else None,
            is_wrong=bool(answer and answer.score < settings.wrong_answer_score_threshold),
            practice_count=len(practice_scores),
            best_practice_score=max(practice_scores) if practice_scores else None,
            mastered=bool(
                practice_scores
                and max(practice_scores) >= settings.wrong_answer_mastery_score
            ),
            )
        )
    return InterviewHistoryDetailResponse(
        id=interview.id,
        interviewer_profile_code=profile.code,
        target_role=interview.target_role,
        difficulty=interview.difficulty,
        status=interview.status,
        question_limit=interview.question_limit,
        resume_id=interview.resume_id,
        question_bank_item_id=interview.question_bank_item_id,
        resume_filename=interview.resume.original_filename if interview.resume else None,
        answered_question_count=sum(item.answer is not None for item in interview.questions),
        overall_score=interview.report.overall_score if interview.report else None,
        elapsed_seconds=_elapsed_seconds(interview),
        has_report=interview.report is not None,
        created_at=interview.created_at,
        completed_at=interview.completed_at,
        questions=questions,
    )


@router.delete("/{interview_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_interview(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> Response:
    """删除当前用户自己的面试记录，不返还已消耗的面试次数。"""

    delete_interview(db, interview_id=interview_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{interview_id}", response_model=InterviewResponse)
def get_interview_detail(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> InterviewResponse:
    return _interview_response(
        get_interview(db, interview_id=interview_id, user_id=current_user.id)
    )


@router.post(
    "/{interview_id}/questions/{question_id}/answers",
    response_model=InterviewTaskSubmissionResponse,
    status_code=202,
)
def answer_question(
    interview_id: int,
    question_id: int,
    payload: SubmitAnswerRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> InterviewTaskSubmissionResponse:
    interview, task = queue_answer_evaluation(
        db,
        interview_id=interview_id,
        user_id=current_user.id,
        question_id=question_id,
        content=payload.content,
    )
    dispatch_task(task.id)
    db.expire_all()
    return _submission_response(
        get_interview(db, interview_id=interview.id, user_id=current_user.id),
        get_task_for_user(db, task_id=task.id, user_id=current_user.id),
    )


@router.post(
    "/{interview_id}/questions/{question_id}/practice",
    response_model=InterviewTaskSubmissionResponse,
    status_code=202,
)
def practice_wrong_question(
    interview_id: int,
    question_id: int,
    payload: WrongQuestionPracticeRequest,
    current_user: CurrentUser,
    db: DbSession,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> InterviewTaskSubmissionResponse:
    """从本人历史低分题创建专项重练，并异步恢复原题作为首题。"""

    request_key = idempotency_key.strip() if idempotency_key else uuid4().hex
    if not request_key or len(request_key) > 128:
        raise HTTPException(422, "Idempotency-Key 必须为 1-128 个字符")
    interview, task = queue_wrong_question_practice(
        db,
        source_interview_id=interview_id,
        source_question_id=question_id,
        user_id=current_user.id,
        question_limit=payload.question_limit,
        request_key=request_key,
    )
    dispatch_task(task.id)
    db.expire_all()
    return _submission_response(
        get_interview(db, interview_id=interview.id, user_id=current_user.id),
        get_task_for_user(db, task_id=task.id, user_id=current_user.id),
    )


@router.post(
    "/{interview_id}/complete",
    response_model=InterviewTaskSubmissionResponse,
    status_code=202,
)
def complete_interview(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> InterviewTaskSubmissionResponse:
    interview, task = queue_report_generation(
        db, interview_id=interview_id, user_id=current_user.id
    )
    dispatch_task(task.id)
    db.expire_all()
    return _submission_response(
        get_interview(db, interview_id=interview.id, user_id=current_user.id),
        get_task_for_user(db, task_id=task.id, user_id=current_user.id),
    )


@router.get("/{interview_id}/tasks/latest", response_model=InterviewTaskResponse)
def get_latest_interview_task(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> InterviewTaskResponse:
    """供页面刷新恢复和轻量轮询使用，只查询单条任务。"""

    return _task_response(
        get_latest_task_for_user(db, interview_id=interview_id, user_id=current_user.id)
    )


@router.get("/{interview_id}/tasks/{task_id}", response_model=InterviewTaskResponse)
def get_interview_task(
    interview_id: int, task_id: str, current_user: CurrentUser, db: DbSession
) -> InterviewTaskResponse:
    task = get_task_for_user(db, task_id=task_id, user_id=current_user.id)
    if task.interview_id != interview_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    return _task_response(task)


def _read_task_snapshot(*, task_id: str, interview_id: int, user_id: int) -> InterviewTask | None:
    """用短会话读取 SSE 快照，避免长连接长期占用请求数据库会话。"""

    with SessionLocal() as db:
        return db.scalar(
            select(InterviewTask).where(
                InterviewTask.id == task_id,
                InterviewTask.interview_id == interview_id,
                InterviewTask.user_id == user_id,
            )
        )


@router.get("/{interview_id}/tasks/{task_id}/events")
async def stream_interview_task(
    interview_id: int,
    task_id: str,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
) -> StreamingResponse:
    """以 SSE 推送任务状态变化；刷新恢复仍以数据库任务记录为准。"""

    task = get_task_for_user(db, task_id=task_id, user_id=current_user.id)
    if task.interview_id != interview_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    settings = get_settings()
    user_id = current_user.id

    async def event_stream():
        started_at = monotonic()
        last_heartbeat_at = started_at
        last_payload: str | None = None
        yield "retry: 1500\n\n"
        while monotonic() - started_at < settings.interview_sse_max_connection_seconds:
            if await request.is_disconnected():
                return
            snapshot = await run_in_threadpool(
                _read_task_snapshot,
                task_id=task_id,
                interview_id=interview_id,
                user_id=user_id,
            )
            if snapshot is None:
                yield 'event: error\ndata: {"detail":"任务不存在"}\n\n'
                return
            payload = _task_response(snapshot).model_dump_json()
            if payload != last_payload:
                last_payload = payload
                yield f"id: {snapshot.id}:{snapshot.attempt}:{snapshot.status}\n"
                yield f"event: task\ndata: {payload}\n\n"
                if snapshot.status in {"succeeded", "failed"}:
                    return
            now = monotonic()
            if now - last_heartbeat_at >= settings.interview_sse_heartbeat_seconds:
                yield ": heartbeat\n\n"
                last_heartbeat_at = now
            await asyncio.sleep(settings.interview_sse_poll_interval_seconds)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/{interview_id}/tasks/{task_id}/retry",
    response_model=InterviewTaskResponse,
    status_code=202,
)
def retry_interview_task(
    interview_id: int, task_id: str, current_user: CurrentUser, db: DbSession
) -> InterviewTaskResponse:
    task = get_task_for_user(db, task_id=task_id, user_id=current_user.id)
    if task.interview_id != interview_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    return _task_response(retry_task(db, task_id=task_id, user_id=current_user.id))


@router.get("/{interview_id}/report", response_model=ReportResponse)
def get_interview_report(
    interview_id: int, current_user: CurrentUser, db: DbSession
) -> ReportResponse:
    """读取已经生成的报告，避免前端依赖结束接口的响应缓存。"""

    interview = get_interview(db, interview_id=interview_id, user_id=current_user.id)
    if interview.report is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="面试报告尚未生成")
    return _report_response(interview)


def _report_response(interview: Interview) -> ReportResponse:
    """把持久化的 JSON 字段转换为稳定的 API 报告结构。"""

    assert interview.report is not None
    grouped: dict[str, list[int]] = {}
    for question in interview.questions:
        if question.answer is not None:
            grouped.setdefault(question.competency, []).append(question.answer.score)
    competency_scores = [
        {"competency": name, "score": round(sum(scores) / len(scores))}
        for name, scores in grouped.items()
    ]
    return ReportResponse(
        interview_id=interview.id,
        overall_score=interview.report.overall_score,
        summary=interview.report.summary,
        strengths=json.loads(interview.report.strengths),
        improvement_plan=json.loads(interview.report.improvement_plan),
        competency_scores=competency_scores,
        elapsed_seconds=interview.active_seconds,
        created_at=interview.report.created_at,
    )
