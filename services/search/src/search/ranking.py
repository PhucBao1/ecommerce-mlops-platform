"""Truy xuất và xếp hạng (design doc search 4.3): từ khóa, vector, gộp bằng RRF."""

import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import lru_cache

import numpy as np
from sqlalchemy import ColumnElement, Text, func, literal_column, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from search.db import VECTOR_WORKERS, vector_engine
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
# Nhánh vector chạy trong lúc nhánh từ khóa chờ Postgres
_VECTOR_POOL = ThreadPoolExecutor(VECTOR_WORKERS, thread_name_prefix="vector")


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


@dataclass(frozen=True)
class Hit:
    product_id: str
    rating_count: int
    in_stock: bool
    similarity: float = 0.0


HIT = (Doc.product_id, Doc.rating_count, Doc.in_stock)


def keyword_branch(session: Session, query: ParsedQuery, filters: Filters) -> list[Hit]:
    """Sản phẩm khớp đủ mọi từ (toàn văn) đứng trước; còn chỗ thì thêm sản phẩm khớp một phần
    (chỉ xét tiêu đề, brand, danh mục: khớp lẻ một từ trong đoạn mô tả dài thường là nhiễu, và chậm)."""
    words = " ".join(filter(None, [query.english, query.alternatives]))
    if not words:
        return []
    every = func.plainto_tsquery(ENGLISH, query.english)
    # plainto_tsquery nối các từ bằng "&"; đổi sang "|" để được bản "khớp một phần"
    some = func.replace(func.plainto_tsquery(ENGLISH, words).cast(Text), "&", "|").cast(TSQUERY)

    def run(column, condition, limit: int, exclude: list[str]) -> list[Hit]:
        stmt = select(*HIT).where(column.op("@@")(condition), *filters.clauses())
        if exclude:
            stmt = stmt.where(Doc.product_id.not_in(exclude))
        rows = session.execute(stmt.order_by(
            func.ts_rank(column, some, 1).desc(), Doc.rating_count.desc(), Doc.product_id).limit(limit))
        return [Hit(*row) for row in rows]

    full = run(Doc.tsv, every, BRANCH_SIZE, [])
    if len(full) == BRANCH_SIZE:
        return full
    return full + run(Doc.head_tsv, some, BRANCH_SIZE - len(full), [h.product_id for h in full])


@lru_cache(maxsize=4096)
def query_vector(text: str) -> np.ndarray:
    """Đổi bộ lọc, khoảng giá hay hết hạn cache kết quả thì câu tìm vẫn thế: không tính lại vector (~6 MB)."""
    return get_embedder().query(text).astype(np.float32)


def vector_branch(query: ParsedQuery, filters: Filters) -> list[Hit]:
    if not query.embedding_text:
        return []
    distance = Doc.embedding.cosine_distance(query_vector(query.embedding_text)).label("distance")
    with vector_engine().connect() as connection:
        rows = connection.execute(
            select(*HIT, distance).where(*filters.clauses()).order_by(distance).limit(BRANCH_SIZE)).all()
    hits = (Hit(*row[:3], similarity=1 - row[3]) for row in rows)
    return sorted((h for h in hits if h.similarity >= MIN_SIMILARITY), key=lambda h: -h.similarity)


def reciprocal_rank_fusion(*rankings: tuple[float, list[str]], k: int = RRF_K) -> dict[str, float]:
    """Mỗi phần tử là (trọng số, thứ hạng)."""
    scores: dict[str, float] = {}
    for weight, ranking in rankings:
        for rank, product_id in enumerate(ranking, start=1):
            scores[product_id] = scores.get(product_id, 0.0) + weight / (k + rank)
    return scores


def rank(session: Session, query: ParsedQuery, filters: Filters, ranker: str) -> list[str]:
    """ID sản phẩm theo thứ tự hiển thị."""
    pending = None if ranker == "keyword-v1" else _VECTOR_POOL.submit(vector_branch, query, filters)
    keyword = [] if ranker == "vector-v1" else keyword_branch(session, query, filters)
    vector = pending.result() if pending else []
    if ranker != "hybrid-v1":
        return [h.product_id for h in keyword or vector]
    weight = MODEL_CODE_VECTOR_WEIGHT if query.has_model_code else VECTOR_WEIGHT
    scores = reciprocal_rank_fusion((1.0, [h.product_id for h in keyword]), (weight, [h.product_id for h in vector]))
    for hit in {h.product_id: h for h in (*keyword, *vector)}.values():
        # ln(1 + 160.000) ≈ 12: độ phổ biến nằm trong [0, 1]
        scores[hit.product_id] += POPULARITY_WEIGHT * min(math.log1p(hit.rating_count) / 12, 1)
        scores[hit.product_id] -= 0 if hit.in_stock else OUT_OF_STOCK_PENALTY
    return sorted(scores, key=lambda p: (-scores[p], p))
