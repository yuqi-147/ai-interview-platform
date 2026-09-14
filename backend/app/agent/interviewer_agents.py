"""专业面试 Agent 集合。
功能：将出题、评分、追问、报告拆为不同角色提示词，并按职责选择模型。"""

from app.agent.single_interviewer import (
    AnswerEvaluation,
    FollowUpDecision,
    QuestionDraft,
    ReportDraft,
)
from app.core.config import get_settings
from app.llm.qwen_client import chat_json

QUESTION_SYSTEM = "你是面试题设计专家，只负责设计递进的中文面试题，只输出合法 JSON。"
EVALUATION_SYSTEM = "你是候选人评估专家，只负责客观评分和可执行反馈，只输出合法 JSON。"
FOLLOW_UP_SYSTEM = "你是面试追问策略专家，只决定下一题是否深挖当前回答，只输出合法 JSON。"
QUALITY_SYSTEM = "你是面试评分质检专家，只复核异常分数是否与回答证据一致，只输出合法 JSON。"
REPORT_SYSTEM = "你是面试报告分析专家，只根据记录总结表现，只输出合法 JSON。"


def _role_model(role: str) -> str:
    """读取角色模型；追问复用评分模型以避免增加额外模型配置。"""

    settings = get_settings()
    configured = getattr(settings, f"qwen_{role}_model", "")
    return configured or settings.qwen_evaluation_model or settings.qwen_model


class InterviewAgentSuite:
    """多角色门面：每个方法由职责独立的专家提示词处理。"""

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
        data = chat_json(
            QUESTION_SYSTEM,
            f"""岗位：{target_role}；难度：{difficulty}；第 {sequence_no} 题。
岗位指引：{interviewer_instruction}
简历：{resume_context[:1800] or "未提供"}
历史：{previous_answers[:1800] or "暂无"}
追问策略：{follow_up_instruction or "切换到尚未覆盖的核心能力"}
生成不重复问题。若策略要求深挖，则围绕该回答继续追问；否则切换能力维度。
JSON：{{"content":"题目","competency":"能力","rubric":"评分要点"}}""",
            model=_role_model("question"),
            operation="generate_question",
        )
        return QuestionDraft(
            str(data["content"]).strip(),
            str(data["competency"]).strip(),
            str(data["rubric"]).strip(),
        )

    def evaluate_answer(
        self, *, question: str, rubric: str, answer: str, interviewer_instruction: str
    ) -> AnswerEvaluation:
        data = chat_json(
            EVALUATION_SYSTEM,
            f"""岗位指引：{interviewer_instruction}
题目：{question}
评分要点：{rubric}
回答：{answer}
评分 0-100，反馈含优点和改进点。
JSON：{{"score":0,"feedback":"反馈"}}""",
            model=_role_model("evaluation"),
            operation="evaluate_answer",
        )
        return AnswerEvaluation(max(0, min(100, int(data["score"]))), str(data["feedback"]).strip())

    def decide_follow_up(
        self, *, question: str, answer: str, score: int, feedback: str, interviewer_instruction: str
    ) -> FollowUpDecision:
        """根据评分选择深挖或切换，并限制指令长度避免污染后续上下文。"""

        data = chat_json(
            FOLLOW_UP_SYSTEM,
            f"""岗位指引：{interviewer_instruction}
题目：{question}
回答：{answer}
得分：{score}
反馈：{feedback}
低分、回答空泛、关键项目细节不足时应追问；回答充分时切换能力。
JSON：{{"should_follow_up":true,"instruction":"不超过80字的下一题策略"}}""",
            model=_role_model("follow_up"),
            operation="decide_follow_up",
        )
        return FollowUpDecision(
            bool(data.get("should_follow_up")),
            str(data.get("instruction", "切换到下一项核心能力")).strip()[:160],
        )

    def review_evaluation(
        self,
        *,
        question: str,
        rubric: str,
        answer: str,
        proposed_score: int,
        proposed_feedback: str,
        interviewer_instruction: str,
    ) -> AnswerEvaluation:
        """仅复核极端评分，防止明显偏离评分要点的结果进入报告。"""

        data = chat_json(
            QUALITY_SYSTEM,
            f"""岗位指引：{interviewer_instruction}
题目：{question}
评分要点：{rubric}
回答：{answer}
原评分：{proposed_score}
原反馈：{proposed_feedback}
请独立核验，必要时修正分数与反馈。
JSON：{{"score":0,"feedback":"复核后的反馈"}}""",
            model=_role_model("review"),
            operation="review_evaluation",
        )
        return AnswerEvaluation(max(0, min(100, int(data["score"]))), str(data["feedback"]).strip())

    def generate_report(
        self, *, target_role: str, interview_summary: str, interviewer_instruction: str
    ) -> ReportDraft:
        data = chat_json(
            REPORT_SYSTEM,
            f"""岗位：{target_role}
岗位指引：{interviewer_instruction}
记录：{interview_summary[:6000]}
JSON：{{"overall_score":0,"summary":"总结","strengths":["优势"],"improvement_plan":["建议"]}}""",
            model=_role_model("report"),
            operation="generate_report",
        )
        return ReportDraft(
            max(0, min(100, int(data["overall_score"]))),
            str(data["summary"]).strip(),
            [str(item).strip() for item in data["strengths"]],
            [str(item).strip() for item in data["improvement_plan"]],
        )
