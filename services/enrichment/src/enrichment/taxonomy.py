"""Khung thuộc tính theo nhánh hàng (`configs/taxonomy/*.yaml`, design doc 4.1).

Mỗi thuộc tính là tập giá trị đóng (`enum`) hoặc số có đơn vị (`number`): không có kiểu chữ tự do, nên nội dung
trong mô tả sản phẩm không đi thẳng vào catalog được. Giá trị giữ tiếng Anh như dữ liệu gốc, tiếng Việt để hiển thị.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path

import yaml

from enrichment.settings import get_settings

NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+")
TOLERANCE = 0.03  # 2 quart và 1,9 lít là một


def _word(term: str) -> str:
    """Khớp trọn từ, kể cả khi từ bắt đầu hoặc kết thúc bằng ký hiệu."""
    left = r"(?<![a-z0-9])" if term[0].isalnum() else ""
    right = r"(?![a-z0-9])" if term[-1].isalnum() else ""
    return left + re.escape(term) + right


def _matcher(terms: dict[str, str]) -> re.Pattern:
    return re.compile("|".join(_word(t) for t in sorted(terms, key=len, reverse=True)))


@dataclass(frozen=True)
class Attribute:
    id: str
    key: str  # tên khóa ghi vào catalog, trùng khóa `details` hay gặp nhất
    name_vi: str
    type: str
    hint: str
    required: bool = False
    multi: bool = False
    highest: bool = False  # có nhiều giá trị thì lấy giá trị khai sau cùng
    aliases: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    values: dict = field(default_factory=dict, hash=False)
    units: dict = field(default_factory=dict, hash=False)
    range: tuple[float, float] = (0, 0)

    @cached_property
    def _terms(self) -> dict[str, str]:
        source = self.values if self.type == "enum" else self.units
        return {str(m).lower(): name for name, spec in source.items() for m in spec["match"]}

    @cached_property
    def _pattern(self) -> re.Pattern:
        return _matcher(self._terms)

    def normalize(self, raw: str) -> str | None:
        """Giá trị tự do → dạng chuẩn; None nếu không thuộc khung hoặc mơ hồ."""
        return self._normalize_enum(raw) if self.type == "enum" else self._normalize_number(raw)

    def mentions(self, text: str) -> set[str]:
        """Các giá trị có từ khớp trong đoạn văn."""
        return {self._terms[m] for m in self._pattern.findall(text.lower())}

    def _normalize_enum(self, raw: str) -> str | None:
        found = self.mentions(raw)
        ordered = [v for v in self.values if v in found]
        if not ordered:
            return None
        if self.multi:
            return ", ".join(ordered)
        if self.highest:
            return ordered[-1]
        return ordered[0] if len(ordered) == 1 else None

    def _normalize_number(self, raw: str) -> str | None:
        numbers = list(NUMBER.finditer(raw))
        if not numbers:
            return None
        rest = raw[numbers[0].end():].lower()
        unit = self._pattern.match(rest.lstrip(" -"))
        if unit is None and (rest.strip() or len(self.units) > 1):
            return None  # có chữ lạ sau số, hoặc thiếu đơn vị mà khung có nhiều đơn vị
        name = self._terms[unit.group()] if unit else next(iter(self.units))
        return self.number(float(numbers[0].group().replace(",", "")), name)

    def states(self, value: str, text: str) -> bool:
        """Đoạn văn có ghi đúng số này kèm đúng đơn vị này không ("5kg" không phải 5 lít)."""
        number, _, unit = value.partition(" ")
        for found in NUMBER.finditer(text):
            if float(found.group().replace(",", "")) != float(number):
                continue
            rest = text[found.end():].lower().lstrip(" -")
            match = self._pattern.match(rest)
            if not unit or (match and self._terms[match.group()] == unit):
                return True
            if len(self.units) == 1 and not rest[:1].isalpha():
                return True  # "Battery capacity: 5000": thuộc tính chỉ có một đơn vị
        return False

    def number(self, value: float, unit: str) -> str | None:
        low, high = self.range
        if unit not in self.units or not low <= value * self.units[unit]["factor"] <= high:
            return None
        return f"{value:g} {unit}".strip() if value < 1e5 else f"{value:.0f} {unit}".strip()

    def amount(self, value: str) -> float:
        number, _, unit = value.partition(" ")
        return float(number) * self.units[unit]["factor"]

    def same(self, a: str, b: str) -> bool:
        """Hai giá trị **chuẩn** có nghĩa như nhau. Nhiều giá trị thì phải trùng hết."""
        if self.type == "enum":
            return a == b
        x, y = self.amount(a), self.amount(b)
        return abs(x - y) <= TOLERANCE * max(x, y)

    def display(self, value: str) -> str:
        """Giá trị chuẩn → tiếng Việt."""
        if self.type == "enum":
            return ", ".join(self.values[v]["vi"] for v in value.split(", "))
        number, _, unit = value.partition(" ")
        return f"{number.replace('.', ',')} {self.units[unit]['vi']}"

    def find(self, attributes: dict[str, str]) -> str | None:
        """Giá trị gốc của thuộc tính này trong các cặp khóa–giá trị của sản phẩm, theo thứ tự ưu tiên khóa."""
        by_key = {k.lower(): v for k, v in attributes.items()}
        return next((by_key[k.lower()] for k in (self.key, *self.aliases) if by_key.get(k.lower())), None)


@dataclass(frozen=True)
class Branch:
    id: str
    name_vi: str
    categories: tuple[tuple[str, ...], ...]
    attributes: dict[str, Attribute] = field(hash=False)

    def missing(self, attributes: dict[str, str]) -> list[Attribute]:
        """Thuộc tính chưa có dưới bất kỳ tên khóa nào. Có mà giá trị lạ vẫn tính là có: người bán đã khai."""
        return [a for a in self.attributes.values() if a.find(attributes) is None]


def _attribute(name: str, spec: dict, colors: dict) -> Attribute:
    values = colors if spec.get("values") == "_colors" else spec.get("values", {})
    return Attribute(id=name, **{**spec, "values": values, "aliases": tuple(spec.get("aliases", ())),
                                 "evidence": tuple(spec.get("evidence", ())),
                                 "range": tuple(spec.get("range", (0, 0)))})


@lru_cache(maxsize=1)
def load_taxonomy() -> dict[str, Branch]:
    root = Path(get_settings().taxonomy_dir)
    colors = yaml.safe_load((root / "_colors.yaml").read_text(encoding="utf-8"))
    branches = {}
    for path in sorted(root.glob("[a-z]*.yaml")):
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        branches[path.stem] = Branch(
            path.stem, spec["name_vi"], tuple(tuple(c) for c in spec["categories"]),
            {k: _attribute(k, v, colors) for k, v in spec["attributes"].items()})
    return branches


def branch_of(category_path: Iterable[str]) -> Branch | None:
    path = tuple(category_path)
    return next((b for b in load_taxonomy().values() if any(path[:len(c)] == c for c in b.categories)), None)
