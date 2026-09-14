"""健康检查测试。
功能：验证应用可以完成生命周期启动并返回正常服务状态。"""

from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
