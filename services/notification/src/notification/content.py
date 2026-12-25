"""Loại thông báo và nội dung tiếng Việt. Chỉ mã đơn, số tiền, số món: không tên, địa chỉ, SĐT (mục 7)."""

from dataclasses import dataclass
from typing import Literal

Channel = Literal["app", "email"]


@dataclass(frozen=True)
class Kind:
    channels: tuple[Channel, ...]
    optional: tuple[Channel, ...]  # kênh khách tắt được


KINDS = {
    # Đơn bằng tiền của khách do agent đặt: luôn báo, không có tùy chọn tắt (US-2.7 AC3)
    "AGENT_ORDER_PLACED": Kind(("app", "email"), ()),
    "ACTION_PENDING": Kind(("app",), ("app",)),
    "ORDER_CONFIRMED": Kind(("app", "email"), ("email",)),
    "ORDER_CANCELLED": Kind(("app", "email"), ("email",)),
    "ORDER_REJECTED": Kind(("app", "email"), ("email",)),
    "ORDER_SHIPPED": Kind(("app",), ("app",)),
    "ORDER_DELIVERED": Kind(("app",), ("app",)),
    "RETURN_APPROVED": Kind(("app",), ("app",)),
    "RETURN_REJECTED": Kind(("app", "email"), ("email",)),  # có hạn khiếu nại
    "RETURN_REFUNDED": Kind(("app", "email"), ("email",)),
}
CANCEL_REASONS = {
    "OUT_OF_STOCK": "Hết hàng.", "PAYMENT_FAILED": "Thanh toán không thành công.", "EXPIRED": "Quá hạn thanh toán.",
    "USER_CANCELLED": "Theo yêu cầu của bạn.",
}
TOOLS = {
    "add_to_cart": "thêm hàng vào giỏ", "update_cart_item": "đổi số lượng trong giỏ", "remove_from_cart": "bỏ món khỏi giỏ",
    "cancel_order": "hủy đơn hàng", "propose_cart": "đưa bạn duyệt giỏ đã chọn",
}


def money(cents: int) -> str:
    return f"${cents // 100:,}.{cents % 100:02d}"


def order_text(kind: str, payload: dict) -> tuple[str, str]:
    code, total = payload["order_id"][-6:].upper(), money(payload["total_cents"])
    count = sum(i["quantity"] for i in payload["items"])
    summary = f"Đơn {code}: {count} món, {total}."
    reason = CANCEL_REASONS.get(payload.get("reason"), "")
    return {
        "AGENT_ORDER_PLACED": ("Trợ lý đã đặt đơn thay bạn", f"{summary} Trả tiền khi nhận hàng. Bạn hủy được trước khi đơn được giao đi."),
        "ORDER_CONFIRMED": ("Đơn hàng đã được xác nhận", summary),
        "ORDER_CANCELLED": ("Đơn hàng đã hủy", f"{summary} {reason}".strip()),
        "ORDER_REJECTED": ("Không đặt được đơn hàng", f"{summary} {reason}".strip()),
        "ORDER_SHIPPED": ("Đơn hàng đang được giao", summary),
        "ORDER_DELIVERED": ("Đơn hàng đã giao", f"{summary} Mời bạn đánh giá sản phẩm."),
    }[kind]


def return_text(kind: str, payload: dict) -> tuple[str, str]:
    summary = f"Đơn {payload['order_id'][-6:].upper()}: {sum(i['quantity'] for i in payload['items'])} món, {money(payload['refund_cents'])}."
    send_back = "Shop sẽ hoàn tiền." if payload["kind"] == "REFUND_ONLY" else "Mời bạn gửi hàng lại trong 7 ngày."
    return {
        "RETURN_APPROVED": ("Yêu cầu trả hàng được chấp nhận", f"{summary} {send_back}"),
        "RETURN_REJECTED": ("Yêu cầu trả hàng bị từ chối", f"{summary} Bạn khiếu nại được trong 7 ngày."),
        "RETURN_REFUNDED": ("Đã hoàn tiền trả hàng", summary),
    }[kind]


def action_text(tool: str) -> tuple[str, str]:
    return "Trợ lý đang chờ bạn duyệt", f"Trợ lý muốn {TOOLS.get(tool, 'làm một việc thay bạn')}. Yêu cầu tự hết hạn sau vài phút."
