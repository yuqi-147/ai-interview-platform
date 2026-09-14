"""简历上传与解析测试。
功能：验证认证用户可上传 TXT 简历，后台任务完成文本解析且列表只返回本人数据。"""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_upload_and_parse_text_resume() -> None:
    from app.api.routes import resumes as resume_routes

    def run_parse_now(resume_id: int) -> None:
        resume_routes.parse_resume_task(resume_id)

    original_delay = resume_routes.parse_resume_task.delay
    resume_routes.parse_resume_task.delay = run_parse_now
    email = f"resume-{uuid4().hex}@example.com"
    try:
        with TestClient(app) as client:
            registered = client.post(
                "/api/v1/auth/register",
                json={"email": email, "password": "safe-password-123", "display_name": "简历测试"},
            )
            headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
            uploaded = client.post(
                "/api/v1/resumes",
                headers=headers,
                files={
                    "file": (
                        "resume.txt",
                        "Python 后端工程师，负责 FastAPI 服务和 PostgreSQL 数据库设计。",
                        "text/plain",
                    )
                },
            )
            assert uploaded.status_code == 201
            resume = uploaded.json()
            assert resume["parse_status"] == "queued"

            detail = client.get("/api/v1/resumes/" + str(resume["id"]), headers=headers)
            assert detail.status_code == 200
            assert detail.json()["parse_status"] == "completed"
            assert detail.json()["storage_backend"] == "local"
            assert detail.json()["parse_method"] == "native_text"
            assert "FastAPI" in detail.json()["text_preview"]

            preview = client.get(
                f"/api/v1/resumes/{resume['id']}/preview", headers=headers
            )
            assert preview.status_code == 200
            assert preview.json()["original_filename"] == "resume.txt"
            assert preview.json()["parse_method"] == "native_text"
            assert "PostgreSQL" in preview.json()["text"]
            assert preview.json()["truncated"] is False

            access = client.get(
                f"/api/v1/resumes/{resume['id']}/file-access", headers=headers
            )
            assert access.status_code == 200
            assert access.json()["url"].endswith(f"/resumes/{resume['id']}/file")
            assert access.json()["expires_in_seconds"] == 0
            downloaded = client.get(
                f"/api/v1/resumes/{resume['id']}/file", headers=headers
            )
            assert downloaded.status_code == 200
            assert b"FastAPI" in downloaded.content
            assert "private, no-store" == downloaded.headers["cache-control"]

            listed = client.get("/api/v1/resumes", headers=headers)
            assert listed.status_code == 200
            assert any(item["id"] == resume["id"] for item in listed.json())
    finally:
        resume_routes.parse_resume_task.delay = original_delay


def test_request_resume_analysis_is_user_triggered(monkeypatch) -> None:
    """已解析简历只有在用户请求后才进入模型分析队列。"""

    from app.api.routes import resumes as resume_routes

    def run_parse_now(resume_id: int) -> None:
        resume_routes.parse_resume_task(resume_id)

    monkeypatch.setattr(resume_routes.parse_resume_task, "delay", run_parse_now)
    monkeypatch.setattr(resume_routes.analyze_resume_task, "delay", lambda _: None)
    email = f"analysis-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "分析测试"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/resumes",
            headers=headers,
            files={"file": ("resume.txt", "具备 Python 与 FastAPI 项目经验。", "text/plain")},
        )
        resume_id = uploaded.json()["id"]
        queued = client.post(f"/api/v1/resumes/{resume_id}/analysis", headers=headers)

        assert queued.status_code == 202
        assert queued.json()["analysis_status"] == "processing"
        assert queued.json()["analysis"] is None
