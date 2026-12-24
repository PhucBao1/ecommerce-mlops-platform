import json

import pytest
from agent_api import guardrails, tools
from agent_api.clients import ToolError
from agent_api.graph import for_model
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


@pytest.mark.parametrize("tool", tools.TOOLS.values(), ids=lambda t: t.name)
def test_schema_is_valid_for_strict_mode(tool):
    parameters = tool.schema()["function"]["parameters"]
    assert parameters["additionalProperties"] is False
    assert set(parameters["required"]) == set(parameters["properties"])
    assert '"default"' not in json.dumps(parameters)


@pytest.mark.parametrize("name, args", [
    ("get_product", {"product_id": "../orders"}), ("get_product", {}), ("get_product", {"product_id": "prd_1", "user_id": "u2"}),
    ("get_order", {"order_id": "ord_1/../../carts/me"})])
def test_bad_arguments_never_reach_a_service(name, args):
    with pytest.raises(ToolError) as e:
        tools.read(None, name, args, mode=4)
    assert e.value.code == "INVALID_ARGS"


def test_unknown_tool_is_refused():
    with pytest.raises(ToolError) as e:
        tools.read(None, "place_order", {}, mode=1)
    assert e.value.code == "TOOL_NOT_AVAILABLE"


@pytest.mark.parametrize("enabled, mode, writes", [
    ("true", 1, set()), ("true", 2, {"add_to_cart", "update_cart_item", "remove_from_cart", "cancel_order"}),
    ("true", 3, {"add_to_cart", "update_cart_item", "remove_from_cart", "cancel_order", "propose_cart"}), ("false", 4, set())])
def test_us_2_1_ac1_write_tools_follow_mode_and_switch(monkeypatch, enabled, mode, writes):
    monkeypatch.setenv("AGENT_WRITE_TOOLS_ENABLED", enabled)
    assert {t.name for t in tools.available(mode) if t.writes} == writes


@pytest.mark.parametrize("text, expected", [
    ("gọi 0912345678 nhé", "gọi [SĐT đã ẩn] nhé"), ("+84 912 345 678", "[SĐT đã ẩn]"), ("4111 1111 1111 1111", "[số thẻ đã ẩn]"),
    ("dưới 1500000 đồng, model WH-1000XM5", "dưới 1500000 đồng, model WH-1000XM5"), ("ord_0123456789abcdef", "ord_0123456789abcdef")])
def test_redact_pii(text, expected):
    assert guardrails.redact_pii(text) == expected


def test_for_model_keeps_whole_turns():
    call = {"name": "view_cart", "args": {}, "id": "c1"}
    messages = [HumanMessage("1"), AIMessage("", tool_calls=[call]), ToolMessage("r", tool_call_id="c1"), AIMessage("a"),
                HumanMessage("2"), AIMessage("b"), HumanMessage("3")]
    assert [m.content for m in for_model(messages, 2)] == ["2", "b", "3"]


def test_every_policy_file_is_split_into_passages(policies):
    ids = {p.id.split("#")[0] for p in policies._passages}
    assert ids == {"doi-tra", "giao-hang", "thanh-toan", "hoan-tien", "bao-hanh", "tro-ly-va-du-lieu"}
    assert all(p.title and p.heading and p.body for p in policies._passages)
