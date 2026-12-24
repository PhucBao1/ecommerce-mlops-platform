"""Model giả cho E2E của trợ lý: nói giao thức Chat Completions có stream, trả lời theo kịch bản cố định.

Chỉ thay model; agent, API nghiệp vụ và giao diện đều là thật. Không tốn tiền và luôn ra cùng một kết quả.
"""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SEARCH = ("search_products", {"query": "headphones", "min_price_usd": None, "max_price_usd": None, "sort": "relevance"})


def _first(pattern: str, results: list[str]) -> str:
    return next(m.group(0) for r in results for m in [re.search(pattern, r)] if m)


def reply(messages: list[dict], tools: set[str]) -> str | tuple[str, dict]:
    """Câu trả lời, hoặc một lời gọi tool."""
    start = max(i for i, m in enumerate(messages) if m["role"] == "user")
    asked = messages[start]["content"].lower()
    results = [m["content"] for m in messages[start + 1:] if m["role"] == "tool"]
    add = ("add_to_cart", {"variant_id": _first(r"var_[0-9a-z]+", results) if results else "", "quantity": 1})
    if "đổi trả" in asked:
        steps = [("search_policies", {"question": "đổi trả bao lâu"}), "Theo chính sách của shop, bạn xem mục **đổi trả** nhé."]
    elif "mua" in asked:
        if "checkout" not in tools:
            return "Bạn đặt hạn mức mua để mình đặt đơn thay nhé."
        done = "Mình đã đặt đơn." if results and '"order_id"' in results[-1] else "Mình chưa đặt được đơn."
        steps = [("search_products", {**SEARCH[1], "max_price_usd": 20}), add, ("checkout", {"variant_ids": [add[1]["variant_id"]]}), done]
    elif "thêm" in asked:
        if "add_to_cart" not in tools:
            return "Mình đang ở chế độ chỉ tư vấn. Bạn đổi chế độ để mình thêm vào giỏ nhé."
        steps = [SEARCH, add, "Đã thêm vào giỏ." if results and '"done": true' in results[-1] else "Mình không thêm nữa."]
    elif "chuẩn bị" in asked:
        steps = [SEARCH, add, ("propose_cart", {}), "Bạn bấm Thanh toán giỏ này nhé."]
    else:
        found = f"Bạn xem [mẫu này](/p/{_first(r'prd_[0-9a-z]+', results)}) nhé. [Xem thêm](https://example.com)" if results else ""
        steps = [SEARCH, found]
    return steps[min(len(results), len(steps) - 1)]


def chunks(body: dict):
    answer = reply(body["messages"], {t["function"]["name"] for t in body.get("tools", [])})
    if isinstance(answer, str):
        for word in re.findall(r"\S+\s*", answer):
            yield {"content": word}, None
        yield {}, "stop"
    else:
        name, args = answer
        call_id = f"call_{len(body['messages'])}"
        yield {"tool_calls": [{"index": 0, "id": call_id, "type": "function",
                               "function": {"name": name, "arguments": json.dumps(args)}}]}, None
        yield {}, "tool_calls"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        base = {"id": "fake", "object": "chat.completion.chunk", "created": 0, "model": body["model"]}
        for delta, reason in chunks(body):
            self._send({**base, "choices": [{"index": 0, "delta": {"role": "assistant", **delta}, "finish_reason": reason}]})
        self._send({**base, "choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2, "cost": 0}})
        self.wfile.write(b"data: [DONE]\n\n")

    def _send(self, chunk: dict):
        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        self.wfile.flush()

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("", 4000), Handler).serve_forever()
