from openai.types.responses.response_computer_tool_call import ResponseComputerToolCall

from framepilot.provider.adapter import normalize_response


class _Usage:
    def model_dump(self):
        return {"input_tokens": 10, "output_tokens": 4}


class _Response:
    def __init__(self, output):
        self.id = "resp_1"
        self.output = output
        self.usage = _Usage()
        self.service_tier = "default"
        self.status = "completed"
        self.input_transformations = None
        self.incomplete_details = None


def test_normalize_omits_unused_computer_call_action_field():
    call = ResponseComputerToolCall.model_validate(
        {
            "id": "cu_1",
            "call_id": "call_1",
            "pending_safety_checks": [],
            "status": "completed",
            "type": "computer_call",
            "actions": [{"type": "screenshot"}],
        }
    )
    dumped = call.model_dump()
    assert "action" in dumped and dumped["action"] is None
    assert "actions" in dumped

    normalized = normalize_response(_Response([call]))
    item = normalized["output"][0]
    assert item["type"] == "computer_call"
    assert "actions" in item
    assert "action" not in item
    assert item["actions"] == [{"type": "screenshot"}]
