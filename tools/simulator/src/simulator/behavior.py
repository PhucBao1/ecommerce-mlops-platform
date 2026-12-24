"""Hành vi giả của khách: gõ gì, bấm gì. Thuần tính toán, mọi ngẫu nhiên đi qua `random.Random`.

Đây là giả định, không phải dữ liệu thật: REES46 không có truy vấn tìm kiếm. A/B trên hành vi này chỉ cho biết
hệ thống đo có đúng không và ranker nào đưa đúng danh mục lên cao hơn (data-foundation 4.6).
"""

import random
import re
from pathlib import Path

import yaml

ATTENTION_DECAY = 0.35        # vị trí i được nhìn với xác suất 1 / (1 + 0,35·i)
CLICK_EXACT, CLICK_CATEGORY, CLICK_OTHER = 0.7, 0.35, 0.03
_WORD = re.compile(r"[a-z][a-z-]{2,}")
_STOP = frozenset("and with for the from set pack inch inches compatible new black white size".split())


def load_terms(path: Path) -> dict[str, list[str]]:
    """{từ tiếng Anh: [cách gõ tiếng Việt]} từ từ điển của search."""
    out: dict[str, list[str]] = {}
    for vietnamese, value in yaml.safe_load(path.read_text(encoding="utf-8")).items():
        english = value.get("en") if isinstance(value, dict) else value
        if english:
            out.setdefault(english.lower(), []).append(vietnamese)
    return out


def make_query(rng: random.Random, title: str, brand: str | None, terms: dict[str, list[str]]) -> str:
    """Khách nhớ món hàng muốn mua: tên tiếng Việt của loại hàng, brand kèm loại, hoặc vài từ trong tiêu đề."""
    text = title.lower()
    known = [e for e in terms if re.search(rf"\b{re.escape(e)}s?\b", text)]
    if known:
        english = max(known, key=len)
        vietnamese = rng.choice(terms[english])
        return rng.choice([vietnamese, english, f"{vietnamese} {brand}" if brand else vietnamese])
    words = [w for w in _WORD.findall(text) if w not in _STOP]
    return " ".join(words[1:4] or words or [text[:40]])


def pick_click(rng: random.Random, results: list[tuple[str, str]], target: tuple[str, str]) -> int | None:
    """Vị trí (từ 0) khách bấm, hoặc None. Mỗi phần tử là (product_id, category_id); xem từ trên xuống, bấm một lần."""
    for i, (product_id, category_id) in enumerate(results[:20]):
        appeal = CLICK_EXACT if product_id == target[0] else CLICK_CATEGORY if category_id == target[1] else CLICK_OTHER
        if rng.random() < appeal / (1 + ATTENTION_DECAY * i):
            return i
    return None
