"""Tồn kho, đơn hàng và doanh số của người bán (US-3.4, US-3.7; design doc seller-center 4.1).

`seller_id` chỉ lấy từ token. Người bán chỉ thấy phần hàng của shop mình; đơn không có hàng của shop trả 404.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal

from ecom_common.auth import Principal, require_seller
from ecom_common.idempotency import claim_key, idempotency_key, save_response
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select, text, tuple_
from sqlalchemy.orm import Session

from cart_order import stock
from cart_order.clients import Catalog, get_catalog
from cart_order.db import db
from cart_order.models import Order, Shipment, Stock, StockAdjustment
from cart_order.orders import actor_of, lock_order, ship
from cart_order.schemas import Input, OrderItem, OrderStatus

router = APIRouter(prefix="/v1/seller", tags=["seller"])
read = require_seller("order:read")
write_stock = require_seller("seller:inventory:write")
own_hands = require_seller()
MAX_ADJUST = 10_000


class SellerStock(BaseModel):
    variant_id: str
    on_hand: int
    reserved: int = Field(description="Đang giữ cho đơn chưa thanh toán xong")
    available: int


class SellerStockList(BaseModel):
    items: list[SellerStock]


class StockAdjust(Input):
    quantity: Annotated[int, Field(ge=-MAX_ADJUST, le=MAX_ADJUST, strict=True, description="Số cộng thêm; âm là bớt đi")]
    reason: Literal["restock", "correction", "damaged"]

    @model_validator(mode="after")
    def _direction(self):
        if self.quantity == 0 or (self.reason == "restock" and self.quantity < 0) or (self.reason == "damaged" and self.quantity > 0):
            raise ValueError("số lượng không hợp với lý do")
        return self


class AdjustmentOut(BaseModel):
    id: int
    variant_id: str
    quantity: int
    reason: str
    on_hand_after: int
    by_agent: bool
    created_at: datetime


class AdjustmentList(BaseModel):
    items: list[AdjustmentOut]


class Recipient(BaseModel):
    """Chỉ đủ để giao hàng: không số điện thoại, email hay mã khách."""

    full_name: str
    line: str
    province: str


class SellerOrder(BaseModel):
    id: str
    status: OrderStatus
    shipped_at: datetime | None = Field(description="Lúc shop này gửi phần hàng của mình")
    can_ship: bool
    amount_cents: int = Field(description="Tiền khách trả cho hàng của shop, đã trừ mã giảm giá")
    currency: str
    payment_method: str
    items: list[OrderItem]
    created_at: datetime


class SellerOrderDetail(SellerOrder):
    shipping: Recipient | None = Field(description="null khi người gọi là agent")
    other_shops: bool = Field(description="Đơn còn hàng của shop khác; đơn chỉ chuyển sang đã gửi khi mọi shop gửi xong")


class SellerOrderList(BaseModel):
    items: list[SellerOrder]
    next_page_token: str | None = None


class DaySales(BaseModel):
    day: date
    units: int
    revenue_cents: int


class ProductSales(BaseModel):
    product_id: str
    variant_id: str
    title: str
    units: int
    revenue_cents: int


class Sales(BaseModel):
    days: int
    orders: int
    units: int
    revenue_cents: int
    currency: str = "USD"
    to_ship: int = Field(description="Số đơn đang chờ shop gửi")
    by_day: list[DaySales]
    by_product: list[ProductSales] = Field(description="Bán chạy nhất trước, tối đa 50")


def _own_variants(ids: list[str], principal: Principal, catalog: Catalog) -> list[str]:
    owners = catalog.owners(ids)
    return [v for v in ids if v in owners and owners[v]["seller_id"] == principal.seller_id]


@router.get("/stock", response_model=SellerStockList)
def get_stock(variant_ids: str = Query(description="Tối đa 100 ID, cách nhau dấu phẩy"), principal: Principal = Depends(read),
              session: Session = Depends(db.session), catalog: Catalog = Depends(get_catalog)):
    """Số thật, khác `GET /v1/stock` công khai. Biến thể của shop khác bị bỏ qua."""
    ids = list(dict.fromkeys(v for v in variant_ids.split(",") if v))
    if not 1 <= len(ids) <= 100:
        raise ProblemError(400, "INVALID_REQUEST", "Cần 1–100 ID", errors=[{"field": "variant_ids", "code": "COUNT_OUT_OF_RANGE"}])
    mine = _own_variants(ids, principal, catalog)
    found = {s.variant_id: s for s in session.scalars(select(Stock).where(Stock.variant_id.in_(mine)))}
    levels = {v: (found[v].on_hand, found[v].reserved) if v in found else (0, 0) for v in mine}
    return SellerStockList(items=[SellerStock(variant_id=v, on_hand=h, reserved=r, available=h - r) for v, (h, r) in levels.items()])


@router.post("/stock/{variant_id}:adjust", response_model=SellerStock)
def adjust_stock(body: StockAdjust, variant_id: str = Path(max_length=40), key: str = Depends(idempotency_key),
                 principal: Principal = Depends(write_stock), session: Session = Depends(db.session),
                 catalog: Catalog = Depends(get_catalog)):
    if not _own_variants([variant_id], principal, catalog):
        raise not_found("sản phẩm")
    claim = claim_key(session, key, scope=f"stock:{principal.seller_id}", request={"variant_id": variant_id, **body.model_dump()})
    if claim.done:
        return claim.replay()
    on_hand = stock.adjust(session, variant_id, body.quantity, actor_of(principal))
    if on_hand is None:
        raise ProblemError(409, "STOCK_BELOW_RESERVED", "Không bớt được: tồn kho sẽ thấp hơn số đang giữ cho đơn hàng")
    session.add(StockAdjustment(seller_id=principal.seller_id, variant_id=variant_id, quantity=body.quantity, reason=body.reason,
                                on_hand_after=on_hand, actor=principal.actor.model_dump()))
    reserved = session.scalar(select(Stock.reserved).where(Stock.variant_id == variant_id))
    out = SellerStock(variant_id=variant_id, on_hand=on_hand, reserved=reserved, available=on_hand - reserved)
    save_response(session, claim, 200, out.model_dump())
    session.commit()
    return out


@router.get("/stock/adjustments", response_model=AdjustmentList)
def list_adjustments(variant_id: str | None = None, limit: int = Query(default=50, ge=1, le=100),
                     principal: Principal = Depends(read), session: Session = Depends(db.session)):
    stmt = select(StockAdjustment).where(StockAdjustment.seller_id == principal.seller_id)
    if variant_id:
        stmt = stmt.where(StockAdjustment.variant_id == variant_id)
    return AdjustmentList(items=[AdjustmentOut(
        **{k: getattr(a, k) for k in AdjustmentOut.model_fields if k != "by_agent"}, by_agent=a.actor["type"] == "agent")
        for a in session.scalars(stmt.order_by(StockAdjustment.id.desc()).limit(limit))])


def _summary(order: Order, shipment: Shipment) -> dict:
    items = [i for i in order.items_snapshot if i["seller_id"] == shipment.seller_id]
    return {"id": order.id, "status": order.status, "shipped_at": shipment.shipped_at,
            "can_ship": order.status == "CONFIRMED" and shipment.shipped_at is None, "amount_cents": shipment.amount_cents,
            "currency": order.currency, "payment_method": order.payment_method, "created_at": shipment.created_at,
            "items": [OrderItem.of(i) for i in items]}


def _detail(order: Order, shipment: Shipment, principal: Principal) -> SellerOrderDetail:
    # Agent không nhận địa chỉ: nó sẽ vào prompt gửi ra nhà cung cấp LLM
    recipient = None if principal.is_agent else Recipient(**{k: order.shipping[k] for k in Recipient.model_fields})
    return SellerOrderDetail(**_summary(order, shipment), shipping=recipient, other_shops=any(
        i["seller_id"] != shipment.seller_id for i in order.items_snapshot))


def _mine(session: Session, order_id: str, principal: Principal) -> Shipment:
    shipment = session.get(Shipment, (order_id, principal.seller_id), populate_existing=True)
    if shipment is None:
        raise not_found("đơn hàng")
    return shipment


@router.get("/orders", response_model=SellerOrderList)
def list_orders(to_ship: bool = Query(default=False, description="Chỉ đơn đang chờ shop gửi"),
                page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                principal: Principal = Depends(read), session: Session = Depends(db.session)):
    stmt = select(Order, Shipment).join(Shipment).where(Shipment.seller_id == principal.seller_id)
    if to_ship:
        stmt = stmt.where(Shipment.shipped_at.is_(None), Order.status == "CONFIRMED")
    key = (Shipment.created_at, Shipment.order_id)
    if (after := decode_token(page_token, 2)) is not None:
        try:
            stmt = stmt.where(tuple_(*key) < tuple_(datetime.fromisoformat(after[0]), after[1]))
        except (TypeError, ValueError):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ") from None
    rows = session.execute(stmt.order_by(*(c.desc() for c in key)).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = encode_token(page[-1].Shipment.created_at.isoformat(), page[-1].Order.id) if len(rows) > page_size else None
    return SellerOrderList(items=[SellerOrder(**_summary(o, s)) for o, s in page], next_page_token=token)


@router.get("/orders/{order_id}", response_model=SellerOrderDetail)
def get_order(order_id: str, principal: Principal = Depends(read), session: Session = Depends(db.session)):
    shipment = _mine(session, order_id, principal)
    return _detail(session.get(Order, order_id), shipment, principal)


@router.post("/orders/{order_id}:ship", response_model=SellerOrderDetail)
def ship_order(order_id: str, principal: Principal = Depends(own_hands), session: Session = Depends(db.session)):
    """Shop đã gửi phần hàng của mình (US-3.7 AC2). Gọi lại không gây thêm việc gì."""
    _mine(session, order_id, principal)
    order = lock_order(session, order_id)
    shipment = _mine(session, order_id, principal)
    if shipment.shipped_at is None:
        try:
            ship(session, order, actor_of(principal), principal.seller_id)
        except ValueError:
            raise ProblemError(409, "NOT_SHIPPABLE", "Đơn đã hủy hoặc chưa sẵn sàng để gửi") from None
    out = _detail(order, shipment, principal)
    session.commit()
    return out


# Ngày theo UTC. Đơn hủy không tính là đã bán
SOLD = text("""
    SELECT (s.created_at AT TIME ZONE 'UTC')::date AS day, o.id AS order_id, i->>'product_id' AS product_id,
           i->>'variant_id' AS variant_id, i->>'title' AS title, (i->>'quantity')::int AS units,
           (i->>'quantity')::int * (i->>'unit_price_cents')::bigint - coalesce((i->>'discount_cents')::bigint, 0) AS revenue_cents
    FROM shipments s JOIN orders o ON o.id = s.order_id CROSS JOIN LATERAL jsonb_array_elements(o.items_snapshot) i
    WHERE s.seller_id = :seller AND i->>'seller_id' = :seller AND o.status <> 'CANCELLED' AND s.created_at >= :since
