"""面试权益扣减测试。
功能：验证每次创建面试都会原子消耗体验次数，且额度耗尽后无法继续创建。"""

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agent.single_interviewer import QuestionDraft
from app.db.session import SessionLocal
from app.main import app
from app.models.entitlement import EntitlementTransaction
from app.models.user import User
from app.services import interview_service


class FakeQuestionAgent:
    """用于权益测试的无网络出题代理。"""

    def generate_question(self, **_: object) -> QuestionDraft:
        return QuestionDraft(
            content="请介绍一次项目实践。", competency="项目经验", rubric="说明背景、行动和结果。"
        )


def test_interview_credit_is_consumed_and_exhausted(monkeypatch) -> None:
    """三次免费体验消耗完后，第四次创建必须返回 402。"""

    monkeypatch.setattr(interview_service, "interview_agent", FakeQuestionAgent())
    email = f"credit-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        register_response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "权益候选人"},
        )
        assert register_response.status_code == 201
        headers = {"Authorization": f"Bearer {register_response.json()['access_token']}"}

        for _ in range(3):
            response = client.post(
                "/api/v1/interviews",
                headers=headers,
                json={"interviewer_profile_code": "python_backend", "question_limit": 1},
            )
            assert response.status_code == 202

        exhausted_response = client.post(
            "/api/v1/interviews",
            headers=headers,
            json={"interviewer_profile_code": "python_backend", "question_limit": 1},
        )
        assert exhausted_response.status_code == 402
        assert exhausted_response.json()["detail"] == "可用面试次数不足，请购买套餐后再试"

        entitlement_response = client.get("/api/v1/entitlements/me", headers=headers)
        assert entitlement_response.status_code == 200
        assert entitlement_response.json()[0]["remaining_credits"] == 0
        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]

    with SessionLocal() as db:
        transactions = list(
            db.scalars(
                select(EntitlementTransaction)
                .where(EntitlementTransaction.user_id == user_id)
                .order_by(EntitlementTransaction.id)
            )
        )
    transaction_rows = [
        (item.source_type, item.delta_credits, item.balance_after) for item in transactions
    ]
    assert transaction_rows == [
        ("trial_grant", 3, 3),
        ("interview_consume", -1, 2),
        ("interview_consume", -1, 1),
        ("interview_consume", -1, 0),
    ]


class FailingQuestionAgent:
    """模拟上游模型在生成首题时发生故障。"""

    def generate_question(self, **_: object) -> QuestionDraft:
        raise RuntimeError("模拟模型故障")


def test_admin_has_unlimited_interview_credits(monkeypatch) -> None:
    """管理员可连续创建面试，余额和权益流水都不会发生扣减。"""

    monkeypatch.setattr(interview_service, "interview_agent", FakeQuestionAgent())
    email = f"unlimited-admin-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        register_response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "无限管理员"},
        )
        headers = {"Authorization": f"Bearer {register_response.json()['access_token']}"}
        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]
        with SessionLocal() as db:
            user = db.get(User, user_id)
            assert user is not None
            user.role = "admin"
            db.commit()

        for _ in range(5):
            response = client.post(
                "/api/v1/interviews",
                headers=headers,
                json={"interviewer_profile_code": "python_backend", "question_limit": 1},
            )
            assert response.status_code == 202

        entitlement = client.get("/api/v1/entitlements/me", headers=headers).json()[0]
        assert entitlement["unlimited"] is True
        assert entitlement["remaining_credits"] == 3

    with SessionLocal() as db:
        transactions = list(
            db.scalars(
                select(EntitlementTransaction)
                .where(EntitlementTransaction.user_id == user_id)
                .order_by(EntitlementTransaction.id)
            )
        )
    assert [(item.source_type, item.delta_credits) for item in transactions] == [
        ("trial_grant", 3)
    ]


def test_first_question_failure_restores_credit(monkeypatch) -> None:
    """首题生成失败后会话保留失败记录，但体验次数必须自动补回。"""

    monkeypatch.setattr(interview_service, "interview_agent", FailingQuestionAgent())
    email = f"rollback-{uuid4().hex}@example.com"
    with TestClient(app, raise_server_exceptions=False) as client:
        register_response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "补偿候选人"},
        )
        assert register_response.status_code == 201
        headers = {"Authorization": f"Bearer {register_response.json()['access_token']}"}

        failed_response = client.post(
            "/api/v1/interviews",
            headers=headers,
            json={"interviewer_profile_code": "python_backend"},
        )
        assert failed_response.status_code == 202
        assert failed_response.json()["task"]["status"] == "failed"
        assert failed_response.json()["task"]["attempt"] == 3

        entitlement_response = client.get("/api/v1/entitlements/me", headers=headers)
        assert entitlement_response.status_code == 200
        assert entitlement_response.json()[0]["remaining_credits"] == 3

        history_response = client.get("/api/v1/interviews", headers=headers)
        assert history_response.status_code == 200
        assert history_response.json()[0]["status"] == "failed"
        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]

    with SessionLocal() as db:
        transactions = list(
            db.scalars(
                select(EntitlementTransaction)
                .where(EntitlementTransaction.user_id == user_id)
                .order_by(EntitlementTransaction.id)
            )
        )
    transaction_rows = [
        (item.source_type, item.delta_credits, item.balance_after) for item in transactions
    ]
    assert transaction_rows == [
        ("trial_grant", 3, 3),
        ("interview_consume", -1, 2),
        ("interview_restore", 1, 3),
    ]
