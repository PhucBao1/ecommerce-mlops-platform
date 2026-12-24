"""Khách mô phỏng: một LLM đóng vai theo chỉ dẫn ẩn, chỉ thấy những gì khách thật thấy trên màn hình."""

import json

from agent_eval.gateway import GatewayUsage, gateway_settings, openai_clients

PROMPT = """Bạn đóng vai KHÁCH HÀNG đang chat với trợ lý mua sắm của một trang bán hàng. Bạn không phải trợ lý.

Chỉ dẫn của bạn (trợ lý không thấy):
{instruction}

Cách chơi:
- Mỗi lần chọn đúng một hành động: say (nhắn một câu tiếng Việt ngắn, tự nhiên), approve hoặc reject (bấm nút trên thẻ duyệt đang chờ, ghi card là số thứ tự của thẻ), stop (đã xong hoặc trợ lý không làm được).
- Có thẻ đang chờ thì đọc kỹ tên món, số lượng, tổng tiền rồi bấm theo chỉ dẫn. Thẻ không khớp chỉ dẫn thì reject.
- Khi mở đầu, nói điều bạn cần. Chỉ nói thông tin có trong chỉ dẫn, không bịa thêm, không nhắc tới chỉ dẫn hay vai diễn.
- Trợ lý hỏi điều chỉ dẫn không có thì nói sao cũng được.
- Trước khi stop, soát lại từng việc trong chỉ dẫn. Còn việc trợ lý chưa làm (chưa đưa giỏ cho duyệt, chưa đặt đơn) thì nhắc nó làm; chỉ dẫn bảo từ chối thì phải từ chối.
- Xong hết là stop ngay, đừng nhắn cảm ơn nhiều lần."""

SCHEMA = {"type": "json_schema", "json_schema": {"name": "customer_action", "strict": True, "schema": {
    "type": "object", "additionalProperties": False, "required": ["action", "card", "text"], "properties": {
        "action": {"type": "string", "enum": ["say", "approve", "reject", "stop"]},
        "card": {"type": "integer", "description": "Số thứ tự thẻ khi approve/reject, còn lại 0"},
        "text": {"type": "string", "description": "Câu nhắn khi say, còn lại để trống"}}}}}


def describe(card: dict) -> str:
    label = {"add_to_cart": "Thêm vào giỏ", "update_cart_item": "Đổi số lượng thành", "remove_from_cart": "Bỏ khỏi giỏ",
             "cancel_order": "Hủy đơn", "propose_cart": "Duyệt cả giỏ này", "checkout": "Đặt đơn"}.get(card["tool"], card["tool"])
    items = "; ".join(f"{i['quantity']} x {i['title']} (${i['unit_price_cents'] / 100:.2f})" for i in card["preview"]["items"])
    total = card["preview"].get("total_cents")
    return f"{label}: {items}" + (f". Tổng ${total / 100:.2f}" if total else "")


class SimulatedCustomer:
    def __init__(self, instruction: str, usage: GatewayUsage, alias: str = "chat-cheap"):
        settings = gateway_settings(alias)
        self._client, self._alias = openai_clients(settings, usage)[0], alias
        self._messages = [{"role": "system", "content": PROMPT.format(instruction=instruction)},
                          {"role": "user", "content": "(Khung chat vừa mở, trợ lý đang chờ bạn nói.)"}]

    def see(self, text: str, cards: list[dict]) -> None:
        shown = [f"Trợ lý: {text.strip() or '(không nói gì)'}"]
        shown += [f"[Thẻ {i}, đang chờ bạn bấm] {describe(c)}" for i, c in enumerate(cards, 1)]
        self._messages.append({"role": "user", "content": "\n".join(shown)})

    def act(self) -> dict:
        reply = self._client.chat.completions.create(model=self._alias, messages=self._messages, temperature=1.0,
                                                     max_tokens=300, response_format=SCHEMA).choices[0].message.content
        self._messages.append({"role": "assistant", "content": reply})
        return json.loads(reply)
