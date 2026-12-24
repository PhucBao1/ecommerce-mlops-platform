"""Truy xuất và xếp hạng (design doc search 4.3): từ khóa, vector, gộp bằng RRF."""

import math
from dataclasses import asdict, dataclass

from sqlalchemy import ColumnElement, Text, func, literal_column, select, text
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from search.embedding import get_embedder
from search.models import SearchDocument as Doc
from search.understanding import ParsedQuery

RANKERS = ("hybrid-v1", "keyword-v1", "vector-v1")
BRANCH_SIZE = 100
RRF_K = 60
POPULARITY_WEIGHT = 0.002  # khoảng cách giữa hai hạng đầu của RRF là ~0,0003
OUT_OF_STOCK_PENALTY = 0.004
# Vector luôn trả về "gần nhất" dù chẳng liên quan. Không có từ khóa nào khớp và câu gần nhất
# vẫn dưới ngưỡng này thì coi là không có kết quả (US-1.3 AC2).
MIN_SIMILARITY = 0.84
ENGLISH = literal_column("'english'::regconfig")


@dataclass(frozen=True)
class Filters:
    category_id: str | None = None
    brands: tuple[str, ...] = ()
    min_price_cents: int | None = None
    max_price_cents: int | None = None
    in_stock: bool = False

    def clauses(self) -> list[ColumnElement[bool]]:
        out = [Doc.status == "ACTIVE"]
        if self.category_id:
            out.append(Doc.category_ids.contains([self.category_id]))
        if self.brands:
            out.append(Doc.brand.in_(self.brands))
        if self.min_price_cents is not None:
            out.append(Doc.price_cents >= self.min_price_cents)
        if self.max_price_cents is not None:
            out.append(Doc.price_cents <= self.max_price_cents)
        if self.in_stock:
            out.append(Doc.in_stock)
        return out

    as_dict = asdict


def keyword_branch(session: Session, query: ParsedQuery, filters: Filters) -> list[str]:
    """Khớp ít nhất một từ; sản phẩm khớp đủ mọi từ đứng trước, rồi tới độ khớp có trọng số."""
    words = " ".join(filter(None, [query.english, query.alternatives]))
    if not words:
        return []
    # plainto_tsquery nối các từ bằng "&"; đổi sang "|" để được bản "khớp một phần"
    q = select(
        func.plainto_tsquery(ENGLISH, query.english).label("every"),
        func.replace(func.plainto_tsquery(ENGLISH, words).cast(Text), "&", "|").cast(TSQUERY).label("some"),
    ).cte("q")
    return list(session.scalars(
        select(Doc.product_id).join(q, Doc.tsv.op("@@")(q.c.some)).where(*filters.clauses())
        .order_by(Doc.tsv.op("@@")(q.c.every).desc(), func.ts_rank(Doc.tsv, q.c.some, 1).desc(),
                  Doc.rating_count.desc(), Doc.product_id)
        .limit(BRANCH_SIZE)))


def vector_branch(session: Session, query: ParsedQuery, filters: Filters) -> list[tuple[str, float]]:
    if not query.embedding_text:
        return []
    # Lọc chặt vẫn đủ 100 kết quả: pgvector 0.8 quét tiếp chỉ mục khi bộ lọc loại bớt
    session.execute(text("SET LOCAL hnsw.ef_search = 100"))
    session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    distance = Doc.embedding.cosine_distance(get_embedder().query(query.embedding_text))
    rows = session.execute(select(Doc.product_id, distance).where(*filters.clauses())
                           .order_by(distance).limit(BRANCH_SIZE)).all()
    return sorted(((r[0], 1 - r[1]) for r in rows), key=lambda r: -r[1])


def reciprocal_rank_fusion(*rankings: list[str], k: int = RRF_K) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, product_id in enumerate(ranking, start=1):
            scores[product_id] = scores.get(product_id, 0.0) + 1 / (k + rank)
    return scores


def rank(session: Session, query: ParsedQuery, filters: Filters, ranker: str) -> list[str]:
    """ID sản phẩm theo thứ tự hiển thị."""
    keyword = [] if ranker == "vector-v1" else keyword_branch(session, query, filters)
    if ranker == "keyword-v1":
        return keyword
    vector = vector_branch(session, query, filters)
    if not keyword and (not vector or vector[0][1] < MIN_SIMILARITY):
        return []
    if ranker == "vector-v1":
        return [p for p, _ in vector]
    scores = reciprocal_rank_fusion(keyword, [p for p, _ in vector])
    facts = session.execute(select(Doc.product_id, Doc.rating_count, Doc.in_stock)
                            .where(Doc.product_id.in_(scores)))
    for product_id, rating_count, in_stock in facts:
        # ln(1 + 160.000) ≈ 12: độ phổ biến nằm trong [0, 1]
        scores[product_id] += POPULARITY_WEIGHT * min(math.log1p(rating_count) / 12, 1)
        scores[product_id] -= 0 if in_stock else OUT_OF_STOCK_PENALTY
    return sorted(scores, key=lambda p: (-scores[p], p))
