"""用户中心流程测试。
功能：验证资料、密码、找回密码、简历删除、学习统计与账号注销安全边界。
"""

from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.main import app
from app.models.order import Order
from app.models.resume import Resume
from app.models.user import User
from app.services.storage_service import get_private_path


def _register(
    client: TestClient, email: str, password: str = "safe-password-123"
) -> tuple[dict, dict]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "原用户名"},
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}
    ).json()


def test_user_profile_password_reset_resume_and_stats() -> None:
    email = f"center-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        headers, user = _register(client, email)
        profile = client.patch(
            "/api/v1/users/me", headers=headers, json={"display_name": "新的用户名"}
        )
        assert profile.status_code == 200
        assert profile.json()["display_name"] == "新的用户名"

        upload = client.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("account.txt", "Python FastAPI 项目经验", "text/plain")},
        )
        assert upload.status_code == 201
        resume_id = upload.json()["id"]
        with SessionLocal() as db:
            resume = db.get(Resume, resume_id)
            assert resume is not None
            stored_path = Path(get_private_path(resume.storage_key))
        assert stored_path.exists()

        with SessionLocal() as db:
            db.add(Order(
                user_id=user["id"],
                order_no=f"TEST{uuid4().hex[:16]}",
                package_code="starter",
                amount_cents=990,
                credits=5,
                status="paid",
            ))
            db.commit()
        stats = client.get("/api/v1/users/me/stats", headers=headers).json()
        assert stats["resume_count"] == 1
        assert stats["paid_order_count"] == 1
        assert stats["purchased_credits"] == 5

        deleted = client.delete(f"/api/v1/resumes/{resume_id}", headers=headers)
        assert deleted.status_code == 204
        assert not stored_path.exists()
        assert client.get("/api/v1/users/me/stats", headers=headers).json()["resume_count"] == 0

        wrong = client.post(
            "/api/v1/users/me/password",
            headers=headers,
            json={"current_password": "wrong-password", "new_password": "new-password-456"},
        )
        assert wrong.status_code == 400
        changed = client.post(
            "/api/v1/users/me/password",
            headers=headers,
            json={"current_password": "safe-password-123", "new_password": "new-password-456"},
        )
        assert changed.status_code == 200
        assert client.get("/api/v1/users/me", headers=headers).status_code == 401
        assert client.post(
            "/api/v1/auth/login", json={"email": email, "password": "safe-password-123"}
        ).status_code == 401

        reset = client.post("/api/v1/auth/password-reset/request", json={"email": email})
        assert reset.status_code == 200
        reset_token = reset.json()["debug_reset_token"]
        assert reset_token
        confirmed = client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_token, "new_password": "reset-password-789"},
        )
        assert confirmed.status_code == 200
        assert client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": reset_token, "new_password": "another-password-789"},
        ).status_code == 400
        assert client.post(
            "/api/v1/auth/login", json={"email": email, "password": "reset-password-789"}
        ).status_code == 200


def test_account_deactivation_anonymizes_user_and_preserves_orders() -> None:
    email = f"delete-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        headers, user = _register(client, email)
        with SessionLocal() as db:
            db.add(Order(
                user_id=user["id"],
                order_no=f"KEEP{uuid4().hex[:16]}",
                package_code="starter",
                amount_cents=990,
                credits=5,
                status="paid",
            ))
            db.commit()
        response = client.request(
            "DELETE",
            "/api/v1/users/me",
            headers=headers,
            json={"current_password": "safe-password-123", "confirmation": "DELETE"},
        )
        assert response.status_code == 204
        assert client.get("/api/v1/users/me", headers=headers).status_code == 401
        assert client.post(
            "/api/v1/auth/login", json={"email": email, "password": "safe-password-123"}
        ).status_code == 401
        with SessionLocal() as db:
            account = db.get(User, user["id"])
            assert account is not None
            assert account.is_active is False
            assert account.display_name == "已注销用户"
            assert account.email.endswith("@invalid.local")
            order_count = db.scalar(select(func.count(Order.id)).where(Order.user_id == user["id"]))
            assert order_count == 1


def test_password_reset_does_not_disclose_unknown_email() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": f"unknown-{uuid4().hex}@example.com"},
        )
        assert response.status_code == 200
        assert response.json()["debug_reset_token"] is None
