"""LangGraph 面试工作流节点。
功能：将出题、评分、追问、报告 Agent 包装为纯状态输入输出节点。"""

from collections.abc import Callable
from typing import Protocol

from app.agent.state import InterviewGraphState


class InterviewAgent(Protocol):
    """工作流所需的多角色门面契约，方便测试替换。"""

    def generate_question(self, **kwargs: object): ...
    def evaluate_answer(self, **kwargs: object): ...
    def decide_follow_up(self, **kwargs: object): ...
    def generate_report(self, **kwargs: object): ...


AgentProvider = Callable[[], InterviewAgent]


def generate_question_node(agent_provider: AgentProvider):
    """创建生成下一题的节点，并注入追问策略。"""

    def run(state: InterviewGraphState) -> dict[str, object]:
        return {
            "question_draft": agent_provider().generate_question(
                target_role=state["target_role"],
                difficulty=state["difficulty"],
                sequence_no=state["sequence_no"],
                resume_context=state["resume_context"],
                previous_answers=state["previous_answers"],
                interviewer_instruction=state["interviewer_instruction"],
                follow_up_instruction=state.get("follow_up_instruction", ""),
            )
        }

    return run


def evaluate_answer_node(agent_provider: AgentProvider):
    """创建对当前题回答进行结构化评分的节点。"""

    def run(state: InterviewGraphState) -> dict[str, object]:
        return {
            "answer_evaluation": agent_provider().evaluate_answer(
                question=state["question"],
                rubric=state["rubric"],
                answer=state["answer"],
                interviewer_instruction=state["interviewer_instruction"],
            )
        }

    return run


def decide_follow_up_node(agent_provider: AgentProvider):
    """创建评分后决定深挖或换题的策略节点。"""

    def run(state: InterviewGraphState) -> dict[str, object]:
        return {
            "follow_up_decision": agent_provider().decide_follow_up(
                question=state["question"],
                answer=state["answer"],
                score=state["score"],
                feedback=state["feedback"],
                interviewer_instruction=state["interviewer_instruction"],
            )
        }

    return run


def generate_report_node(agent_provider: AgentProvider):
    """创建基于完整问答记录生成最终报告的节点。"""

    def run(state: InterviewGraphState) -> dict[str, object]:
        return {
            "report_draft": agent_provider().generate_report(
                target_role=state["target_role"],
                interview_summary=state["interview_summary"],
                interviewer_instruction=state["interviewer_instruction"],
            )
        }

    return run
