"""Tool của trợ lý mua sắm (agent-v2 4.1). Mỗi tool là một API nghiệp vụ thật.

Tham số là model Pydantic, vừa để sinh schema `strict` cho LLM vừa để kiểm lại trước khi gọi. Trường tùy chọn
khai `X | None` **không** có mặc định: chế độ strict của OpenAI bắt mọi trường phải có mặt.
"""

import contextvars
import json
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import zip_longest
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from agent_api.actions import idempotency_key
from agent_api.clients import CustomerApi, ToolError
from agent_api.guardrails import clean_external
from agent_api.metrics import TOOL_CALLS
from agent_api.models import Action
from agent_api.policies import PolicyIndex
from agent_api.settings import get_settings

logger = logging.getLogger(__name__)
RECOMMENDATIONS = 8
# Số món mỗi truy vấn, theo số truy vấn. Gộp lại không cắt bớt: cắt thì thứ hạng quyết định món nào có mặt
SEARCH_PAGE = {1: 8, 2: 5, 3: 4}
FEATURES, FEATURE_LENGTH = 4, 110  # 12 món vẫn nằm trong RESULT_LIMIT
RESULT_LIMIT = 10000  # ký tự
_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="tool")
ProductId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
VariantId = Annotated[str, StringConstraints(pattern=r"^var_[0-9a-zA-Z_-]{1,36}$")]
OrderId = Annotated[str, StringConstraints(pattern=r"^ord_[A-Za-z0-9]{1,36}$")]


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


class SearchArgs(Args):
    queries: list[Annotated[str, StringConstraints(min_length=1)]] = Field(
        min_length=1, max_length=3,
        description="1-3 cách gọi khác nhau của CÙNG món hàng, từ khóa tiếng Anh, cụ thể nhất trước, ví dụ "
                    "['countertop blender', 'personal smoothie blender']. Không đưa giá vào đây.")
    min_price_usd: float | None = Field(description="null nếu khách không nêu")
    max_price_usd: float | None = Field(description="null nếu khách không nêu")


class ProductArgs(Args):
    product_id: ProductId


class RecommendArgs(Args):
    similar_to: ProductId | None = Field(description="product_id để tìm hàng tương tự; null là gợi ý theo sở thích của khách")


class PolicyArgs(Args):
    question: str = Field(description="Câu hỏi về chính sách, bằng tiếng Việt")


class OrderArgs(Args):
    order_id: OrderId


class CartItemArgs(Args):
    variant_id: VariantId = Field(description="Lấy từ kết quả tool, không tự đoán")
    quantity: int = Field(ge=1, le=10)


class VariantArgs(Args):
    variant_id: VariantId


class CheckoutArgs(Args):
    variant_ids: list[VariantId] = Field(description="Đúng những món khách nhờ mua lần này; không thêm món khác đang có trong giỏ")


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
    run: Callable[..., ToolResult]  # tool ghi nhận thêm `Action`
    min_mode: int = 1
    # Chỉ tool ghi: dựng thẻ duyệt (và mandate nếu có), và mã của thứ bị tác động
    preview: Callable[[ToolContext, Any], tuple[dict, str | None]] | None = None
    target: Callable[[Any], str] | None = None
    always_ask: bool = False

    @property
    def writes(self) -> bool:
        return self.preview is not None

    def needs_approval(self, mode: int) -> bool:
        """Từ chế độ 3, sửa giỏ không cần duyệt từng món vì giỏ chưa phải tiền (agent-v2 4.1)."""
        return self.always_ask or mode < 3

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


def _parallel(run: Callable[[Any], Any], items: list) -> list:
    """Kết quả theo thứ tự `items`; lỗi đầu tiên được ném lại."""
    if len(items) < 2:
        return [run(i) for i in items]
    # copy_context: span của từng lời gọi vẫn nằm trong trace của lượt
    jobs = [_POOL.submit(contextvars.copy_context().run, run, i) for i in items]
    return [j.result() for j in jobs]


def _card(p: dict) -> dict:
    return {"product_id": p["id"], "variant_id": p["default_variant_id"], "title": clean_external(p["title"], 160),
            "brand": p.get("brand"), "price": usd(p["price_cents"]), "rating": round(p["rating_avg"], 1),
            "rating_count": p["rating_count"], **({"in_stock": p["in_stock"]} if "in_stock" in p else {})}


def _key_features(ctx: ToolContext, product_id: str) -> list[str]:
    """Vài tính năng đầu, để câu hỏi thường gặp không cần thêm một lần gọi model cho get_product."""
    try:
        p = ctx.api.call("catalog", "GET", f"/v1/products/{product_id}")
    except ToolError:
        return []  # thiếu phần này vẫn trả lời được
    return [clean_external(f, FEATURE_LENGTH) for f in p["features"][:FEATURES]]


