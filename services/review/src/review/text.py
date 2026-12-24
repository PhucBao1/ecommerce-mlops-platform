"""Xử lý chữ của review: che thông tin liên hệ, đoán ngôn ngữ, tên hiển thị."""

import hashlib
import re
import unicodedata

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
# Số Việt Nam 9–11 chữ số (0… hoặc +84…) và số kiểu Mỹ, có hoặc không có dấu ngăn
_PHONE = re.compile(r"(?<![\w.$])(?:(?:\+?84|0)(?:[\s.-]?\d){8,10}"
                    r"|(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4})(?!\w)")
_SPACE = re.compile(r"[ \t]+")
# Từ tiếng Việt hay gặp khi gõ không dấu, và không phải từ tiếng Anh
_VIETNAMESE = set("khong hang dep tot giao nhanh dung chat luong mua voi duoc nhung san pham shop rat qua "
                  "cung hai long te gia tien nhan ok dong goi".split()) - {"shop", "ok", "long", "dung", "chat", "qua"}


def clean(value: str) -> str:
    """Bỏ ký tự điều khiển, gộp khoảng trắng, che email/SĐT/link trước khi lưu."""
    value = "".join(c for c in unicodedata.normalize("NFC", value) if c == "\n" or unicodedata.category(c)[0] != "C")
    value = _PHONE.sub("[số điện thoại]", _EMAIL.sub("[email]", _URL.sub("[link]", value)))
    return "\n".join(_SPACE.sub(" ", line).strip() for line in value.splitlines()).strip()


def language(value: str) -> str:
    lowered = value.lower()
    if re.search(r"[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", lowered):
        return "vi"
    words = re.findall(r"[a-z]+", unicodedata.normalize("NFD", lowered).encode("ascii", "ignore").decode())
    return "vi" if sum(w in _VIETNAMESE for w in words) >= max(1, 0.2 * len(words)) else "en"


def display_name(user_id: str) -> str:
    """Tên ẩn danh, cố định theo người viết."""
    return f"Khách hàng #{hashlib.sha256(user_id.encode()).hexdigest()[:4].upper()}"
