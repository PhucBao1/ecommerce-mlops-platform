"""Người bán quản lý sản phẩm của mình (US-3.1, US-3.6; design doc seller-center 4.1, 4.3).

`seller_id` chỉ lấy từ token; sản phẩm của shop khác trả 404 như không tồn tại. Mọi thay đổi khóa dòng sản phẩm,
ghi nhật ký và event trong cùng transaction.
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from ecom_common.auth import Principal, require_seller, require_service
from ecom_common.idempotency import claim_key, idempotency_key, save_response
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from ecom_events.envelope import Actor
from fastapi import APIRouter, Depends, Query
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session, selectinload

from catalog import cache
from catalog.db import db
from catalog.events import category_names, product_upserted
from catalog.models import AuditLog, Category, PriceHistory, Product, ProductAttribute, ProductImage, Seller, Variant
from catalog.routes import MAX_IDS, _ids
from catalog.schemas import AttributeOut
from catalog.settings import get_settings

router = APIRouter(prefix="/v1", tags=["seller"])
SELLER_EDITED = "seller"  # content_hash của sản phẩm người bán đã sửa: job import không ghi đè
ENRICHMENT = Actor(type="system", id="svc-enrichment")
MAX_PRICE_CHANGE = 50  # phần trăm mỗi lần
read = require_seller("catalog:read")
write = require_seller("seller:catalog:write")
write_price = require_seller("seller:price:write")
own_hands = require_seller()

Status = Literal["DRAFT", "ACTIVE", "HIDDEN"]


def _line(max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


# Rộng hơn nội dung dài nhất của dữ liệu Amazon, để mở ra rồi lưu lại không bị từ chối
Title, Feature, Value = _line(500), _line(2000), _line(4000)
Price = Annotated[int, Field(ge=1, le=100_000_000)]


def _allowed_image(url: str) -> str:
    # Ảnh tải thẳng từ trình duyệt của khách: link tùy ý sẽ thành công cụ theo dõi khách
    if not any(url.startswith(f"https://{host}/") for host in get_settings().image_hosts.split(",")):
        raise ValueError("ảnh phải là https và nằm trên máy chủ ảnh được phép")
    return url


Image = Annotated[str, StringConstraints(max_length=500), AfterValidator(_allowed_image)]


class AttributeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    value: Value


class ProductFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    category_id: str
    brand: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    description: str = Field(default="", max_length=10_000)
    features: list[Feature] = Field(default=[], max_length=20)
    attributes: list[AttributeIn] = Field(default=[], max_length=50)
    images: list[Image] = Field(default=[], max_length=10)


class ProductCreate(ProductFields):
    price_cents: Price


class ProductPatch(BaseModel):
    """Chỉ trường có gửi mới đổi. `revision` là bản người bán đang nhìn."""

    model_config = ConfigDict(extra="forbid")

    revision: int
    title: Title = None
    category_id: str = None
    brand: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    description: str = Field(default=None, max_length=10_000)
    features: list[Feature] = Field(default=None, max_length=20)
    attributes: list[AttributeIn] = Field(default=None, max_length=50)
    images: list[Image] = Field(default=None, max_length=10)


class RevisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int


class PriceIn(RevisionIn):
    price_cents: Price


class SellerProduct(BaseModel):
    id: str
    default_variant_id: str
    title: str
    brand: str | None
    category_id: str
    thumbnail_url: str | None
    price_cents: int
    currency: str = "USD"
    rating_avg: float
    rating_count: int
    status: Status
    revision: int
    updated_at: datetime


class SellerProductDetail(SellerProduct):
    description: str
    features: list[str]
    attributes: list[AttributeOut]
    images: list[str]
    version: int = Field(description="Tăng ở mọi thay đổi, trùng `version` trong event; để biết service khác đã theo kịp chưa")


class SellerProductList(BaseModel):
    items: list[SellerProduct]
    next_page_token: str | None = None


class ActorOut(BaseModel):
    type: Literal["user", "agent", "system"]


class ChangeOut(BaseModel):
    id: int
    product_id: str
    title: str
    action: Literal["create", "update", "price", "publish", "archive", "undo"]
    before: dict[str, Any]
    after: dict[str, Any]
    actor: ActorOut
    created_at: datetime
    undone: bool
    can_undo: bool


class ChangeList(BaseModel):
    items: list[ChangeOut]
    next_page_token: str | None = None


class VariantOwner(BaseModel):
    variant_id: str
    product_id: str
    seller_id: str | None
    title: str
    status: Status


class VariantOwnerList(BaseModel):
    items: list[VariantOwner]


def _out(product: Product) -> SellerProductDetail:
    images = [i.url for i in product.images]
    variant = product.default_variant
    return SellerProductDetail(
        **{k: getattr(product, k) for k in ("id", "title", "brand", "category_id", "rating_count", "status", "revision",
                                            "updated_at", "description", "features", "version")},
        default_variant_id=variant.id, price_cents=variant.price_cents, rating_avg=float(product.rating_avg),
        thumbnail_url=images[0] if images else None, images=images,
        attributes=[AttributeOut(key=a.key, value=a.value, source=a.source) for a in product.attributes])


def _mine(session: Session, product_id: str, principal: Principal, *, lock: bool = False) -> Product:
    stmt = select(Product).where(Product.id == product_id, Product.seller_id == principal.seller_id)
    product = session.scalar(stmt.with_for_update().execution_options(populate_existing=True) if lock else stmt)
    if product is None:
        raise not_found("sản phẩm")
    return product


def _for_edit(session: Session, product_id: str, principal: Principal, revision: int) -> Product:
    product = _mine(session, product_id, principal, lock=True)
    if product.revision != revision:
        raise ProblemError(409, "REVISION_CONFLICT", "Sản phẩm vừa được sửa ở nơi khác, tải lại rồi sửa tiếp")
    return product


def _check_category(session: Session, category_id: str) -> None:
    if session.get(Category, category_id) is None:
        raise ProblemError(400, "INVALID_REQUEST", "Danh mục không tồn tại",
                           errors=[{"field": "category_id", "code": "UNKNOWN_CATEGORY"}])


def _read(product: Product, field: str) -> Any:
    if field == "price_cents":
        return product.default_variant.price_cents
    if field == "images":
        return [i.url for i in product.images]
    if field == "attributes":
        return [{"key": a.key, "value": a.value, "source": a.source} for a in product.attributes]
    return getattr(product, field)


def _write(session: Session, product: Product, field: str, value: Any) -> None:
    if field == "price_cents":
        product.default_variant.price_cents = value
        session.add(PriceHistory(variant_id=product.default_variant.id, price_cents=value))
    elif field == "images":
        product.images.clear()
        session.flush()  # xóa dòng cũ trước khi chèn cùng khóa
        product.images = [ProductImage(position=i, url=u) for i, u in enumerate(value)]
    elif field == "attributes":
        product.attributes.clear()
        session.flush()
        product.attributes = [ProductAttribute(**a, position=i) for i, a in enumerate(value)]
    else:
        setattr(product, field, value)


def _attributes(product: Product | None, wanted: list[dict]) -> list[dict]:
    """Giá trị giữ nguyên thì giữ nguồn cũ; sửa hoặc thêm thì nguồn là người bán."""
    old = {(a["key"], a["value"]): a["source"] for a in _read(product, "attributes")} if product else {}
    unique = {a["key"]: a["value"] for a in wanted}
    return [{"key": k, "value": v, "source": old.get((k, v), "seller")} for k, v in unique.items()]


def _change(session: Session, product: Product, principal: Principal, action: str, values: dict[str, Any],
            undo_of: int | None = None) -> None:
    """Áp giá trị mới, ghi nhật ký phần thực sự đổi, phát event. Không đổi gì thì không làm gì."""
    before = {k: _read(product, k) for k in values}
    changed = {k: v for k, v in values.items() if before[k] != v}
    if not changed:
        return
    for field, value in changed.items():
        _write(session, product, field, value)
    product.content_hash = SELLER_EDITED
    product.version += 1
    product.revision += 1
    product.updated_at = func.now()
    _record(session, product, _actor(principal), action, {k: before[k] for k in changed}, changed, undo_of)


def _actor(principal: Principal) -> Actor:
    return Actor(**principal.actor.model_dump())


def _record(session: Session, product: Product, actor: Actor, action: str, before: dict, after: dict,
            undo_of: int | None = None) -> None:
    session.add(AuditLog(seller_id=product.seller_id, product_id=product.id, action=action, before=before, after=after,
                         actor=actor.model_dump(), undo_of=undo_of))
    session.flush()
    session.refresh(product)
    product_upserted(session, product, category_names(session, product), actor)


def _commit(session: Session, product: Product) -> SellerProductDetail:
    out = _out(product)
    session.commit()
    cache.drop([product.id])
    return out


@router.get("/seller/products", response_model=SellerProductList)
def list_products(status: Status | None = None, q: str = Query(default="", max_length=100),
                  page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                  principal: Principal = Depends(read), session: Session = Depends(db.session)):
    stmt = (select(Product).where(Product.seller_id == principal.seller_id)
            .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.attributes)))
    if status:
        stmt = stmt.where(Product.status == status)
    if q.strip():
        stmt = stmt.where(Product.title.icontains(q.strip(), autoescape=True))
    key = (Product.created_at, Product.id)
    if (after := decode_token(page_token, 2)) is not None:
        try:
            stmt = stmt.where(tuple_(*key) < tuple_(datetime.fromisoformat(after[0]), after[1]))
        except (TypeError, ValueError):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ") from None
    rows = session.scalars(stmt.order_by(*(c.desc() for c in key)).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = encode_token(page[-1].created_at.isoformat(), page[-1].id) if len(rows) > page_size else None
    return SellerProductList(items=[SellerProduct(**_out(p).model_dump(include=set(SellerProduct.model_fields)))
                                    for p in page], next_page_token=token)


@router.get("/seller/products/{product_id}", response_model=SellerProductDetail)
def get_own_product(product_id: str, principal: Principal = Depends(read), session: Session = Depends(db.session)):
    return _out(_mine(session, product_id, principal))


@router.post("/seller/products", response_model=SellerProductDetail, status_code=201)
def create_product(body: ProductCreate, key: str = Depends(idempotency_key), principal: Principal = Depends(write),
                   session: Session = Depends(db.session)):
    """Tạo bản nháp: khách chưa thấy, đăng bằng `:publish`."""
    claim = claim_key(session, key, scope=f"product:{principal.seller_id}", request=body.model_dump())
    if claim.done:
        return claim.replay()
    if session.get(Seller, principal.seller_id) is None:
        raise ProblemError(403, "SELLER_REQUIRED", "Tài khoản chưa gắn với gian hàng nào")
    _check_category(session, body.category_id)
    code = uuid.uuid4().hex[:20]
    product = Product(id=f"prd_{code}", source_id=f"seller:{code}", seller_id=principal.seller_id, status="DRAFT",
                      rating_avg=0, rating_count=0, rating_sum=0, content_hash=SELLER_EDITED, version=1, revision=1,
                      **body.model_dump(include={"title", "category_id", "brand", "description", "features"}))
    product.variants = [Variant(id=f"var_{code}", sku=code, is_default=True, options={}, price_cents=body.price_cents)]
    product.attributes = [ProductAttribute(**a, position=i) for i, a in
                          enumerate(_attributes(None, body.model_dump()["attributes"]))]
    product.images = [ProductImage(position=i, url=u) for i, u in enumerate(body.images)]
    session.add(product)
    session.flush()
    session.add(PriceHistory(variant_id=product.default_variant.id, price_cents=body.price_cents))
    _record(session, product, _actor(principal), "create", {}, {"title": product.title, "price_cents": body.price_cents})
    save_response(session, claim, 201, _out(product).model_dump(mode="json"))
    return _commit(session, product)


@router.patch("/seller/products/{product_id}", response_model=SellerProductDetail)
def update_product(product_id: str, body: ProductPatch, principal: Principal = Depends(write),
                   session: Session = Depends(db.session)):
    product = _for_edit(session, product_id, principal, body.revision)
    values = body.model_dump(exclude_unset=True, exclude={"revision"})
    if "category_id" in values:
        _check_category(session, values["category_id"])
    if "attributes" in values:
        values["attributes"] = _attributes(product, values["attributes"])
    _change(session, product, principal, "update", values)
    return _commit(session, product)


@router.post("/seller/products/{product_id}:publish", response_model=SellerProductDetail)
def publish_product(product_id: str, body: RevisionIn, principal: Principal = Depends(write),
                    session: Session = Depends(db.session)):
    product = _for_edit(session, product_id, principal, body.revision)
    if product.status == "DRAFT" and product.released_on is None:
        product.released_on = date.today()
    _change(session, product, principal, "publish", {"status": "ACTIVE"})
    return _commit(session, product)


@router.post("/seller/products/{product_id}:archive", response_model=SellerProductDetail)
def archive_product(product_id: str, body: RevisionIn, principal: Principal = Depends(write),
                    session: Session = Depends(db.session)):
    """Ẩn khỏi sàn. Đơn cũ giữ bản chụp riêng nên không ảnh hưởng."""
    product = _for_edit(session, product_id, principal, body.revision)
    _change(session, product, principal, "archive", {"status": "HIDDEN"})
    return _commit(session, product)


@router.patch("/seller/variants/{variant_id}/price", response_model=SellerProductDetail)
def change_price(variant_id: str, body: PriceIn, principal: Principal = Depends(write_price),
                 session: Session = Depends(db.session)):
    """Chặn đổi quá ±50% một lần (US-3.6 AC1). Bản nháp chưa ai thấy nên sửa tự do."""
    product_id = session.scalar(select(Variant.product_id).where(Variant.id == variant_id, Variant.is_default))
    product = _for_edit(session, product_id or "", principal, body.revision)
    old = product.default_variant.price_cents
    if product.status != "DRAFT" and abs(body.price_cents - old) * 100 > old * MAX_PRICE_CHANGE:
        low, high = -(-old * (100 - MAX_PRICE_CHANGE) // 100), old * (100 + MAX_PRICE_CHANGE) // 100
        raise ProblemError(409, "PRICE_CHANGE_TOO_LARGE", f"Mỗi lần chỉ đổi giá trong khoảng ±{MAX_PRICE_CHANGE}%",
                           errors=[{"field": "price_cents", "code": "PRICE_CHANGE_TOO_LARGE", "min": low, "max": high}])
    _change(session, product, principal, "price", {"price_cents": body.price_cents})
    return _commit(session, product)


@router.get("/seller/changes", response_model=ChangeList)
def list_changes(product_id: str | None = None, page_size: int = Query(default=20, ge=1, le=100),
                 page_token: str | None = None, principal: Principal = Depends(read),
                 session: Session = Depends(db.session)):
    stmt = select(AuditLog, Product.title).join(Product).where(AuditLog.seller_id == principal.seller_id)
    if product_id:
        stmt = stmt.where(AuditLog.product_id == product_id)
    if (after := decode_token(page_token, 1)) is not None:
        if not isinstance(after[0], int):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ")
        stmt = stmt.where(AuditLog.id < after[0])
    rows = session.execute(stmt.order_by(AuditLog.id.desc()).limit(page_size + 1)).all()
    page = rows[:page_size]
    undone = set(session.scalars(select(AuditLog.undo_of).where(AuditLog.undo_of.in_([r.AuditLog.id for r in page]))))
    return ChangeList(
        items=[ChangeOut(**{k: getattr(r.AuditLog, k) for k in ("id", "product_id", "action", "before", "after", "created_at")},
                         actor=ActorOut(type=r.AuditLog.actor["type"]), title=r.title, undone=r.AuditLog.id in undone,
                         can_undo=_undoable(r.AuditLog) and r.AuditLog.id not in undone) for r in page],
        next_page_token=encode_token(page[-1].AuditLog.id) if len(rows) > page_size else None)


def _undoable(change: AuditLog) -> bool:
    # Đăng lần đầu thì trước đó là bản nháp: không quay về nháp, dùng "ẩn" thay
    return change.action != "create" and change.before.get("status") != "DRAFT"


@router.post("/seller/changes/{change_id}:undo", response_model=SellerProductDetail)
def undo_change(change_id: int, key: str = Depends(idempotency_key), principal: Principal = Depends(own_hands),
                session: Session = Depends(db.session)):
    """Trả các trường về giá trị trước thay đổi (US-3.6 AC2). Không áp giới hạn ±50%: đây là giá đã từng dùng."""
    claim = claim_key(session, key, scope=f"undo:{principal.seller_id}", request={"change_id": change_id})
    if claim.done:
        return claim.replay()
    change = session.get(AuditLog, change_id)
    if change is None or change.seller_id != principal.seller_id:
        raise not_found("thay đổi")
    product = _mine(session, change.product_id, principal, lock=True)
    if not _undoable(change):
        raise ProblemError(409, "NOT_UNDOABLE", "Thay đổi này không hoàn tác được")
    if session.scalar(select(AuditLog.id).where(AuditLog.undo_of == change.id)):
        raise ProblemError(409, "ALREADY_UNDONE", "Thay đổi này đã được hoàn tác")
    if any(_read(product, k) != v for k, v in change.after.items()):
        raise ProblemError(409, "CHANGED_SINCE", "Đã có thay đổi mới hơn trên cùng thông tin, hãy hoàn tác thay đổi đó trước")
    _change(session, product, principal, "undo", change.before, undo_of=change.id)
    save_response(session, claim, 200, _out(product).model_dump(mode="json"))
    return _commit(session, product)


class WrittenAttribute(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    value: Value
    confidence: float | None = Field(default=None, ge=0, le=1)


class AttributesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attributes: list[WrittenAttribute] = Field(min_length=1, max_length=50)


class AttributesWritten(BaseModel):
    written: list[str]


@router.post("/internal/products/{product_id}/attributes", response_model=AttributesWritten,
             dependencies=[Depends(require_service("svc-enrichment"))])
def write_attributes(product_id: str, body: AttributesIn, session: Session = Depends(db.session)):
    """Thêm thuộc tính máy trích được (US-3.3). Chỉ thêm khóa chưa có, và bỏ qua sản phẩm người bán đã tự sửa.

    Có trong lịch sử thay đổi nên người bán hoàn tác được. Gọi lặp không ghi đôi vì khóa đã có.
    """
    product = session.scalar(select(Product).where(Product.id == product_id).with_for_update())
    if product is None:
        raise not_found("sản phẩm")
    have = {a.key.lower() for a in product.attributes}
    new = {a.key: a for a in body.attributes if a.key.lower() not in have}
    if product.content_hash == SELLER_EDITED or not new:
        return AttributesWritten(written=[])
    before = _read(product, "attributes")
    start = max((a.position for a in product.attributes), default=-1) + 1
    product.attributes.extend(ProductAttribute(key=a.key, value=a.value, confidence=a.confidence, source="enrichment", position=start + i)
                              for i, a in enumerate(new.values()))
    product.version += 1
    product.revision += 1
    product.updated_at = func.now()
    session.flush()
    _record(session, product, ENRICHMENT, "update", {"attributes": before}, {"attributes": _read(product, "attributes")})
    session.commit()
    cache.drop([product.id])
    return AttributesWritten(written=list(new))


@router.get("/internal/variants", response_model=VariantOwnerList, dependencies=[Depends(require_service("svc-cart-order"))])
def variant_owners(ids: str = Query(description=f"Tối đa {MAX_IDS} ID"), session: Session = Depends(db.session)):
    """Biến thể thuộc shop nào, kể cả nháp và đã ẩn — cart-order kiểm quyền trước khi sửa tồn kho."""
    rows = session.execute(select(Variant.id, Product).join(Product, Product.id == Variant.product_id)
                           .where(Variant.id.in_(_ids(ids))))
    return VariantOwnerList(items=[VariantOwner(variant_id=v, product_id=p.id, seller_id=p.seller_id, title=p.title,
                                                status=p.status) for v, p in rows])
