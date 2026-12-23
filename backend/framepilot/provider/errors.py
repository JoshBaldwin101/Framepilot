"""Classify provider failures for retry versus immediate pause."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ProviderFailure:
    kind: str
    message: str
    retryable: bool
    request_id: str | None = None
    retry_after: float | None = None


_OVERFLOW_CODES = {
    "context_length_exceeded",
    "context_window_exceeded",
}
_OVERFLOW_PHRASES = (
    "context length",
    "context window",
    "maximum context",
    "exceeds the context",
    "exceeded the context",
    "exceeded the model context",
    "too many tokens",
    "maximum number of tokens",
    "input tokens exceed",
)
_UNSUPPORTED_TOOL_CODES = {
    "unsupported_tool",
    "unsupported_tools",
    "invalid_tool",
}


def _error_code(exc: BaseException) -> str | None:
    code = getattr(exc, "code", None)
    if code:
        return str(code)
    body = getattr(exc, "body", None)
    if isinstance(body, dict) and body.get("code"):
        return str(body["code"])
    return None


def _is_context_overflow(code: str | None, lowered: str) -> bool:
    if code in _OVERFLOW_CODES:
        return True
    return any(phrase in lowered for phrase in _OVERFLOW_PHRASES)


def classify_exception(exc: BaseException) -> ProviderFailure:
    name = exc.__class__.__name__
    text = str(exc)
    request_id = getattr(exc, "request_id", None)
    status = getattr(exc, "status_code", None)
    retry_after = None
    response = getattr(exc, "response", None)
    if response is not None:
        headers = getattr(response, "headers", {}) or {}
        raw = headers.get("retry-after") or headers.get("Retry-After")
        if raw:
            try:
                retry_after = float(raw)
            except ValueError:
                retry_after = None
        request_id = request_id or headers.get("x-request-id")

    lowered = text.lower()
    code = _error_code(exc)
    if status == 401 or "invalid api key" in lowered or "incorrect api key" in lowered:
        return ProviderFailure("invalid_credentials", "The API key was rejected.", False, request_id)
    if status == 403 or "permission" in lowered or "access" in lowered and status == 403:
        return ProviderFailure("access_denied", "This project cannot use the selected model or tool.", False, request_id)
    if status == 429 and ("quota" in lowered or "insufficient" in lowered or "billing" in lowered):
        return ProviderFailure("quota", "The API quota is exhausted.", False, request_id)
    if status == 429:
        return ProviderFailure("rate_limit", "The API rate-limited this request.", True, request_id, retry_after)
    if status in {408, 409, 500, 502, 503, 504}:
        return ProviderFailure("transient", "The API request failed temporarily.", True, request_id, retry_after)
    if name in {"APITimeoutError", "APIConnectionError", "TimeoutException", "ConnectError"}:
        return ProviderFailure("transient", "The API connection failed temporarily.", True, request_id, retry_after)
    if status == 400:
        if _is_context_overflow(code, lowered):
            return ProviderFailure("context_overflow", "The request exceeded the model context.", False, request_id)
        if code in _UNSUPPORTED_TOOL_CODES or "unsupported tool" in lowered:
            return ProviderFailure("unsupported_tools", "The selected model rejected a tool.", False, request_id)
        detail = _safe_parameter_detail(text)
        message = "The API rejected the request parameters."
        if detail:
            message = f"{message} {detail}"
        return ProviderFailure("invalid_parameters", message, False, request_id)
    return ProviderFailure("provider_error", "The API request failed.", False, request_id)


def _safe_parameter_detail(text: str) -> str:
    cleaned = " ".join(text.split())
    if cleaned.lower().startswith("error code:"):
        parts = cleaned.split(" - ", 1)
        cleaned = parts[1] if len(parts) == 2 else cleaned
    if "data:image" in cleaned.lower() or "authorization" in cleaned.lower() or "api_key" in cleaned.lower():
        return ""
    return cleaned[:300]
