"""Giao thức UI message stream v1 của AI SDK (agent-v2 4.3).

`MessageBuilder` vừa sinh từng chunk gửi đi vừa gom thành `parts` để lưu, nên tải lại trang thấy đúng như lúc chat.
"""

import json
import uuid
from collections.abc import Iterator

HEADERS = {"x-vercel-ai-ui-message-stream": "v1", "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
DONE = "data: [DONE]\n\n"


def sse(chunk: dict) -> str:
    return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"


class MessageBuilder:
    def __init__(self, message_id: str):
        self.id = message_id
        self.parts: list[dict] = []
        self._text: dict | None = None
        self._text_id = ""
        self._step_open = False

    @property
    def text(self) -> str:
        return "".join(p["text"] for p in self.parts if p["type"] == "text")

    def start(self) -> Iterator[str]:
        yield sse({"type": "start", "messageId": self.id})

    def _open_step(self) -> Iterator[str]:
        if not self._step_open:
            self._step_open = True
            self.parts.append({"type": "step-start"})
            yield sse({"type": "start-step"})

    def _close_text(self) -> Iterator[str]:
        if self._text is not None:
            self._text["state"] = "done"
            self._text = None
            yield sse({"type": "text-end", "id": self._text_id})

    def text_delta(self, delta: str) -> Iterator[str]:
        yield from self._open_step()
        if self._text is None:
            self._text_id = uuid.uuid4().hex[:12]
            self._text = {"type": "text", "text": "", "state": "streaming"}
            self.parts.append(self._text)
            yield sse({"type": "text-start", "id": self._text_id})
        self._text["text"] += delta
        yield sse({"type": "text-delta", "id": self._text_id, "delta": delta})

    def tool_start(self, call_id: str, name: str, args: dict) -> Iterator[str]:
        yield from self._open_step()
        yield from self._close_text()
        self.parts.append({"type": f"tool-{name}", "toolCallId": call_id, "state": "input-available", "input": args})
        yield sse({"type": "tool-input-available", "toolCallId": call_id, "toolName": name, "input": args})

    def tool_end(self, call_id: str, output: dict | None = None, error: str | None = None) -> Iterator[str]:
        part = next(p for p in self.parts if p.get("toolCallId") == call_id)
        if error is None:
            part.update(state="output-available", output=output)
            yield sse({"type": "tool-output-available", "toolCallId": call_id, "output": output})
        else:
            part.update(state="output-error", errorText=error)
            yield sse({"type": "tool-output-error", "toolCallId": call_id, "errorText": error})

    def source(self, source_id: str, title: str) -> Iterator[str]:
        part = {"type": "source-document", "sourceId": source_id, "mediaType": "text/markdown", "title": title}
        if part not in self.parts:
            self.parts.append(part)
            yield sse(part)

    def data(self, name: str, value) -> Iterator[str]:
        yield from self.end_step()
        part = {"type": f"data-{name}", "id": f"{name}-{self.id}", "data": value}
        self.parts.append(part)
        yield sse(part)

    def end_step(self) -> Iterator[str]:
        yield from self._close_text()
        if self._step_open:
            self._step_open = False
            yield sse({"type": "finish-step"})

    def error(self, text: str) -> Iterator[str]:
        yield from self.end_step()
        yield sse({"type": "error", "errorText": text})

    def finish(self, reason: str = "stop") -> Iterator[str]:
        yield from self.end_step()
        yield sse({"type": "finish", "finishReason": reason})
        yield DONE
