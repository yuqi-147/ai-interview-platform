"""订单支付幂等测试。"""


from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.main import app
from app.models.entitlement import EntitlementTransaction
from app.models.outbox import OutboxEvent
from app.models.user import User
from app.tasks.outbox_tasks import deliver_outbox_event


def test_mock_payment_is_idempotent() -> None:
    email = f"order-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "订单测试"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        package = client.get("/api/v1/orders/packages").json()[0]
        order = client.post(
            "/api/v1/orders", headers=headers, json={"package_code": package["code"]}
        ).json()
        first = client.post(f"/api/v1/orders/{order['order_no']}/mock-pay", headers=headers)
        second = client.post(f"/api/v1/orders/{order['order_no']}/mock-pay", headers=headers)
        credits = client.get("/api/v1/entitlements/me", headers=headers).json()[0][
            "remaining_credits"
        ]
        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]
        assert first.json()["status"] == second.json()["status"] == "paid"
        assert first.json()["paid_at"] is not None
        assert first.json()["created_at"] is not None
        assert credits == 3 + package["credits"]

    with SessionLocal() as db:
        transactions = list(
            db.scalars(
                select(EntitlementTransaction)
                .where(EntitlementTransaction.user_id == user_id)
                .order_by(EntitlementTransaction.id)
            )
        )
    assert [(item.source_type, item.delta_credits) for item in transactions] == [
        ("trial_grant", 3),
        ("order_paid", package["credits"]),
    ]
    assert transactions[-1].source_ref == order["order_no"]
    assert transactions[-1].balance_after == 3 + package["credits"]

    with SessionLocal() as db:
        events = list(
            db.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.aggregate_id == order["order_no"])
                .order_by(OutboxEvent.id)
            )
        )
    assert len(events) == 1
    assert events[0].event_type == "order.paid"
    # 测试环境的 Celery eager 模式会在提交后立刻消费，真实环境由 Worker 异步处理。
    assert events[0].status == "published"
    assert events[0].attempts == 1


def test_paid_order_is_committed_before_async_fulfillment_and_delivery_is_idempotent(
    monkeypatch,
) -> None:
    """Broker 暂不可用时支付照常成功，后续重投也只能到账一次。"""

    monkeypatch.setattr("app.api.routes.orders._enqueue_outbox_delivery", lambda _: None)
    email = f"order-outbox-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "异步订单"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        package = client.get("/api/v1/orders/packages").json()[0]
        order = client.post(
            "/api/v1/orders", headers=headers, json={"package_code": package["code"]}
        ).json()
        paid = client.post(f"/api/v1/orders/{order['order_no']}/mock-pay", headers=headers)
        credits_before = client.get("/api/v1/entitlements/me", headers=headers).json()[0][
            "remaining_credits"
        ]

    assert paid.status_code == 200
    assert credits_before == 3
    with SessionLocal() as db:
        event = db.scalar(select(OutboxEvent).where(OutboxEvent.aggregate_id == order["order_no"]))
        assert event is not None
        assert event.status == "pending"
        assert event.attempts == 0
        event_id = event.id

    deliver_outbox_event.apply(args=(event_id,))
    deliver_outbox_event.apply(args=(event_id,))

    with SessionLocal() as db:
        event = db.get(OutboxEvent, event_id)
        balance = db.scalar(
            select(EntitlementTransaction.balance_after)
            .where(EntitlementTransaction.source_ref == order["order_no"])
        )
        paid_transactions = list(
            db.scalars(
                select(EntitlementTransaction).where(
                    EntitlementTransaction.source_ref == order["order_no"]
                )
            )
        )
    assert event is not None
    assert event.status == "published"
    assert event.attempts == 1
    assert balance == 3 + package["credits"]
    assert len(paid_transactions) == 1


def test_admin_can_retry_failed_outbox_event() -> None:
    email = f"order-retry-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "补偿管理员"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        user_id = client.get("/api/v1/users/me", headers=headers).json()["id"]
        with SessionLocal() as db:
            user = db.get(User, user_id)
            assert user is not None
            user.role = "admin"
            db.commit()
        package = client.get("/api/v1/orders/packages").json()[0]
        order = client.post(
            "/api/v1/orders", headers=headers, json={"package_code": package["code"]}
        ).json()
        client.post(f"/api/v1/orders/{order['order_no']}/mock-pay", headers=headers)
        with SessionLocal() as db:
            event = db.scalar(
                select(OutboxEvent).where(OutboxEvent.aggregate_id == order["order_no"])
            )
            assert event is not None
            event.status = "failed"
            event.last_error = "模拟的 Worker 故障"
            db.commit()
            event_id = event.id

        retried = client.post(f"/api/v1/admin/outbox/{event_id}/retry", headers=headers)
        listed = client.get("/api/v1/admin/outbox", headers=headers)

    assert retried.status_code == 200
    assert retried.json()["status"] == "published"
    assert listed.status_code == 200
    assert any(item["id"] == event_id for item in listed.json()["items"])


def test_mock_payment_is_not_available_in_production(monkeypatch) -> None:
    """防止部署环境被模拟支付接口绕过真实支付回调。"""

    monkeypatch.setattr(
        "app.api.routes.orders.get_settings", lambda: SimpleNamespace(environment="production")
    )
    email = f"order-production-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "订单测试"},
        )
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}
        package = client.get("/api/v1/orders/packages").json()[0]
        order = client.post(
            "/api/v1/orders", headers=headers, json={"package_code": package["code"]}
        ).json()
        response = client.post(f"/api/v1/orders/{order['order_no']}/mock-pay", headers=headers)

    assert response.status_code == 404


def test_create_order_is_idempotent_for_same_request_key() -> None:
    email = f"order-key-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "订单测试"},
        )
        headers = {
            "Authorization": f"Bearer {registered.json()['access_token']}",
            "Idempotency-Key": "checkout-20260824-001",
        }
        package = client.get("/api/v1/orders/packages").json()[0]
        first = client.post(
            "/api/v1/orders", headers=headers, json={"package_code": package["code"]}
        )
        second = client.post(
            "/api/v1/orders", headers=headers, json={"package_code": package["code"]}
        )
        history = client.get("/api/v1/orders", headers=headers)

    assert first.status_code == second.status_code == 201
    assert first.json()["order_no"] == second.json()["order_no"]
    assert len(history.json()) == 1


def test_create_order_rejects_reusing_request_key_for_another_package() -> None:
    email = f"order-key-conflict-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "safe-password-123", "display_name": "订单测试"},
        )
        headers = {
            "Authorization": f"Bearer {registered.json()['access_token']}",
            "Idempotency-Key": "checkout-20260824-001",
        }
        packages = client.get("/api/v1/orders/packages").json()
        client.post("/api/v1/orders", headers=headers, json={"package_code": packages[0]["code"]})
        conflict = client.post(
            "/api/v1/orders", headers=headers, json={"package_code": packages[1]["code"]}
        )

    assert conflict.status_code == 409
