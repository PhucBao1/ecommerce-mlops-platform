"""Bảng của catalog_db (design doc catalog 4.1). Schema đổi qua Alembic."""

from datetime import date, datetime
from decimal import Decimal

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base, OutboxEvent  # noqa: F401
from sqlalchemy import DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str]
    name_vi: Mapped[str | None]
    slug: Mapped[str]
    path: Mapped[str]
    level: Mapped[int]


class Seller(Base):
    __tablename__ = "sellers"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    logo_url: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="ACTIVE")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(unique=True)
    seller_id: Mapped[str | None] = mapped_column(ForeignKey("sellers.id"))
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.id"))
    brand: Mapped[str | None]
    title: Mapped[str]
    features: Mapped[list[str]] = mapped_column(ARRAY(Text))
    description: Mapped[str] = mapped_column(Text)
    rating_avg: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int]
    # Nguồn của rating_avg: cộng dồn vào số đã làm tròn thì 1 review giữa 10.000 không bao giờ hiện ra
    rating_sum: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    released_on: Mapped[date | None]
    status: Mapped[str] = mapped_column(server_default="ACTIVE")
    content_hash: Mapped[str]
    version: Mapped[int] = mapped_column(server_default="1")  # mọi thay đổi, để consumer bỏ event cũ
    revision: Mapped[int] = mapped_column(server_default="1")  # chỉ khi nội dung bị sửa, để khóa lạc quan
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())

    category: Mapped[Category] = relationship()
    seller: Mapped[Seller | None] = relationship()
    variants: Mapped[list["Variant"]] = relationship(order_by="Variant.id", cascade="all, delete-orphan")
    attributes: Mapped[list["ProductAttribute"]] = relationship(
        order_by="ProductAttribute.position", cascade="all, delete-orphan")
    images: Mapped[list["ProductImage"]] = relationship(
        order_by="ProductImage.position", cascade="all, delete-orphan")

    @property
    def default_variant(self) -> "Variant":
        return next((v for v in self.variants if v.is_default), self.variants[0])


class Variant(Base):
    __tablename__ = "variants"

    id: Mapped[str] = mapped_column(primary_key=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    sku: Mapped[str] = mapped_column(unique=True)
    price_cents: Mapped[int]
    list_price_cents: Mapped[int | None]
    # `attributes` của biến thể (màu, cỡ); lát 1 luôn rỗng
    options: Mapped[dict] = mapped_column("attributes", JSONB, default=dict)
    is_default: Mapped[bool] = mapped_column(default=True)


class ProductAttribute(Base):
    __tablename__ = "product_attributes"

    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(primary_key=True, default="dataset")
    value: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None]
    position: Mapped[int] = mapped_column(default=0)


class ProductImage(Base):
    __tablename__ = "product_images"

    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(Text)


class PriceHistory(Base):
    __tablename__ = "price_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[str] = mapped_column(ForeignKey("variants.id"))
    price_cents: Mapped[int]
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    """Nhật ký thay đổi của người bán. `before`/`after` chỉ chứa trường đã đổi, đủ để hoàn tác."""

    __tablename__ = "seller_audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    seller_id: Mapped[str]
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    action: Mapped[str]
    before: Mapped[dict] = mapped_column(JSONB)
    after: Mapped[dict] = mapped_column(JSONB)
    actor: Mapped[dict] = mapped_column(JSONB)
    undo_of: Mapped[int | None] = mapped_column(ForeignKey("seller_audit_log.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
