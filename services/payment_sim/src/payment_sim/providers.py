"""Interface cổng thanh toán và hai provider của lát 1 (design doc 4.1, 4.4).

Cổng thật (VNPay, MoMo — lát 5) chỉ cần thêm một class ở đây.
"""

import hashlib
import hmac
import logging
import random
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Literal, Protocol
from urllib.parse import urlencode

import httpx
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session

from payment_sim.db import db
from payment_sim.models import GatewayRecord, Payment
from payment_sim.settings import get_settings

logger = logging.getLogger(__name__)
Outcome = Literal["PENDING", "SUCCEEDED", "FAILED"]


@dataclass(frozen=True)
class CreateResult:
    provider_ref: str
    redirect_url: str | None
    status: str = "CREATED"


@dataclass(frozen=True)
class CallbackResult:
    signature_ok: bool
    provider_ref: str | None = None
    amount_cents: int | None = None
    outcome: Outcome | None = None


class PaymentProvider(Protocol):
    name: str

    def create(self, session: Session, payment: Payment) -> CreateResult: ...
    def verify_callback(self, params: dict) -> CallbackResult: ...
    def query(self, session: Session, provider_ref: str) -> Outcome: ...
    def close(self, session: Session, provider_ref: str) -> Outcome:
        """Đóng giao dịch chưa trả; trả kết quả cuối (SUCCEEDED nếu khách đã kịp trả)."""

    def refund(self, session: Session, payment: Payment, amount_cents: int) -> bool:
        """Trả lại một phần hoặc toàn bộ. Người gọi giữ khóa dòng payment và không hoàn quá số đã thu."""


def sign(params: dict, secret: str) -> str:
    """HMAC-SHA512 trên chuỗi tham số đã sắp xếp, cách VNPay làm."""
    message = urlencode(sorted((k, str(v)) for k, v in params.items() if k != "signature"))
    return hmac.new(secret.encode(), message.encode(), hashlib.sha512).hexdigest()


def _refund_at_gateway(session: Session, payment: Payment, amount_cents: int) -> bool:
    """Cổng tự từ chối khi hoàn quá số đã thu, không dựa vào số liệu của service."""
    left = GatewayRecord.amount_cents - GatewayRecord.refunded_cents
    return session.scalar(update(GatewayRecord).where(
        GatewayRecord.provider_ref == payment.provider_ref, GatewayRecord.status == "SUCCEEDED", left >= amount_cents,
    ).values(refunded_cents=GatewayRecord.refunded_cents + amount_cents, updated_at=func.now(),
             status=case((left == amount_cents, "REFUNDED"), else_=GatewayRecord.status))
        .returning(GatewayRecord.provider_ref).execution_options(synchronize_session=False)) is not None


class CodProvider:
    """Thu tiền khi giao: cart-order chỉ tạo payment lúc đơn DELIVERED, nên tạo là đã thu."""

    name = "cod"

    def create(self, session: Session, payment: Payment) -> CreateResult:
        ref = f"cod_{payment.id}"
        session.add(GatewayRecord(provider_ref=ref, status="SUCCEEDED", amount_cents=payment.amount_cents))
        return CreateResult(provider_ref=ref, redirect_url=None, status="SUCCEEDED")

    def verify_callback(self, params: dict) -> CallbackResult:
        return CallbackResult(signature_ok=False)

    def query(self, session: Session, provider_ref: str) -> Outcome:
        return "SUCCEEDED"

    close = query

    def refund(self, session: Session, payment: Payment, amount_cents: int) -> bool:
        return _refund_at_gateway(session, payment, amount_cents)


class SimulatedProvider:
    name = "simulated"

    def create(self, session: Session, payment: Payment) -> CreateResult:
        ref = f"sim_{secrets.token_hex(16)}"
        session.add(GatewayRecord(provider_ref=ref, status="PENDING", amount_cents=payment.amount_cents))
        return CreateResult(ref, f"{get_settings().public_base_url}/pay/{payment.id}")

    def verify_callback(self, params: dict) -> CallbackResult:
        expected = sign(params, get_settings().sim_signing_secret)
        if not hmac.compare_digest(expected, str(params.get("signature", ""))):
            return CallbackResult(signature_ok=False)
        try:
            return CallbackResult(True, str(params["provider_ref"]), int(params["amount_cents"]),
                                  {"SUCCEEDED": "SUCCEEDED", "FAILED": "FAILED"}[params["status"]])
        except (KeyError, ValueError, TypeError):
            return CallbackResult(signature_ok=False)

    def query(self, session: Session, provider_ref: str) -> Outcome:
        status = session.scalar(select(GatewayRecord.status).where(GatewayRecord.provider_ref == provider_ref))
        return status if status in ("PENDING", "SUCCEEDED") else "FAILED"

    def close(self, session: Session, provider_ref: str) -> Outcome:
        # Một câu UPDATE có điều kiện: khách bấm trả đúng lúc này thì chỉ một bên thắng
        session.execute(update(GatewayRecord).values(status="FAILED", updated_at=func.now()).where(
            GatewayRecord.provider_ref == provider_ref, GatewayRecord.status == "PENDING"))
        return self.query(session, provider_ref)

    def refund(self, session: Session, payment: Payment, amount_cents: int) -> bool:
        return _refund_at_gateway(session, payment, amount_cents)

    # ---- phía "cổng": khách bấm nút trên trang /pay ----

    def settle(self, provider_ref: str, amount_cents: int, success: bool) -> bool:
        """Ghi kết quả vào sổ của cổng rồi gửi IPN. False nếu giao dịch đã có kết quả từ trước."""
        settings = get_settings()
        time.sleep(settings.sim_latency_ms / 1000)
        if success and random.random() < settings.sim_fail_rate:
            success = False
        status = "SUCCEEDED" if success else "FAILED"
        with db.factory() as session, session.begin():
            changed = session.scalar(update(GatewayRecord).values(status=status, updated_at=func.now()).where(
                GatewayRecord.provider_ref == provider_ref, GatewayRecord.status == "PENDING",
            ).returning(GatewayRecord.provider_ref))
        if changed is None:
            return False
        if random.random() < settings.sim_drop_ipn_rate:
            logger.warning("sim_ipn_dropped", extra={"provider_ref": provider_ref})
            return True
        times = random.choice((2, 3)) if random.random() < settings.sim_duplicate_ipn_rate else 1
        params = {"provider_ref": provider_ref, "amount_cents": amount_cents, "status": status}
        params["signature"] = sign(params, settings.sim_signing_secret)
        for _ in range(times):
            self._send_ipn(params)
        return True

    def settle_later(self, provider_ref: str, amount_cents: int) -> None:
        """SIM_AUTO_PAY: tự trả trong luồng nền, sau khi request tạo payment đã commit."""
        threading.Thread(target=self.settle, args=(provider_ref, amount_cents, True), daemon=True).start()

    @staticmethod
    def _send_ipn(params: dict) -> None:
        url = f"{get_settings().internal_base_url}/v1/providers/simulated/ipn"
        for attempt in range(3):  # cổng thật cũng gọi lại khi không nhận được 2xx
            try:
                if httpx.post(url, json=params, timeout=5).is_success:
                    return
            except httpx.TransportError as exc:
                logger.warning("sim_ipn_failed", extra={"attempt": attempt, "error": type(exc).__name__})
            time.sleep(0.5 * (attempt + 1))


PROVIDERS: dict[str, PaymentProvider] = {p.name: p for p in (SimulatedProvider(), CodProvider())}
