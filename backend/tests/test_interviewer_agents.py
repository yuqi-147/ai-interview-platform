"""专业面试 Agent 的职责分离与模型路由测试。"""

from types import SimpleNamespace

from app.agent import interviewer_agents


def test_agent_suite_uses_role_specific_prompts_and_models(monkeypatch):
    """出题、评分、报告分别携带对应提示词与模型配置。"""
    calls = []
    replies = iter(
        [
            {
                "content": "请介绍 FastAPI 依赖注入。",
                "competency": "框架基础",
                "rubric": "说明原理",
            },
            {"score": 91, "feedback": "回答完整，建议补充生命周期。"},
            {
                "overall_score": 88,
                "summary": "基础扎实。",
                "strengths": ["表达清晰"],
                "improvement_plan": ["补充案例"],
            },
        ]
    )

    def fake_chat(system_prompt, _user_prompt, *, model, operation):
        calls.append((system_prompt, model, operation))
        return next(replies)

    monkeypatch.setattr(interviewer_agents, "chat_json", fake_chat)
    monkeypatch.setattr(
        interviewer_agents,
        "get_settings",
        lambda: SimpleNamespace(
            qwen_model="fallback",
            qwen_question_model="question-model",
            qwen_evaluation_model="evaluation-model",
            qwen_report_model="report-model",
        ),
    )
    suite = interviewer_agents.InterviewAgentSuite()
    question = suite.generate_question(
        target_role="Python 后端",
        difficulty="中级",
        sequence_no=1,
        resume_context="",
        previous_answers="",
        interviewer_instruction="考察工程实践",
    )
    evaluation = suite.evaluate_answer(
        question=question.content,
        rubric=question.rubric,
        answer="依赖注入用于解耦。",
        interviewer_instruction="考察工程实践",
    )
    report = suite.generate_report(
        target_role="Python 后端", interview_summary="Q&A", interviewer_instruction="考察工程实践"
    )

    assert question.competency == "框架基础"
    assert evaluation.score == 91
    assert report.overall_score == 88
    assert calls == [
        (interviewer_agents.QUESTION_SYSTEM, "question-model", "generate_question"),
        (interviewer_agents.EVALUATION_SYSTEM, "evaluation-model", "evaluate_answer"),
        (interviewer_agents.REPORT_SYSTEM, "report-model", "generate_report"),
    ]
