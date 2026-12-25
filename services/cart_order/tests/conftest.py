import uuid
from pathlib import Path

import pytest
from ecom_common.testing import FakeIdP, start_postgres, truncate_all

ADDRESS = {"full_name": "Lan Test", "phone": "0900000000", "line": "1 Đường Thử", "province": "Hà Nội"}


class FakeCatalog:
    """Giá theo cent. Sửa `prices` để giả lập đổi giá, xóa phần tử để giả lập ngừng bán."""

    def __init__(self):
        self.prices = {"var_a": 1000, "var_b": 250}
        self.sellers = {}  # biến thể → shop; mặc định "s-1"

    def variants(self, ids):
        return {v: {"variant_id": v, "product_id": v.replace("var", "prd"), "title": v, "thumbnail_url": None,
                    "seller_id": self.sellers.get(v, "s-1"), "category_id": "home", "category_ids": ["root", "home"], "price_cents": self.prices[v]}
                for v in ids if v in self.prices}

    def owners(self, ids):
        return {v: {"variant_id": v, "seller_id": self.sellers.get(v, "s-1")} for v in ids if v in self.prices}


class FakePayments:
    """Cùng hợp đồng với payment-sim: một thanh toán mỗi đơn, `cancel` trả trạng thái cuối."""

    def __init__(self):
        self.by_order: dict[str, dict] = {}
        self.refunds: list[str] = []
        self.creates = 0
        self.down = False

    def _check(self):
        from cart_order.clients import PaymentUnavailable

        if self.down:
            raise PaymentUnavailable("down")

    def create(self, *, order_id, user_id, provider, amount_cents):
        self._check()
        self.creates += 1
        return dict(self.by_order.setdefault(order_id, {
            "id": f"pay_{order_id[4:]}", "order_id": order_id, "provider": provider, "amount_cents": amount_cents,
            "status": "SUCCEEDED" if provider == "cod" else "CREATED", "redirect_url": f"http://pay/{order_id}"}))

    def cancel(self, order_id):
        self._check()
        payment = self.by_order.get(order_id)
        if payment and payment["status"] == "CREATED":
            payment["status"] = "CANCELLED"
        return payment and dict(payment)

    def refund(self, payment_id, order_id):
        self._check()
        self.refunds.append(order_id)
        self.by_order[order_id]["status"] = "REFUNDED"

    def refund_part(self, payment_id, return_id, seller_id, amount_cents):
        self._check()
        payment = next(p for p in self.by_order.values() if p["id"] == payment_id)
        done = payment.setdefault("returns", {})
        if done.setdefault(return_id, (seller_id, amount_cents)) != (seller_id, amount_cents):
            raise AssertionError("cùng return_id, khác số tiền")
        payment["refunded_cents"] = sum(cents for _, cents in done.values())
        if payment["refunded_cents"] == payment["amount_cents"]:
            payment["status"] = "REFUNDED"

    def by_orders(self, order_ids):
        return {o: self.by_order[o] for o in order_ids if o in self.by_order}


class FakeDelegations:
    """Chế độ khách đang cho agent, như identity trả lời."""

    def __init__(self):
        self.current = 1

    def mode(self, user_id, agent, *, fresh=False):
        return self.current


