"""API đọc của catalog (design doc 4.3). Công khai: không dữ liệu cá nhân, chưa có ghi ở lát 1."""

from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import Select, func, select, tuple_
from sqlalchemy.orm import Session, selectinload

from catalog import cache
from catalog.db import db
from catalog.models import Category, Product, ProductImage, Variant
from catalog.schemas import (
    AttributeOut,
    CategoryList,
    CategoryNode,
    CategoryRef,
    ProductDetail,
    ProductList,
    ProductSummary,
    SellerRef,
    Sort,
    VariantList,
    VariantOut,
    VariantPrice,
    VariantSummary,
)

router = APIRouter(prefix="/v1", tags=["catalog"])
MAX_IDS = 100


def _ids(raw: str) -> list[str]:
    ids = list(dict.fromkeys(i.strip() for i in raw.split(",") if i.strip()))
    if not 1 <= len(ids) <= MAX_IDS:
        raise ProblemError(400, "INVALID_REQUEST", f"Cần 1–{MAX_IDS} ID",
                           errors=[{"field": "ids", "code": "COUNT_OUT_OF_RANGE"}])
    return ids


def _thumbnail():
    return (select(ProductImage.url).where(ProductImage.product_id == Product.id)
            .order_by(ProductImage.position).limit(1).scalar_subquery())


def _summaries() -> Select:
    return (select(Product, Variant, _thumbnail().label("thumbnail"))
            .join(Variant, (Variant.product_id == Product.id) & Variant.is_default)
            .where(Product.status == "ACTIVE"))


def _summary(product: Product, variant: Variant, thumbnail: str | None) -> ProductSummary:
    return ProductSummary(
        id=product.id, title=product.title, brand=product.brand, category_id=product.category_id,
        thumbnail_url=thumbnail, price_cents=variant.price_cents, default_variant_id=variant.id,
        rating_avg=float(product.rating_avg), rating_count=product.rating_count)


@router.get("/products/{product_id}", response_model=ProductDetail)
def get_product(product_id: str, session: Session = Depends(db.session)):
    if (cached := cache.get(product_id)) is not None:
        return Response(cached, media_type="application/json")
    product = session.scalar(
        select(Product).where(Product.id == product_id, Product.status == "ACTIVE")
        .options(selectinload(Product.variants), selectinload(Product.attributes),
                 selectinload(Product.images), selectinload(Product.seller),
                 selectinload(Product.category)))
    if product is None:
        raise not_found("sản phẩm")
    ids = product.category.path.split("/")
    names = {c.id: c for c in session.scalars(select(Category).where(Category.id.in_(ids)))}
    images = [i.url for i in product.images]
    summary = _summary(product, product.default_variant, images[0] if images else None)
    body = ProductDetail(
        **summary.model_dump(),
        features=product.features, description=product.description,
        category_path=[CategoryRef(id=i, name=names[i].name, name_vi=names[i].name_vi) for i in ids],
        seller=SellerRef(id=product.seller.id, name=product.seller.name) if product.seller else None,
        variants=[VariantOut(id=v.id, sku=v.sku, price_cents=v.price_cents,
                             list_price_cents=v.list_price_cents, attributes=v.options)
                  for v in product.variants],
        attributes=[AttributeOut(key=a.key, value=a.value, source=a.source) for a in product.attributes],
        images=images, released_on=product.released_on, status=product.status, version=product.version,
    ).model_dump_json()
    cache.put(product_id, body)
    return Response(body, media_type="application/json")


@router.get("/products", response_model=ProductList)
def get_products(ids: str = Query(description="Tối đa 100 ID, cách nhau dấu phẩy"),
                 session: Session = Depends(db.session)):
    """Lấy theo lô, giữ thứ tự `ids`; ID không có hoặc đã ẩn thì bỏ qua."""
    wanted = _ids(ids)
    found = {p.id: _summary(p, v, t) for p, v, t in
             session.execute(_summaries().where(Product.id.in_(wanted)))}
    return ProductList(items=[found[i] for i in wanted if i in found])


