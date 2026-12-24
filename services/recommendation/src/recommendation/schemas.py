"""Hợp đồng API (docs/reference/openapi/recommendation.json)."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Slot = Literal["home.for_you", "pdp.similar", "cart.complements"]
ProductId = Annotated[str, StringConstraints(max_length=64)]


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot: Slot
    product_id: ProductId | None = Field(default=None, description="Bắt buộc với pdp.similar")
    cart_product_ids: list[ProductId] = Field(default=[], max_length=100, description="Bắt buộc với cart.complements")
    # False khi người dùng tắt cá nhân hóa: trả hàng thịnh hành, không đọc lịch sử
    personalize: bool = True
    top_k: int = Field(default=12, ge=1, le=30)

    @model_validator(mode="after")
    def _inputs(self):
        if self.slot == "pdp.similar" and not self.product_id:
            raise ValueError("pdp.similar cần product_id")
        if self.slot == "cart.complements" and not self.cart_product_ids:
            raise ValueError("cart.complements cần cart_product_ids")
        return self


class RecommendedProduct(BaseModel):
    product_id: str
    score: float
    reason: str


class Recommendations(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    recommendation_id: str
    slot: Slot
    # personalized | trending | similar | complements
    strategy: str
    model_version: str
    items: list[RecommendedProduct]
