"""Mã băm của giỏ hàng, dùng chung giữa identity (lúc duyệt) và cart-order (lúc đặt)."""

import hashlib
import json


def cart_hash(items: list[dict]) -> str:
    """Phụ thuộc món, số lượng và đơn giá; không phụ thuộc thứ tự hay tên hiển thị."""
    lines = sorted([i["variant_id"], i["quantity"], i["unit_price_cents"]] for i in items)
    return hashlib.sha256(json.dumps(lines).encode()).hexdigest()
