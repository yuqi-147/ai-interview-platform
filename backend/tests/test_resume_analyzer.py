"""简历分析 Agent 测试。
功能：验证模型输出会被规范为平台可展示的简历画像与岗位推荐。"""

from types import SimpleNamespace

from app.agent import resume_analyzer


def test_resume_analyzer_filters_unknown_profile_codes(monkeypatch) -> None:
    """模型只能向前端返回平台已支持的岗位代码。"""

    monkeypatch.setattr(
        resume_analyzer,
        "get_settings",
        lambda: SimpleNamespace(qwen_model="fallback", qwen_report_model="report-model"),
    )
    received: dict[str, object] = {}

    def fake_chat_json(*args: object, **kwargs: object) -> dict[str, object]:
        received.update(kwargs)
        return {
            "candidate_summary": "两年 Python 后端经验。",
            "skills": ["Python", "FastAPI"],
            "project_highlights": ["搭建接口服务"],
            "improvement_suggestions": ["补充量化结果"],
            "recommended_profile_codes": ["python_backend", "unknown_role"],
        }

    monkeypatch.setattr(resume_analyzer, "chat_json", fake_chat_json)

    analysis = resume_analyzer.analyze_resume_text("Python FastAPI 项目经验")

    assert analysis.skills == ["Python", "FastAPI"]
    assert analysis.recommended_profile_codes == ["python_backend"]
    assert received["max_tokens"] == 600
