"""API đơn hàng và tồn kho (design doc 4.4)."""

from datetime import datetime

from ecom_common.auth import AuthError, Principal, current_principal, require_role, require_scope, require_service, require_user_actor
from ecom_common.delegation import require_delegation
from ecom_common.idempotency import claim_key, idempotency_key, save_response
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from ecom_events.envelope import Actor
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session, object_session

from cart_order import returns, stock
from cart_order.clients import Payments, PaymentUnavailable, get_payments
from cart_order.db import db
from cart_order.models import OPEN, Order
from cart_order.orders import actor_of, any_shipped, cancel, lock_order, ship, transition
from cart_order.saga import settle_order
from cart_order.schemas import (
    MAX_QUANTITY,
    Address,
    InternalOrder,
    OrderDetail,
    OrderItem,
    OrderList,
    OrderSummary,
    Returnable,
    StatusChange,
    StockLevel,
    StockList,
)

router = APIRouter(prefix="/v1", tags=["orders"])
AGENT_READ = [Depends(require_scope("order:read"))]
AGENT_CANCEL = [Depends(require_scope("order:cancel")), Depends(require_delegation(2))]
CANCELLABLE = (*OPEN, "CONFIRMED")


def _summary(o: Order) -> dict:
    return {"id": o.id, "status": o.status, "total_cents": o.total_cents, "discount_cents": sum(i.get("discount_cents", 0) for i in o.items_snapshot), "currency": o.currency,
            "item_count": sum(i["quantity"] for i in o.items_snapshot), "created_at": o.created_at,
            "items": [OrderItem.of(i) for i in o.items_snapshot]}


def current_customer(principal: Principal = Depends(current_principal)) -> Principal:
    """Khách, hoặc agent làm thay khách; service account không có đơn nào của mình."""
    if principal.actor.type == "service":
        raise AuthError(403, "USER_TOKEN_REQUIRED", "Đơn hàng chỉ nhận token của khách")
    return principal


def _detail(o: Order, principal: Principal) -> OrderDetail:
    # Địa chỉ và link thanh toán không đưa cho agent: chúng sẽ vào prompt gửi ra nhà cung cấp LLM
    private = not principal.is_agent
    return OrderDetail(
        **_summary(o), shipping=Address(**o.shipping) if private else None, payment_method=o.payment_method,
        payment_redirect_url=o.payment_url if private else None, refund_status=o.refund_status, cancel_reason=o.cancel_reason,
        cancellable=o.status in CANCELLABLE and not any_shipped(object_session(o), o.id), placed_by_agent=o.actor.get("type") == "agent",
        mandate_id=o.mandate_id, expires_at=o.expires_at,
        return_until=returns.window_end(o),
        returnable=[Returnable(variant_id=v, quantity=q) for v, q in returns.returnable(object_session(o), o).items()],
        history=[StatusChange(status=h.status, reason=h.reason, at=h.at) for h in o.history])


def _own(session: Session, order_id: str, principal: Principal) -> Order:
    """Đơn của người khác cũng trả 404, không để lộ là có đơn đó (C6)."""
    order = session.get(Order, order_id)
    if order is None or order.user_id != principal.user_id:
        raise not_found("đơn hàng")
    return order