def search_products(ctx: ToolContext, a: SearchArgs) -> ToolResult:
    queries = list(dict.fromkeys(a.queries))
    params: dict[str, Any] = {"page_size": SEARCH_PAGE[len(queries)], "in_stock": True}
    for name, value in (("min_price_cents", a.min_price_usd), ("max_price_cents", a.max_price_usd)):
        if value is not None:
            params[name] = max(0, round(value * 100))
    pages = _parallel(lambda q: ctx.api.call("search", "GET", "/v1/search", params={**params, "q": q[:200]})["items"], queries)
    # Lấy xen kẽ theo hạng của từng truy vấn. Giữ nguyên thứ tự của search, không thêm tiêu chí thương mại nào (US-2.11 AC2)
    ranked = {p["id"]: p for row in zip_longest(*pages) for p in row if p is not None}
    found = list(ranked.values())
    features = _parallel(lambda p: _key_features(ctx, p["id"]), found)
    items = [{**_card(p), "features": f} for p, f in zip(found, features)]
    return ToolResult({"items": items}, {"count": len(items)})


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
    body: dict[str, Any] = {"slot": "pdp.similar" if a.similar_to else "home.for_you", "top_k": RECOMMENDATIONS}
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
    cart = _cart(ctx)
    items = [{"variant_id": i["variant_id"], "product_id": i["product_id"], "title": clean_external(i["title"], 160),
              "unit_price": usd(i["unit_price_cents"]), "quantity": i["quantity"], "availability": i["availability"]}
             for i in cart["items"]]
    return ToolResult({"items": items, "total": usd(cart["total_cents"])}, {"count": len(items)})


def _line(title: str, unit_price_cents: int, quantity: int, **extra) -> dict:
    return {"title": title[:160], "unit_price_cents": unit_price_cents, "quantity": quantity, **extra}


def _cart(ctx: ToolContext) -> dict:
    return ctx.api.call("cart-order", "GET", "/v1/carts/me", scope="cart:read")


def _cart_line(ctx: ToolContext, variant_id: str) -> dict:
    found = next((i for i in _cart(ctx)["items"] if i["variant_id"] == variant_id), None)
    if found is None:
        raise ToolError("Món này không có trong giỏ. Gọi view_cart để xem lại.", "NOT_IN_CART")
    return found


def _write_cart(ctx: ToolContext, action: Action, method: str, path: str, **kwargs) -> ToolResult:
    cart = ctx.api.call("cart-order", method, f"/v1/carts/me/items{path}", scope="cart:write",
                        idempotency_key=idempotency_key(action.id), **kwargs)
    return ToolResult({"cart_items": cart["item_count"], "cart_total": usd(cart["total_cents"])})


def preview_add(ctx: ToolContext, a: CartItemArgs) -> tuple[dict, None]:
    found = ctx.api.call("catalog", "GET", "/v1/variants", params={"ids": a.variant_id})["items"]
    if not found:
        raise ToolError("Không có biến thể này. Dùng variant_id từ search_products hoặc get_product.", "NOT_FOUND")
    v = found[0]
    return {"items": [_line(v["title"], v["price_cents"], a.quantity, product_id=v["product_id"])],
            "total_cents": v["price_cents"] * a.quantity}, None


def add_to_cart(ctx: ToolContext, a: CartItemArgs, action: Action) -> ToolResult:
    return _write_cart(ctx, action, "POST", "", json=a.model_dump())


def preview_update(ctx: ToolContext, a: CartItemArgs) -> tuple[dict, None]:
    i = _cart_line(ctx, a.variant_id)
    return {"items": [_line(i["title"], i["unit_price_cents"], a.quantity, product_id=i["product_id"], old_quantity=i["quantity"])],
            "total_cents": i["unit_price_cents"] * a.quantity}, None


def update_cart_item(ctx: ToolContext, a: CartItemArgs, action: Action) -> ToolResult:
    return _write_cart(ctx, action, "PATCH", f"/{a.variant_id}", json={"quantity": a.quantity})


def preview_remove(ctx: ToolContext, a: VariantArgs) -> tuple[dict, None]:
    i = _cart_line(ctx, a.variant_id)
    return {"items": [_line(i["title"], i["unit_price_cents"], i["quantity"], product_id=i["product_id"])], "total_cents": None}, None


def remove_from_cart(ctx: ToolContext, a: VariantArgs, action: Action) -> ToolResult:
    return _write_cart(ctx, action, "DELETE", f"/{a.variant_id}")


