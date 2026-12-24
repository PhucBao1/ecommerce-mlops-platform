"""Gợi ý khi gõ và gợi ý truy vấn gần nhất."""

import difflib

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from search.models import SearchDocument as Doc
from search.schemas import Suggestion
from search.understanding import get_dictionary, normalize, strip_diacritics

MAX_SUGGESTIONS = 8
TITLE_WORDS = 8


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _terms() -> dict[str, str]:
    """dạng bỏ dấu → từ khóa tiếng Việt có dấu (bỏ từ đệm)."""
    return {" ".join(k): t.vi for k, t in get_dictionary().plain.items() if t.en}


def suggest(session: Session, raw: str) -> list[Suggestion]:
    query = normalize(raw)
    plain = strip_diacritics(query)
    if len(query) < 2:
        return []
    out: dict[str, Suggestion] = {}

    def add(text: str, kind: str) -> None:
        if len(out) < MAX_SUGGESTIONS:
            out.setdefault(text.lower(), Suggestion(text=text, kind=kind))

    for key in sorted((k for k in _terms() if k.startswith(plain)), key=len)[:4]:
        add(_terms()[key], "term")
    like = _escape_like(query)
    active = Doc.status == "ACTIVE"
    for brand in session.scalars(
            select(Doc.brand).where(active, Doc.brand.ilike(f"{like}%"))
            .group_by(Doc.brand).order_by(func.sum(Doc.rating_count).desc()).limit(2)):
        add(brand, "brand")
    for title in session.scalars(
            # Khớp từ đầu một từ: gõ "loa" không ra "Floating"
            select(Doc.title).where(active, Doc.title.ilike(f"{like}%") | Doc.title.ilike(f"% {like}%"))
            .order_by(Doc.title.ilike(f"{like}%").desc(), Doc.rating_count.desc()).limit(MAX_SUGGESTIONS)):
        add(" ".join(title.split()[:TITLE_WORDS]).rstrip(",-–|( "), "product")
    return list(out.values())


def nearest_queries(session: Session, raw: str, limit: int = 5) -> list[str]:
    """Truy vấn không có kết quả: từ khóa/brand gần nhất về mặt chính tả, thiếu thì lấy danh mục đông nhất."""
    terms = _terms()
    brands = session.scalars(select(Doc.brand).where(Doc.status == "ACTIVE", Doc.brand.is_not(None))
                             .group_by(Doc.brand).order_by(func.sum(Doc.rating_count).desc()).limit(500))
    vocabulary = {**{strip_diacritics(b.lower()): b for b in brands}, **terms}
    plain = strip_diacritics(normalize(raw))
    close = difflib.get_close_matches(plain, vocabulary, n=limit, cutoff=0.5)
    for word in plain.split():
        close += difflib.get_close_matches(word, vocabulary, n=2, cutoff=0.75) if len(word) > 3 else []
    out = list(dict.fromkeys(vocabulary[c] for c in close))[:limit]
    if len(out) < 3:
        out += [t for t in ("tai nghe", "ốp lưng", "sạc nhanh", "chăn ga") if t not in out][:3 - len(out)]
    return out
