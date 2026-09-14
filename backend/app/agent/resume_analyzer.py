"""简历分析 Agent。
功能：将已提取的简历文本转为结构化能力画像、优化建议和平台岗位推荐。"""

from typing import Any

from app.agent.interviewer_profiles import list_interviewer_profiles
from app.core.config import get_settings
from app.llm.qwen_client import chat_json
from app.schemas.resume import ResumeAnalysis

SYSTEM_PROMPT = "你是专业招聘顾问，只基于候选人简历生成客观的中文分析，只输出合法 JSON。"
RESUME_CONTEXT_LIMIT = 2000


def _items(value: Any, limit: int) -> list[str]:
    """将模型列表输出规范为前端安全可展示的短文本列表。"""

    if not isinstance(value, list):
        return []
    return [str(item).strip()[:300] for item in value if str(item).strip()][:limit]


def analyze_resume_text(raw_text: str) -> ResumeAnalysis:
    """调用报告模型生成简历画像；仅发送有长度上限的已解析文本。"""

    settings = get_settings()
    profile_codes = [profile.code for profile in list_interviewer_profiles()]
    data = chat_json(
        SYSTEM_PROMPT,
        (
            f"简历文本：\n{raw_text[:RESUME_CONTEXT_LIMIT]}\n\n"
            "识别真实出现的技能与项目经历，不要虚构。给出可执行的简历改进建议。"
            f"岗位推荐只能从以下代码选择，最多 3 个：{profile_codes}。\n"
            'JSON：{"candidate_summary":"不超过300字画像","skills":["技能"],'
            '"project_highlights":["项目亮点"],"improvement_suggestions":["改进建议"],'
            '"recommended_profile_codes":["岗位代码"]}'
        ),
        model=settings.qwen_report_model or settings.qwen_model,
        max_tokens=600,
        operation="resume_analysis",
    )
    recommended = [
        item for item in _items(data.get("recommended_profile_codes"), 3) if item in profile_codes
    ]
    return ResumeAnalysis(
        candidate_summary=str(data.get("candidate_summary", "暂未生成简历画像")).strip()[:1000],
        skills=_items(data.get("skills"), 20),
        project_highlights=_items(data.get("project_highlights"), 6),
        improvement_suggestions=_items(data.get("improvement_suggestions"), 6),
        recommended_profile_codes=recommended,
    )
