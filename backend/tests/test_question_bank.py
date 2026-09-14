"""题库中心测试。
功能：验证题库初始化、筛选、鉴权，以及从题库首题创建面试的完整契约。"""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def _register(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"question-bank-{uuid4().hex}@example.com",
            "password": "safe-password-123",
            "display_name": "题库候选人",
        },
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_question_bank_filters_and_starts_interview_from_fixed_first_question() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/question-bank").status_code == 401
        headers = _register(client)

        response = client.get(
            "/api/v1/question-bank",
            headers=headers,
            params={
                "profile_code": "python_backend",
                "difficulty": "junior",
                "question_type": "fundamentals",
            },
        )
        assert response.status_code == 200
        page = response.json()
        assert page["total"] == 1
        question = page["items"][0]
        assert question["target_role"] == "Python 后端工程师"
        assert question["answer_outline"]

        mismatch = client.post(
            "/api/v1/interviews",
            headers=headers,
            json={
                "interviewer_profile_code": "java_backend",
                "difficulty": "junior",
                "question_limit": 1,
                "question_bank_item_id": question["id"],
            },
        )
        assert mismatch.status_code == 422
        entitlement = client.get("/api/v1/entitlements/me", headers=headers).json()[0]
        assert entitlement["remaining_credits"] == 3

        started_response = client.post(
            "/api/v1/interviews",
            headers=headers,
            json={
                "interviewer_profile_code": "python_backend",
                "difficulty": "junior",
                "question_limit": 1,
                "question_bank_item_id": question["id"],
            },
        )
        assert started_response.status_code == 202
        started = started_response.json()["interview"]
        assert started["question_bank_item_id"] == question["id"]
        assert started["current_question"]["content"] == question["content"]

        history = client.get("/api/v1/interviews", headers=headers).json()[0]
        assert history["question_bank_item_id"] == question["id"]
