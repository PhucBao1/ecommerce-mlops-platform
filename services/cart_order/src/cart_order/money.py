"""Chia tiền theo cent. Tiền của một dòng hàng luôn là giá × số lượng − phần giảm của dòng đó."""

from itertools import accumulate


def split(total: int, weights: list[int]) -> list[int]:
    """Chia `total` theo tỉ lệ; tổng các phần luôn đúng bằng `total` và `total` ≤ tổng trọng số thì không phần nào vượt trọng số."""
    whole = sum(weights)
    marks = [0, *(total * w // whole for w in accumulate(weights))]
    return [b - a for a, b in zip(marks, marks[1:])]


def line_cents(item: dict) -> int:
    """Tiền khách trả cho một dòng của `items_snapshot`. Đơn trước lát 3 không có `discount_cents`."""
    return item["unit_price_cents"] * item["quantity"] - item.get("discount_cents", 0)
