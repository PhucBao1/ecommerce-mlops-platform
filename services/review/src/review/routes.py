"""API đánh giá (design doc review 4.3)."""

import re
import uuid
from datetime import datetime, timedelta, timezone

from ecom_common.auth import Principal, require_service, require_user_actor
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from ecom_events.envelope import Actor, build_envelope
from ecom_events.outbox import add_event
from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy import func, select, text, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from review.db import db
from review.models import Review
from review.orders import Orders, get_orders
from review.schemas import (
    MyReview,
    MyReviewList,
    ReviewCreate,
    ReviewList,
    ReviewOut,
    ReviewSummary,
    SentimentUpdate,
    Sort,
)
from review.settings import get_settings
from review.text import clean, display_name, language

router = APIRouter(prefix="/v1", tags=["reviews"])
SUBMITTED = "review.review.submitted.v1"
ORDER_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _fields(review: Review, schema: type) -> dict:
    return {f: getattr(review, f) for f in schema.model_fields}


@router.get("/products/{product_id}/reviews", response_model=ReviewList)
def list_reviews(product_id: str, rating: int | None = Query(default=None, ge=1, le=5), verified: bool | None = None,
                 sort: Sort = "helpful", page_size: int = Query(default=10, ge=1, le=50),
                 page_token: str | None = None, session: Session = Depends(db.session)):
    stmt = select(Review).where(Review.product_id == product_id, Review.status == "PUBLISHED")
    if rating:
        stmt = stmt.where(Review.rating == rating)
    if verified:
        stmt = stmt.where(Review.is_verified_purchase)
    # Hai kiểu sắp xếp cùng một khóa ba cột; "newest" thay số lượt hữu ích bằng hằng số
    votes = Review.helpful_votes if sort == "helpful" else text("0")
    if (after := decode_token(page_token, 4)) is not None:
        try:
            position = (int(after[1]), datetime.fromisoformat(after[2]), str(after[3]))
        except (TypeError, ValueError):
            position = None
        if after[0] != sort or position is None:
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không khớp kiểu sắp xếp")
        stmt = stmt.where(tuple_(votes, Review.created_at, Review.id) < tuple_(*position))
    order = [Review.created_at.desc(), Review.id.desc()]
    if sort == "helpful":
        order.insert(0, Review.helpful_votes.desc())
    rows = session.scalars(stmt.order_by(*order).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = None
    if len(rows) > page_size:
        last = page[-1]
        token = encode_token(sort, last.helpful_votes if sort == "helpful" else 0, last.created_at.isoformat(), last.id)
    return ReviewList(items=[ReviewOut(**_fields(r, ReviewOut)) for r in page], next_page_token=token)


@router.get("/products/{product_id}/reviews/summary", response_model=ReviewSummary)
def review_summary(product_id: str, session: Session = Depends(db.session)):
    counts = dict(session.execute(
        select(Review.rating, func.count()).where(Review.product_id == product_id, Review.status == "PUBLISHED")
        .group_by(Review.rating)).all())
    stars = [counts.get(s, 0) for s in range(1, 6)]
    total = sum(stars)
    average = round(sum(s * n for s, n in enumerate(stars, 1)) / total, 2) if total else None
    return ReviewSummary(product_id=product_id, review_count=total, rating_avg=average, stars=stars)


@router.get("/reviews/mine", response_model=MyReviewList)
def my_reviews(order_id: str = Query(max_length=64), principal: Principal = Depends(require_user_actor),
               session: Session = Depends(db.session)):
    """Các đánh giá của chính mình trong một đơn, để biết sản phẩm nào còn viết được."""
    rows = session.scalars(select(Review).where(Review.user_id == principal.user_id, Review.order_id == order_id))
    return MyReviewList(items=[MyReview(**_fields(r, MyReview)) for r in rows])


def _check_purchase(orders: Orders, body: ReviewCreate, user_id: str) -> None:
    """Đơn phải của người viết, đã giao và có sản phẩm này (US-1.12 AC2)."""
    order = orders.get(body.order_id) if ORDER_ID.fullmatch(body.order_id) else None
    if order is None or order["user_id"] != user_id:
        raise not_found("đơn hàng")  # đơn của người khác cũng 404, không để lộ là có đơn đó
    if body.product_id not in order["product_ids"]:
        raise ProblemError(403, "NOT_PURCHASED", "Đơn này không có sản phẩm bạn muốn đánh giá")
    if order["status"] not in ("DELIVERED", "COMPLETED"):
        raise ProblemError(409, "NOT_DELIVERED", "Bạn đánh giá được sau khi nhận hàng")


def _check_rate(session: Session, user_id: str) -> None:
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    written = session.scalar(select(func.count()).where(Review.user_id == user_id, Review.created_at > since))
    if written >= get_settings().max_reviews_per_hour:
        raise ProblemError(429, "RATE_LIMITED", "Bạn viết hơi nhanh, thử lại sau", headers={"Retry-After": "600"})


@router.post("/reviews", response_model=MyReview, status_code=201)
def create_review(body: ReviewCreate, principal: Principal = Depends(require_user_actor),
                  session: Session = Depends(db.session), orders: Orders = Depends(get_orders)):
    """Chỉ chính người mua viết được: token của agent bị từ chối (US-1.12)."""
    user_id = principal.user_id
    _check_rate(session, user_id)
    session.commit()  # không giữ kết nối DB trong lúc gọi cart-order
    _check_purchase(orders, body, user_id)
    content = clean(body.content)
    if not content:
        raise ProblemError(400, "INVALID_REQUEST", "Nội dung đánh giá trống",
                           errors=[{"field": "content", "code": "EMPTY"}])
    review = Review(id=f"rev_{uuid.uuid4().hex}", product_id=body.product_id, user_id=user_id, order_id=body.order_id,
                    rating=body.rating, title="", content=content, language=language(content),
                    is_verified_purchase=True, helpful_votes=0, source="native", display_name=display_name(user_id),
                    status="PUBLISHED", created_at=datetime.now(timezone.utc))
    session.add(review)
    try:
        session.flush()
    except IntegrityError:
        raise ProblemError(409, "ALREADY_REVIEWED", "Bạn đã đánh giá sản phẩm này trong đơn này") from None
    add_event(session, build_envelope(SUBMITTED, {
        "review_id": review.id, "product_id": review.product_id, "order_id": review.order_id,
        "rating": review.rating, "content": review.content, "language": review.language,
        "is_verified_purchase": True,
    }, producer="review", actor=Actor(type="user", id=user_id), user_id=user_id), key=review.product_id)
    session.commit()
    return MyReview(**_fields(review, MyReview))


@router.patch("/internal/reviews/{review_id}/sentiment", status_code=204, dependencies=[Depends(require_service("svc-nlp"))])
def set_sentiment(body: SentimentUpdate, review_id: str = Path(max_length=64), session: Session = Depends(db.session)):
    review = session.get(Review, review_id)
    if review is None:
        raise not_found("đánh giá")
    review.sentiment_score, review.sentiment_model = body.score, body.model
    session.commit()
    return Response(status_code=204)
