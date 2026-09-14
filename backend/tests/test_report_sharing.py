"""报告导出与受限分享测试。
功能：验证默认私有、令牌摘要、字段隐私、PDF、撤销和越权隔离。
"""

import json
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.main import app
from app.models.interview import Interview, InterviewAnswer, InterviewQuestion, InterviewReport
from app.models.report_share import ReportShare


def _register(client: TestClient, label: str) -> tuple[dict[str, str], int]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{label}-{uuid4().hex}@example.com",
            "password": "safe-password-123",
            "display_name": label,
        },
    )
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    return headers, client.get("/api/v1/users/me", headers=headers).json()["id"]


def _add_report(user_id: int) -> int:
    with SessionLocal() as db:
        interview = Interview(
            user_id=user_id,
            target_role="Python 后端工程师",
            difficulty="middle",
            question_limit=1,
            status="completed",
            active_seconds=305,
        )
        db.add(interview)
        db.flush()
        question = InterviewQuestion(
            interview_id=interview.id,
            sequence_no=1,
            content="请说明事务隔离级别。",
            competency="数据库",
            rubric="说明并发异常。",
        )
        db.add(question)
        db.flush()
        db.add_all([
            InterviewAnswer(
                question_id=question.id,
                content="这是不应出现在分享页的私密回答。",
                score=82,
                feedback="反馈也不应公开。",
            ),
            InterviewReport(
                interview_id=interview.id,
                overall_score=82,
                summary="基础扎实，表达清楚。",
                strengths=json.dumps(["结构清晰"], ensure_ascii=False),
                improvement_plan=json.dumps(["补充并发案例"], ensure_ascii=False),
            ),
        ])
        db.commit()
        return interview.id


def test_report_is_private_and_owner_can_export_pdf() -> None:
    with TestClient(app) as client:
        owner_headers, owner_id = _register(client, "报告所有者")
        other_headers, _ = _register(client, "其他用户")
        interview_id = _add_report(owner_id)

        assert client.get(f"/api/v1/interviews/{interview_id}/report").status_code == 401
        assert (
            client.get(
                f"/api/v1/interviews/{interview_id}/report", headers=other_headers
            ).status_code
            == 404
        )
        pdf = client.get(
            f"/api/v1/interviews/{interview_id}/report.pdf", headers=owner_headers
        )
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.headers["cache-control"] == "private, no-store"
        assert pdf.content.startswith(b"%PDF")


def test_share_hides_disabled_fields_stores_only_hash_and_can_be_revoked() -> None:
    with TestClient(app) as client:
        headers, user_id = _register(client, "分享用户")
        interview_id = _add_report(user_id)
        created = client.post(
            f"/api/v1/interviews/{interview_id}/report-shares",
            headers=headers,
            json={
                "expires_in_days": 1,
                "show_competency_scores": True,
                "show_strengths": False,
                "show_improvement_plan": False,
            },
        )
        assert created.status_code == 201
        share = created.json()
        token = share["share_path"].removeprefix("/share/")
        assert len(token) >= 32

        with SessionLocal() as db:
            stored = db.scalar(select(ReportShare).where(ReportShare.id == share["id"]))
            assert stored is not None
            assert stored.token_hash != token
            assert token not in stored.token_hash

        public = client.get(f"/api/v1/shared-reports/{token}")
        assert public.status_code == 200
        body = public.json()
        assert public.headers["cache-control"] == "private, no-store"
        assert public.headers["x-robots-tag"] == "noindex, nofollow"
        assert body["strengths"] is None
        assert body["improvement_plan"] is None
        assert body["competency_scores"] == [{"competency": "数据库", "score": 82}]
        serialized = public.text
        assert "私密回答" not in serialized
        assert "反馈也不应公开" not in serialized

        shared_pdf = client.get(f"/api/v1/shared-reports/{token}/report.pdf")
        assert shared_pdf.status_code == 200
        assert shared_pdf.content.startswith(b"%PDF")

        revoked = client.delete(
            f"/api/v1/interviews/{interview_id}/report-shares/{share['id']}",
            headers=headers,
        )
        assert revoked.status_code == 204
        assert client.get(f"/api/v1/shared-reports/{token}").status_code == 410
