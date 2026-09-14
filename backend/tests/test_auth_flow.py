"""认证与权益流程测试。
功能：验证注册 -> JWT 鉴权 -> 用户查询 -> 试用权益初始化 -> 登录的完整基础链路。"""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_register_login_and_entitlement_flow() -> None:
    email = f"candidate-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        register_response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "测试候选人"},
        )
        assert register_response.status_code == 201
        token = register_response.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        me_response = client.get("/api/v1/users/me", headers=headers)
        assert me_response.status_code == 200
        assert me_response.json()["email"] == email

        entitlement_response = client.get("/api/v1/entitlements/me", headers=headers)
        assert entitlement_response.status_code == 200
        assert entitlement_response.json() == [
            {
                "benefit_code": "trial_interview",
                "remaining_credits": 3,
                "unlimited": False,
                "expires_at": None,
            }
        ]

        login_response = client.post(
            "/api/v1/auth/login", json={"email": email, "password": "safe-password-123"}
        )
        assert login_response.status_code == 200
        assert login_response.json()["token_type"] == "bearer"
