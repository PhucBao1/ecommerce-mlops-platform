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


class Shop:
    """`results`: truy vấn → ID theo thứ tự search trả về."""

    def __init__(self, results, broken=()):
        self.results, self.broken, self.searches = results, broken, []

    def call(self, service, method, path, params=None, **_):
        if service == "search":
            self.searches.append(params)
            return {"items": [_product(i) for i in self.results[params["q"]]]}
        if (i := path.rsplit("/", 1)[1]) in self.broken:
            raise ToolError("down")
        return {"features": [f"feature {n} of {i} " + "x" * 200 for n in range(9)]}


def _product(i):
    return {"id": i, "title": "T" * 300, "brand": "Acme", "price_cents": 4599, "default_variant_id": f"var_{i}",
            "rating_avg": 4.4, "rating_count": 12, "in_stock": True}


def test_reversing_the_order_does_not_change_which_products_are_shown():
    """# US-2.11 AC1"""
    first, second = [f"a{n}" for n in range(4)], [f"b{n}" for n in range(4)]
    shown = [{i["product_id"] for i in _search(Shop({"q": x, "r": y, "s": []}), "q", "r", "s")["items"]}
             for x, y in ((first, second), (first[::-1], second[::-1]))]
    assert shown[0] == shown[1] == {*first, *second}


def _search(shop, *queries):
    args = {"queries": list(queries), "min_price_usd": None, "max_price_usd": 50}
    return tools.read(tools.ToolContext(shop, None), "search_products", args, mode=1).data


def test_us_2_11_ac2_several_phrasings_are_merged_in_search_order():
    shop = Shop({"blender": ["a", "b", "c"], "smoothie maker": ["b", "d"]})
    assert [i["product_id"] for i in _search(shop, "blender", "smoothie maker")["items"]] == ["a", "b", "d", "c"]
    assert all(s["max_price_cents"] == 5000 and "sort" not in s for s in shop.searches)


def test_search_results_carry_key_features_and_fit_the_limit():
    ids = [f"prd_{n:010d}" for n in range(12)]
    data = _search(Shop({"q": ids[::3], "r": ids[1::3], "s": ids[2::3]}, broken=ids[:1]), "q", "r", "s")
    assert [i["product_id"] for i in data["items"]] == ids
    assert data["items"][0]["features"] == [] and len(data["items"][1]["features"]) == tools.FEATURES
    json.loads(tools.as_data(data).removeprefix("<data>").removesuffix("</data>"))  # không bị cắt giữa chừng


@pytest.mark.parametrize("queries", [[], [""], ["a", "b", "c", "d"]])
def test_search_takes_one_to_three_phrasings(queries):
    with pytest.raises(ToolError) as e:
        _search(Shop({}), *queries)
    assert e.value.code == "INVALID_ARGS"
