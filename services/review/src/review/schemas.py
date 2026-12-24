"""Hợp đồng API (docs/reference/openapi/review.json)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from review.models import MAX_CONTENT

Sort = Literal["helpful", "newest"]
Status = Literal["PUBLISHED", "PENDING", "HIDDEN"]


class ReviewOut(BaseModel):
    id: str
    product_id: str
    rating: int
    title: str
    content: str
    language: str
    is_verified_purchase: bool
    helpful_votes: int
    source: Literal["amazon_import", "native"]
    display_name: str
    created_at: datetime


class ReviewList(BaseModel):
    items: list[ReviewOut]
    next_page_token: str | None = None


class ReviewSummary(BaseModel):
    """Tính trên các review đang hiển thị, không phải tổng số đánh giá Amazon của sản phẩm."""

    product_id: str
    review_count: int
    rating_avg: float | None
    # Số review theo sao, từ 1 tới 5
    stars: list[int]


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(max_length=64)
    product_id: str = Field(max_length=64)
    rating: int = Field(ge=1, le=5, strict=True)
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_CONTENT)]


class MyReview(ReviewOut):
    order_id: str
    status: Status


class MyReviewList(BaseModel):
    items: list[MyReview]


class SentimentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # -1 tiêu cực … 1 tích cực
    score: float = Field(ge=-1, le=1)
    model: str = Field(min_length=1, max_length=100)
