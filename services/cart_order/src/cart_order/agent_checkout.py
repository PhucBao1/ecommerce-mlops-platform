"""`POST /v1/checkout:by-mandate` — agent đặt đơn COD trong hạn mức khách đã duyệt (delegation-and-mandates 4.3).

Hai DB khác nhau nên không có transaction chung. Thứ tự: ghi `mandate_holds` → xin phép identity → tạo đơn.
Chết ở giữa thì còn dòng `PENDING` không có đơn, và `release_mandates` trả lại hạn mức. Bước tạo đơn khóa đúng
dòng đó, nên một đơn không thể vừa được tạo vừa bị trả hạn mức.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from ecom_common.auth import Principal, require_scope
from ecom_common.delegation import require_delegation
from ecom_common.idempotency import claim_key, find_key, idempotency_key, save_response
from ecom_common.problems import ProblemError
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cart_order.checkout import create_order, priced_cart
from cart_order.clients import Catalog, Mandates, MandateUnavailable, get_catalog, get_mandates
from cart_order.db import db
from cart_order.models import MandateHold, Order
from cart_order.orders import actor_of
from cart_order.schemas import AgentCheckoutRequest, CheckoutResult

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["checkout"])
ABANDONED_AFTER = timedelta(minutes=2)  # dài hơn nhiều so với một request


def _hold(session: Session, order_id: str) -> MandateHold:
    return session.scalar(select(MandateHold).where(MandateHold.order_id == order_id).with_for_update()
                          .execution_options(populate_existing=True))


def _give_back(session: Session, order_id: str, mandates: Mandates) -> None:
    """Đơn không thành. Không trả được ngay thì job làm tiếp."""
    session.rollback()
    hold = _hold(session, order_id)
    if hold.status == "PENDING":
        hold.status = "RELEASING"
    user_id, releasing = hold.user_id, hold.status == "RELEASING"
    session.commit()
    if releasing:
        _release(session, order_id, user_id, mandates)


def _release(session: Session, order_id: str, user_id: str, mandates: Mandates) -> bool:
    try:
        mandates.release(order_id, user_id)
    except MandateUnavailable as exc:
        logger.warning("mandate_release_failed", extra={"order_id": order_id, "error": str(exc)})
        return False
    _hold(session, order_id).status = "RELEASED"
    session.commit()
    return True


@router.post("/checkout:by-mandate", response_model=CheckoutResult, status_code=201,
             dependencies=[Depends(require_scope("checkout:request"))])
def checkout_by_mandate(body: AgentCheckoutRequest, key: str = Depends(idempotency_key),
                        principal: Principal = Depends(require_delegation(4, fresh=True)), session: Session = Depends(db.session),
                        catalog: Catalog = Depends(get_catalog), mandates: Mandates = Depends(get_mandates)):
    if not principal.is_agent:
        raise ProblemError(403, "AGENT_TOKEN_REQUIRED", "Endpoint này dành cho agent; khách dùng /v1/checkout")
    user_id, scope, request = principal.user_id, f"agent-checkout:{principal.user_id}", body.model_dump()
    if claim := find_key(session, key, scope=scope, request=request):
        return claim.replay()  # khóa, đơn và kết quả được ghi cùng transaction nên có khóa là có kết quả
    # Mã đơn suy từ khóa: gửi lại cùng khóa thì identity nhận ra đúng đơn cũ
    order_id = f"ord_{uuid.uuid5(uuid.NAMESPACE_URL, f'ecom:agent-order:{user_id}:{key}').hex}"
    wanted, items, total, _ = priced_cart(session, user_id, body.expected_total_cents, catalog)
    session.execute(insert(MandateHold).values(order_id=order_id, user_id=user_id, status="PENDING").on_conflict_do_nothing())
    session.commit()
    try:
        granted = mandates.authorize(body.mandate_id, order_id=order_id, user_id=user_id, agent=principal.actor.id, items=items)
    except MandateUnavailable as exc:
        raise ProblemError(503, "MANDATE_UNAVAILABLE", "Chưa kiểm được hạn mức, thử lại sau", headers={"Retry-After": "5"}) from exc
    except ProblemError:
        _give_back(session, order_id, mandates)
        raise
    try:
        hold = _hold(session, order_id)
        if claim := find_key(session, key, scope=scope, request=request):
            session.commit()
            return claim.replay()  # request trùng khóa chạy song song đã xong trước
        if hold.status != "PENDING":
            raise ProblemError(409, "REQUEST_EXPIRED", "Yêu cầu đặt đơn này đã hết hiệu lực, hãy đặt lại")
        claim = claim_key(session, key, scope=scope, request=request)
        order = Order(id=order_id, user_id=user_id, checkout_key=key, mandate_id=granted["mandate_id"], status="PENDING",
                      total_cents=total, currency="USD", items_snapshot=items, shipping=granted["address"], version=1,
                      refund_status="NONE", payment_method="cod", actor=actor_of(principal).model_dump())
        error = create_order(session, order, wanted)
        out = CheckoutResult(order_id=order_id, status=order.status, total_cents=total, payment_redirect_url=None)
        save_response(session, claim, error.status if error else 201, error.body() if error else out.model_dump())
        hold.status = "RELEASING" if error else "PLACED"
        session.commit()
    except ProblemError:
        _give_back(session, order_id, mandates)
        raise
    if error:
        _release(session, order_id, user_id, mandates)
        raise error
    return out


def release_mandates(limit: int = 100) -> int:
    """Job nền: trả hạn mức của các lần đặt dở dang (US-2.5 AC4)."""
    done = 0
    with db.factory() as session:
        for hold in session.scalars(select(MandateHold).where(
                MandateHold.status == "PENDING", MandateHold.created_at < datetime.now(timezone.utc) - ABANDONED_AFTER)
                .limit(limit).with_for_update(skip_locked=True)):
            hold.status = "RELEASING"
        session.commit()
        for order_id, user_id in session.execute(select(MandateHold.order_id, MandateHold.user_id)
                                                 .where(MandateHold.status == "RELEASING").limit(limit)).all():
            done += _release(session, order_id, user_id, get_mandates())
    return done
