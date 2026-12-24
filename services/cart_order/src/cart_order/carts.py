"""API giỏ hàng. Khách chưa đăng nhập: BFF gọi bằng service account + `X-Anonymous-Id` (US-1.6)."""

import uuid
from dataclasses import dataclass
from typing import Annotated

from ecom_common.auth import AuthError, Principal, current_principal, require_scope, require_user_actor
from ecom_common.delegation import require_delegation
from ecom_common.idempotency import claim_key, idempotency_key
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Header
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cart_order import stock
from cart_order.clients import Catalog, get_catalog
from cart_order.db import db
from cart_order.models import Cart, CartItem, Order
from cart_order.schemas import (
    MAX_LINES,
    MAX_QUANTITY,
    CartItemAdd,
    CartItemPatch,
    CartLine,
    CartOut,
    CartRestore,
    VariantId,
)

router = APIRouter(prefix="/v1/carts", tags=["carts"])
STOREFRONT_BFF = "svc-storefront"
# Chỉ ràng buộc token agent; khách và cửa hàng đi qua bình thường
AGENT_READ = [Depends(require_scope("cart:read"))]
AGENT_WRITE = [Depends(require_scope("cart:write")), Depends(require_delegation(2))]
# Chuỗi ngẫu nhiên BFF giữ trong cookie httpOnly; biết nó là sở hữu giỏ, nên phải đủ dài
AnonymousId = Annotated[str | None, Header(alias="X-Anonymous-Id", pattern=r"^[0-9a-f]{32,64}$")]


@dataclass(frozen=True)
class Owner:
    user_id: str | None = None
    anonymous_id: str | None = None

    @property
    def condition(self):
        return Cart.user_id == self.user_id if self.user_id else Cart.anonymous_id == self.anonymous_id


def cart_owner(principal: Principal = Depends(current_principal), anonymous_id: AnonymousId = None) -> Owner:
    if principal.actor.type in ("user", "agent"):  # agent: `sub` vẫn là khách
        return Owner(user_id=principal.user_id)
    if principal.actor.type == "service" and principal.actor.id == STOREFRONT_BFF:
        if not anonymous_id:
            raise ProblemError(400, "ANONYMOUS_ID_REQUIRED", "Thiếu X-Anonymous-Id")
        return Owner(anonymous_id=anonymous_id)
    raise AuthError(403, "USER_TOKEN_REQUIRED", "Giỏ hàng chỉ nhận token của khách hoặc của cửa hàng")


def get_or_create(session: Session, owner: Owner, *, lock: bool = False) -> Cart:
    session.execute(insert(Cart).values(id=f"crt_{uuid.uuid4().hex}", user_id=owner.user_id,
                                        anonymous_id=owner.anonymous_id).on_conflict_do_nothing())
    stmt = select(Cart).where(owner.condition)
    return session.scalars(stmt.with_for_update() if lock else stmt).one()


def quantities(session: Session, owner: Owner) -> dict[str, int]:
    return dict(session.execute(select(CartItem.variant_id, CartItem.quantity).join(Cart, Cart.id == CartItem.cart_id)
                                .where(owner.condition).order_by(CartItem.added_at, CartItem.variant_id)).all())


def render(session: Session, owner: Owner, catalog: Catalog) -> CartOut:
    wanted = quantities(session, owner)
    levels = stock.levels(session, list(wanted))
    session.commit()  # trả kết nối DB trước khi gọi HTTP
    infos = catalog.variants(list(wanted))
    lines = []
    for variant_id, quantity in wanted.items():
        info = infos.get(variant_id)
        left = levels[variant_id] if info else 0  # ngừng bán = không mua được
        price = info["price_cents"] if info else 0
        lines.append(CartLine(
            variant_id=variant_id, product_id=info and info["product_id"],
            title=info["title"] if info else "Sản phẩm không còn bán", thumbnail_url=info and info["thumbnail_url"],
            unit_price_cents=price, quantity=quantity, line_total_cents=price * quantity,
            availability=stock.availability(left), available=min(max(left, 0), MAX_QUANTITY)))
    return CartOut(items=lines, item_count=sum(i.quantity for i in lines), total_cents=sum(i.line_total_cents for i in lines))


def _touch(cart: Cart) -> None:
    cart.updated_at = func.now()


def put_items(session: Session, cart: Cart, items: dict[str, int], *, add: bool) -> None:
    """`add`: cộng dồn (chặn ở 10); ngược lại lấy số lớn hơn giữa giỏ và `items`."""
    count = session.scalar(select(func.count()).select_from(CartItem).where(CartItem.cart_id == cart.id))
    for variant_id, quantity in items.items():
        current = session.get(CartItem, (cart.id, variant_id))
        if current:
            current.quantity = min(current.quantity + quantity if add else max(current.quantity, quantity), MAX_QUANTITY)
        elif count < MAX_LINES:
            session.add(CartItem(cart_id=cart.id, variant_id=variant_id, quantity=min(quantity, MAX_QUANTITY)))
            count += 1
    _touch(cart)


