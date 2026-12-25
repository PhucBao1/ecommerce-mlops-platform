"""API cho người bán và ops (US-3.1, US-3.2, US-3.3). `seller_id` chỉ lấy từ token.

Không có endpoint "chấp nhận": người bán đưa giá trị vào form rồi lưu qua catalog, service nhận kết quả từ event.
"""

import uuid
from datetime import datetime
from typing import Literal

from ecom_common.auth import Principal, require_role, require_seller
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.orm import Session

from enrichment.db import db
from enrichment.metrics import DECISIONS
from enrichment.models import Job, Product, Suggestion
from enrichment.pipeline import MAX_ATTEMPTS
from enrichment.taxonomy import load_taxonomy

router = APIRouter(prefix="/v1", tags=["enrichment"])
read = require_seller("catalog:read")
write = require_seller("seller:catalog:write")
ops = require_role("ops", "admin")
SHORT_TEXT = 200  # ký tự, gồm tiêu đề, gạch đầu dòng và mô tả


class MissingOut(BaseModel):
    key: str
    name_vi: str
    required: bool


class SuggestionOut(BaseModel):
    id: int
    key: str = Field(description="Tên khóa để lưu vào sản phẩm")
    name_vi: str
    value: str = Field(description="Giá trị để lưu vào sản phẩm")
    value_vi: str
    evidence: str = Field(description="Đoạn nguyên văn trong nội dung sản phẩm")
    confidence: float | None = Field(description="Tỉ lệ đúng đo được của thuộc tính này; null khi chưa đủ dữ liệu để đo")
    source: Literal["ai"] = "ai"


class SuggestionList(BaseModel):
    status: Literal["waiting", "ready", "failed", "unsupported"] = Field(
        description="unsupported: danh mục chưa có khung thuộc tính")
    version: int = Field(description="Gợi ý tính trên bản này của sản phẩm; nhỏ hơn bản vừa lưu thì hỏi lại sau")
    items: list[SuggestionOut]
    missing: list[MissingOut]


class QualityItem(BaseModel):
    product_id: str
    title: str
    status: str
    missing_required: list[str]
    missing_optional: list[str]
    short_text: bool
    checked: bool = Field(description="Ngành hàng đã có khung; false thì hai danh sách thiếu luôn rỗng")
    suggestions: int


class QualityList(BaseModel):
    items: list[QualityItem]
    checked: int = Field(description="Số sản phẩm thuộc ngành hàng đã có khung")
    incomplete: int = Field(description="Số sản phẩm thiếu ít nhất một thuộc tính bắt buộc")
    next_page_token: str | None = None


class JobIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch: str | None = None
    max_products: int | None = Field(default=None, ge=1)
    auto_write: bool = Field(default=False, description="Ghi thẳng các thuộc tính đã đạt ngưỡng precision")


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    branch: str | None
    max_products: int | None
    auto_write: bool
    status: Literal["QUEUED", "RUNNING", "DONE", "STOPPED_BUDGET", "FAILED"]
    done: int
    failed: int
    suggested: int
    written: int
    cost_usd: float
    created_at: datetime
    finished_at: datetime | None


@router.get("/seller/products/{product_id}/suggestions", response_model=SuggestionList)
def list_suggestions(product_id: str, principal: Principal = Depends(read), session: Session = Depends(db.session)):
    product = session.scalar(select(Product).where(Product.id == product_id, Product.seller_id == principal.seller_id))
    if product is None:
        raise not_found("sản phẩm")
    if product.branch is None:
        return SuggestionList(status="unsupported", version=product.version, items=[], missing=[])
    attributes = load_taxonomy()[product.branch].attributes
    rows = session.scalars(select(Suggestion).where(Suggestion.product_id == product_id, Suggestion.status == "pending")).all()
    rows = sorted((r for r in rows if r.attribute in product.missing), key=lambda r: list(attributes).index(r.attribute))
    status = "waiting" if product.queued_at else "failed" if product.attempts >= MAX_ATTEMPTS else "ready"
    return SuggestionList(
        status=status, version=product.version,
        items=[SuggestionOut(id=r.id, key=a.key, name_vi=a.name_vi, value=r.value, value_vi=a.display(r.value),
                             evidence=r.evidence, confidence=r.confidence)
               for r in rows for a in [attributes[r.attribute]]],
        missing=[MissingOut(key=a.key, name_vi=a.name_vi, required=a.required)
                 for a in attributes.values() if a.id in product.missing])


