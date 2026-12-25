from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Product(Base):
    """Bản chụp sản phẩm từ `catalog.product.upserted.v1`, đủ để trích và xếp hạng thiếu sót mà không hỏi lại catalog."""

    __tablename__ = "products"

    id: Mapped[str] = mapped_column(primary_key=True)
    seller_id: Mapped[str | None]
    version: Mapped[int]
    status: Mapped[str]
    title: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    branch: Mapped[str | None]  # None: danh mục chưa có khung
    attributes: Mapped[dict] = mapped_column(JSONB)
    missing: Mapped[list] = mapped_column(JSONB)  # id thuộc tính của khung mà sản phẩm chưa có
    missing_required: Mapped[int]
    seller_edited: Mapped[bool]
    input_hash: Mapped[str]
    extracted_hash: Mapped[str | None]
    # Người bán vừa tạo/sửa thì trích ngay; hẹn lại vào tương lai khi LLM lỗi
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Suggestion(Base):
    """Trạng thái: pending → accepted | edited | rejected (người bán), written (job tự ghi), superseded (hết hiệu lực)."""

    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    seller_id: Mapped[str | None]
    branch: Mapped[str]
    attribute: Mapped[str]
    value: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None]
    status: Mapped[str] = mapped_column(default="pending")
    final_value: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Job(Base):
    __tablename__ = "enrichment_jobs"

    id: Mapped[str] = mapped_column(primary_key=True)
    branch: Mapped[str | None]
    max_products: Mapped[int | None]
    auto_write: Mapped[bool]
    status: Mapped[str] = mapped_column(default="QUEUED")
    done: Mapped[int] = mapped_column(default=0)
    failed: Mapped[int] = mapped_column(default=0)
    suggested: Mapped[int] = mapped_column(default=0)
    written: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(Numeric(10, 6, asdecimal=False), default=0)
    created_by: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
