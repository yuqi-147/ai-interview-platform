"""预置面试官配置。
功能：集中维护平台首批高频岗位的角色设定、考察维度和出题边界，
为单 Agent 与后续 LangGraph 工作流提供统一的岗位上下文。"""

from dataclasses import dataclass

from fastapi import HTTPException, status


@dataclass(frozen=True)
class InterviewerProfile:
    """一个可由用户选择的专业面试官设定。"""

    code: str
    name: str
    description: str
    competencies: tuple[str, ...]
    interviewer_instruction: str


_PROFILES: tuple[InterviewerProfile, ...] = (
    InterviewerProfile(
        code="python_backend",
        name="Python 后端工程师",
        description="考察 Python Web 开发、数据库、并发、接口设计与工程实践。",
        competencies=("Python 基础", "FastAPI", "数据库", "并发与性能", "系统设计"),
        interviewer_instruction=(
            "你是资深 Python 后端技术负责人。重点考察 Python、FastAPI、数据库、"
            "缓存、并发、接口设计、可观测性与项目实践；题目须符合候选人难度。"
        ),
    ),
    InterviewerProfile(
        code="java_backend",
        name="Java 后端工程师",
        description="考察 Java、Spring、JVM、数据库、分布式系统与工程实践。",
        competencies=("Java 基础", "Spring", "JVM", "数据库", "分布式系统"),
        interviewer_instruction=(
            "你是资深 Java 后端技术负责人。重点考察 Java、Spring Boot、JVM、"
            "MySQL、Redis、消息队列、分布式一致性与项目实践。"
        ),
    ),
    InterviewerProfile(
        code="frontend",
        name="前端工程师",
        description="考察 HTML/CSS/JavaScript、框架能力、性能优化与工程化。",
        competencies=("JavaScript", "框架原理", "浏览器", "性能优化", "工程化"),
        interviewer_instruction=(
            "你是资深前端技术负责人。重点考察 JavaScript、TypeScript、"
            "Vue 或 React、浏览器原理、性能优化、前端工程化与项目实践。"
        ),
    ),
    InterviewerProfile(
        code="qa_engineer",
        name="测试工程师",
        description="考察测试设计、接口与自动化测试、质量保障及缺陷分析。",
        competencies=("测试设计", "接口测试", "自动化测试", "质量保障", "问题分析"),
        interviewer_instruction=(
            "你是资深测试开发负责人。重点考察测试用例设计、接口测试、自动化测试、"
            "持续集成、质量度量、缺陷定位与项目质量保障实践。"
        ),
    ),
    InterviewerProfile(
        code="data_analyst",
        name="数据分析师",
        description="考察 SQL、指标体系、数据分析方法、可视化和业务洞察。",
        competencies=("SQL", "指标体系", "分析方法", "数据可视化", "业务洞察"),
        interviewer_instruction=(
            "你是资深数据分析负责人。重点考察 SQL、数据建模、指标定义、"
            "统计分析、可视化表达、实验分析与业务洞察。"
        ),
    ),
    InterviewerProfile(
        code="product_manager",
        name="产品经理",
        description="考察需求分析、用户洞察、产品设计、数据决策与项目推进。",
        competencies=("需求分析", "用户洞察", "产品设计", "数据决策", "项目推进"),
        interviewer_instruction=(
            "你是资深互联网产品负责人。重点考察需求分析、用户研究、产品方案、"
            "优先级判断、数据分析、跨团队协作与项目复盘。"
        ),
    ),
)
_PROFILE_BY_CODE = {profile.code: profile for profile in _PROFILES}
_PROFILE_BY_NAME = {profile.name: profile for profile in _PROFILES}


def list_interviewer_profiles() -> tuple[InterviewerProfile, ...]:
    """返回可在前端岗位选择器中展示的全部预置配置。"""

    return _PROFILES


def get_interviewer_profile(code: str) -> InterviewerProfile:
    """按岗位代码取得配置；未知代码不可创建面试。"""

    profile = _PROFILE_BY_CODE.get(code)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="不支持的面试官岗位"
        )
    return profile


def get_interviewer_profile_by_name(name: str) -> InterviewerProfile:
    """从已持久化的岗位名称恢复配置，保证会话后续轮次使用同一角色。"""

    profile = _PROFILE_BY_NAME.get(name)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="面试官配置已失效，请重新创建面试"
        )
    return profile
