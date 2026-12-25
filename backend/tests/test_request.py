from framepilot.provider.request import build_request, initial_items, prefix_signature, sanitize_input_item
from framepilot.provider.tools import TOOLS


PNG = b"\x89PNG\r\n\x1a\n" + b"fake"


def test_request_has_no_top_level_instructions():
    items = initial_items("Be careful.", "Collect logs.", PNG)
    request = build_request(model="gpt-6.1-terra", effort="low", fast=False, items=items)
    assert "instructions" not in request
    assert request["store"] is False
    assert request["truncation"] == "disabled"
    assert request["tools"] == TOOLS
    assert request["input"][0]["role"] == "developer"
    assert request["image"]["context_compression"] == "disabled"
    assert request["reasoning"]["effort"] == "low"
    assert request["reasoning"]["summary"] == "auto"
    sequence = next(tool for tool in request["tools"] if tool.get("name") == "input_sequence")
    event_schema = sequence["parameters"]["properties"]["events"]["items"]
    assert set(event_schema["required"]) == set(event_schema["properties"])
    wait = next(tool for tool in request["tools"] if tool.get("name") == "wait")
    assert wait["strict"] is True
    assert wait["parameters"]["required"] == ["duration_ms"]
    assert [tool.get("name") or tool.get("type") for tool in request["tools"]] == [
        "computer",
        "hold_keys",
        "hold_mouse",
        "move_mouse_relative",
        "input_sequence",
        "wait",
    ]


def test_prefix_stable_across_turns():
    items = initial_items("", "Collect logs.", PNG)
    first = build_request(model="gpt-6.1-terra", effort="low", fast=False, items=items)
    second_items = items + [{"type": "computer_call_output", "call_id": "c1", "output": {"type": "computer_screenshot", "image_url": "data:image/png;base64,xx", "detail": "original"}}]
    second = build_request(model="gpt-6.1-terra", effort="low", fast=False, items=second_items)
    assert prefix_signature(first, 2)["prefix"] == prefix_signature(second, 2)["prefix"]
    assert prefix_signature(first, 2)["tools"] == prefix_signature(second, 2)["tools"]


def test_replayed_computer_call_keeps_exactly_one_action_field():
    dumped = {
        "type": "computer_call",
        "id": "cu_1",
        "call_id": "call_1",
        "status": "completed",
        "pending_safety_checks": [],
        "action": None,
        "actions": [{"type": "click", "button": "left", "x": 10, "y": 20, "keys": None}],
    }
    cleaned = sanitize_input_item(dumped)
    assert "action" not in cleaned
    assert cleaned["actions"] == [{"type": "click", "button": "left", "x": 10, "y": 20}]

    items = initial_items("", "Collect logs.", PNG) + [
        dumped,
        {"type": "computer_call_output", "call_id": "call_1", "output": {"type": "computer_screenshot", "image_url": "data:image/png;base64,xx"}},
    ]
    request = build_request(model="gpt-6.1-terra", effort="low", fast=False, items=items)
    replayed = next(item for item in request["input"] if item.get("type") == "computer_call")
    assert ("action" in replayed) ^ ("actions" in replayed)
    assert replayed["actions"][0]["type"] == "click"


def test_legacy_computer_call_drops_null_actions():
    cleaned = sanitize_input_item(
        {
            "type": "computer_call",
            "id": "cu_1",
            "call_id": "call_1",
            "action": {"type": "screenshot"},
            "actions": None,
        }
    )
    assert cleaned["action"] == {"type": "screenshot"}
    assert "actions" not in cleaned
