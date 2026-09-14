"""单 Agent 面试流程测试。
功能：替换真实大模型，验证创建面试、评分、续题、完成报告和报告查询的完整 API 闭环。"""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.agent.single_interviewer import AnswerEvaluation, QuestionDraft, ReportDraft
from app.main import app
from app.services import interview_service


class FakeInterviewAgent:
    """供测试使用的确定性面试官，不访问真实模型网络。"""

    def generate_question(self, **kwargs: object) -> QuestionDraft:
        sequence_no = int(kwargs["sequence_no"])
        return QuestionDraft(
            content=f"第 {sequence_no} 题：请说明 FastAPI 的依赖注入机制。",
            competency="后端基础",
            rubric="说明依赖声明、生命周期和测试替换方式。",
        )

    def evaluate_answer(self, **_: object) -> AnswerEvaluation:
        return AnswerEvaluation(score=82, feedback="回答覆盖了核心概念；可再补充测试中的依赖覆盖。")

    def decide_follow_up(self, **_: object):
        from app.agent.single_interviewer import FollowUpDecision

        return FollowUpDecision(should_follow_up=True, instruction="继续追问依赖注入的测试覆盖细节")

    def generate_report(self, **_: object) -> ReportDraft:
        return ReportDraft(
            overall_score=84,
            summary="候选人具备良好的 FastAPI 基础。",
            strengths=["能够解释依赖注入"],
            improvement_plan=["补充工程化测试实践"],
        )


def test_single_agent_interview_flow(monkeypatch) -> None:
    """以两个问题覆盖会话状态机从 in_progress 到 completed 的转换。"""

    monkeypatch.setattr(interview_service, "interview_agent", FakeInterviewAgent())
    email = f"interview-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        register_response = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "面试候选人"},
        )
        assert register_response.status_code == 201
        headers = {"Authorization": f"Bearer {register_response.json()['access_token']}"}

        start_response = client.post(
            "/api/v1/interviews",
            headers=headers,
            json={"interviewer_profile_code": "python_backend", "question_limit": 2},
        )
        assert start_response.status_code == 202
        start_submission = start_response.json()
        assert start_submission["task"]["task_type"] == "generate_question"
        assert start_submission["task"]["status"] == "succeeded"
        started = start_submission["interview"]
        assert started["status"] == "in_progress"
        assert started["interviewer_profile_code"] == "python_backend"
        interview_id = started["id"]
        first_question_id = started["current_question"]["id"]
        first_task_id = start_submission["task"]["id"]

        with client.stream(
            "GET",
            f"/api/v1/interviews/{interview_id}/tasks/{first_task_id}/events",
            headers=headers,
        ) as stream_response:
            stream_body = "".join(stream_response.iter_text())
        assert stream_response.status_code == 200
        assert stream_response.headers["content-type"].startswith("text/event-stream")
        assert "retry: 1500" in stream_body
        assert "event: task" in stream_body
        assert '"task_type":"generate_question"' in stream_body
        assert '"status":"succeeded"' in stream_body

        unauthorized_stream = client.get(
            f"/api/v1/interviews/{interview_id}/tasks/{first_task_id}/events"
        )
        assert unauthorized_stream.status_code == 401

        first_answer_response = client.post(
            f"/api/v1/interviews/{interview_id}/questions/{first_question_id}/answers",
            headers=headers,
            json={"content": "我会用 Depends 声明可复用的依赖。"},
        )
        assert first_answer_response.status_code == 202
        first_answer_task = first_answer_response.json()["task"]
        assert first_answer_task["status"] == "succeeded"
        assert first_answer_task["result"]["score"] == 82
        second_question_id = first_answer_task["result"]["next_question"]["id"]

        duplicate_answer_response = client.post(
            f"/api/v1/interviews/{interview_id}/questions/{first_question_id}/answers",
            headers=headers,
            json={"content": "重复点击不应再次评分。"},
        )
        assert duplicate_answer_response.status_code == 202
        assert duplicate_answer_response.json()["task"]["id"] == first_answer_task["id"]

        second_answer_response = client.post(
            f"/api/v1/interviews/{interview_id}/questions/{second_question_id}/answers",
            headers=headers,
            json={"content": "测试中可以覆盖依赖。"},
        )
        assert second_answer_response.status_code == 202
        second_result = second_answer_response.json()["task"]["result"]
        assert second_result["interview_status"] == "ready_to_complete"
        assert second_result["next_question"] is None

        complete_response = client.post(
            f"/api/v1/interviews/{interview_id}/complete", headers=headers
        )
        assert complete_response.status_code == 202
        assert complete_response.json()["task"]["status"] == "succeeded"
        assert complete_response.json()["task"]["result"]["overall_score"] == 84

        entitlement_response = client.get("/api/v1/entitlements/me", headers=headers)
        assert entitlement_response.status_code == 200
        assert entitlement_response.json()[0]["remaining_credits"] == 2

        history_response = client.get("/api/v1/interviews", headers=headers)
        assert history_response.status_code == 200
        history = history_response.json()
        assert len(history) == 1
        assert history[0]["id"] == interview_id
        assert history[0]["answered_question_count"] == 2
        assert history[0]["overall_score"] == 84

        report_response = client.get(f"/api/v1/interviews/{interview_id}/report", headers=headers)
        assert report_response.status_code == 200
        assert report_response.json()["strengths"] == ["能够解释依赖注入"]

        history_page_response = client.get(
            "/api/v1/interviews/history",
            headers=headers,
            params={"keyword": "Python", "status": "completed", "difficulty": "middle"},
        )
        assert history_page_response.status_code == 200
        history_page = history_page_response.json()
        assert history_page["total"] == 1
        assert history_page["items"][0]["id"] == interview_id

        detail_response = client.get(
            f"/api/v1/interviews/{interview_id}/history-detail", headers=headers
        )
        assert detail_response.status_code == 200
        detail = detail_response.json()
        assert detail["has_report"] is True
        assert detail["answered_question_count"] == 2
        assert {
            key: detail["questions"][0][key]
            for key in (
                "question_id",
                "sequence_no",
                "question",
                "competency",
                "answer",
                "score",
                "feedback",
            )
        } == {
            "question_id": first_question_id,
            "sequence_no": 1,
            "question": "第 1 题：请说明 FastAPI 的依赖注入机制。",
            "competency": "后端基础",
            "answer": "我会用 Depends 声明可复用的依赖。",
            "score": 82,
            "feedback": "回答覆盖了核心概念；可再补充测试中的依赖覆盖。",
        }
        assert detail["questions"][0]["difficulty"] == "middle"
        assert detail["questions"][0]["review_status"] == "not_required"

        empty_filter_response = client.get(
            "/api/v1/interviews/history",
            headers=headers,
            params={"keyword": "不存在的岗位"},
        )
        assert empty_filter_response.status_code == 200
        assert empty_filter_response.json()["total"] == 0

        delete_response = client.delete(f"/api/v1/interviews/{interview_id}", headers=headers)
        assert delete_response.status_code == 204
        assert client.get(f"/api/v1/interviews/{interview_id}", headers=headers).status_code == 404