@router.post("/seller/suggestions/{suggestion_id}:reject", status_code=204)
def reject_suggestion(suggestion_id: int, principal: Principal = Depends(write), session: Session = Depends(db.session)):
    """Bỏ gợi ý; đúng giá trị này sẽ không được gợi ý lại. Bấm lặp không sao."""
    row = session.scalar(select(Suggestion).where(Suggestion.id == suggestion_id, Suggestion.seller_id == principal.seller_id)
                         .with_for_update())
    if row is None:
        raise not_found("gợi ý")
    if row.status == "pending":
        row.status, row.decided_by, row.decided_at = "rejected", principal.user_id, func.now()
        session.commit()
        DECISIONS.labels("rejected").inc()
    elif row.status != "rejected":
        raise ProblemError(409, "ALREADY_DECIDED", "Gợi ý này đã được xử lý")
    return Response(status_code=204)


@router.get("/seller/listing-quality", response_model=QualityList)
def listing_quality(page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                    principal: Principal = Depends(read), session: Session = Depends(db.session)):
    """Sản phẩm cần bổ sung, thiếu nhiều thuộc tính bắt buộc nhất lên đầu (US-3.2 AC1)."""
    mine = (Product.seller_id == principal.seller_id, Product.status != "HIDDEN")
    waiting = select(Suggestion.product_id, func.count().label("n")).where(
        Suggestion.seller_id == principal.seller_id, Suggestion.status == "pending").group_by(Suggestion.product_id).subquery()
    short = func.length(Product.text) < SHORT_TEXT
    stmt = (select(Product, func.coalesce(waiting.c.n, 0), short).outerjoin(waiting, waiting.c.product_id == Product.id)
            .where(*mine, or_(Product.missing_required > 0, short, waiting.c.n > 0)))
    if (after := decode_token(page_token, 2)) is not None:
        if not isinstance(after[0], int) or not isinstance(after[1], str):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ")
        stmt = stmt.where(tuple_(-Product.missing_required, Product.id) > tuple_(after[0], after[1]))
    rows = session.execute(stmt.order_by(-Product.missing_required, Product.id).limit(page_size + 1)).all()
    checked, incomplete = session.execute(select(
        func.count().filter(Product.branch.is_not(None)), func.count().filter(Product.missing_required > 0)).where(*mine)).one()
    items = []
    for product, count, is_short in rows[:page_size]:
        spec = load_taxonomy()[product.branch].attributes if product.branch else {}
        lacking = [a for a in spec.values() if a.id in product.missing]
        items.append(QualityItem(
            product_id=product.id, title=product.title, status=product.status, short_text=is_short, suggestions=count,
            checked=product.branch is not None,
            missing_required=[a.name_vi for a in lacking if a.required],
            missing_optional=[a.name_vi for a in lacking if not a.required]))
    last = rows[page_size - 1][0] if len(rows) > page_size else None
    return QualityList(items=items, checked=checked, incomplete=incomplete,
                       next_page_token=encode_token(-last.missing_required, last.id) if last else None)


@router.post("/jobs", response_model=JobOut, status_code=202)
def create_job(body: JobIn, principal: Principal = Depends(ops), session: Session = Depends(db.session)):
    """Trích cho hàng đang bán còn thiếu thuộc tính. Chạy lại là làm tiếp phần chưa trích."""
    if body.branch and body.branch not in load_taxonomy():
        raise ProblemError(400, "INVALID_REQUEST", "Nhánh hàng chưa có khung thuộc tính",
                           errors=[{"field": "branch", "code": "UNKNOWN_BRANCH"}])
    if session.scalar(select(Job.id).where(Job.status.in_(["QUEUED", "RUNNING"])).limit(1)):
        raise ProblemError(409, "JOB_RUNNING", "Đang có job chạy, chờ xong rồi tạo job mới")
    job = Job(id=f"enj_{uuid.uuid4().hex[:20]}", created_by=principal.user_id, **body.model_dump())
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


@router.get("/jobs/{job_id}", response_model=JobOut, dependencies=[Depends(ops)])
def get_job(job_id: str, session: Session = Depends(db.session)):
    job = session.get(Job, job_id)
    if job is None:
        raise not_found("job")
    return job
