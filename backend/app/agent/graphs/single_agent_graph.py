"""单 Agent LangGraph 工作流。
功能：编译出题、评分、报告三个最小 StateGraph,作为现有业务服务的图编排入口,
并允许未来把节点无缝替换为多 Agent 协作节点。"""

from collections.abc import Callable

from langgraph.graph import END, START, StateGraph

from app.agent.nodes.interview_nodes import (
    decide_follow_up_node,
    evaluate_answer_node,
    generate_question_node,
    generate_report_node,
)
from app.agent.single_interviewer import (
    AnswerEvaluation,
    FollowUpDecision,
    QuestionDraft,
    ReportDraft,
    SingleInterviewerAgent,
)
from app.agent.state import InterviewGraphState


class SingleAgentInterviewWorkflow:
    """将单 Agent 能力编译为可执行、可测试的 LangGraph 子图。"""

    def __init__(self, agent_provider: Callable[[], SingleInterviewerAgent]) -> None:
        self._question_graph = self._compile(
            "generate_question", generate_question_node(agent_provider)
        )
        self._evaluation_graph = self._compile(
            "evaluate_answer", evaluate_answer_node(agent_provider)
        )
        self._follow_up_graph = self._compile(
            "decide_follow_up", decide_follow_up_node(agent_provider)
        )
        self._report_graph = self._compile("generate_report", generate_report_node(agent_provider))

    @staticmethod
    def _compile(node_name: str, node: Callable[[InterviewGraphState], dict[str, object]]):
        """构建 START -> 单节点 -> END 的最小可组合子图。"""

        builder = StateGraph(InterviewGraphState)
        builder.add_node(node_name, node)
        builder.add_edge(START, node_name)
        builder.add_edge(node_name, END)
        return builder.compile()

    def generate_question(
        self,
        *,
        target_role: str,
        difficulty: str,
        sequence_no: int,
        resume_context: str,
        previous_answers: str,
        interviewer_instruction: str,
        follow_up_instruction: str = "",
    ) -> QuestionDraft:
        """执行出题图并取回结构化题目草稿。"""

        state = self._question_graph.invoke(
            {
                "target_role": target_role,
                "difficulty": difficulty,
                "sequence_no": sequence_no,
                "resume_context": resume_context,
                "previous_answers": previous_answers,
                "interviewer_instruction": interviewer_instruction,
                "follow_up_instruction": follow_up_instruction,
            }
        )
        return state["question_draft"]

    def evaluate_answer(
        self, *, question: str, rubric: str, answer: str, interviewer_instruction: str
    ) -> AnswerEvaluation:
        """执行评分图并取回单题评分。"""

        state = self._evaluation_graph.invoke(
            {
                "target_role": "",
                "difficulty": "",
                "sequence_no": 0,
                "resume_context": "",
                "previous_answers": "",
                "interviewer_instruction": interviewer_instruction,
                "question": question,
                "rubric": rubric,
                "answer": answer,
            }
        )
        return state["answer_evaluation"]

    def generate_report(
        self, *, target_role: str, interview_summary: str, interviewer_instruction: str
    ) -> ReportDraft:
        """执行报告图并取回结构化报告草稿。"""

        state = self._report_graph.invoke(
            {
                "target_role": target_role,
                "difficulty": "",
                "sequence_no": 0,
                "resume_context": "",
                "previous_answers": "",
                "interviewer_instruction": interviewer_instruction,
                "interview_summary": interview_summary,
            }
        )
        return state["report_draft"]

    def decide_follow_up(
        self, *, question: str, answer: str, score: int, feedback: str, interviewer_instruction: str
    ) -> FollowUpDecision:
        """执行追问策略图并取回下一题策略。"""

        state = self._follow_up_graph.invoke(
            {
                "target_role": "",
                "difficulty": "",
                "sequence_no": 0,
                "resume_context": "",
                "previous_answers": "",
                "interviewer_instruction": interviewer_instruction,
                "question": question,
                "answer": answer,
                "score": score,
                "feedback": feedback,
            }
        )
        return state["follow_up_decision"]
