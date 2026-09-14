"""评分复核、难度自适应与错题专项重练测试。"""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.agent.single_interviewer import (
    AnswerEvaluation,
    FollowUpDecision,
    QuestionDraft,
    ReportDraft,
)
from app.db.session import SessionLocal
from app.main import app
from app.models.interview import InterviewQuestion
from app.services import interview_service


class AdaptiveReviewAgent:
    def __init__(self) -> None:
        self.score = 25
        self.generated_difficulties: list[str] = []

    def generate_question(self, **kwargs: object) -> QuestionDraft:
        difficulty = str(kwargs["difficulty"])
        self.generated_difficulties.append(difficulty)
        return QuestionDraft(
            content=f"{difficulty} 难度：解释 FastAPI 异步任务设计。",
            competency="异步架构",
            rubric="说明队列、幂等和失败恢复。",
        )

    def evaluate_answer(self, **_: object) -> AnswerEvaluation:
        return AnswerEvaluation(self.score, f"初评 {self.score} 分")

    def review_evaluation(self, **_: object) -> AnswerEvaluation:
        return AnswerEvaluation(45, "复核后确认基础概念不完整，建议补充幂等与补偿。")

    def decide_follow_up(self, **_: object) -> FollowUpDecision:
        return FollowUpDecision(True, "围绕薄弱点继续追问")

    def generate_report(self, **_: object) -> ReportDraft:
        return ReportDraft(70, "仍需练习。", ["有基础"], ["补充异步可靠性"])


def test_review_adaptive_difficulty_and_wrong_question_practice(monkeypatch) -> None:
    agent = AdaptiveReviewAgent()
    monkeypatch.setattr(interview_service, "interview_agent", agent)
    email = f"adaptive-{uuid4().hex}@example.com"

    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "自适应候选人"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        started = client.post(
            "/api/v1/interviews",
            headers=headers,
            json={
                "interviewer_profile_code": "python_backend",
                "difficulty": "middle",
                "question_limit": 2,
            },
        ).json()
        interview_id = started["interview"]["id"]
        first_question = started["interview"]["current_question"]
        assert first_question["difficulty"] == "middle"

        evaluated = client.post(
            f"/api/v1/interviews/{interview_id}/questions/{first_question['id']}/answers",
            headers=headers,
            json={"content": "我会把任务放到队列。"},
        ).json()["task"]["result"]
        assert evaluated["initial_score"] == 25
        assert evaluated["review_status"] == "reviewed"
        assert evaluated["review_score"] == 45
        assert evaluated["score"] == 45
        assert evaluated["next_difficulty"] == "junior"
        assert evaluated["next_question"]["difficulty"] == "junior"
        assert agent.generated_difficulties == ["middle", "junior"]

        detail = client.get(
            f"/api/v1/interviews/{interview_id}/history-detail", headers=headers
        ).json()
        audit = detail["questions"][0]
        assert audit["initial_score"] == 25
        assert audit["review_score"] == 45
        assert audit["review_reason"] == "low_score"
        assert audit["is_wrong"] is True
        assert audit["mastered"] is False

        practice_headers = {**headers, "Idempotency-Key": "practice-fastapi-async-001"}
        practice = client.post(
            f"/api/v1/interviews/{interview_id}/questions/{first_question['id']}/practice",
            headers=practice_headers,
            json={"question_limit": 2},
        )
        duplicate = client.post(
            f"/api/v1/interviews/{interview_id}/questions/{first_question['id']}/practice",
            headers=practice_headers,
            json={"question_limit": 2},
        )
        assert practice.status_code == duplicate.status_code == 202
        assert practice.json()["task"]["id"] == duplicate.json()["task"]["id"]
        practice_interview = practice.json()["interview"]
        practice_question = practice_interview["current_question"]
        assert practice_question["content"] == first_question["content"]
        assert practice_question["difficulty"] == "middle"

        with SessionLocal() as db:
            stored_practice_question = db.get(InterviewQuestion, practice_question["id"])
            assert stored_practice_question is not None
            assert stored_practice_question.source_question_id == first_question["id"]

        agent.score = 75
        mastered = client.post(
            f"/api/v1/interviews/{practice_interview['id']}/questions/"
            f"{practice_question['id']}/answers",
            headers=headers,
            json={"content": "采用持久化任务、幂等键、重试和补偿。"},
        )
        assert mastered.status_code == 202
        detail_after_practice = client.get(
            f"/api/v1/interviews/{interview_id}/history-detail", headers=headers
        ).json()
        practiced = detail_after_practice["questions"][0]
        assert practiced["practice_count"] == 1
        assert practiced["best_practice_score"] == 75
        assert practiced["mastered"] is True

        entitlement = client.get("/api/v1/entitlements/me", headers=headers).json()[0]
        assert entitlement["remaining_credits"] == 1


def test_adaptive_difficulty_changes_only_one_level() -> None:
    assert interview_service.adapt_question_difficulty("middle", 95) == (
        "senior",
        "increased",
    )
    assert interview_service.adapt_question_difficulty("senior", 95) == (
        "senior",
        "unchanged",
    )
    assert interview_service.adapt_question_difficulty("middle", 20) == (
        "junior",
        "decreased",
    )
    assert interview_service.adapt_question_difficulty("junior", 20) == (
        "junior",
        "unchanged",
    )
