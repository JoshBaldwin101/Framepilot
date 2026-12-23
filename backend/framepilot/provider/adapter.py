"""Official OpenAI SDK adapter. SDK retries stay disabled."""

from __future__ import annotations

from typing import Any

from openai import AsyncOpenAI

from framepilot.credentials import resolve_key
from framepilot.provider.errors import classify_exception
from framepilot.provider.fake import FakeResponse
from framepilot.provider.request import sanitize_input_item


class OpenAIAdapter:
    def __init__(self) -> None:
        self._client: AsyncOpenAI | None = None

    def _ensure(self) -> AsyncOpenAI:
        key, _source = resolve_key()
        if not key:
            raise RuntimeError("No API key is configured.")
        if self._client is None:
            self._client = AsyncOpenAI(api_key=key, max_retries=0, timeout=120.0)
        return self._client

    def reset_client(self) -> None:
        self._client = None

    async def create(self, request: dict[str, Any]) -> Any:
        client = self._ensure()
        try:
            return await client.responses.create(**request)
        except Exception as exc:
            failure = classify_exception(exc)
            raise ProviderCallError(failure) from exc

    async def count_tokens(self, request: dict[str, Any]) -> int:
        client = self._ensure()
        payload = {
            "model": request["model"],
            "input": request["input"],
            "tools": request["tools"],
            "reasoning": request.get("reasoning"),
        }
        result = await client.responses.input_tokens.count(**payload)
        return int(result.input_tokens)


class ProviderCallError(RuntimeError):
    def __init__(self, failure) -> None:
        super().__init__(failure.message)
        self.failure = failure


def normalize_response(response: Any) -> dict[str, Any]:
    if isinstance(response, FakeResponse):
        return {
            "id": response.id,
            "output": [sanitize_input_item(item) if isinstance(item, dict) else item for item in response.output],
            "usage": response.usage,
            "service_tier": response.service_tier,
            "status": response.status,
            "input_transformations": response.input_transformations,
        }
    output = []
    for item in response.output or []:
        if hasattr(item, "model_dump"):
            output.append(sanitize_input_item(item.model_dump(exclude_none=True)))
        elif isinstance(item, dict):
            output.append(sanitize_input_item(item))
    usage = response.usage.model_dump() if getattr(response, "usage", None) is not None and hasattr(response.usage, "model_dump") else (response.usage or {})
    transformations = []
    raw_t = getattr(response, "input_transformations", None)
    if raw_t:
        for item in raw_t:
            transformations.append(item.model_dump() if hasattr(item, "model_dump") else item)
    tier = getattr(response, "service_tier", None) or "default"
    if tier == "priority":
        tier = "fast"
    return {
        "id": response.id,
        "output": output,
        "usage": usage,
        "service_tier": tier,
        "status": getattr(response, "status", "completed"),
        "input_transformations": transformations,
        "incomplete_details": getattr(response, "incomplete_details", None),
    }
