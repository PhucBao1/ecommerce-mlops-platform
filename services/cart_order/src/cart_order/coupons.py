"""Mã giảm giá (US-3.9, design doc promotion-uplift 4.1). Shop tạo mã chịu tiền giảm, nên mã chỉ giảm hàng của shop đó."""

from datetime import datetime, timezone

from ecom_common.problems import ProblemError
from sqlalchemy import and_, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cart_order.models import Coupon, CouponRedemption, Order
from cart_order.money import line_cents, split

EXHAUSTED = ("COUPON_EXHAUSTED", "Mã đã hết lượt dùng")
USED = ("COUPON_ALREADY_USED", "Bạn đã dùng mã này rồi")


def problem(code: str, title: str, **extra) -> ProblemError:
    return ProblemError(409, code, title, errors=[{"field": "coupon_code", "code": code, **extra}])


def apply(session: Session, code: str, user_id: str, items: list[dict]) -> Coupon:
    """Kiểm mã và ghi `discount_cents` vào các dòng được giảm. Chưa giữ lượt, xem `redeem`."""
    coupon = session.scalar(select(Coupon).where(Coupon.code == code))
    now = datetime.now(timezone.utc)
    if coupon is None or now < coupon.starts_at:
        raise problem("COUPON_NOT_FOUND", "Không có mã này")
    if now >= coupon.ends_at:
        raise problem("COUPON_EXPIRED", "Mã đã hết hạn")
    if coupon.redeemed_count >= coupon.max_redemptions:
        raise problem(*EXHAUSTED)
    if session.scalar(select(CouponRedemption.order_id).where(
            CouponRedemption.coupon_id == coupon.id, CouponRedemption.user_id == user_id, CouponRedemption.released_at.is_(None))):
        raise problem(*USED)
    mine = [i for i in items if i["seller_id"] == coupon.seller_id]
    subtotal = sum(map(line_cents, mine))
    if not mine:
        raise problem("COUPON_NOT_APPLICABLE", "Mã không áp dụng cho sản phẩm trong giỏ")
    if subtotal < coupon.min_order_cents:
        raise problem("COUPON_MIN_ORDER", "Chưa đủ giá trị tối thiểu để dùng mã", min=coupon.min_order_cents, value=subtotal)
    discount = coupon.value if coupon.kind == "amount" else subtotal * coupon.value // 100
    discount = min(discount, coupon.max_discount_cents or discount)
    for item, part in zip(mine, split(discount, [line_cents(i) for i in mine])):
        item["discount_cents"] = part
    return coupon


def redeem(session: Session, order: Order) -> None:
    """Lấy một lượt trong transaction tạo đơn. Gọi **sau** khi giữ hàng: hủy đơn cũng khóa kho trước rồi mới tới mã."""
    taken = session.execute(update(Coupon).where(
        Coupon.id == order.coupon_id, Coupon.redeemed_count < Coupon.max_redemptions, Coupon.ends_at > func.now())
        .values(redeemed_count=Coupon.redeemed_count + 1))
    if taken.rowcount == 0:
        raise problem(*EXHAUSTED)
    added = session.execute(insert(CouponRedemption).values(
        order_id=order.id, coupon_id=order.coupon_id, user_id=order.user_id,
        discount_cents=sum(i["discount_cents"] for i in order.items_snapshot)).on_conflict_do_nothing())
    if added.rowcount == 0:
        raise problem(*USED)


def release(session: Session, order: Order) -> None:
    """Đơn hủy thì trả lượt (US-3.9 AC2). Gọi lại không trả hai lần."""
    if order.coupon_id is None:
        return
    given_back = session.execute(update(CouponRedemption).where(and_(
        CouponRedemption.order_id == order.id, CouponRedemption.released_at.is_(None))).values(released_at=func.now()))
    if given_back.rowcount:
        session.execute(update(Coupon).where(Coupon.id == order.coupon_id).values(redeemed_count=Coupon.redeemed_count - 1))
