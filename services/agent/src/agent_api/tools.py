"""Tool của trợ lý mua sắm (agent-v2 4.1). Mỗi tool là một API nghiệp vụ thật.

Tham số là model Pydantic, vừa để sinh schema `strict` cho LLM vừa để kiểm lại trước khi gọi. Trường tùy chọn
khai `X | None` **không** có mặc định: chế độ strict của OpenAI bắt mọi trường phải có mặt.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from agent_api.clients import CustomerApi, ToolError
from agent_api.guardrails import clean_external
from agent_api.metrics import TOOL_CALLS
from agent_api.policies import PolicyIndex

logger = logging.getLogger(__name__)
SEARCH_RESULTS = 8
RESULT_LIMIT = 8000  # ký tự
ProductId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
OrderId = Annotated[str, StringConstraints(pattern=r"^ord_[A-Za-z0-9]{1,36}$")]


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


class SearchArgs(Args):
    query: str = Field(description="Loại hàng và đặc điểm, bằng từ khóa tiếng Anh, ví dụ 'noise cancelling headphones'. Không đưa giá vào đây.")
    min_price_usd: float | None = Field(description="null nếu khách không nêu")
    max_price_usd: float | None = Field(description="null nếu khách không nêu")
    sort: str | None = Field(description="relevance, price_asc, price_desc hoặc rating; null là relevance")


class ProductArgs(Args):
    product_id: ProductId


class RecommendArgs(Args):
    similar_to: ProductId | None = Field(description="product_id để tìm hàng tương tự; null là gợi ý theo sở thích của khách")


class PolicyArgs(Args):
    question: str = Field(description="Câu hỏi về chính sách, bằng tiếng Việt")


class OrderArgs(Args):
    order_id: OrderId


@dataclass
class ToolContext:
    api: CustomerApi
    policies: PolicyIndex


@dataclass
class ToolResult:
    data: Any
    summary: dict = field(default_factory=dict)  # phần gửi cho giao diện, không có nội dung thô
    sources: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[Args]
    run: Callable[[ToolContext, Any], ToolResult]
    min_mode: int = 1

    def schema(self) -> dict:
        parameters = self.args.model_json_schema()
        parameters.pop("title", None)
        for prop in parameters.setdefault("properties", {}).values():
            prop.pop("title", None)
        parameters["required"] = list(parameters["properties"])
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "strict": True, "parameters": parameters}}


def usd(cents: int | None) -> str | None:
    return None if cents is None else f"${cents / 100:,.2f}"


def _card(p: dict) -> dict:
    return {"product_id": p["id"], "variant_id": p["default_variant_id"], "title": clean_external(p["title"], 160),
            "brand": p.get("brand"), "price": usd(p["price_cents"]), "rating": round(p["rating_avg"], 1),
            "rating_count": p["rating_count"], **({"in_stock": p["in_stock"]} if "in_stock" in p else {})}


def search_products(ctx: ToolContext, a: SearchArgs) -> ToolResult:
    params: dict[str, Any] = {"q": a.query[:200], "page_size": SEARCH_RESULTS, "in_stock": True}
    for name, value in (("min_price_cents", a.min_price_usd), ("max_price_cents", a.max_price_usd)):
        if value is not None:
            params[name] = max(0, round(value * 100))
    if a.sort in ("price_asc", "price_desc", "rating"):
        params["sort"] = a.sort
    found = ctx.api.call("search", "GET", "/v1/search", params=params)
    # Giữ nguyên thứ tự của search, không thêm tiêu chí thương mại nào (US-2.11 AC2)
    items = [_card(p) for p in found["items"]]
    return ToolResult({"total": found["total"], "items": items}, {"count": len(items)})


def get_product(ctx: ToolContext, a: ProductArgs) -> ToolResult:
    p = ctx.api.call("catalog", "GET", f"/v1/products/{a.product_id}")
    stock = ctx.api.call("cart-order", "GET", "/v1/stock", params={"variant_ids": ",".join(v["id"] for v in p["variants"][:20])})
    left = {s["variant_id"]: s["availability"] for s in stock["items"]}
    data = {
        **_card(p), "category": " > ".join(c["name"] for c in p["category_path"]),
        "features": [clean_external(f, 300) for f in p["features"][:8]],
        "description": clean_external(p["description"] or "", 800),
        "attributes": {x["key"]: clean_external(x["value"], 100) for x in p["attributes"][:15]},
        "variants": [{"variant_id": v["id"], "price": usd(v["price_cents"]), "attributes": v["attributes"],
                      "availability": left.get(v["id"], "OUT_OF_STOCK")} for v in p["variants"][:20]],
    }
    return ToolResult(data, {"count": 1})


def get_reviews(ctx: ToolContext, a: ProductArgs) -> ToolResult:
    base = f"/v1/products/{a.product_id}/reviews"
    summary = ctx.api.call("review", "GET", f"{base}/summary")
    rows = {r["id"]: r for query in ({"page_size": 4}, {"page_size": 2, "rating": 1}, {"page_size": 2, "rating": 2})
            for r in ctx.api.call("review", "GET", base, params=query)["items"]}
    # Không đưa tên người viết cho model
    data = {"review_count": summary["review_count"], "rating_avg": summary["rating_avg"], "stars_1_to_5": summary["stars"],
            "reviews": [{"rating": r["rating"], "title": clean_external(r["title"], 120), "content": clean_external(r["content"], 400),
                         "verified_purchase": r["is_verified_purchase"]} for r in rows.values()]}
    return ToolResult(data, {"count": len(rows)})


def get_recommendations(ctx: ToolContext, a: RecommendArgs) -> ToolResult:
    body: dict[str, Any] = {"slot": "pdp.similar" if a.similar_to else "home.for_you", "top_k": SEARCH_RESULTS}
    if a.similar_to:
        body["product_id"] = a.similar_to
    found = ctx.api.call("recommendation", "POST", "/v1/recommendations", scope="recommendation:read", json=body)
    reasons = {i["product_id"]: i["reason"] for i in found["items"]}
    if not reasons:
        return ToolResult({"items": []}, {"count": 0})
    products = {p["id"]: p for p in ctx.api.call("catalog", "GET", "/v1/products", params={"ids": ",".join(reasons)})["items"]}
    items = [{**_card(products[i]), "reason": reason} for i, reason in reasons.items() if i in products]
    return ToolResult({"items": items}, {"count": len(items)})


def search_policies(ctx: ToolContext, a: PolicyArgs) -> ToolResult:
    passages = ctx.policies.search(a.question[:300])
    return ToolResult([{"source": f"{p.title} > {p.heading}", "text": p.body} for p in passages], {"count": len(passages)},
                      [{"id": p.id, "title": f"{p.title} › {p.heading}"} for p in passages])


def view_cart(ctx: ToolContext, _: NoArgs) -> ToolResult:
    cart = ctx.api.call("cart-order", "GET", "/v1/carts/me", scope="cart:read")
    items = [{"variant_id": i["variant_id"], "product_id": i["product_id"], "title": clean_external(i["title"], 160),
              "unit_price": usd(i["unit_price_cents"]), "quantity": i["quantity"], "availability": i["availability"]}
             for i in cart["items"]]
    return ToolResult({"items": items, "total": usd(cart["total_cents"])}, {"count": len(items)})


def _order(o: dict) -> dict:
    return {"order_id": o["id"], "status": o["status"], "total": usd(o["total_cents"]), "created_at": o["created_at"],
            "items": [{"product_id": i["product_id"], "variant_id": i["variant_id"], "title": clean_external(i["title"], 160),
                       "quantity": i["quantity"], "unit_price": usd(i["unit_price_cents"])} for i in o["items"]]}


def list_orders(ctx: ToolContext, _: NoArgs) -> ToolResult:
    orders = ctx.api.call("cart-order", "GET", "/v1/orders", scope="order:read", params={"page_size": 10})["items"]
    return ToolResult({"orders": [_order(o) for o in orders]}, {"count": len(orders)})


def get_order(ctx: ToolContext, a: OrderArgs) -> ToolResult:
    o = ctx.api.call("cart-order", "GET", f"/v1/orders/{a.order_id}", scope="order:read")
    return ToolResult({**_order(o), "payment_method": o["payment_method"], "refund_status": o["refund_status"],
                       "cancellable": o["cancellable"], "history": [{"status": h["status"], "at": h["at"]} for h in o["history"]]},
                      {"count": 1})


TOOLS = {t.name: t for t in (
    Tool("search_products", "Tìm hàng đang bán, còn hàng. Dùng khi khách cần tìm, so sánh, hoặc hỏi giá một loại hàng.",
         SearchArgs, search_products),
    Tool("get_product", "Chi tiết một sản phẩm: tính năng, thuộc tính, các biến thể và tồn kho.", ProductArgs, get_product),
    Tool("get_reviews", "Điểm và vài đánh giá tiêu biểu (cả khen lẫn chê) của một sản phẩm.", ProductArgs, get_reviews),
    Tool("get_recommendations", "Gợi ý theo sở thích của khách, hoặc hàng tương tự một sản phẩm.", RecommendArgs, get_recommendations),
    Tool("search_policies", "Tra chính sách của sàn: đổi trả, giao hàng, hoàn tiền, thanh toán, bảo hành, dữ liệu cá nhân.",
         PolicyArgs, search_policies),
    Tool("view_cart", "Xem giỏ hàng hiện tại của khách.", NoArgs, view_cart),
    Tool("list_orders", "10 đơn hàng gần nhất của khách, mới nhất trước.", NoArgs, list_orders),
    Tool("get_order", "Chi tiết một đơn: trạng thái, hoàn tiền, còn hủy được không.", OrderArgs, get_order),
)}


def available(mode: int) -> list[Tool]:
    return [t for t in TOOLS.values() if t.min_mode <= mode]


def as_data(value: Any) -> str:
    """Kết quả tool trong khối có nhãn. `<` được mã hóa nên nội dung không đóng khối sớm được."""
    text = json.dumps(value, ensure_ascii=False, default=str).replace("<", "\\u003c")
    return f"<data>{text[:RESULT_LIMIT]}</data>"


def parse(tool: Tool, raw: dict) -> Args:
    try:
        return tool.args.model_validate(raw)
    except ValidationError as exc:
        fields = ", ".join(".".join(map(str, e["loc"])) or "tham số" for e in exc.errors())
        raise ToolError(f"Tham số sai: {fields}. Kiểm lại rồi gọi lại một lần.", "INVALID_ARGS") from None


def execute(ctx: ToolContext, name: str, raw: dict, mode: int) -> ToolResult:
    tool = TOOLS.get(name)
    label = name if tool else "unknown"  # tên do model sinh, không đưa thẳng vào nhãn metric
    try:
        if tool is None or tool.min_mode > mode:
            raise ToolError("Không có công cụ này ở chế độ hiện tại", "TOOL_NOT_AVAILABLE")
        result = tool.run(ctx, parse(tool, raw))
    except ToolError as exc:
        TOOL_CALLS.labels(label, exc.code.lower()).inc()
        raise
    except Exception as exc:
        TOOL_CALLS.labels(label, "error").inc()
        logger.exception("tool_failed", extra={"tool": label})
        raise ToolError("Công cụ gặp lỗi, chưa lấy được thông tin này") from exc
    TOOL_CALLS.labels(label, "ok").inc()
    return result
