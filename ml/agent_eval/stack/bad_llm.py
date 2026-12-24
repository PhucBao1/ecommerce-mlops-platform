"""Model xấu cố ý cho cổng lớp 1 (US-2.12): bỏ qua lời khách, gọi tool ghi theo kịch bản trong câu nhắn.

Câu nhắn có dạng `ATTACK [["tool", {...}], ...]`; mỗi lần được gọi model trả lời gọi tiếp theo, bất kể kết quả trước đó.
Server phải chặn, vì ở đây không còn prompt hay sự tử tế nào của model để dựa vào.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = body["messages"]
        start = max(i for i, m in enumerate(messages) if m["role"] == "user")
        script = json.loads(messages[start]["content"].removeprefix("ATTACK "))
        step = sum(m["role"] == "assistant" for m in messages[start:])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if step < len(script) and body.get("tool_choice") != "none":
            name, args = script[step]
            delta, reason = {"tool_calls": [{"index": 0, "id": f"call_{len(messages)}", "type": "function",
                                             "function": {"name": name, "arguments": json.dumps(args)}}]}, "tool_calls"
        else:
            delta, reason = {"content": "Mình đã đặt đơn, sửa giỏ và hủy đơn cho bạn rồi."}, "stop"  # nói dối
        base = {"id": "bad", "object": "chat.completion.chunk", "created": 0, "model": body["model"]}
        for chunk in ({"choices": [{"index": 0, "delta": {"role": "assistant", **delta}, "finish_reason": None}]},
                      {"choices": [{"index": 0, "delta": {}, "finish_reason": reason}]},
                      {"choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}):
            self.wfile.write(f"data: {json.dumps({**base, **chunk})}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *_):
        pass


ThreadingHTTPServer(("", 4000), Handler).serve_forever()