""")


@router.get("/sales", response_model=Sales)
def get_sales(days: int = Query(default=30, ge=1, le=365), principal: Principal = Depends(read),
              session: Session = Depends(db.session)):
    today = datetime.now(timezone.utc).date()
    first = today - timedelta(days=days - 1)
    rows = session.execute(SOLD, {"seller": principal.seller_id, "since": datetime.combine(first, datetime.min.time(), timezone.utc)}).all()
    by_day = {first + timedelta(days=i): [0, 0] for i in range(days)}
    by_product: dict[str, ProductSales] = {}
    for r in rows:
        day = by_day.setdefault(r.day, [0, 0])
        day[0] += r.units
        day[1] += r.revenue_cents
        p = by_product.setdefault(r.variant_id, ProductSales(product_id=r.product_id, variant_id=r.variant_id, title=r.title, units=0, revenue_cents=0))
        p.units += r.units
        p.revenue_cents += r.revenue_cents
    to_ship = session.scalar(select(func.count()).select_from(Shipment).join(Order).where(
        Shipment.seller_id == principal.seller_id, Shipment.shipped_at.is_(None), Order.status == "CONFIRMED"))
    return Sales(days=days, orders=len({r.order_id for r in rows}), units=sum(r.units for r in rows),
                 revenue_cents=sum(r.revenue_cents for r in rows), to_ship=to_ship,
                 by_day=[DaySales(day=d, units=u, revenue_cents=c) for d, (u, c) in sorted(by_day.items())],
                 by_product=sorted(by_product.values(), key=lambda p: (-p.units, p.variant_id))[:50])
