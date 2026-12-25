"""`POST /v1/checkout` — bước 1–3 của saga (design doc 4.3).

1. Đọc giỏ, lấy giá hiện tại từ catalog.
2. Một transaction: chiếm Idempotency-Key + tạo đơn + giữ hàng + trừ giỏ + event.
3. Gọi payment-sim (ngoài transaction), rồi chuyển đơn sang `AWAITING_PAYMENT`.

Process chết sau bước 2: client gửi lại cùng khóa thì làm tiếp từ bước 3; không gửi lại thì job hết
hạn nhả hàng.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from ecom_common.auth import Principal, require_user_actor
from ecom_common.idempotency import claim_key, find_key, idempotency_key, save_response
from ecom_common.problems import ProblemError
from ecom_events.envelope import Actor
from fastapi import APIRouter, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from cart_order import coupons, stock
from cart_order.carts import Owner, get_or_create, quantities
from cart_order.clients import Catalog, Mandates, Payments, PaymentUnavailable, get_catalog, get_mandates, get_payments
from cart_order.db import db
from cart_order.models import OPEN, CartItem, Order
from cart_order.money import line_cents
from cart_order.orders import confirm, lock_order, record, transition
from cart_order.schemas import CheckoutPreview, CheckoutPreviewRequest, CheckoutRequest, CheckoutResult
from cart_order.settings import get_settings

router = APIRouter(prefix="/v1/checkout", tags=["checkout"])


def _snapshot(wanted: dict[str, int], infos: dict[str, dict]) -> list[dict]:
    return [{"variant_id": v, "product_id": infos[v]["product_id"], "title": infos[v]["title"],
             "thumbnail_url": infos[v]["thumbnail_url"], "seller_id": infos[v]["seller_id"],
             "category_id": infos[v]["category_id"], "category_ids": infos[v]["category_ids"], "unit_price_cents": infos[v]["price_cents"],
             "quantity": q, "discount_cents": 0}
            for v, q in wanted.items()]


class Priced(NamedTuple):
    wanted: dict[str, int]
    items: list[dict]
    total: int
    coupon_id: str | None = None


def priced_cart(session: Session, user_id: str, expected_total_cents: int | None, catalog: Catalog, check=None,
                coupon_code: str | None = None) -> Priced:
    wanted = quantities(session, Owner(user_id=user_id))
    open_orders = session.scalar(select(func.count()).select_from(Order).where(
        Order.user_id == user_id, Order.status.in_(OPEN)))
    session.commit()  # trả kết nối DB trước khi gọi HTTP
    if not wanted:
        raise ProblemError(422, "CART_EMPTY", "Giỏ hàng trống")
    if open_orders >= get_settings().max_open_orders:
        raise ProblemError(429, "TOO_MANY_OPEN_ORDERS", "Bạn có nhiều đơn chưa thanh toán. Thanh toán hoặc hủy bớt rồi đặt tiếp.",
                           headers={"Retry-After": "60"})
    infos = catalog.variants(list(wanted))
    gone = [v for v in wanted if v not in infos]
    if gone:
        raise ProblemError(409, "ITEM_UNAVAILABLE", "Có sản phẩm không còn bán",
                           errors=[{"field": v, "code": "UNAVAILABLE"} for v in gone])
    items = _snapshot(wanted, infos)
    if check:
        check(items)  # khách duyệt giỏ theo giá chưa giảm
    coupon_id = None
    if coupon_code:
        coupon_id = coupons.apply(session, coupon_code, user_id, items).id
        session.commit()
    total = sum(map(line_cents, items))
    if expected_total_cents is not None and total != expected_total_cents:
        # US-1.7 AC3: khách phải thấy giá mới trước khi đặt
        raise ProblemError(409, "PRICE_CHANGED", "Giá vừa thay đổi, vui lòng xem lại tổng tiền",
                           errors=[{"field": "total_cents", "code": "PRICE_CHANGED", "value": total}])
    return Priced(wanted, items, total, coupon_id)


def _result(order: Order) -> CheckoutResult:
    return CheckoutResult(order_id=order.id, status=order.status, total_cents=order.total_cents,
                          payment_redirect_url=order.payment_url)


def create_order(session: Session, order: Order, wanted: dict[str, int]) -> ProblemError | None:
    """Tạo đơn, giữ hàng, trừ giỏ trong transaction đang mở. Hết hàng: đơn thành `REJECTED` và trả lỗi để caller ném."""
    owner, actor = Owner(user_id=order.user_id), Actor(**order.actor)
    cart = get_or_create(session, owner, lock=True)
    if quantities(session, owner) != wanted:
        raise ProblemError(409, "CART_CHANGED", "Giỏ hàng vừa thay đổi, vui lòng xem lại")
    session.add(order)
    session.flush()
    record(session, order, actor)
    savepoint = session.begin_nested()
    short = stock.reserve(session, order)
    if short:
        savepoint.rollback()  # nhả mọi dòng đã giữ của đơn này
        transition(session, order, "REJECTED", actor, "OUT_OF_STOCK")
        return ProblemError(409, "OUT_OF_STOCK", "Một số sản phẩm không đủ hàng", errors=[
            {"field": v, "code": "OUT_OF_STOCK", "available": left} for v, left in short.items()])
    savepoint.commit()
    if order.coupon_id:
        coupons.redeem(session, order)  # lỗi thì cả transaction bị bỏ: không có đơn, khách bỏ mã rồi đặt lại
    session.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    if order.payment_method == "cod":
        confirm(session, order, actor)
    return None


def _place(session: Session, body: CheckoutRequest, key: str, principal: Principal, catalog: Catalog, mandates: Mandates,
           request: dict) -> None:
    """Bước 1–2. Ném lỗi hết hàng sau khi đã lưu đơn `REJECTED`."""
    user_id = principal.user_id
    scope = f"checkout:{user_id}"
    try:
        priced = priced_cart(
            session, user_id, body.expected_total_cents, catalog,
            (lambda found: mandates.verify_cart(body.mandate_id, user_id, found)) if body.mandate_id else None, body.coupon_code)
    except ProblemError:
        # Request trùng khóa vừa xong và đã lấy hàng khỏi giỏ: trả kết quả của nó, không báo giỏ trống
        if find_key(session, key, scope=scope, request=request):
            return
        raise
    # Request trùng khóa chạy song song chờ ở đây tới khi request đầu commit
    claim = claim_key(session, key, scope=scope, request=request)
    if not claim.is_new:
        session.commit()
        return
    order = Order(id=f"ord_{uuid.uuid4().hex}", user_id=user_id, checkout_key=key, status="PENDING",
                  total_cents=priced.total, coupon_id=priced.coupon_id, currency="USD", items_snapshot=priced.items, shipping=body.address.model_dump(), version=1, refund_status="NONE",
                  payment_method=body.payment_method, actor=Actor(type="user", id=user_id).model_dump(),
                  expires_at=datetime.now(timezone.utc) + timedelta(minutes=get_settings().reservation_minutes))
    error = create_order(session, order, priced.wanted)
    if error:
        save_response(session, claim, 409, error.body())
    session.commit()
    if error:
        raise error


def _start_payment(session: Session, order_id: str, payments: Payments) -> Order:
    """Bước 3. Gọi lại an toàn: khóa của payment-sim suy ra từ mã đơn."""
    order = session.get(Order, order_id, populate_existing=True)
    amount, user_id = order.total_cents, order.user_id
    session.commit()
    try:
        payment = payments.create(order_id=order_id, user_id=user_id, provider="simulated", amount_cents=amount)
    except PaymentUnavailable as exc:
        # Hàng vẫn được giữ; gửi lại cùng Idempotency-Key là làm tiếp
        raise ProblemError(503, "PAYMENT_UNAVAILABLE", "Cổng thanh toán đang bận, thử lại sau ít giây",
                           headers={"Retry-After": "5"}) from exc
    order = lock_order(session, order_id)
    order.payment_id = order.payment_id or payment["id"]
    if order.status == "PENDING":
        order.payment_url = payment["redirect_url"]
        transition(session, order, "AWAITING_PAYMENT", Actor(**order.actor))
    elif order.status == "CANCELLED" and payment["status"] == "CREATED":
        session.commit()
        payments.cancel(order_id)  # job hết hạn đã hủy đơn trong lúc ta gọi thanh toán
        order = lock_order(session, order_id)
    return order


@router.post(":preview", response_model=CheckoutPreview)
def preview(body: CheckoutPreviewRequest, principal: Principal = Depends(require_user_actor),
            session: Session = Depends(db.session), catalog: Catalog = Depends(get_catalog)):
    """Tổng tiền nếu đặt bây giờ với mã này. Không giữ hàng hay giữ lượt mã."""
    priced = priced_cart(session, principal.user_id, None, catalog, coupon_code=body.coupon_code)
    discount = sum(i["discount_cents"] for i in priced.items)
    return CheckoutPreview(subtotal_cents=priced.total + discount, discount_cents=discount, total_cents=priced.total)


@router.post("", response_model=CheckoutResult, status_code=201)
def checkout(body: CheckoutRequest, key: str = Depends(idempotency_key),
             principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session),
             catalog: Catalog = Depends(get_catalog), payments: Payments = Depends(get_payments),
             mandates: Mandates = Depends(get_mandates)):
    # Bỏ trường trống để khóa của request gửi từ trước bản này vẫn khớp
    request, scope = body.model_dump(exclude_none=True), f"checkout:{principal.user_id}"
    claim = find_key(session, key, scope=scope, request=request)
    if claim is None:
        _place(session, body, key, principal, catalog, mandates, request)
        claim = find_key(session, key, scope=scope, request=request)
    if claim.done:
        return claim.replay()
    order = session.scalar(select(Order).where(Order.user_id == principal.user_id, Order.checkout_key == key))
    if order.status == "PENDING":
        order = _start_payment(session, order.id, payments)
    out = _result(order)
    save_response(session, claim, 201, out.model_dump())
    session.commit()
    return out