@router.get("/categories", response_model=CategoryList)
def get_categories(max_level: int = Query(default=1, ge=0, le=2), session: Session = Depends(db.session)):
    """Cây danh mục; `product_count` tính cả danh mục con."""
    direct = dict(session.execute(
        select(Product.category_id, func.count()).where(Product.status == "ACTIVE")
        .group_by(Product.category_id)).all())
    categories = session.scalars(select(Category)).all()
    totals: dict[str, int] = {}
    for c in categories:
        for ancestor in c.path.split("/"):
            totals[ancestor] = totals.get(ancestor, 0) + direct.get(c.id, 0)
    items = [CategoryNode(id=c.id, name=c.name, name_vi=c.name_vi, slug=c.slug, parent_id=c.parent_id,
                          level=c.level, product_count=totals[c.id])
             for c in categories if c.level <= max_level and totals[c.id]]
    return CategoryList(items=sorted(items, key=lambda c: (c.level, -c.product_count, c.name)))


@router.get("/categories/{category_id}/products", response_model=ProductList)
def get_category_products(category_id: str, sort: Sort = "popular",
                          page_size: int = Query(default=20, ge=1, le=100), page_token: str | None = None,
                          session: Session = Depends(db.session)):
    category = session.get(Category, category_id)
    if category is None:
        raise not_found("danh mục")
    released = func.coalesce(func.to_char(Product.released_on, "YYYY-MM-DD"), "0001-01-01")
    column, descending = {
        "popular": (Product.rating_count, True), "price_asc": (Variant.price_cents, False),
        "price_desc": (Variant.price_cents, True), "newest": (released, True),
    }[sort]
    stmt = (_summaries().add_columns(column.label("sort_value"))
            .join(Category, Category.id == Product.category_id)
            .where((Category.id == category_id) | Category.path.like(f"{category.path}/%")))
    if (after := decode_token(page_token, 3)) is not None:
        if after[0] != sort or not isinstance(after[1], str if sort == "newest" else int):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không khớp kiểu sắp xếp")
        position = tuple_(column, Product.id)
        stmt = stmt.where(position < tuple_(*after[1:]) if descending else position > tuple_(*after[1:]))
    order = (column.desc(), Product.id.desc()) if descending else (column, Product.id)
    rows = session.execute(stmt.order_by(*order).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = encode_token(sort, page[-1].sort_value, page[-1].Product.id) if len(rows) > page_size else None
    return ProductList(items=[_summary(r.Product, r.Variant, r.thumbnail) for r in page], next_page_token=token)


@router.get("/variants", response_model=VariantList)
def get_variants(ids: str = Query(description="Tối đa 100 ID, cách nhau dấu phẩy"),
                 session: Session = Depends(db.session)):
    """Giá và thông tin hiện tại theo lô — cart-order dùng cho giỏ và checkout."""
    wanted = _ids(ids)
    rows = session.execute(
        select(Product, Variant, _thumbnail().label("thumbnail"), Category.path).join(Variant)
        .join(Category, Category.id == Product.category_id)
        .where(Product.status == "ACTIVE", Variant.id.in_(wanted)))
    found = {v.id: VariantSummary(variant_id=v.id, price_cents=v.price_cents, product_id=p.id, title=p.title,
                                  thumbnail_url=t, seller_id=p.seller_id, category_id=p.category_id,
                                  category_ids=path.split("/"))
             for p, v, t, path in rows}
    return VariantList(items=[found[i] for i in wanted if i in found])


@router.get("/variants/{variant_id}/price", response_model=VariantPrice)
def get_variant_price(variant_id: str, session: Session = Depends(db.session)):
    price = session.scalar(select(Variant.price_cents).join(Product, Product.id == Variant.product_id)
                           .where(Variant.id == variant_id, Product.status == "ACTIVE"))
    if price is None:
        raise not_found("biến thể")
    return VariantPrice(variant_id=variant_id, price_cents=price)
