"""API tìm kiếm (design doc search 4.4). Công khai: khách chưa đăng nhập cũng tìm được."""

import hashlib
import json
import logging
import time
import uuid
from collections import Counter as Tally
from functools import lru_cache
from typing import Annotated

import redis
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError
from ecom_common.redis_client import get_redis
from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query
from prometheus_client import Counter, Histogram
from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from search import events
from search.db import db
from search.experiment import ranker_for
from search.models import SearchDocument as Doc
from search.ranking import RANKERS, Filters, rank
from search.schemas import (
    Facets,
    FacetValue,
    PriceBucket,
    SearchItem,
    SearchResponse,
    Sort,
    SuggestResponse,
    Understood,
)
from search.settings import get_settings
from search.suggest import nearest_queries, suggest
from search.understanding import MAX_QUERY_LENGTH, ParsedQuery, parse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/search", tags=["search"])
SECONDS = Histogram("search_ranking_seconds", "Thời gian truy xuất + xếp hạng (không tính cache)", ["ranker"],
                    buckets=(.01, .025, .05, .1, .2, .3, .5, 1, 2))
EMPTY = Counter("search_empty_total", "Truy vấn không có kết quả", ["ranker"])
PRICE_BUCKETS = ((0, 2500), (2500, 5000), (5000, 10000), (10000, 25000), (25000, None))


@lru_cache(maxsize=1)
def _redis() -> redis.Redis:
    return get_redis(db=0, timeout=0.2)


def _cached_rank(session: Session, query: ParsedQuery, filters: Filters, ranker: str) -> list[str]:
    """Danh sách ID theo hạng, giữ 60 giây: trang sau không bị lệch và truy vấn hay gặp không tính lại."""
    raw = json.dumps([query.text, query.english, filters.as_dict(), ranker], sort_keys=True)
    key = f"search:rank:{hashlib.sha256(raw.encode()).hexdigest()}"
    try:
        if (hit := _redis().get(key)) is not None:
            return json.loads(hit)
    except redis.RedisError as exc:
        logger.warning("search_cache_unavailable", extra={"error": type(exc).__name__})
    with SECONDS.labels(ranker).time():
        ids = rank(session, query, filters, ranker)
    try:
        _redis().set(key, json.dumps(ids), ex=get_settings().result_cache_ttl)
    except redis.RedisError:
        pass
    return ids


# Chỉ cột trang kết quả cần: `attrs_text` dài tới 4.000 ký tự mỗi sản phẩm
CARD = (Doc.product_id, Doc.variant_id, Doc.title, Doc.brand, Doc.category_ids, Doc.category_path, Doc.price_cents,
        Doc.thumbnail_url, Doc.rating_avg, Doc.rating_count, Doc.in_stock)


def _facets(docs: list[Row]) -> Facets:
    brands = Tally(d.brand for d in docs if d.brand)
    categories = Tally((d.category_ids[-1], d.category_path.split(" > ")[-1]) for d in docs)
    return Facets(
        brands=[FacetValue(value=b, count=n) for b, n in brands.most_common(12)],
        categories=[FacetValue(value=f"{i}|{name}", count=n) for (i, name), n in categories.most_common(10)],
        prices=[PriceBucket(min_price_cents=lo, max_price_cents=hi, count=n) for lo, hi in PRICE_BUCKETS
                if (n := sum(lo <= d.price_cents and (hi is None or d.price_cents < hi) for d in docs))],
    )


@router.get("", response_model=SearchResponse)
def search(
    background: BackgroundTasks,
    q: Annotated[str, Query(min_length=1, max_length=MAX_QUERY_LENGTH)],
    category_id: str | None = None,
    brand: Annotated[list[str] | None, Query(max_length=20)] = None,
    min_price_cents: Annotated[int | None, Query(ge=0)] = None,
    max_price_cents: Annotated[int | None, Query(ge=0)] = None,
    in_stock: bool = False,
    sort: Sort = "relevance",
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    page_token: str | None = None,
    x_session_id: Annotated[str | None, Header(max_length=64)] = None,
    x_visitor_id: Annotated[str | None, Header(max_length=64)] = None,
    session: Session = Depends(db.session),
) -> SearchResponse:
    started = time.perf_counter()
    query = parse(q)
    if not query.text and query.min_price_cents is None and query.max_price_cents is None:
        raise ProblemError(400, "INVALID_REQUEST", "Truy vấn trống", errors=[{"field": "q", "code": "EMPTY"}])
    # Bộ lọc người dùng chọn thắng ràng buộc suy ra từ câu gõ
    low = min_price_cents if min_price_cents is not None else query.min_price_cents
    high = max_price_cents if max_price_cents is not None else query.max_price_cents
    filters = Filters(category_id, tuple(brand or ()), low, high, in_stock)
    ranker, variant = ranker_for(x_visitor_id, x_session_id)
    assert ranker in RANKERS, ranker
    after = decode_token(page_token, 1)
    offset = after[0] if after else 0
    if not isinstance(offset, int) or offset < 0:
        raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ")

    ids = _cached_rank(session, query, filters, ranker)
    position = {p: i for i, p in enumerate(ids)}
    docs = sorted(session.execute(select(*CARD).where(Doc.product_id.in_(ids), Doc.status == "ACTIVE")),
                  key=lambda d: position[d.product_id])
    if sort != "relevance":
        # Sắp lại trong nhóm liên quan nhất, để "giá thấp nhất" không đẩy hàng lạc đề lên đầu
        docs = docs[:60]
        docs.sort(key={"price_asc": lambda d: d.price_cents, "price_desc": lambda d: -d.price_cents,
                       "rating": lambda d: -d.rating_avg}[sort])
    page = docs[offset:offset + page_size]
    response = SearchResponse(
        search_request_id=str(uuid.uuid4()), ranker_version=ranker,
        understood=Understood(text=query.text, english=query.english, min_price_cents=low, max_price_cents=high),
        items=[SearchItem(id=d.product_id, title=d.title, brand=d.brand, thumbnail_url=d.thumbnail_url,
                          price_cents=d.price_cents, default_variant_id=d.variant_id, rating_avg=d.rating_avg,
                          rating_count=d.rating_count, in_stock=d.in_stock) for d in page],
        total=len(docs), facets=_facets(docs),
        suggestions=[] if docs else nearest_queries(session, query.text),
        next_page_token=encode_token(offset + page_size) if len(docs) > offset + page_size else None,
    )
    if not docs:
        EMPTY.labels(ranker).inc()
    background.add_task(
        events.query_served, search_request_id=response.search_request_id, session_id=x_session_id,
        anonymous_id=x_visitor_id, choice=variant, query=q,
        english=query.english, ranker=ranker, product_ids=[d.product_id for d in page], total=len(docs),
        offset=offset, latency_ms=round((time.perf_counter() - started) * 1000))
    return response


@router.get("/suggest", response_model=SuggestResponse)
def get_suggestions(q: Annotated[str, Query(max_length=MAX_QUERY_LENGTH)],
                    session: Session = Depends(db.session)) -> SuggestResponse:
    return SuggestResponse(items=suggest(session, q))
