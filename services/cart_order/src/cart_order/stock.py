"""Tồn kho (design doc 4.3). Mỗi thay đổi là một câu UPDATE nguyên tử và một event trong cùng transaction.

`available = on_hand - reserved`. Các dòng luôn được đổi theo thứ tự `variant_id`, nên hai đơn có
chung nhiều sản phẩm không khóa chéo nhau.
"""

from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cart_order.models import Order, Reservation, Stock

PRODUCER = "cart-order"
SYSTEM = Actor(type="system", id=PRODUCER)
LOW_STOCK = 5


def emit(session: Session, event: str, variant_id: str, quantity: int, available: int, version: int,
         order: Order | None = None, actor: Actor = SYSTEM) -> None:
    payload = {"variant_id": variant_id, "order_id": order.id if order else None, "quantity": quantity,
               "available": available, "stock_version": version}
    add_event(session, build_envelope(f"inventory.stock.{event}.v1", payload, producer=PRODUCER, actor=actor,
                                      user_id=order.user_id if order else None), key=variant_id)


def _change(session: Session, event: str, order: Order, variant_id: str, quantity: int, *,
            on_hand: int = 0, reserved: int = 0, only_if_available: bool = False) -> bool:
    stmt = update(Stock).where(Stock.variant_id == variant_id)
    if only_if_available:
        stmt = stmt.where(Stock.on_hand - Stock.reserved >= quantity)
    row = session.execute(
        stmt.values(on_hand=Stock.on_hand + on_hand * quantity, reserved=Stock.reserved + reserved * quantity,
                    version=Stock.version + 1)
        .returning(Stock.on_hand - Stock.reserved, Stock.version)
        .execution_options(synchronize_session=False)).one_or_none()
    if row is None:
        return False
    emit(session, event, variant_id, quantity, row[0], row[1], order)
    return True


def adjust(session: Session, variant_id: str, quantity: int, actor: Actor) -> int | None:
    """Người bán cộng/trừ tồn thực tế. Trả số tồn mới; None nếu sẽ thấp hơn số đang giữ cho đơn."""
    session.execute(insert(Stock).values(variant_id=variant_id, on_hand=0).on_conflict_do_nothing())
    row = session.execute(
        update(Stock).where(Stock.variant_id == variant_id, Stock.on_hand + quantity >= Stock.reserved)
        .values(on_hand=Stock.on_hand + quantity, version=Stock.version + 1)
        .returning(Stock.on_hand, Stock.reserved, Stock.version).execution_options(synchronize_session=False)).one_or_none()
    if row is None:
        return None
    emit(session, "adjusted", variant_id, quantity, row.on_hand - row.reserved, row.version, actor=actor)
    return row.on_hand


def reserve(session: Session, order: Order) -> dict[str, int]:
    """Giữ hàng cho mọi dòng. Trả {variant_id: số còn lại} của dòng thiếu; có dòng thiếu thì người gọi
    phải rollback về savepoint."""
    short: dict[str, int] = {}
    for item in sorted(order.items_snapshot, key=lambda i: i["variant_id"]):
        if _change(session, "reserved", order, item["variant_id"], item["quantity"], reserved=1, only_if_available=True):
            session.add(Reservation(order_id=order.id, variant_id=item["variant_id"], quantity=item["quantity"],
                                    status="HELD"))
        else:
            left = session.scalar(select(Stock.on_hand - Stock.reserved).where(Stock.variant_id == item["variant_id"]))
            short[item["variant_id"]] = max(left or 0, 0)
    return short


def _reservations(session: Session, order: Order, status: str) -> list[Reservation]:
    return list(session.scalars(select(Reservation).where(Reservation.order_id == order.id, Reservation.status == status)
                                .order_by(Reservation.variant_id)))


def commit(session: Session, order: Order) -> None:
    """Đơn xác nhận: trừ hẳn hàng đang giữ."""
    for r in _reservations(session, order, "HELD"):
        _change(session, "committed", order, r.variant_id, r.quantity, on_hand=-1, reserved=-1)
        r.status = "COMMITTED"


def release(session: Session, order: Order) -> None:
    """Đơn hủy: nhả hàng đang giữ, hoặc cộng lại hàng đã trừ (hủy sau khi xác nhận, trước khi giao)."""
    for r in _reservations(session, order, "HELD"):
        _change(session, "released", order, r.variant_id, r.quantity, reserved=-1)
        r.status = "RELEASED"
    for r in _reservations(session, order, "COMMITTED"):
        _change(session, "released", order, r.variant_id, r.quantity, on_hand=1)
        r.status = "RELEASED"


def levels(session: Session, variant_ids: list[str]) -> dict[str, int]:
    rows = session.execute(select(Stock.variant_id, Stock.on_hand - Stock.reserved)
                           .where(Stock.variant_id.in_(variant_ids))).all()
    found = dict(rows)
    return {v: found.get(v, 0) for v in variant_ids}


def availability(available: int) -> str:
    return "OUT_OF_STOCK" if available <= 0 else "LOW_STOCK" if available <= LOW_STOCK else "IN_STOCK"
