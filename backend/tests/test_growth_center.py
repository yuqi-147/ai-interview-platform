"""面试成长中心测试。
功能：验证多场报告的分数趋势、能力变化、薄弱项、练习建议和报告对比数据。
"""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.main import app
from app.models.interview import Interview, InterviewAnswer, InterviewQuestion, InterviewReport


def _add_completed_interview(
    *, user_id: int, completed_at: datetime, overall_score: int, fastapi_score: int, db_score: int
) -> int:
    with SessionLocal() as db:
        interview = Interview(
            user_id=user_id,
            target_role="Python 后端工程师",
            difficulty="middle",
            question_limit=2,
            status="completed",
            active_seconds=600,
            completed_at=completed_at,
        )
        db.add(interview)
        db.flush()
        first = InterviewQuestion(
            interview_id=interview.id,
            sequence_no=1,
            content="请解释 FastAPI 依赖注入。",
            competency="FastAPI",
            rubric="说明 Depends。",
        )
        second = InterviewQuestion(
            interview_id=interview.id,
            sequence_no=2,
            content="如何定位慢 SQL？",
            competency="数据库",
            rubric="说明执行计划。",
        )
        db.add_all([first, second])
        db.flush()
        db.add_all([
            InterviewAnswer(
                question_id=first.id,
                content="使用 Depends。",
                score=fastapi_score,
                feedback="继续补充生命周期。",
            ),
            InterviewAnswer(
                question_id=second.id,
                content="查看执行计划。",
                score=db_score,
                feedback="需要补充索引取舍。",
            ),
            InterviewReport(
                interview_id=interview.id,
                overall_score=overall_score,
                summary=f"本场综合得分 {overall_score}。",
                strengths=json.dumps(["表达清晰"], ensure_ascii=False),
                improvement_plan=json.dumps(["加强数据库实践"], ensure_ascii=False),
            ),
        ])
        db.commit()
        return interview.id


def test_growth_center_aggregates_completed_interviews() -> None:
    email = f"growth-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "成长用户"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]
        now = datetime.now(UTC).replace(tzinfo=None)
        first_id = _add_completed_interview(
            user_id=user_id,
            completed_at=now - timedelta(days=7),
            overall_score=62,
            fastapi_score=50,
            db_score=48,
        )
        second_id = _add_completed_interview(
            user_id=user_id,
            completed_at=now,
            overall_score=74,
            fastapi_score=70,
            db_score=52,
        )

        response = client.get("/api/v1/interviews/growth", headers=headers)
        assert response.status_code == 200
        growth = response.json()
        assert growth["overview"] == {
            "completed_interviews": 2,
            "average_score": 68,
            "best_score": 74,
            "latest_score": 74,
            "score_change": 12,
        }
        assert [point["interview_id"] for point in growth["score_trend"]] == [
            first_id,
            second_id,
        ]
        database = next(
            item for item in growth["competency_trends"] if item["competency"] == "数据库"
        )
        assert database["average_score"] == 50
        assert database["change"] == 4
        assert growth["weaknesses"][0]["competency"] == "数据库"
        assert growth["recommendation"]["interviewer_profile_code"] == "python_backend"
        assert growth["recommendation"]["question_type"] == "project"
        assert growth["recommendation"]["difficulty"] == "middle"
        assert [item["interview_id"] for item in growth["reports"]] == [second_id, first_id]


def test_growth_center_requires_authentication() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/interviews/growth").status_code == 401
