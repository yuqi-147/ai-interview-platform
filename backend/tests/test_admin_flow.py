"""管理员权限与套餐运营测试。"""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.main import app
from app.models.user import User


def _register_admin(client: TestClient) -> dict[str, str]:
    email = f"admin-{uuid4().hex}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "safe-password-123", "display_name": "运营管理员"},
    )
    assert response.status_code == 201
    user_id = client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"}
    ).json()["id"]
    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        user.role = "admin"
        db.commit()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_normal_user_cannot_access_admin_api() -> None:
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"user-{uuid4().hex}@example.com",
                "password": "safe-password-123",
                "display_name": "普通用户",
            },
        )
        response = client.get(
            "/api/v1/admin/dashboard",
            headers={"Authorization": f"Bearer {registered.json()['access_token']}"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "需要管理员权限"


def test_admin_can_view_metrics_and_manage_packages() -> None:
    package_code = f"admin_{uuid4().hex[:12]}"
    with TestClient(app) as client:
        headers = _register_admin(client)
        dashboard = client.get("/api/v1/admin/dashboard", headers=headers)
        created = client.post(
            "/api/v1/admin/packages",
            headers=headers,
            json={
                "code": package_code,
                "name": "管理员测试套餐",
                "amount_cents": 4500,
                "credits": 12,
                "description": "用于验证管理员套餐管理。",
            },
        )
        updated = client.patch(
            f"/api/v1/admin/packages/{package_code}",
            headers=headers,
            json={"amount_cents": 3900, "is_active": False},
        )
        public_packages = client.get("/api/v1/orders/packages")
        managed_packages = client.get("/api/v1/admin/packages", headers=headers)

    assert dashboard.status_code == 200
    assert dashboard.json()["registered_user_count"] >= 1
    assert created.status_code == 201
    assert created.json()["amount_cents"] == 4500
    assert updated.status_code == 200
    assert updated.json()["amount_cents"] == 3900
    assert updated.json()["is_active"] is False
    assert package_code not in {item["code"] for item in public_packages.json()}
    assert any(
        item["code"] == package_code and item["is_active"] is False
        for item in managed_packages.json()
    )


def test_admin_can_manage_users_and_view_orders() -> None:
    user_email = f"managed-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        headers = _register_admin(client)
        registered = client.post(
            "/api/v1/auth/register",
            json={
                "email": user_email,
                "password": "safe-password-123",
                "display_name": "待管理用户",
            },
        )
        user_token = registered.json()["access_token"]
        user_id = client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {user_token}"}
        ).json()["id"]
        listed_users = client.get("/api/v1/admin/users", headers=headers)
        disabled = client.patch(
            f"/api/v1/admin/users/{user_id}", headers=headers, json={"is_active": False}
        )
        disabled_access = client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {user_token}"}
        )
        listed_orders = client.get("/api/v1/admin/orders", headers=headers)

    assert listed_users.status_code == 200
    assert any(item["email"] == user_email for item in listed_users.json()["items"])
    assert listed_users.json()["total"] >= 2
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False
    assert disabled_access.status_code == 401
    assert listed_orders.status_code == 200
    assert {"items", "total", "offset", "limit"} <= listed_orders.json().keys()