@router.get("/orders", response_model=OrderList, dependencies=AGENT_READ)
def list_orders(page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                principal: Principal = Depends(current_customer), session: Session = Depends(db.session)):
    stmt = select(Order).where(Order.user_id == principal.user_id)
    if (after := decode_token(page_token, 2)) is not None:
        try:
            stmt = stmt.where(tuple_(Order.created_at, Order.id) < tuple_(datetime.fromisoformat(after[0]), after[1]))
        except (TypeError, ValueError):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ") from None
    rows = session.scalars(stmt.order_by(Order.created_at.desc(), Order.id.desc()).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = encode_token(page[-1].created_at.isoformat(), page[-1].id) if len(rows) > page_size else None
    return OrderList(items=[OrderSummary(**_summary(o)) for o in page], next_page_token=token)


@router.get("/orders/{order_id}", response_model=OrderDetail, dependencies=AGENT_READ)
def get_order(order_id: str, principal: Principal = Depends(current_customer), session: Session = Depends(db.session)):
    return _detail(_own(session, order_id, principal), principal)


@router.post("/orders/{order_id}:cancel", response_model=OrderDetail, dependencies=AGENT_CANCEL)
def cancel_order(order_id: str, background: BackgroundTasks, key: str = Depends(idempotency_key),
                 principal: Principal = Depends(current_customer), session: Session = Depends(db.session),
                 payments: Payments = Depends(get_payments)):
    """Hủy trước khi giao (US-1.11). Đã trả tiền thì hoàn."""
    order = _own(session, order_id, principal)
    waiting = order.status in OPEN and order.payment_method != "cod"
    session.commit()
    payment = None
    if waiting:
        # Đóng giao dịch trước: khách đã kịp trả thì phải biết để hoàn tiền
        try:
            payment = payments.cancel(order_id)
        except PaymentUnavailable as exc:
            raise ProblemError(503, "PAYMENT_UNAVAILABLE", "Chưa hủy được, thử lại sau ít giây",
                               headers={"Retry-After": "5"}) from exc
    # Kết quả lưu cho khách có địa chỉ, nên khách và agent không dùng chung khóa
    caller = f":{principal.actor.id}" if principal.is_agent else ""
    claim = claim_key(session, key, scope=f"cancel:{principal.user_id}{caller}", request={"order_id": order_id})
    if claim.done:
        return claim.replay()
    order = lock_order(session, order_id)
    if order.status in CANCELLABLE and not any_shipped(session, order_id):  # một shop đã gửi thì không hủy được nữa
        if payment:
            order.payment_id = payment["id"]
        paid = order.payment_method != "cod" and (
            order.status == "CONFIRMED" or bool(payment and payment["status"] == "SUCCEEDED"))
        cancel(session, order, "USER_CANCELLED", actor_of(principal), paid=paid)
        if paid:
            background.add_task(settle_order, order_id)  # lỗi thì job settle-payments làm tiếp
    elif order.status != "CANCELLED":
        raise ProblemError(409, "NOT_CANCELLABLE", "Đơn đã giao cho vận chuyển hoặc đã kết thúc")
    session.flush()
    session.refresh(order)
    out = _detail(order, principal)
    save_response(session, claim, 200, out.model_dump(mode="json"))
    session.commit()
    return out


@router.post("/orders/{order_id}:complete", response_model=OrderDetail)
def complete_order(order_id: str, key: str = Depends(idempotency_key), principal: Principal = Depends(require_user_actor),
                   session: Session = Depends(db.session)):
    """Khách bấm "Đã nhận được hàng" (US-3.13 AC1): tiền chuyển cho người bán, nên agent không được bấm thay."""
    _own(session, order_id, principal)
    claim = claim_key(session, key, scope=f"complete:{principal.user_id}", request={"order_id": order_id})
    if claim.done:
        return claim.replay()
    order = lock_order(session, order_id)
    if order.status == "DELIVERED":
        if returns.open_returns(session, [order_id]):
            raise ProblemError(409, "RETURN_OPEN", "Đơn đang có yêu cầu trả hàng, chờ xử lý xong")
        transition(session, order, "COMPLETED", actor_of(principal))
    elif order.status != "COMPLETED":
        raise ProblemError(409, "NOT_DELIVERED", "Đơn chưa được giao")
    session.flush()
    session.refresh(order)
    out = _detail(order, principal)
    save_response(session, claim, 200, out.model_dump(mode="json"))
    session.commit()
    return out


def _fulfil(order_id: str, to: str, principal: Principal, session: Session) -> Order:
    order = lock_order(session, order_id)
    if order is None:
        raise not_found("đơn hàng")
    if order.status != to:
        try:
            actor = Actor(type="user", id=principal.user_id)
            ship(session, order, actor) if to == "SHIPPED" else transition(session, order, to, actor)
        except ValueError:
            raise ProblemError(409, "INVALID_TRANSITION", f"Đơn đang ở trạng thái {order.status}") from None
        session.flush()
        session.refresh(order)
    return order


@router.post("/orders/{order_id}:ship", response_model=OrderSummary)
def ship_order(order_id: str, principal: Principal = Depends(require_role("ops", "admin")),
               session: Session = Depends(db.session)):
    order = _fulfil(order_id, "SHIPPED", principal, session)
    session.commit()
    return OrderSummary(**_summary(order))


@router.post("/orders/{order_id}:deliver", response_model=OrderSummary)
def deliver_order(order_id: str, background: BackgroundTasks, principal: Principal = Depends(require_role("ops", "admin")),
                  session: Session = Depends(db.session)):
    order = _fulfil(order_id, "DELIVERED", principal, session)
    session.commit()
    background.add_task(settle_order, order_id)  # COD: ghi nhận tiền đã thu
    return OrderSummary(**_summary(order))


@router.get("/internal/orders/{order_id}/items", response_model=InternalOrder,
            dependencies=[Depends(require_service("svc-review"))])
def internal_order(order_id: str, session: Session = Depends(db.session)):
    """Cho service review kiểm "đã mua"; không có địa chỉ, giá hay thanh toán."""
    order = session.get(Order, order_id)
    if order is None:
        raise not_found("đơn hàng")
    return InternalOrder(order_id=order.id, user_id=order.user_id, status=order.status,
                         product_ids=[i["product_id"] for i in order.items_snapshot])


@router.get("/stock", response_model=StockList)
def get_stock(variant_ids: str = Query(description="Tối đa 100 ID, cách nhau dấu phẩy"),
              session: Session = Depends(db.session)):
    """Công khai như catalog. Chỉ cho biết tới 10 cái, không lộ tồn kho thật."""
    ids = list(dict.fromkeys(v for v in variant_ids.split(",") if v))
    if not 1 <= len(ids) <= 100:
        raise ProblemError(400, "INVALID_REQUEST", "Cần 1–100 ID", errors=[{"field": "variant_ids", "code": "COUNT_OUT_OF_RANGE"}])
    return StockList(items=[StockLevel(variant_id=v, availability=stock.availability(n), available=min(max(n, 0), MAX_QUANTITY))
                            for v, n in stock.levels(session, ids).items()])
