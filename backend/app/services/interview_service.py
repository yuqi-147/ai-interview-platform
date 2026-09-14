"""多角色面试业务服务。
功能：编排创建会话、生成题目、提交答案、评分、下一题和报告，
由 LangGraph 调度出题、评分、报告三个专业角色，并从预置岗位配置恢复角色语境。"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.agent.graphs.single_agent_graph import SingleAgentInterviewWorkflow
from app.agent.interviewer_agents import InterviewAgentSuite
from app.agent.interviewer_profiles import get_interviewer_profile, get_interviewer_profile_by_name
from app.agent.single_interviewer import AnswerEvaluation
from app.core.config import get_settings
from app.core.time import elapsed_seconds_since
from app.models.interview import Interview, InterviewQuestion
from app.repositories import interview_repository
from app.services.entitlement_service import consume_interview_credit, restore_interview_credit
from app.services.question_bank_service import get_active_question
from app.services.resume_service import get_resume_for_user

interview_agent = InterviewAgentSuite()
# 图节点通过 provider 延迟获取多角色门面，测试替换 interview_agent 后无需重建工作流。
interview_workflow = SingleAgentInterviewWorkflow(lambda: interview_agent)
DIFFICULTY_LEVELS = ("junior", "middle", "senior")


@dataclass(frozen=True)
class EvaluationAudit:
    initial: AnswerEvaluation
    final: AnswerEvaluation
    review_status: str
    review_reason: str | None


def evaluate_answer_with_review(
    *, question: str, rubric: str, answer: str, interviewer_instruction: str
) -> EvaluationAudit:
    """执行初评，并把异常高低分交给独立质检角色复核。"""

    initial = interview_workflow.evaluate_answer(
        question=question,
        rubric=rubric,
        answer=answer,
        interviewer_instruction=interviewer_instruction,
    )
    settings = get_settings()
    reason = None
    if initial.score <= settings.evaluation_review_low_score:
        reason = "low_score"
    elif initial.score >= settings.evaluation_review_high_score:
        reason = "high_score"
    if reason is None:
        return EvaluationAudit(initial, initial, "not_required", None)

    reviewer = getattr(interview_agent, "review_evaluation", None)
    if not callable(reviewer):
        return EvaluationAudit(initial, initial, "unavailable", reason)
    reviewed = reviewer(
        question=question,
        rubric=rubric,
        answer=answer,
        proposed_score=initial.score,
        proposed_feedback=initial.feedback,
        interviewer_instruction=interviewer_instruction,
    )
    return EvaluationAudit(initial, reviewed, "reviewed", reason)


def adapt_question_difficulty(current: str, score: int) -> tuple[str, str]:
    """根据最终复核分在三级难度中单步升降，避免一次表现造成剧烈跳变。"""

    settings = get_settings()
    index = DIFFICULTY_LEVELS.index(current) if current in DIFFICULTY_LEVELS else 1
    if score >= settings.adaptive_difficulty_up_score and index < len(DIFFICULTY_LEVELS) - 1:
        return DIFFICULTY_LEVELS[index + 1], "increased"
    if score <= settings.adaptive_difficulty_down_score and index > 0:
        return DIFFICULTY_LEVELS[index - 1], "decreased"
    return DIFFICULTY_LEVELS[index], "unchanged"


def _ensure_interview(db: Session, interview_id: int, user_id: int) -> Interview:
    """加载当前用户自己的面试会话，隔离其他用户数据。"""

    interview = interview_repository.get_for_user(db, interview_id, user_id)
    if interview is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="面试不存在")
    return interview


def _history(interview: Interview) -> str:
    """将已完成问答压缩为模型可用的下一题和报告上下文。"""

    rows = []
    for question in sorted(interview.questions, key=lambda item: item.sequence_no):
        if question.answer is not None:
            rows.append(
                f"第{question.sequence_no}题：{question.content}\n"
                f"回答：{question.answer.content}\n得分：{question.answer.score}"
            )
    return "\n\n".join(rows)


def _stop_active_clock(interview: Interview) -> None:
    """将正在计时的区间累加到持久化秒数，并停止当前计时。"""
    if interview.active_started_at is not None:
        interview.active_seconds += elapsed_seconds_since(interview.active_started_at)
        interview.active_started_at = None


def _current_question(interview: Interview) -> InterviewQuestion | None:
    """返回本场面试唯一尚未作答的题目。"""

    return next(
        (
            item
            for item in sorted(interview.questions, key=lambda row: row.sequence_no)
            if item.answer is None
        ),
        None,
    )


def create_interview(
    db: Session,
    *,
    user_id: int,
    interviewer_profile_code: str,
    difficulty: str,
    question_limit: int,
    resume_id: int | None,
    question_bank_item_id: int | None,
) -> Interview:
    """用用户选择的预置专业面试官创建会话并生成首题。"""

    # 创建流程：校验配置/简历 -> 原子扣权益 -> 建立会话 -> Agent 出首题 -> 切换状态。
    profile = get_interviewer_profile(interviewer_profile_code)
    resume_context = ""
    if resume_id is not None:
        resume_context = get_resume_for_user(db, resume_id, user_id).raw_text or ""
    bank_question = None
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

    interview: Interview | None = None
    credit_committed = False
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
        db.commit()
        credit_committed = credit_debited
        db.refresh(interview)

        if bank_question is not None:
            interview_repository.add_question(
                db,
                interview_id=interview.id,
                sequence_no=1,
                content=bank_question.content,
                competency=bank_question.competency,
                rubric="；".join(json.loads(bank_question.answer_outline)),
                difficulty=difficulty,
            )
        else:
            question = interview_workflow.generate_question(
                target_role=profile.name,
                difficulty=difficulty,
                sequence_no=1,
                resume_context=resume_context,
                previous_answers="",
                interviewer_instruction=profile.interviewer_instruction,
            )
            interview_repository.add_question(
                db,
                interview_id=interview.id,
                sequence_no=1,
                content=question.content,
                competency=question.competency,
                rubric=question.rubric,
                difficulty=difficulty,
            )
        interview.status = "in_progress"
        interview.active_started_at = datetime.now(UTC)
        db.commit()
    except Exception:
        db.rollback()
        if credit_committed:
            # 首题失败：将会话标记为 failed，并在同一补偿事务中返还次数。
            assert interview is not None
            failed_interview = db.get(Interview, interview.id)
            if failed_interview is not None:
                failed_interview.status = "failed"
            restore_interview_credit(db, user_id)
            db.commit()
        raise

    assert interview is not None
    return _ensure_interview(db, interview.id, user_id)


def submit_answer(
    db: Session, *, interview_id: int, user_id: int, question_id: int, content: str
) -> tuple[int, str, InterviewQuestion | None, str]:
    """评分当前题，并由同一专业面试官续出下一题或结束答题。"""

    # 答题流程：定位当前题 -> 按岗位评分 -> 保存回答 -> 续题或等待生成报告。
    interview = _ensure_interview(db, interview_id, user_id)
    if interview.status != "in_progress":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="当前面试不能继续答题")
    question = interview_repository.get_question(interview, question_id)
    if question is None or question != _current_question(interview):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="只能回答当前题目")

    profile = get_interviewer_profile_by_name(interview.target_role)
    audit = evaluate_answer_with_review(
        question=question.content,
        rubric=question.rubric,
        answer=content,
        interviewer_instruction=profile.interviewer_instruction,
    )
    evaluation = audit.final
    interview_repository.add_answer(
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

    interview = _ensure_interview(db, interview_id, user_id)
    next_question = None
    if question.sequence_no < interview.question_limit:
        decision = interview_workflow.decide_follow_up(
            question=question.content,
            answer=content,
            score=evaluation.score,
            feedback=evaluation.feedback,
            interviewer_instruction=profile.interviewer_instruction,
        )
        next_difficulty, adaptation = adapt_question_difficulty(
            question.difficulty, evaluation.score
        )
        generated = interview_workflow.generate_question(
            target_role=interview.target_role,
            difficulty=next_difficulty,
            sequence_no=question.sequence_no + 1,
            resume_context=interview.resume.raw_text
            if interview.resume and interview.resume.raw_text
            else "",
            previous_answers=_history(interview),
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
        db.commit()
    else:
        interview.status = "ready_to_complete"
        db.commit()
    return evaluation.score, evaluation.feedback, next_question, interview.status


def finish_interview(db: Session, *, interview_id: int, user_id: int) -> Interview:
    """汇总问答并由同一专业面试官生成最终报告。"""

    # 结束流程：汇总已答内容 -> 按岗位角色生成报告 -> 保存快照 -> completed。
    interview = _ensure_interview(db, interview_id, user_id)
    if interview.report is not None:
        return interview
    if interview.status not in {
        "in_progress",
        "ready_to_complete",
        "report_generating",
        "report_failed",
    }:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="当前面试不能生成报告")
    history = _history(interview)
    if not history:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="至少回答一道题后才能结束面试"
        )

    profile = get_interviewer_profile_by_name(interview.target_role)
    report = interview_workflow.generate_report(
        target_role=interview.target_role,
        interview_summary=history,
        interviewer_instruction=profile.interviewer_instruction,
    )
    interview_repository.add_report(
        db,
        interview_id=interview.id,
        overall_score=report.overall_score,
        summary=report.summary,
        strengths=json.dumps(report.strengths, ensure_ascii=False),
        improvement_plan=json.dumps(report.improvement_plan, ensure_ascii=False),
    )
    _stop_active_clock(interview)
    interview.status = "completed"
    interview.completed_at = datetime.now(UTC)
    db.commit()
    return _ensure_interview(db, interview_id, user_id)


def list_interviews(db: Session, *, user_id: int, limit: int, offset: int) -> list[Interview]:
    """读取当前用户的面试工作台列表，不返回其他用户数据。"""

    return interview_repository.list_for_user(db, user_id=user_id, limit=limit, offset=offset)


def list_interview_history(
    db: Session,
    *,
    user_id: int,
    limit: int,
    offset: int,
    keyword: str | None,
    interview_status: str | None,
    difficulty: str | None,
) -> tuple[list[Interview], int]:
    """筛选并分页读取当前用户的历史中心数据。"""

    return interview_repository.list_history_for_user(
        db,
        user_id=user_id,
        limit=limit,
        offset=offset,
        keyword=keyword,
        interview_status=interview_status,
        difficulty=difficulty,
    )


def get_interview(db: Session, *, interview_id: int, user_id: int) -> Interview:
    """读取当前用户的面试详情。"""

    return _ensure_interview(db, interview_id, user_id)


def delete_interview(db: Session, *, interview_id: int, user_id: int) -> None:
    """删除当前用户自己的历史记录；已消耗的面试次数不会返还。"""

    interview_repository.delete(db, _ensure_interview(db, interview_id, user_id))


def pause_interview(db: Session, *, interview_id: int, user_id: int) -> Interview:
    """暂停正在进行的会话；题目和已答内容会保留在数据库。"""

    interview = _ensure_interview(db, interview_id, user_id)
    if interview.status != "in_progress":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="当前面试不能暂停")
    _stop_active_clock(interview)
    interview.status = "paused"
    db.commit()
    return _ensure_interview(db, interview_id, user_id)


def resume_interview(db: Session, *, interview_id: int, user_id: int) -> Interview:
    """恢复已暂停的会话，使当前未答题目重新可提交。"""

    interview = _ensure_interview(db, interview_id, user_id)
    if interview.status != "paused":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="当前面试不能继续")
    interview.status = "in_progress"
    interview.active_started_at = datetime.now(UTC)
    db.commit()
    return _ensure_interview(db, interview_id, user_id)
