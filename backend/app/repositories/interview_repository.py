"""面试仓储。
功能：封装会话、题目、回答和报告的数据访问与写入。"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.interview import Interview, InterviewAnswer, InterviewQuestion, InterviewReport


def create_interview(
    db: Session,
    *,
    user_id: int,
    resume_id: int | None,
    question_bank_item_id: int | None,
    target_role: str,
    difficulty: str,
    question_limit: int,
) -> Interview:
    interview = Interview(
        user_id=user_id,
        resume_id=resume_id,
        question_bank_item_id=question_bank_item_id,
        target_role=target_role,
        difficulty=difficulty,
        question_limit=question_limit,
    )
    db.add(interview)
    return interview


def get_for_user(db: Session, interview_id: int, user_id: int) -> Interview | None:
    return db.scalar(
        select(Interview)
        .where(Interview.id == interview_id, Interview.user_id == user_id)
        .options(
            selectinload(Interview.questions).selectinload(InterviewQuestion.answer),
            selectinload(Interview.report),
        )
    )


def list_for_user(db: Session, *, user_id: int, limit: int, offset: int) -> list[Interview]:
    """按创建时间倒序返回用户自己的面试工作台列表。"""

    statement = (
        select(Interview)
        .where(Interview.user_id == user_id)
        .order_by(Interview.created_at.desc(), Interview.id.desc())
        .offset(offset)
        .limit(limit)
        .options(
            selectinload(Interview.questions).selectinload(InterviewQuestion.answer),
            selectinload(Interview.report),
        )
    )
    return list(db.scalars(statement))


def list_history_for_user(
    db: Session,
    *,
    user_id: int,
    limit: int,
    offset: int,
    keyword: str | None,
    interview_status: str | None,
    difficulty: str | None,
) -> tuple[list[Interview], int]:
    """按筛选条件分页读取个人历史，并返回符合条件的总数。"""

    conditions = [Interview.user_id == user_id]
    if keyword:
        conditions.append(Interview.target_role.ilike(f"%{keyword}%"))
    if interview_status:
        conditions.append(Interview.status == interview_status)
    if difficulty:
        conditions.append(Interview.difficulty == difficulty)

    total = db.scalar(select(func.count(Interview.id)).where(*conditions)) or 0
    statement = (
        select(Interview)
        .where(*conditions)
        .order_by(Interview.created_at.desc(), Interview.id.desc())
        .offset(offset)
        .limit(limit)
        .options(
            selectinload(Interview.questions).selectinload(InterviewQuestion.answer),
            selectinload(Interview.report),
            selectinload(Interview.resume),
        )
    )
    return list(db.scalars(statement)), total


def list_completed_for_growth(
    db: Session, *, user_id: int, limit: int = 50
) -> list[Interview]:
    """读取用户最近完成且已有报告的面试，供成长趋势聚合。"""

    statement = (
        select(Interview)
        .join(InterviewReport, InterviewReport.interview_id == Interview.id)
        .where(Interview.user_id == user_id, Interview.status == "completed")
        .order_by(Interview.completed_at.desc(), Interview.id.desc())
        .limit(limit)
        .options(
            selectinload(Interview.questions).selectinload(InterviewQuestion.answer),
            selectinload(Interview.report),
        )
    )
    return list(db.scalars(statement))


def delete(db: Session, interview: Interview) -> None:
    """删除面试聚合；题目、回答和报告由 ORM 级联删除。"""

    db.delete(interview)
    db.commit()


def add_question(
    db: Session,
    *,
    interview_id: int,
    sequence_no: int,
    content: str,
    competency: str,
    rubric: str,
    difficulty: str = "middle",
    source_question_id: int | None = None,
) -> InterviewQuestion:
    question = InterviewQuestion(
        interview_id=interview_id,
        sequence_no=sequence_no,
        difficulty=difficulty,
        source_question_id=source_question_id,
        content=content,
        competency=competency,
        rubric=rubric,
    )
    db.add(question)
    return question


def get_question(interview: Interview, question_id: int) -> InterviewQuestion | None:
    return next((item for item in interview.questions if item.id == question_id), None)


def add_answer(
    db: Session,
    *,
    question_id: int,
    content: str,
    score: int,
    feedback: str,
    initial_score: int | None = None,
    initial_feedback: str | None = None,
    review_status: str = "not_required",
    review_score: int | None = None,
    review_feedback: str | None = None,
    review_reason: str | None = None,
) -> InterviewAnswer:
    answer = InterviewAnswer(
        question_id=question_id,
        content=content,
        score=score,
        feedback=feedback,
        initial_score=initial_score,
        initial_feedback=initial_feedback,
        review_status=review_status,
        review_score=review_score,
        review_feedback=review_feedback,
        review_reason=review_reason,
    )
    db.add(answer)
    return answer


def add_report(
    db: Session,
    *,
    interview_id: int,
    overall_score: int,
    summary: str,
    strengths: str,
    improvement_plan: str,
) -> InterviewReport:
    report = InterviewReport(
        interview_id=interview_id,
        overall_score=overall_score,
        summary=summary,
        strengths=strengths,
        improvement_plan=improvement_plan,
    )
    db.add(report)
    return report