@router.get("/me", response_model=CartOut, dependencies=AGENT_READ)
def get_cart(owner: Owner = Depends(cart_owner), session: Session = Depends(db.session),
             catalog: Catalog = Depends(get_catalog)):
    return render(session, owner, catalog)


def agent_key(principal: Principal = Depends(current_principal),
              key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> str | None:
    """Agent gọi lại khi không rõ lần trước đã xong chưa, nên bắt buộc có khóa; khách bấm trên trang thì không."""
    return idempotency_key(key) if key or principal.is_agent else None


@router.post("/me/items", response_model=CartOut, dependencies=AGENT_WRITE)
def add_item(body: CartItemAdd, owner: Owner = Depends(cart_owner), key: str | None = Depends(agent_key),
             session: Session = Depends(db.session), catalog: Catalog = Depends(get_catalog)):
    if key and not claim_key(session, key, scope=f"cart:{owner.user_id or owner.anonymous_id}", request=body.model_dump()).is_new:
        return render(session, owner, catalog)  # đã cộng ở lần gọi trước
    if body.variant_id not in catalog.variants([body.variant_id]):
        raise not_found("sản phẩm")
    if stock.levels(session, [body.variant_id])[body.variant_id] <= 0:
        raise ProblemError(409, "OUT_OF_STOCK", "Sản phẩm đã hết hàng")
    cart = get_or_create(session, owner, lock=True)
    current = session.get(CartItem, (cart.id, body.variant_id))
    if (current.quantity if current else 0) + body.quantity > MAX_QUANTITY:
        raise ProblemError(422, "MAX_QUANTITY", f"Mỗi sản phẩm tối đa {MAX_QUANTITY} cái",
                           errors=[{"field": "quantity", "code": "MAX_EXCEEDED"}])
    if current is None and len(quantities(session, owner)) >= MAX_LINES:
        raise ProblemError(422, "CART_FULL", f"Giỏ tối đa {MAX_LINES} sản phẩm khác nhau")
    put_items(session, cart, {body.variant_id: body.quantity}, add=True)
    session.commit()
    return render(session, owner, catalog)


@router.patch("/me/items/{variant_id}", response_model=CartOut, dependencies=AGENT_WRITE)
def set_quantity(variant_id: VariantId, body: CartItemPatch, owner: Owner = Depends(cart_owner),
                 session: Session = Depends(db.session), catalog: Catalog = Depends(get_catalog)):
    cart = get_or_create(session, owner, lock=True)
    item = session.get(CartItem, (cart.id, variant_id))
    if item is None:
        raise not_found("sản phẩm trong giỏ")
    item.quantity = body.quantity
    _touch(cart)
    session.commit()
    return render(session, owner, catalog)


@router.delete("/me/items/{variant_id}", response_model=CartOut, dependencies=AGENT_WRITE)
def remove_item(variant_id: VariantId, owner: Owner = Depends(cart_owner), session: Session = Depends(db.session),
                catalog: Catalog = Depends(get_catalog)):
    cart = get_or_create(session, owner, lock=True)
    session.execute(delete(CartItem).where(CartItem.cart_id == cart.id, CartItem.variant_id == variant_id))
    _touch(cart)
    session.commit()
    return render(session, owner, catalog)


@router.post("/me:merge", response_model=CartOut)
def merge_cart(anonymous_id: AnonymousId = None, principal: Principal = Depends(require_user_actor),
               session: Session = Depends(db.session), catalog: Catalog = Depends(get_catalog)):
    """Gộp giỏ khách vào giỏ tài khoản sau khi đăng nhập (US-1.6 AC1).

    Giỏ khách bị xóa trong cùng transaction, nên gọi lại không cộng hai lần.
    """
    owner = Owner(user_id=principal.user_id)
    guest = session.scalar(select(Cart).where(Cart.anonymous_id == anonymous_id).with_for_update()) if anonymous_id else None
    if guest is not None:
        items = quantities(session, Owner(anonymous_id=anonymous_id))
        put_items(session, get_or_create(session, owner, lock=True), items, add=True)
        session.execute(delete(CartItem).where(CartItem.cart_id == guest.id))
        session.delete(guest)
        session.commit()
    return render(session, owner, catalog)


@router.post("/me:restore", response_model=CartOut)
def restore_cart(body: CartRestore, principal: Principal = Depends(require_user_actor),
                 session: Session = Depends(db.session), catalog: Catalog = Depends(get_catalog)):
    """"Thanh toán lại": đưa hàng của đơn hủy/bị từ chối về giỏ (US-1.10 AC1). Gọi lại không cộng dồn."""
    order = session.get(Order, body.order_id)
    if order is None or order.user_id != principal.user_id:
        raise not_found("đơn hàng")
    if order.status not in ("CANCELLED", "REJECTED"):
        raise ProblemError(409, "ORDER_ACTIVE", "Đơn này vẫn đang được xử lý")
    owner = Owner(user_id=principal.user_id)
    put_items(session, get_or_create(session, owner, lock=True),
              {i["variant_id"]: i["quantity"] for i in order.items_snapshot}, add=False)
    session.commit()
    return render(session, owner, catalog)
