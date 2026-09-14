"""管理员题库管理测试。
功能：验证权限、题目 CRUD、审核上架约束、使用次数和 CSV/Excel 导入。
"""

from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.db.session import SessionLocal
from app.main import app
from app.models.interview import Interview
from app.models.user import User

ROOT = Path(__file__).resolve().parents[2]


def _register(client: TestClient, label: str, *, admin: bool = False) -> tuple[dict[str, str], int]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{label}-{uuid4().hex}@example.com",
            "password": "safe-password-123",
            "display_name": label,
        },
    )
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]
    if admin:
        with SessionLocal() as db:
            user = db.get(User, user_id)
            assert user is not None
            user.role = "admin"
            db.commit()
    return headers, user_id


def _draft(code: str) -> dict[str, object]:
    return {
        "code": code,
        "interviewer_profile_code": "python_backend",
        "difficulty": "middle",
        "question_type": "scenario",
        "competency": "系统设计",
        "content": "如何设计高并发接口的限流与降级？",
        "answer_outline": ["分层限流", "服务降级", "监控告警"],
        "review_status": "pending",
        "is_active": False,
    }


def test_normal_user_cannot_manage_question_bank() -> None:
    with TestClient(app) as client:
        headers, _ = _register(client, "普通题库用户")
        assert client.get("/api/v1/admin/question-bank", headers=headers).status_code == 403
        assert (
            client.post(
                "/api/v1/admin/question-bank", headers=headers, json=_draft("forbidden-item")
            ).status_code
            == 403
        )


def test_admin_can_create_review_publish_count_usage_and_delete() -> None:
    code = f"managed-{uuid4().hex[:12]}"
    with TestClient(app) as client:
        headers, admin_id = _register(client, "题库管理员", admin=True)
        created = client.post("/api/v1/admin/question-bank", headers=headers, json=_draft(code))
        assert created.status_code == 201
        item = created.json()
        assert item["review_status"] == "pending"
        assert item["is_active"] is False
        assert item["usage_count"] == 0

        forbidden_publish = client.patch(
            f"/api/v1/admin/question-bank/{item['id']}",
            headers=headers,
            json={"is_active": True},
        )
        assert forbidden_publish.status_code == 422

        approved = client.patch(
            f"/api/v1/admin/question-bank/{item['id']}",
            headers=headers,
            json={"review_status": "approved", "is_active": True},
        )
        assert approved.status_code == 200
        assert approved.json()["is_active"] is True

        with SessionLocal() as db:
            db.add(
                Interview(
                    user_id=admin_id,
                    question_bank_item_id=item["id"],
                    target_role="Python 后端工程师",
                    difficulty="middle",
                    question_limit=1,
                    status="completed",
                )
            )
            db.commit()

        listed = client.get(
            "/api/v1/admin/question-bank",
            headers=headers,
            params={"keyword": code, "profile_code": "python_backend", "is_active": True},
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["usage_count"] == 1

        deleted = client.delete(f"/api/v1/admin/question-bank/{item['id']}", headers=headers)
        assert deleted.status_code == 204
        assert client.get(
            "/api/v1/admin/question-bank", headers=headers, params={"keyword": code}
        ).json()["total"] == 0


def test_admin_can_import_csv_and_read_excel_template() -> None:
    first_code = f"csv-{uuid4().hex[:10]}"
    second_code = f"csv-{uuid4().hex[:10]}"
    csv_content = (
        "code,interviewer_profile_code,difficulty,question_type,competency,content,"
        "answer_outline,review_status,is_active\n"
        f"{first_code},python_backend,middle,project,数据库,请说明慢 SQL 的排查过程,"
        "慢日志|执行计划|指标对比,approved,true\n"
        f"{second_code},java_backend,senior,scenario,分布式系统,如何保证消息最终一致性,"
        "事务消息|消费幂等,pending,true\n"
    ).encode()
    with TestClient(app) as client:
        headers, _ = _register(client, "导入管理员", admin=True)
        imported = client.post(
            "/api/v1/admin/question-bank/import",
            headers=headers,
            files={"file": ("questions.csv", csv_content, "text/csv")},
        )
        assert imported.status_code == 200
        result = imported.json()
        assert result["imported_count"] == 1
        assert result["errors"][0]["row"] == 3

        template_path = (
            ROOT / "frontend" / "public" / "templates" / "question-bank-import-template.xlsx"
        )
        with template_path.open("rb") as stream:
            template = client.post(
                "/api/v1/admin/question-bank/import",
                headers=headers,
                files={
                    "file": (
                        "question-bank-import-template.xlsx",
                        stream.read(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        assert template.status_code == 200
        assert template.json()["imported_count"] == 0
