"""Hợp đồng API (docs/reference/openapi/cart-order.json)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MAX_QUANTITY = 10  # mỗi dòng (C4)
MAX_LINES = 50
Availability = Literal["IN_STOCK", "LOW_STOCK", "OUT_OF_STOCK"]
OrderStatus = Literal["PENDING", "REJECTED", "AWAITING_PAYMENT", "CONFIRMED", "SHIPPED", "DELIVERED", "COMPLETED", "CANCELLED"]
PaymentMethod = Literal["simulated", "cod"]
VariantId = Annotated[str, StringConstraints(pattern=r"^var_[0-9a-zA-Z_-]{1,36}$")]
CouponCode = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[0-9A-Za-z]{4,20}$")]
Quantity = Annotated[int, Field(ge=1, le=MAX_QUANTITY, strict=True)]


def _text(low: int, high: int):
    return StringConstraints(strip_whitespace=True, min_length=low, max_length=high)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")  # `user_id`, giá trong body → 400 (C1, C3)


class CartItemAdd(Input):
    variant_id: VariantId
    quantity: Quantity = 1


class CartItemPatch(Input):
    quantity: Quantity


class CartRestore(Input):
    order_id: str = Field(max_length=40)


class CartLine(BaseModel):
    variant_id: str
    product_id: str | None
    title: str
    thumbnail_url: str | None
    unit_price_cents: int
    quantity: int
    line_total_cents: int
    availability: Availability
    available: int = Field(description="Số còn mua được, chặn trên ở 10")


class CartOut(BaseModel):
    items: list[CartLine]
    item_count: int
    total_cents: int
    currency: str = "USD"


class Address(Input):
    full_name: Annotated[str, _text(2, 100)]
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{8,15}$")]
    line: Annotated[str, _text(5, 200)]
    province: Annotated[str, _text(2, 100)]


class CheckoutRequest(Input):
    address: Address
    payment_method: PaymentMethod
    expected_total_cents: int = Field(ge=0, description="Tổng tiền khách đang thấy; lệch với server → 409 PRICE_CHANGED")
    mandate_id: Annotated[str, StringConstraints(pattern=r"^mnd_[0-9a-f]{32}$")] | None = Field(
        default=None, description="Giỏ do trợ lý chọn mà khách đã duyệt (chế độ 3); giỏ hoặc giá đã đổi → 409, phải duyệt lại")
    coupon_code: CouponCode | None = None


class CheckoutPreviewRequest(Input):
    coupon_code: CouponCode


class CheckoutPreview(BaseModel):
    subtotal_cents: int
    discount_cents: int
    total_cents: int
    currency: str = "USD"


class AgentCheckoutRequest(Input):
    """Chế độ 4. Địa chỉ và cách trả tiền nằm trong mandate, agent không gửi được."""

    mandate_id: Annotated[str, StringConstraints(pattern=r"^mnd_[0-9a-f]{32}$")]
    expected_total_cents: int = Field(ge=0)


class CheckoutResult(BaseModel):
    order_id: str
    status: OrderStatus
    total_cents: int
    payment_redirect_url: str | None


class OrderItem(BaseModel):
    variant_id: str
    product_id: str
    title: str
    thumbnail_url: str | None
    unit_price_cents: int
    quantity: int
    discount_cents: int = Field(default=0, description="Phần giảm của cả dòng nhờ mã giảm giá")

    @classmethod
    def of(cls, item: dict) -> "OrderItem":
        return cls(**{k: item[k] for k in cls.model_fields if k in item})


class OrderSummary(BaseModel):
    id: str
    status: OrderStatus
    total_cents: int = Field(description="Số khách trả, đã trừ mã giảm giá")
    discount_cents: int
    currency: str
    item_count: int
    items: list[OrderItem]
    created_at: datetime


class StatusChange(BaseModel):
    status: OrderStatus
    reason: str | None
    at: datetime


class Returnable(BaseModel):
    variant_id: str
    quantity: int


class OrderDetail(OrderSummary):
    shipping: Address | None = Field(description="null khi người gọi là agent")
    payment_method: PaymentMethod
    payment_redirect_url: str | None
    refund_status: Literal["NONE", "PENDING", "DONE"]
    cancel_reason: str | None
    cancellable: bool
    placed_by_agent: bool
    mandate_id: str | None
    expires_at: datetime | None
    return_until: datetime | None = Field(description="Hạn yêu cầu trả hàng; null khi chưa giao")
    returnable: list[Returnable] = Field(description="Món còn trả được, đã trừ các yêu cầu khác")
    history: list[StatusChange]


class OrderList(BaseModel):
    items: list[OrderSummary]
    next_page_token: str | None = None


class StockLevel(BaseModel):
    variant_id: str
    availability: Availability
    available: int = Field(description="Số còn mua được, chặn trên ở 10")


class StockList(BaseModel):
    items: list[StockLevel]


class InternalOrder(BaseModel):
    order_id: str
    user_id: str
    status: str
    product_ids: list[str]