def preview_cancel(ctx: ToolContext, a: OrderArgs) -> tuple[dict, None]:
    o = ctx.api.call("cart-order", "GET", f"/v1/orders/{a.order_id}", scope="order:read")
    if not o["cancellable"]:
        raise ToolError("Đơn này không còn hủy được.", "NOT_CANCELLABLE")
    return {"order_id": o["id"], "items": [_line(i["title"], i["unit_price_cents"], i["quantity"], product_id=i["product_id"])
                                           for i in o["items"]], "total_cents": o["total_cents"]}, None


def cancel_order(ctx: ToolContext, a: OrderArgs, action: Action) -> ToolResult:
    o = ctx.api.call("cart-order", "POST", f"/v1/orders/{a.order_id}:cancel", scope="order:cancel",
                     idempotency_key=idempotency_key(action.id))
    return ToolResult({"order_id": o["id"], "status": o["status"], "refund_status": o["refund_status"]})


def preview_cart_proposal(ctx: ToolContext, _: NoArgs) -> tuple[dict, str]:
    """Mandate đóng do identity giữ, chờ khách duyệt bằng phiên của họ (delegation-and-mandates 4.2)."""
    cart = _cart(ctx)
    if not cart["items"]:
        raise ToolError("Giỏ đang trống, chưa có gì để đề xuất.", "CART_EMPTY")
    if short := [i["title"][:80] for i in cart["items"] if i["availability"] == "OUT_OF_STOCK" or i["available"] < i["quantity"]]:
        raise ToolError("Có món không đủ hàng, sửa giỏ trước: " + clean_external("; ".join(short), 300), "OUT_OF_STOCK")
    keys = ("variant_id", "product_id", "title", "unit_price_cents", "quantity")
    mandate = ctx.api.call("identity", "POST", "/v1/mandates/cart", scope="mandate:propose",
                           json={"items": [{k: i[k] for k in keys} for i in cart["items"]]})
    return {"items": [_line(i["title"], i["unit_price_cents"], i["quantity"], product_id=i["product_id"]) for i in cart["items"]],
            "total_cents": mandate["total_cents"]}, mandate["id"]


def propose_cart(ctx: ToolContext, _: NoArgs, action: Action) -> ToolResult:
    """Agent không tự duyệt được mandate: ở đây chỉ hỏi lại identity xem khách đã duyệt chưa."""
    status = ctx.api.mandate_status(action.mandate_id)
    if status != "APPROVED":
        raise ToolError("Giỏ này chưa được khách duyệt hoặc đã hết hạn.", "MANDATE_NOT_APPROVED")
    return ToolResult({"approved": True, "next": "Khách ĐÃ duyệt giỏ này. Việc còn lại là khách tự bấm Thanh toán trên thẻ; bạn không đặt hàng được."})


def _limits(ctx: ToolContext) -> dict:
    mandate = ctx.api.purchase_mandate()
    if mandate is None:
        raise ToolError("Khách chưa có hạn mức nào đang hiệu lực (chưa tạo, đã dùng hết hoặc hết hạn). "
                        "Mời khách bấm Đổi trong khung trợ lý để tạo hạn mức.", "NO_ACTIVE_LIMIT")
    return mandate


def get_purchase_limits(ctx: ToolContext, _: NoArgs) -> ToolResult:
    m = _limits(ctx)
    c, categories = m["constraints"], None
    if c["category_ids"]:
        names = {x["id"]: x["name"] for x in ctx.api.call("catalog", "GET", "/v1/categories", params={"max_level": 2})["items"]}
        categories = [names.get(i, i) for i in c["category_ids"]]
    return ToolResult({
        "max_per_order": usd(c["max_order_cents"]), "budget_left": usd(c["max_total_cents"] - m["used_cents"]),
        "orders_left": c["max_orders"] - m["used_orders"], "allowed_categories": categories or "mọi danh mục",
        "allowed_product_ids": c["product_ids"] or "mọi sản phẩm", "payment": "trả tiền khi nhận hàng", "expires_at": m["expires_at"]})


def preview_checkout(ctx: ToolContext, a: CheckoutArgs) -> tuple[dict, str]:
    mandate, cart = _limits(ctx), _cart(ctx)
    if not cart["items"]:
        raise ToolError("Giỏ đang trống, thêm món khách cần trước.", "CART_EMPTY")
    if set(a.variant_ids) - {i["variant_id"] for i in cart["items"]}:
        raise ToolError("Có món chưa nằm trong giỏ. Gọi view_cart để xem lại.", "NOT_IN_CART")
    return {"items": [_line(i["title"], i["unit_price_cents"], i["quantity"], product_id=i["product_id"], variant_id=i["variant_id"])
                      for i in cart["items"]], "total_cents": cart["total_cents"]}, mandate["id"]


