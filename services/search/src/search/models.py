"""Bảng của search_db (design doc search 4.1)."""

from ecom_events.consumer import ProcessedEvent  # noqa: F401  (cùng metadata)
from ecom_events.outbox import Base
from pgvector.sqlalchemy import Vector
from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

DIMENSIONS = 384


class SearchDocument(Base):
    __tablename__ = "search_documents"

    product_id: Mapped[str] = mapped_column(primary_key=True)
    variant_id: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    brand: Mapped[str | None]
    category_ids: Mapped[list[str]] = mapped_column(ARRAY(Text))
    category_path: Mapped[str] = mapped_column(Text)
    attrs_text: Mapped[str] = mapped_column(Text)
    price_cents: Mapped[int]
    thumbnail_url: Mapped[str | None] = mapped_column(Text)
    rating_avg: Mapped[float]
    rating_count: Mapped[int]
    in_stock: Mapped[bool]
    status: Mapped[str]
    version: Mapped[int]
    tsv: Mapped[str] = mapped_column(TSVECTOR, deferred=True)  # cột sinh, không bao giờ ghi
    head_tsv: Mapped[str] = mapped_column(TSVECTOR, deferred=True)  # chỉ tiêu đề, brand, danh mục
    embedding: Mapped[list[float]] = mapped_column(Vector(DIMENSIONS), deferred=True)
    embedding_model: Mapped[str]


class VariantStock(Base):
    __tablename__ = "variant_stock"

    variant_id: Mapped[str] = mapped_column(primary_key=True)
    available: Mapped[int]
    version: Mapped[int]
