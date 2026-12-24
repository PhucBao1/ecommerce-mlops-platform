"""Hợp đồng API (docs/reference/openapi/search.json)."""

from typing import Literal

from pydantic import BaseModel

Sort = Literal["relevance", "price_asc", "price_desc", "rating"]


class SearchItem(BaseModel):
    id: str
    title: str
    brand: str | None
    thumbnail_url: str | None
    price_cents: int
    currency: str = "USD"
    default_variant_id: str
    rating_avg: float
    rating_count: int
    in_stock: bool


class FacetValue(BaseModel):
    value: str
    count: int


class PriceBucket(BaseModel):
    min_price_cents: int
    max_price_cents: int | None
    count: int


class Facets(BaseModel):
    brands: list[FacetValue]
    categories: list[FacetValue]
    prices: list[PriceBucket]


class Understood(BaseModel):
    """Hệ thống đã hiểu truy vấn thế nào — giao diện hiện lại bộ lọc giá (US-1.2)."""

    text: str
    english: str
    min_price_cents: int | None
    max_price_cents: int | None


class SearchResponse(BaseModel):
    search_request_id: str
    ranker_version: str
    understood: Understood
    items: list[SearchItem]
    total: int
    facets: Facets
    # Chỉ có khi không ra kết quả nào (US-1.3 AC2)
    suggestions: list[str] = []
    next_page_token: str | None = None


class Suggestion(BaseModel):
    text: str
    kind: Literal["term", "brand", "product"]


class SuggestResponse(BaseModel):
    items: list[Suggestion]