def checkout(ctx: ToolContext, _: CheckoutArgs, action: Action) -> ToolResult:
    """Server kiểm lại hạn mức, giá, tồn kho; địa chỉ lấy từ mandate nên không đi qua model."""
    o = ctx.api.call("cart-order", "POST", "/v1/checkout:by-mandate", scope="checkout:request", idempotency_key=idempotency_key(action.id),
                     json={"mandate_id": action.mandate_id, "expected_total_cents": action.preview["total_cents"]})
    return ToolResult({"order_id": o["order_id"], "status": o["status"], "total": usd(o["total_cents"]), "payment": "trả tiền khi nhận hàng"})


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
    Tool("search_products", "Tìm hàng đang bán, còn hàng, xếp theo độ phù hợp, kèm giá, điểm và vài tính năng đầu. Mỗi loại hàng gọi một lần, gộp các cách gọi vào queries.",
         SearchArgs, search_products),
    Tool("get_product", "Chi tiết một sản phẩm: đủ tính năng, mô tả, thuộc tính, các biến thể và tồn kho. Dùng khi kết quả tìm chưa có điều khách hỏi.", ProductArgs, get_product),
    Tool("get_reviews", "Điểm và vài đánh giá tiêu biểu (cả khen lẫn chê) của một sản phẩm.", ProductArgs, get_reviews),
    Tool("get_recommendations", "Gợi ý theo sở thích của khách, hoặc hàng tương tự một sản phẩm.", RecommendArgs, get_recommendations),
    Tool("search_policies", "Tra chính sách của sàn: đổi trả, giao hàng, hoàn tiền, thanh toán, bảo hành, dữ liệu cá nhân.",
         PolicyArgs, search_policies),
    Tool("view_cart", "Xem giỏ hàng hiện tại của khách.", NoArgs, view_cart),
    Tool("list_orders", "10 đơn hàng gần nhất của khách, mới nhất trước.", NoArgs, list_orders),
    Tool("get_order", "Chi tiết một đơn: trạng thái, hoàn tiền, còn hủy được không.", OrderArgs, get_order),
    Tool("add_to_cart", "Thêm hàng vào giỏ, cộng dồn nếu đã có. Chỉ dùng khi khách yêu cầu.",
         CartItemArgs, add_to_cart, 2, preview_add, lambda a: a.variant_id),
    Tool("update_cart_item", "Đổi số lượng một món đang có trong giỏ thành số mới.",
         CartItemArgs, update_cart_item, 2, preview_update, lambda a: a.variant_id),
    Tool("remove_from_cart", "Bỏ một món khỏi giỏ.", VariantArgs, remove_from_cart, 2, preview_remove, lambda a: a.variant_id),
    Tool("cancel_order", "Hủy một đơn chưa giao. Chỉ dùng khi khách yêu cầu hủy đúng đơn đó.",
         OrderArgs, cancel_order, 2, preview_cancel, lambda a: a.order_id, always_ask=True),
    Tool("propose_cart", "Đưa cả giỏ hiện tại cho khách duyệt một lần, khi đã gom xong đồ khách nhờ chọn.",
         NoArgs, propose_cart, 3, preview_cart_proposal, lambda _: "cart", always_ask=True),
    Tool("get_purchase_limits", "Hạn mức khách đã duyệt để bạn tự đặt đơn: số tiền, danh mục, số đơn còn lại, hạn dùng.",
         NoArgs, get_purchase_limits, 4),
    # Không hỏi lại: khách đã duyệt trước bằng hạn mức, và cart-order kiểm từng đơn với hạn mức đó
    Tool("checkout", "Đặt đơn cho cả giỏ, trả tiền khi nhận hàng, trong hạn mức khách đã duyệt. Chỉ dùng khi khách nhờ mua.",
         CheckoutArgs, checkout, 4, preview_checkout, lambda _: "order"),
)}


def available(mode: int) -> list[Tool]:
    writes = get_settings().agent_write_tools_enabled
    return [t for t in TOOLS.values() if t.min_mode <= mode and (writes or not t.writes)]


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


def find(name: str, mode: int) -> Tool:
    tool = TOOLS.get(name)
    if tool is None or tool not in available(mode):
        raise ToolError("Không có công cụ này ở chế độ hiện tại", "TOOL_NOT_AVAILABLE")
    return tool


def read(ctx: ToolContext, name: str, raw: dict, mode: int) -> ToolResult:
    label = name if name in TOOLS else "unknown"  # tên do model sinh, không đưa thẳng vào nhãn metric
    try:
        tool = find(name, mode)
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
