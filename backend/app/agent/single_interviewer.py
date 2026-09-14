"""单 Agent 面试官。
功能：以同一专业面试官完成出题、单题评分与最终报告，
为后续拆分为 LangGraph 多 Agent 节点建立稳定契约。"""

from dataclasses import dataclass

from app.llm.qwen_client import chat_json

SYSTEM_PROMPT = """你是面试罗盘的专业中文面试官。保持客观、具体、尊重候选人。
你只能输出合法 JSON 对象，不要使用 Markdown 代码块，不要编造候选人未提供的经历。"""


@dataclass(frozen=True)
class QuestionDraft:
    content: str
    competency: str
    rubric: str


@dataclass(frozen=True)
class AnswerEvaluation:
    score: int
    feedback: str


@dataclass(frozen=True)
class FollowUpDecision:
    """评分后的下一题策略：深挖当前主题或切换能力维度。"""

    should_follow_up: bool
    instruction: str


@dataclass(frozen=True)
class ReportDraft:
    overall_score: int
    summary: str
    strengths: list[str]
    improvement_plan: list[str]


class SingleInterviewerAgent:
    """首版单 Agent：接口未来可由 LangGraph 图中的多个节点复用。"""

    def generate_question(
        self,
        *,
        target_role: str,
        difficulty: str,
        sequence_no: int,
        resume_context: str,
        previous_answers: str,
        interviewer_instruction: str,
    ) -> QuestionDraft:
        prompt = f"""为 {target_role} 候选人生成第 {sequence_no} 道 {difficulty} 难度面试题。
岗位面试官指引：{interviewer_instruction}
简历摘要：{resume_context[:1800] or "未提供简历"}
历史问答摘要：{previous_answers[:1800] or "暂无"}
题目应与岗位相关，避免重复，适合一次真实中文面试。
仅输出 JSON：{{"content": "题目", "competency": "考察能力", "rubric": "评分要点"}}"""
        data = chat_json(SYSTEM_PROMPT, prompt, operation="generate_question")
        return QuestionDraft(
            content=str(data["content"]).strip(),
            competency=str(data["competency"]).strip(),
            rubric=str(data["rubric"]).strip(),
        )

    def evaluate_answer(
        self, *, question: str, rubric: str, answer: str, interviewer_instruction: str
    ) -> AnswerEvaluation:
        prompt = f"""请评价候选人对面试题的回答。
岗位面试官指引：{interviewer_instruction}
题目：{question}
评分要点：{rubric}
候选人回答：{answer}
评分范围 0-100。反馈必须指出优点与一个可执行改进点。
仅输出 JSON：{{"score": 0, "feedback": "具体反馈"}}"""
        data = chat_json(SYSTEM_PROMPT, prompt, operation="evaluate_answer")
        score = max(0, min(100, int(data["score"])))
        return AnswerEvaluation(score=score, feedback=str(data["feedback"]).strip())

    def decide_follow_up(
        self, *, question: str, answer: str, score: int, feedback: str, interviewer_instruction: str
    ) -> FollowUpDecision:
        """首版兼容实现：由同一模型决定是否围绕当前回答继续追问。"""

        prompt = (
            f"根据本题表现决定下一题策略。\n岗位指引：{interviewer_instruction}\n"
            f"题目：{question}\n回答：{answer}\n得分：{score}\n评分反馈：{feedback}\n"
            "低分、回答含糊或项目细节不足时应追问；回答充分时切换能力维度。\n"
            '仅输出 JSON：{"should_follow_up": true, "instruction": "不超过80字的下一题指引"}'
        )
        data = chat_json(SYSTEM_PROMPT, prompt, operation="decide_follow_up")
        return FollowUpDecision(
            bool(data.get("should_follow_up")),
            str(data.get("instruction", "切换到下一项核心能力")).strip()[:160],
        )

    def generate_report(
        self, *, target_role: str, interview_summary: str, interviewer_instruction: str
    ) -> ReportDraft:
        prompt = f"""为 {target_role} 候选人的模拟面试生成报告。
岗位面试官指引：{interviewer_instruction}
面试记录：{interview_summary[:6000]}
综合评分范围 0-100，结论必须来自提供的记录。
仅输出 JSON：
{{"overall_score": 0, "summary": "总结", "strengths": ["优势"],
  "improvement_plan": ["建议"]}}"""
        data = chat_json(SYSTEM_PROMPT, prompt, operation="generate_report")
        return ReportDraft(
            overall_score=max(0, min(100, int(data["overall_score"]))),
            summary=str(data["summary"]).strip(),
            strengths=[str(item).strip() for item in data["strengths"]],
            improvement_plan=[str(item).strip() for item in data["improvement_plan"]],
        )
