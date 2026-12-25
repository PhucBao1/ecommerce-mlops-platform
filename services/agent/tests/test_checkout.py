"""Chế độ 4: agent đặt đơn trong hạn mức (US-2.5). Kiểm hạn mức thật nằm ở cart-order và identity."""

import pytest
from conftest import cards_of, text_of
from ecom_events import registry
from ecom_events.outbox import OutboxEvent
from sqlalchemy import select

ADD = ("add_to_cart", {"variant_id": "var_prd_1", "quantity": 1})
BUY = ("checkout", {"variant_ids": ["var_prd_1"]})


@pytest.fixture
def chat(customer, shop):
    shop.mode = 4
    shop.mandates["mnd_open"] = {"id": "mnd_open", "kind": "open", "status": "APPROVED", "used_cents": 0, "used_orders": 0,
                                 "expires_at": "2026-12-26T00:00:00Z",
                                 "constraints": {"max_orders": 1, "max_order_cents": 5000, "max_total_cents": 5000,
                                                 "category_ids": ["cat_1"], "product_ids": None, "ship_to_address_id": "adr_secret"}}
    return customer()


def test_us_2_5_ac1_places_the_order_without_asking_again(chat, llm, shop, database):
    """# US-2.5 AC1"""
    llm.steps = [("", [("get_purchase_limits", {})]), ("", [ADD]), ("", [BUY]), "Mình đã đặt đơn."]
    chunks = chat.say(chat.open(), "mua giúp mình")
    [_, card] = cards_of(chunks)
    assert (card["status"], card["order_id"], card["preview"]["total_cents"]) == ("EXECUTED", "ord_1", 4599)
    assert shop.orders == [{"mandate_id": "mnd_open", "expected_total_cents": 4599}]
    limits = llm.prompts[1][-1].content
    assert "$50.00" in limits and "Electronics" in limits and "adr_secret" not in str(llm.prompts)  # A6
    with database.factory() as s:
        event = registry.decode(*s.execute(select(OutboxEvent.topic, OutboxEvent.payload_avro).order_by(OutboxEvent.id.desc())).first())
    assert event["payload"]["order_id"] == "ord_1" and event["payload"]["mandate_id"] == "mnd_open"


def test_us_2_5_ac2_refusal_reason_reaches_the_model(chat, llm, shop):
    """# US-2.5 AC2"""
    shop.replies["/v1/checkout:by-mandate"] = (403, {"code": "MANDATE_VIOLATED", "detail": "Đơn không khớp mandate: vượt tổng hạn mức"})
    llm.steps = [("", [ADD]), ("", [BUY]), "Đơn vượt hạn mức."]
    chunks = chat.say(chat.open(), "mua")
    assert cards_of(chunks)[-1]["status"] == "FAILED"
    assert "vượt tổng hạn mức" in llm.prompts[2][-1].content and text_of(chunks) == "Đơn vượt hạn mức."


def test_items_the_customer_did_not_ask_for_are_not_bought(chat, llm, shop):
    shop.cart["var_prd_2"] = 1
    llm.steps = [("", [ADD]), ("", [BUY]), "Giỏ còn món khác."]
    chat.say(chat.open(), "mua tai nghe prd_1")
    assert "CART_HAS_OTHER_ITEMS" in llm.prompts[2][-1].content and shop.orders == []


def test_model_cannot_ask_about_leftovers_and_buy_them_in_the_same_turn(chat, llm, shop):
    """Eval v4: model hỏi "bỏ loa ra không?" rồi tự khai cả loa và đặt luôn. Khách trả lời ở lượt sau thì mới được."""
    shop.cart["var_prd_2"] = 1
    everything = ("checkout", {"variant_ids": ["var_prd_1", "var_prd_2"]})
    llm.steps = [("", [ADD]), ("Mua luôn món kia chứ?", [everything]), ("", [everything]), "Bạn muốn mua luôn không?"]
    conversation = chat.open()
    chat.say(conversation, "mua tai nghe prd_1")
    assert shop.orders == []
    llm.steps = [("", [everything]), "Xong."]
    chat.say(conversation, "ừ mua luôn")
    assert len(shop.orders) == 1


def test_without_a_live_limit_nothing_is_placed(chat, llm, shop):
    shop.mandates["mnd_open"]["status"] = "USED"
    llm.steps = [("", [BUY]), "Bạn cần tạo hạn mức."]
    chat.say(chat.open(), "mua")
    assert "NO_ACTIVE_LIMIT" in llm.prompts[1][-1].content and shop.orders == []


@pytest.mark.parametrize("mode", [1, 2, 3])
def test_us_2_4_ac3_checkout_does_not_exist_below_mode_4(chat, llm, shop, mode):
    """# US-2.4 AC3"""
    shop.mode = mode
    llm.steps = [("", [BUY]), "Mình chưa được phép."]
    chat.say(chat.open(), "mua")
    names = {t["function"]["name"] for t in llm.bound[0]["tools"]}
    assert not names & {"checkout", "get_purchase_limits"}
    assert "TOOL_NOT_AVAILABLE" in llm.prompts[1][-1].content and shop.orders == []
