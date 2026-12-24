"""Phân trang con trỏ (API_GUIDELINES mục 3): token mờ chứa giá trị sắp xếp của dòng cuối."""

import base64
import binascii
import json
from typing import Any

from ecom_common.problems import ProblemError


def encode_token(*values: Any) -> str:
    raw = json.dumps(values, separators=(",", ":"), default=str).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_token(token: str | None, length: int) -> list | None:
    """None nếu trang đầu; token hỏng hoặc của kiểu sắp xếp khác → 400."""
    if not token:
        return None
    try:
        values = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
    except (ValueError, binascii.Error):
        values = None
    if not isinstance(values, list) or len(values) != length:
        raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ")
    return values
