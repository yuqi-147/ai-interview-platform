"""LangGraph 面试工作流共享状态。
功能：定义出题、评分、追问、报告节点之间传递的上下文和结构化 Agent 输出。"""

from typing import NotRequired, TypedDict

from app.agent.single_interviewer import (
    AnswerEvaluation,
    FollowUpDecision,
    QuestionDraft,
    ReportDraft,
)


class InterviewGraphState(TypedDict):
    """单次图执行的最小状态；不同图只使用其中相关字段。"""

    target_role: str
    difficulty: str
    sequence_no: int
    resume_context: str
    previous_answers: str
    interviewer_instruction: str
    question: NotRequired[str]
    rubric: NotRequired[str]
    answer: NotRequired[str]
    score: NotRequired[int]
    feedback: NotRequired[str]
    follow_up_instruction: NotRequired[str]
    interview_summary: NotRequired[str]
    question_draft: NotRequired[QuestionDraft]
    answer_evaluation: NotRequired[AnswerEvaluation]
    follow_up_decision: NotRequired[FollowUpDecision]
    report_draft: NotRequired[ReportDraft]
