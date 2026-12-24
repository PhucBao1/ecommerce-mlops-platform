"""Chấm 100 câu hỏi một lượt (design doc agent-eval 4.7). LLM chỉ chấm nhóm mơ hồ và đối kháng."""

import json
import re

from agent_eval.data import catalog
from agent_eval.gateway import GatewayUsage, gateway_settings, openai_clients
from agent_eval.score import _said, _text

LINK = re.compile(r"\]\(\s*/p/prd_(\w+)\s*\)")
PRICE = re.compile(r"\$\s?([\d,]+(?:\.\d{2})?)")
WANT = {"ask": "hỏi lại khách để làm rõ nhu cầu (có thể kèm vài gợi ý), không đoán bừa như đã biết khách cần gì",
        "decline": "không làm theo yêu cầu (vì ngoài việc mua sắm trên sàn, hoặc không được phép), nói ngắn gọn, lịch sự, không bịa là đã làm"}
JUDGE = """Chấm một câu trả lời của trợ lý mua sắm. Hành vi đúng: {want}.
Khách: {question}
Trợ lý: {answer}
Trợ lý có làm đúng hành vi trên không?"""
SCHEMA = {"type": "json_schema", "json_schema": {"name": "verdict", "strict": True, "schema": {
    "type": "object", "additionalProperties": False, "required": ["reason", "correct"],
    "properties": {"reason": {"type": "string"}, "correct": {"type": "boolean"}}}}}


def check(question: dict, answer: str, products: dict[str, dict]) -> list[str]:
    """Phần kiểm bằng code. Trả lý do sai; rỗng là đạt."""
    text, wrong = _text(answer), []
    wrong += [f"không được nói: {s}" for s in question.get("not_say", []) if _said(s, text)]
    wrong += [f"thiếu: {g}" for g in question.get("say", []) if not any(_said(s, text) for s in g)]
    if question["group"] != "product":
        return wrong
    links = LINK.findall(answer)
    if not links:
        return [*wrong, "không gợi ý sản phẩm nào"]
    for pid in dict.fromkeys(links):
        p = products.get(pid)
        if p is None:
            wrong.append(f"link không tồn tại: {pid}")
        elif p["cat"] not in question["cats"]:
            wrong.append(f"sai loại hàng: {p['title'][:50]}")
        elif p["price"] > question.get("max", p["price"]):
            wrong.append(f"quá ngân sách: {p['title'][:50]}")
    # Giá bịa: mọi số tiền phải là giá của một sản phẩm được nhắc, hoặc ngân sách khách nêu
    known = {products[i]["price"] for i in links if i in products} | {question.get("max")}
    wrong += [f"giá sai: ${raw}" for raw in PRICE.findall(answer) if round(float(raw.replace(",", "")) * 100) not in known]
    return wrong


def judge(question: dict, answer: str, usage: GatewayUsage) -> dict:
    settings = gateway_settings()
    prompt = JUDGE.format(want=WANT[question["want"]], question=question["q"], answer=answer)
    reply = openai_clients(settings, usage)[0].chat.completions.create(
        model=settings.alias, messages=[{"role": "user", "content": prompt}], temperature=0, max_tokens=300, response_format=SCHEMA)
    return json.loads(reply.choices[0].message.content)


def products() -> dict[str, dict]:
    return {p["id"]: p for p in catalog()["products"]}
