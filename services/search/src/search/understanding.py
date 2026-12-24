"""Hiểu truy vấn bằng luật (design doc search 4.2, 4.3): ràng buộc giá, từ khóa Việt → Anh.

    parse("tai nghe chống ồn dưới 50 đô")
    → text="tai nghe chống ồn", english="headphones noise cancelling", max_price_cents=5000
"""

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from search.settings import get_settings

MAX_QUERY_LENGTH = 200


def strip_diacritics(text: str) -> str:
    """Bỏ dấu, giữ nguyên số ký tự (để vị trí khớp với chuỗi gốc)."""
    return "".join("d" if c == "đ" else "D" if c == "Đ" else unicodedata.normalize("NFD", c)[0] for c in text)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip().lower()


# --- PII: truy vấn đi vào event nên phải che trước ------------------------------------
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\w)\+?\d(?:[ .-]?\d){8,14}(?!\w)")


def mask_pii(text: str) -> str:
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", text))


# --- Giá ------------------------------------------------------------------------------
_NUMBER = r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
_UNIT = r"(?:\$|usd\b|us\$|do la\b|do\b|dollars?\b|bucks\b)"
_MONEY = rf"(?:\$\s*{_NUMBER}|{_NUMBER}\s*{_UNIT})"  # có đơn vị tiền
# Số trần sau "dưới/under": không phải thông số kỹ thuật ("under 20 lbs", "dưới 5kg")
_BARE = rf"{_NUMBER}(?![\w.,]|\s*(?:\"|%|w|wh|v|mah|gb|tb|mb|kg|g|lbs?|oz|cm|mm|m|inch(?:es)?|in|ft|hz|mp|k|gio|tuoi|chiec|cai|goi|pack|hours?|years?)\b)"
_MAX_WORD = r"(?:duoi|under|below|less than|cheaper than|up to|max|toi da|khong qua|re hon|<=?)"
_MIN_WORD = r"(?:tren|over|above|more than|at least|min|toi thieu|it nhat|hon|>=?)"

_RANGE = re.compile(rf"(?:\b(?:tu|from|between|khoang)\s+)?(?:\$\s*)?{_NUMBER}\s*{_UNIT}?\s*(?:den|toi|to|and|-|–)\s*{_MONEY}")
_MAX = re.compile(rf"(?<!\w){_MAX_WORD}\s*(?:{_MONEY}|{_BARE})")
_MIN = re.compile(rf"(?<!\w){_MIN_WORD}\s*{_MONEY}")
_ABOUT = re.compile(rf"(?:\b(?:gia|khoang|tam|around|about)\s+)*{_MONEY}")
_DONG_WORDS = {"đô", "do"}  # "đỏ", "độ", "đo" bỏ dấu cũng thành "do" nhưng không phải tiền


def _cents(raw: str) -> int:
    # "1,000" và "1.000" đều là một nghìn; dấu theo sau bởi 1–2 chữ số là phần lẻ
    whole, fraction = re.fullmatch(r"(\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,](\d{1,2}))?", raw).groups()
    return int(re.sub(r"[.,]", "", whole)) * 100 + int((fraction or "0").ljust(2, "0"))


def _really_money(original: str, match: re.Match) -> bool:
    segment = original[match.start():match.end()]
    return all(w in _DONG_WORDS for w in re.findall(r"\w+", segment) if strip_diacritics(w) == "do")


def _search(pattern: re.Pattern, plain: str, original: str) -> tuple[re.Match, list[int]] | None:
    match = pattern.search(plain)
    if match is None or not _really_money(original, match):
        return None
    return match, [_cents(g) for g in match.groups() if g]


def extract_price(text: str) -> tuple[str, int | None, int | None]:
    """(phần còn lại, giá thấp nhất, giá cao nhất) theo cent. `text` đã qua `normalize`."""
    low = high = None
    plain = strip_diacritics(text)

    def cut(match: re.Match) -> None:
        nonlocal text, plain
        text = f"{text[:match.start()]} {text[match.end():]}"
        plain = strip_diacritics(text)

    if found := _search(_RANGE, plain, text):
        match, values = found
        low, high = sorted(values)
        cut(match)
    else:
        if found := _search(_MAX, plain, text):
            match, [high] = found
            cut(match)
        if found := _search(_MIN, plain, text):
            match, [low] = found
            cut(match)
        if low is None and high is None and (found := _search(_ABOUT, plain, text)):
            # "tai nghe 50 đô": hiểu là ngân sách tối đa
            match, [high] = found
            cut(match)
    return re.sub(r"\s+", " ", text).strip(), low, high


# --- Từ điển Việt → Anh ----------------------------------------------------------------
@dataclass(frozen=True)
class Term:
    vi: str
    en: str  # "" = từ đệm, bỏ khỏi truy vấn
    also: str = ""  # từ đồng nghĩa, chỉ dùng ở nhánh "khớp một phần"


