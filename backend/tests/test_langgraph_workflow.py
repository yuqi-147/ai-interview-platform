"""LangGraph 单 Agent 工作流测试。
功能：验证出题、评分、报告三个图节点都会调用可替换的面试官，并返回结构化结果。"""

from app.agent.graphs.single_agent_graph import SingleAgentInterviewWorkflow
from app.agent.single_interviewer import AnswerEvaluation, QuestionDraft, ReportDraft


class FakeGraphAgent:
    """不访问模型网络的确定性 Agent，用于验证图编排。"""

    def generate_question(self, **_: object) -> QuestionDraft:
        return QuestionDraft(
            content="请介绍 FastAPI 依赖注入。", competency="FastAPI", rubric="说明 Depends。"
        )

    def evaluate_answer(self, **_: object) -> AnswerEvaluation:
        return AnswerEvaluation(score=88, feedback="回答清晰。")

    def decide_follow_up(self, **_: object):
        from app.agent.single_interviewer import FollowUpDecision

        return FollowUpDecision(should_follow_up=True, instruction="继续追问依赖注入的测试覆盖细节")

    def generate_report(self, **_: object) -> ReportDraft:
        return ReportDraft(
            overall_score=86,
            summary="具备良好后端基础。",
            strengths=["表达清晰"],
            improvement_plan=["补充工程实践"],
        )


def test_single_agent_workflow_runs_all_three_graphs() -> None:
    """三个独立子图均应保留单 Agent 既有的结构化输出契约。"""

    workflow = SingleAgentInterviewWorkflow(lambda: FakeGraphAgent())
    question = workflow.generate_question(
        target_role="Python 后端工程师",
        difficulty="middle",
        sequence_no=1,
        resume_context="",
        previous_answers="",
        interviewer_instruction="考察 FastAPI。",
    )
    evaluation = workflow.evaluate_answer(
        question=question.content,
        rubric=question.rubric,
        answer="使用 Depends 声明依赖。",
        interviewer_instruction="考察 FastAPI。",
    )
    report = workflow.generate_report(
        target_role="Python 后端工程师",
        interview_summary="第1题：FastAPI 依赖注入。",
        interviewer_instruction="考察 FastAPI。",
    )

    assert question.competency == "FastAPI"
    assert evaluation.score == 88
    assert report.overall_score == 86