class FakeMandates:
    """identity: `:verify-cart` khớp giá trong `approved`; `:authorize` một đơn mỗi hạn mức trong `limits`."""

    def __init__(self):
        self.approved: dict[str, int] = {}
        self.limits: dict[str, int] = {}
        self.used: dict[str, str] = {}  # hạn mức → đơn
        self.calls: list[dict] = []
        self.down = self.crash_after = False

    def authorize(self, mandate_id, *, order_id, user_id, agent, items):
        from cart_order.clients import MandateUnavailable
        from ecom_common.problems import ProblemError

        self.calls.append({"order_id": order_id, "agent": agent, "items": items})
        if self.down:
            raise MandateUnavailable("down")
        if self.used.get(mandate_id, order_id) != order_id:
            raise ProblemError(403, "MANDATE_USED", "Đã dùng")
        if sum(i["unit_price_cents"] * i["quantity"] for i in items) > self.limits.get(mandate_id, 0):
            raise ProblemError(403, "MANDATE_VIOLATED", "Vượt hạn mức", errors=[{"field": "mandate", "code": "ORDER_LIMIT"}])
        self.used[mandate_id] = order_id
        if self.crash_after:
            raise MandateUnavailable("mất phản hồi")
        return {"mandate_id": f"mnd_{order_id[4:]}", "address": ADDRESS}

    def release(self, order_id, user_id):
        from cart_order.clients import MandateUnavailable

        if self.down:
            raise MandateUnavailable("down")
        self.used = {m: o for m, o in self.used.items() if o != order_id}

    def verify_cart(self, mandate_id, user_id, items):
        from ecom_common.problems import ProblemError

        if self.approved.get(mandate_id) != sum(i["unit_price_cents"] * i["quantity"] for i in items):
            raise ProblemError(409, "MANDATE_CART_CHANGED", "Giỏ đã đổi")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from cart_order.settings import get_settings

    monkeypatch.delenv("PROMETHEUS_MULTIPROC_DIR", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def database():
    from cart_order.db import db
    from sqlalchemy import create_engine

    container, url = start_postgres(Path(__file__).resolve().parents[1] / "alembic.ini")
    db.engine = create_engine(url, pool_size=20)
    yield db
    db.engine.dispose()
    container.stop()


@pytest.fixture(scope="session")
def idp():
    return FakeIdP()


@pytest.fixture
def catalog():
    return FakeCatalog()


@pytest.fixture
def payments():
    return FakePayments()


@pytest.fixture
def delegations():
    return FakeDelegations()


@pytest.fixture
def mandates():
    return FakeMandates()


@pytest.fixture
def client(database, idp, catalog, payments, delegations, mandates, monkeypatch):
    from cart_order import agent_checkout, clients, returns, saga
    from cart_order.main import app
    from cart_order.models import Stock
    from ecom_common.delegation import get_delegations
    from fastapi.testclient import TestClient

    truncate_all(database.engine)
    with database.factory() as s, s.begin():
        s.add_all([Stock(variant_id="var_a", on_hand=10), Stock(variant_id="var_b", on_hand=10)])
    idp.override(app, "cart-order")
    app.dependency_overrides[clients.get_catalog] = lambda: catalog
    app.dependency_overrides[clients.get_payments] = lambda: payments
    app.dependency_overrides[clients.get_mandates] = lambda: mandates
    app.dependency_overrides[get_delegations] = lambda: delegations
    monkeypatch.setattr(saga, "get_payments", lambda: payments)
    monkeypatch.setattr(returns, "get_payments", lambda: payments)
    monkeypatch.setattr(agent_checkout, "get_mandates", lambda: mandates)
    return TestClient(app)


@pytest.fixture
def shop(client, database, idp, payments):
    return Shop(client, database, idp, payments)


class Shop:
    """Thao tác của khách, viết gọn cho test."""

    def __init__(self, client, database, idp, payments):
        self.client, self.database, self.idp, self.payments = client, database, idp, payments

    def auth(self, user="u1", **kw):
        return self.idp.headers(user, "cart-order", **kw)

    def agent(self, *scopes, user="u1"):
        """Token agent sau khi đổi qua Keycloak: `sub` vẫn là khách, chỉ có scope đã xin."""
        return self.auth(user, azp="agent-buyer", scope=" ".join(scopes))

    def add(self, variant="var_a", quantity=1, user="u1", headers=None):
        return self.client.post("/v1/carts/me/items", headers=headers or self.auth(user),
                                json={"variant_id": variant, "quantity": quantity})

    def checkout(self, total, user="u1", key=None, method="simulated", **body):
        return self.client.post("/v1/checkout", headers={**self.auth(user), "Idempotency-Key": key or str(uuid.uuid4())},
                                json={"address": ADDRESS, "payment_method": method, "expected_total_cents": total, **body})

    def buy(self, user="u1", quantity=1, method="simulated"):
        assert self.add(quantity=quantity, user=user).status_code == 200
        r = self.checkout(1000 * quantity, user=user, method=method)
        assert r.status_code == 201, r.text
        return r.json()["order_id"]

    def cancel(self, order_id, user="u1", key=None):
        return self.client.post(f"/v1/orders/{order_id}:cancel",
                                headers={**self.auth(user), "Idempotency-Key": key or str(uuid.uuid4())})

    def order(self, order_id, user="u1"):
        return self.client.get(f"/v1/orders/{order_id}", headers=self.auth(user)).json()

    def stock(self, variant="var_a"):
        from cart_order.models import Stock

        with self.database.factory() as s:
            row = s.get(Stock, variant)
            return row.on_hand, row.reserved

    def events(self, prefix=""):
        from ecom_events import registry
        from ecom_events.outbox import OutboxEvent
        from sqlalchemy import select

        with self.database.factory() as s:
            decoded = [registry.decode(e.topic, e.payload_avro) for e in s.scalars(select(OutboxEvent).order_by(OutboxEvent.id))]
        return [e for e in decoded if e["event_type"].startswith(prefix)]

    def event_names(self, prefix=""):
        return [e["event_type"].split(".", 1)[1] for e in self.events(prefix)]

    def payment_event(self, order_id, outcome="succeeded", settle=True):
        """Event payment-sim sẽ phát. `settle`: đồng thời cập nhật trạng thái bên thanh toán."""
        from ecom_events.envelope import Actor, build_envelope

        p = self.payments.by_order[order_id]
        if settle:
            p["status"] = outcome.upper()
        return build_envelope(f"payment.payment.{outcome}.v1", {
            "payment_id": p["id"], "order_id": order_id, "provider": p["provider"],
            "amount_cents": p["amount_cents"], "currency": "USD"},
            producer="payment-sim", actor=Actor(type="system", id="payment-sim"), user_id="u1")

    def deliver(self, envelope):
        """Đưa event qua đúng consumer idempotent của ecom_events."""
        from types import SimpleNamespace

        from cart_order import saga  # noqa: F401  (đăng ký handler)
        from ecom_events.consumer import HANDLERS, EventProcessor

        topic = f"{envelope.event_type}.v1"
        [handler] = [h for h in HANDLERS if h.topic == topic]
        dlq = SimpleNamespace(produce=lambda *a, **k: pytest.fail(f"vào DLQ: {k}"), flush=lambda *_: 0)
        return EventProcessor(handler, SimpleNamespace(decode=lambda *_: envelope), dlq,
                              session_factory=self.database.factory, backoff=()).process(topic, None, b"")

    def pay(self, order_id, outcome="succeeded"):
        return self.deliver(self.payment_event(order_id, outcome))

    def expire(self, order_id):
        """Đẩy hạn giữ hàng về quá khứ rồi chạy job."""
        from datetime import datetime, timezone

        from cart_order.models import Order
        from cart_order.saga import expire_orders

        with self.database.factory() as s, s.begin():
            s.get(Order, order_id).expires_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
        return expire_orders()
