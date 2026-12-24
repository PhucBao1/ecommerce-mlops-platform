"""Hợp đồng API (docs/reference/openapi/catalog.json)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

Sort = Literal["popular", "price_asc", "price_desc", "newest"]


class CategoryRef(BaseModel):
    id: str
    name: str
    name_vi: str | None


class CategoryNode(CategoryRef):
    slug: str
    parent_id: str | None
    level: int
    product_count: int


class SellerRef(BaseModel):
    id: str
    name: str


class VariantOut(BaseModel):
    id: str
    sku: str
    price_cents: int
    list_price_cents: int | None
    currency: str = "USD"
    attributes: dict[str, str]


class AttributeOut(BaseModel):
    key: str
    value: str
    source: str


class ProductSummary(BaseModel):
    id: str
    title: str
    brand: str | None
    category_id: str
    thumbnail_url: str | None
    price_cents: int
    currency: str = "USD"
    default_variant_id: str
    rating_avg: float
    rating_count: int


class ProductDetail(ProductSummary):
    features: list[str]
    description: str
    category_path: list[CategoryRef]
    seller: SellerRef | None
    variants: list[VariantOut]
    attributes: list[AttributeOut]
    images: list[str]
    released_on: date | None
    status: str
    version: int


class ProductList(BaseModel):
    items: list[ProductSummary]
    next_page_token: str | None = None


class CategoryList(BaseModel):
    items: list[CategoryNode]


class VariantPrice(BaseModel):
    variant_id: str
    price_cents: int
    currency: str = "USD"


class VariantSummary(VariantPrice):
    """Đủ để hiện một dòng giỏ hàng và chụp vào đơn."""

    product_id: str
    title: str
    thumbnail_url: str | None
    seller_id: str | None
    category_id: str
    category_ids: list[str]  # từ gốc tới lá, để kiểm hạn mức danh mục của mandate


class VariantList(BaseModel):
    items: list[VariantSummary]
