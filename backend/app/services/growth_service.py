"""面试成长分析服务。
功能：聚合历史报告和单题能力评分，生成趋势、薄弱项、练习建议及报告对比快照。
"""

import json
from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.interviewer_profiles import (
    get_interviewer_profile_by_name,
    list_interviewer_profiles,
)
from app.models.interview import Interview
from app.models.question_bank import QuestionBankItem
from app.repositories import interview_repository
from app.schemas.interview import (
    CompetencyScore,
    GrowthCenterResponse,
    GrowthCompetencyPoint,
    GrowthCompetencyTrend,
    GrowthOverview,
    GrowthRecommendation,
    GrowthReportSnapshot,
    GrowthScorePoint,
    GrowthWeakness,
)


def _completed_at(interview: Interview) -> datetime:
    return interview.completed_at or interview.report.created_at  # type: ignore[union-attr]


def _competency_scores(interview: Interview) -> dict[str, int]:
    grouped: dict[str, list[int]] = defaultdict(list)
    for question in interview.questions:
        if question.answer is not None:
            grouped[question.competency].append(question.answer.score)
    return {name: round(sum(scores) / len(scores)) for name, scores in grouped.items()}


def _suggestion(score: int) -> str:
    if score < 60:
        return "优先补齐核心概念，并用一道基础题验证理解。"
    if score < 75:
        return "结合真实项目复盘决策过程，补充数据、取舍和结果。"
    return "继续练习复杂场景，把答案提升到系统设计和权衡层面。"


def _recommendation(
    db: Session,
    trends: list[GrowthCompetencyTrend],
    role_counts: dict[str, Counter[str]],
) -> GrowthRecommendation:
    if not trends:
        profile = list_interviewer_profiles()[0]
        return GrowthRecommendation(
            interviewer_profile_code=profile.code,
            target_role=profile.name,
            competency=profile.competencies[0],
            question_type="fundamentals",
            difficulty="middle",
            reason="完成第一场面试后，成长中心会根据真实评分生成个性化建议。",
        )

    weakest = min(trends, key=lambda item: (item.average_score, -item.sample_count))
    target_role = role_counts[weakest.competency].most_common(1)[0][0]
    profile = get_interviewer_profile_by_name(target_role)
    bank_item = db.scalar(
        select(QuestionBankItem)
        .where(
            QuestionBankItem.interviewer_profile_code == profile.code,
            QuestionBankItem.competency == weakest.competency,
            QuestionBankItem.is_active.is_(True),
        )
        .order_by(QuestionBankItem.id)
    )
    if bank_item is not None:
        question_type = bank_item.question_type
        difficulty = bank_item.difficulty
    elif weakest.average_score < 60:
        question_type = "fundamentals"
        difficulty = "junior"
    elif weakest.average_score < 75:
        question_type = "project"
        difficulty = "middle"
    else:
        question_type = "scenario"
        difficulty = "senior"
    return GrowthRecommendation(
        interviewer_profile_code=profile.code,
        target_role=target_role,
        competency=weakest.competency,
        question_type=question_type,
        difficulty=difficulty,
        reason=(
            f"{weakest.competency} 当前平均 {weakest.average_score} 分，"
            f"在 {weakest.sample_count} 次能力评分中是优先提升方向。"
        ),
    )


def build_growth_center(db: Session, *, user_id: int, limit: int = 50) -> GrowthCenterResponse:
    """基于最近完成的面试构建个人成长视图，不额外调用大模型。"""

    interviews = list(reversed(interview_repository.list_completed_for_growth(
        db, user_id=user_id, limit=limit
    )))
    scores = [interview.report.overall_score for interview in interviews if interview.report]
    score_trend = [
        GrowthScorePoint(
            interview_id=interview.id,
            target_role=interview.target_role,
            difficulty=interview.difficulty,
            score=interview.report.overall_score,  # type: ignore[union-attr]
            completed_at=_completed_at(interview),
        )
        for interview in interviews
    ]

    competency_points: dict[str, list[GrowthCompetencyPoint]] = defaultdict(list)
    role_counts: dict[str, Counter[str]] = defaultdict(Counter)
    snapshots: list[GrowthReportSnapshot] = []
    for interview in interviews:
        if interview.report is None:
            continue
        per_interview = _competency_scores(interview)
        for competency, score in per_interview.items():
            competency_points[competency].append(GrowthCompetencyPoint(
                interview_id=interview.id,
                score=score,
                completed_at=_completed_at(interview),
            ))
            role_counts[competency][interview.target_role] += 1
        snapshots.append(GrowthReportSnapshot(
            interview_id=interview.id,
            target_role=interview.target_role,
            difficulty=interview.difficulty,
            overall_score=interview.report.overall_score,
            summary=interview.report.summary,
            strengths=json.loads(interview.report.strengths),
            improvement_plan=json.loads(interview.report.improvement_plan),
            competency_scores=[
                CompetencyScore(competency=name, score=score)
                for name, score in per_interview.items()
            ],
            completed_at=_completed_at(interview),
        ))

    trends = []
    for competency, points in competency_points.items():
        values = [point.score for point in points]
        trends.append(GrowthCompetencyTrend(
            competency=competency,
            average_score=round(sum(values) / len(values)),
            latest_score=values[-1],
            previous_score=values[-2] if len(values) > 1 else None,
            change=values[-1] - values[-2] if len(values) > 1 else None,
            sample_count=len(values),
            points=points,
        ))
    trends.sort(key=lambda item: (item.average_score, -item.sample_count, item.competency))

    weaknesses = [
        GrowthWeakness(
            competency=item.competency,
            average_score=item.average_score,
            latest_score=item.latest_score,
            occurrences=item.sample_count,
            target_role=role_counts[item.competency].most_common(1)[0][0],
            suggestion=_suggestion(item.average_score),
        )
        for item in trends[:5]
    ]

    return GrowthCenterResponse(
        overview=GrowthOverview(
            completed_interviews=len(scores),
            average_score=round(sum(scores) / len(scores)) if scores else None,
            best_score=max(scores) if scores else None,
            latest_score=scores[-1] if scores else None,
            score_change=scores[-1] - scores[-2] if len(scores) > 1 else None,
        ),
        score_trend=score_trend,
        competency_trends=trends,
        weaknesses=weaknesses,
        recommendation=_recommendation(db, trends, role_counts),
        reports=list(reversed(snapshots[-12:])),
    )
