"""预置面试官目录测试。
功能：验证用户可读取岗位选择列表，且创建面试时会拒绝未启用的岗位代码。"""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_list_profiles_and_reject_unknown_profile() -> None:
    """岗位选择页获得目录后，只能用目录内的代码创建面试。"""

    email = f"profile-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        profiles_response = client.get("/api/v1/interviewer-profiles")
        assert profiles_response.status_code == 200
        profiles = profiles_response.json()
        assert {item["code"] for item in profiles} >= {
            "python_backend",
            "java_backend",
            "frontend",
            "qa_engineer",
            "data_analyst",
            "product_manager",
        }

        register_response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "岗位候选人"},
        )
        assert register_response.status_code == 201
        headers = {"Authorization": f"Bearer {register_response.json()['access_token']}"}
        create_response = client.post(
            "/api/v1/interviews",
            headers=headers,
            json={"interviewer_profile_code": "unknown_role"},
        )
        assert create_response.status_code == 422
        assert create_response.json()["detail"] == "不支持的面试官岗位"
