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
# Chọn trên nửa số ý định (chỉ số chẵn) của bộ truy vấn, đo trên nửa còn lại (design doc mục 5)
RRF_K = 20
VECTOR_WEIGHT = 2.0
MODEL_CODE_VECTOR_WEIGHT = 0.3  # truy vấn có mã model: để nhánh từ khóa quyết định (US-1.1 AC3)
POPULARITY_WEIGHT = 0.0024  # nhỏ hơn khoảng cách giữa hai hạng đầu (~0,004): chỉ phá thế gần hòa
OUT_OF_STOCK_PENALTY = 0.01
# Vector luôn trả về "gần nhất" dù chẳng liên quan. Đo trên 20.000 sản phẩm: truy vấn vô nghĩa hoặc
# ngoài catalog cao nhất 0,82; truy vấn thật thấp nhất 0,834. Dưới ngưỡng thì bỏ (US-1.3 AC2).
MIN_SIMILARITY = 0.83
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
    """Sản phẩm khớp đủ mọi từ (toàn văn) đứng trước; còn chỗ thì thêm sản phẩm khớp một phần
    (chỉ xét tiêu đề, brand, danh mục: khớp lẻ một từ trong đoạn mô tả dài thường là nhiễu, và chậm)."""
    words = " ".join(filter(None, [query.english, query.alternatives]))
    if not words:
        return []
    every = func.plainto_tsquery(ENGLISH, query.english)
    # plainto_tsquery nối các từ bằng "&"; đổi sang "|" để được bản "khớp một phần"
    some = func.replace(func.plainto_tsquery(ENGLISH, words).cast(Text), "&", "|").cast(TSQUERY)

    def run(column, condition, limit: int, exclude: list[str]) -> list[str]:
        stmt = select(Doc.product_id).where(column.op("@@")(condition), *filters.clauses())
        if exclude:
            stmt = stmt.where(Doc.product_id.not_in(exclude))
        return list(session.scalars(stmt.order_by(
            func.ts_rank(column, some, 1).desc(), Doc.rating_count.desc(), Doc.product_id).limit(limit)))

    full = run(Doc.tsv, every, BRANCH_SIZE, [])
    return full if len(full) == BRANCH_SIZE else full + run(Doc.head_tsv, some, BRANCH_SIZE - len(full), full)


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


def reciprocal_rank_fusion(*rankings: tuple[float, list[str]], k: int = RRF_K) -> dict[str, float]:
    """Mỗi phần tử là (trọng số, thứ hạng)."""
    scores: dict[str, float] = {}
    for weight, ranking in rankings:
        for rank, product_id in enumerate(ranking, start=1):
            scores[product_id] = scores.get(product_id, 0.0) + weight / (k + rank)
    return scores


def rank(session: Session, query: ParsedQuery, filters: Filters, ranker: str) -> list[str]:
    """ID sản phẩm theo thứ tự hiển thị."""
    keyword = [] if ranker == "vector-v1" else keyword_branch(session, query, filters)
    if ranker == "keyword-v1":
        return keyword
    vector = [p for p, similarity in vector_branch(session, query, filters) if similarity >= MIN_SIMILARITY]
    if ranker == "vector-v1":
        return vector
    weight = MODEL_CODE_VECTOR_WEIGHT if query.has_model_code else VECTOR_WEIGHT
    scores = reciprocal_rank_fusion((1.0, keyword), (weight, vector))
    facts = session.execute(select(Doc.product_id, Doc.rating_count, Doc.in_stock)
                            .where(Doc.product_id.in_(scores)))
    for product_id, rating_count, in_stock in facts:
        # ln(1 + 160.000) ≈ 12: độ phổ biến nằm trong [0, 1]
        scores[product_id] += POPULARITY_WEIGHT * min(math.log1p(rating_count) / 12, 1)
        scores[product_id] -= 0 if in_stock else OUT_OF_STOCK_PENALTY
    return sorted(scores, key=lambda p: (-scores[p], p))