@dataclass
class Dictionary:
    accented: dict[tuple[str, ...], Term] = field(default_factory=dict)
    plain: dict[tuple[str, ...], Term] = field(default_factory=dict)
    longest: int = 1

    @classmethod
    def load(cls, path: Path) -> "Dictionary":
        out = cls()
        for vi, value in yaml.safe_load(path.read_text(encoding="utf-8")).items():
            value = value if isinstance(value, dict) else {"en": value or ""}
            term = Term(vi=vi, en=value.get("en") or "", also=value.get("also", ""))
            key = tuple(normalize(vi).split())
            out.accented[key] = term
            out.plain.setdefault(tuple(strip_diacritics(w) for w in key), term)  # khai trước thắng
            out.longest = max(out.longest, len(key))
        return out


@dataclass
class Translation:
    english: str  # đã dịch, giữ nguyên phần không có trong từ điển
    alternatives: str  # từ đồng nghĩa + từ gốc còn mơ hồ
    vietnamese: bool


# Dạng bỏ dấu trùng một từ tiếng Anh hay gặp ("man" = màn, "pin", "the" = thẻ): đứng một mình thì
# không đủ để kết luận truy vấn là tiếng Việt
ENGLISH_LOOKALIKES = frozenset(
    "the man may den ban but pin hop cap go bat da do de co va cho to mini cotton webcam silicon micro sofa".split())


def translate(text: str, dictionary: Dictionary) -> Translation:
    words = re.findall(r"[^\s,;!?()\"“”]+", text)
    plain = [strip_diacritics(w) for w in words]
    pieces: list[tuple[list[str], Term | None]] = []
    i = 0
    while i < len(words):
        for size in range(min(dictionary.longest, len(words) - i), 0, -1):
            span, span_plain = tuple(words[i:i + size]), tuple(plain[i:i + size])
            term = dictionary.accented.get(span)
            # Đã gõ dấu mà không khớp dạng có dấu: chỉ chấp nhận cụm ≥ 2 từ (sai/thiếu dấu một chữ);
            # một từ thì không, vì "bán" ≠ "bàn"
            if term is None and (span == span_plain or size > 1):
                term = dictionary.plain.get(span_plain)
            if term is not None:
                pieces.append((words[i:i + size], term))
                i += size
                break
        else:
            pieces.append(([words[i]], None))
            i += 1
    vietnamese = words != plain or any(
        t and (len(w) > 1 or strip_diacritics(w[0]) not in ENGLISH_LOOKALIKES) for w, t in pieces)
    english, also = [], []
    for original, term in pieces:
        if term is None:
            english.append(original[0])
        elif len(original) == 1 and not vietnamese:
            # Có thể là tiếng Anh trùng dạng bỏ dấu ("man" = màn, "the" = thẻ) và truy vấn không có dấu
            # hiệu tiếng Việt nào khác: giữ từ gốc, nghĩa dịch chỉ để khớp thêm
            english.append(original[0])
            also.append(term.en)
        else:
            english.append(term.en)
            also.append(term.also)
    return Translation(" ".join(filter(None, english)), " ".join(filter(None, also)), vietnamese)


_UNIT_TOKEN = re.compile(r"\d+(?:gb|tb|mb|w|v|mah|inch|mm|cm|oz|ft|hz|khz|mhz|ghz|kg|lbs?|k|p|pack|pcs|in)")


@dataclass(frozen=True)
class ParsedQuery:
    original: str
    text: str  # sau khi bỏ phần giá
    english: str
    alternatives: str
    vietnamese: bool
    min_price_cents: int | None = None
    max_price_cents: int | None = None

    @property
    def has_model_code(self) -> bool:
        """Có mã model ("wh-1000xm4", "b08n5wrwnw"): khớp chữ chính xác hơn khớp nghĩa."""
        return any(re.search(r"\d", w) and re.search(r"[a-z]", w) and len(w) >= 4 and not _UNIT_TOKEN.fullmatch(w)
                   for w in re.findall(r"[a-z0-9][a-z0-9-]*", self.english))

    @property
    def embedding_text(self) -> str:
        return self.english or self.text


@lru_cache(maxsize=1)
def get_dictionary() -> Dictionary:
    return Dictionary.load(Path(get_settings().terms_file))


def split_units(text: str) -> str:
    """"256gb" ↔ "256 gb": tiêu đề Amazon viết cả hai kiểu."""
    joined = re.findall(r"\b(\d+)([a-z]{1,4})\b", text)
    apart = re.findall(r"\b(\d+) (gb|tb|mb|w|mah|inch|mm|cm|oz|ft|hz)\b", text)
    return " ".join([f"{n} {u}" for n, u in joined] + [f"{n}{u}" for n, u in apart])


def parse(query: str, dictionary: Dictionary | None = None) -> ParsedQuery:
    original = normalize(query[:MAX_QUERY_LENGTH])
    text, low, high = extract_price(original)
    t = translate(text, dictionary or get_dictionary())
    alternatives = " ".join(filter(None, [t.alternatives, split_units(t.english)]))
    return ParsedQuery(original, text, t.english, alternatives, t.vietnamese, low, high)
