"""Deterministic fake provider for tests. Never calls the network."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class FakeResponse:
    id: str
    output: list[dict[str, Any]]
    usage: dict[str, Any]
    service_tier: str = "default"
    status: str = "completed"
    input_transformations: list[dict[str, Any]] = field(default_factory=list)


class FakeProvider:
    def __init__(self, script: list[FakeResponse] | None = None) -> None:
        self.script = list(script or [])
        self.requests: list[dict[str, Any]] = []
        self.fail_times = 0
        self.fail_factory: Callable[[], BaseException] | None = None
        self.calls = 0

    async def create(self, request: dict[str, Any]) -> FakeResponse:
        self.calls += 1
        self.requests.append(request)
        if self.fail_times > 0 and self.fail_factory is not None:
            self.fail_times -= 1
            raise self.fail_factory()
        if not self.script:
            return FakeResponse(
                id=f"resp_fake_{self.calls}",
                output=[
                    {
                        "type": "reasoning",
                        "id": f"rs_fake_{self.calls}",
                        "summary": [{"type": "summary_text", "text": "The fake desktop is idle, so I will stop."}],
                        "encrypted_content": "fake",
                    },
                    {"type": "message", "role": "assistant", "phase": "final_answer", "content": [{"type": "output_text", "text": "Done."}]},
                ],
                usage=_usage(1200, 40, 0, 1200),
            )
        return self.script.pop(0)

    async def count_tokens(self, request: dict[str, Any]) -> int:
        # Conservative fake: 800 tokens plus 2500 per image.
        images = 0
        for item in request.get("input") or []:
            content = item.get("content")
            if isinstance(content, list):
                images += sum(1 for part in content if isinstance(part, dict) and part.get("type") in {"input_image", "computer_screenshot"})
            output = item.get("output")
            if isinstance(output, dict) and output.get("type") == "computer_screenshot":
                images += 1
            if isinstance(output, list):
                images += sum(1 for part in output if isinstance(part, dict) and part.get("type") == "input_image")
        return 800 + images * 2500


def _usage(input_tokens: int, output_tokens: int, cached: int, writes: int) -> dict[str, Any]:
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "input_tokens_details": {
            "cached_tokens": cached,
            "cache_write_tokens": writes,
            "cache_write_tokens_details": {"ttl_30m_tokens": writes, "ttl_12h_tokens": 0},
        },
    }


def computer_call(call_id: str, actions: list[dict[str, Any]], pending: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "type": "computer_call",
        "id": f"item_{call_id}",
        "call_id": call_id,
        "actions": actions,
        "status": "completed",
        "pending_safety_checks": pending or [],
    }


def function_call(call_id: str, name: str, arguments: str) -> dict[str, Any]:
    return {
        "type": "function_call",
        "id": f"item_{call_id}",
        "call_id": call_id,
        "name": name,
        "arguments": arguments,
        "status": "completed",
    }
