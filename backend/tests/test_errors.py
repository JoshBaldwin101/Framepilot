from framepilot.provider.errors import classify_exception
from framepilot.provider.tools import TOOLS


class FakeAPIError(Exception):
    def __init__(self, message: str, *, status_code: int = 400, code: str | None = None, body: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.body = body or ({"code": code} if code else None)


def _assert_strict_object(schema: dict) -> None:
    if schema.get("type") == "object" or "properties" in schema:
        properties = schema.get("properties") or {}
        required = schema.get("required") or []
        assert schema.get("additionalProperties") is False
        assert set(required) == set(properties)
        for child in properties.values():
            _assert_strict_schema(child)
    if schema.get("type") == "array" and isinstance(schema.get("items"), dict):
        _assert_strict_schema(schema["items"])


def _assert_strict_schema(schema: dict) -> None:
    schema_type = schema.get("type")
    if schema_type == "object" or "properties" in schema:
        _assert_strict_object(schema)
        return
    if schema_type == "array" or (isinstance(schema_type, list) and "array" in schema_type):
        items = schema.get("items")
        if isinstance(items, dict):
            _assert_strict_schema(items)


def test_function_schemas_require_every_property():
    for tool in TOOLS:
        if tool.get("type") != "function":
            continue
        assert tool.get("strict") is True
        _assert_strict_object(tool["parameters"])


def test_schema_context_wording_is_not_overflow():
    exc = FakeAPIError(
        "Error code: 400 - Invalid schema for function 'input_sequence': "
        "In context=('properties', 'events', 'items'), 'required' is required "
        "to be supplied and to be an array including every key in properties. Missing 'key'.",
        code="invalid_function_parameters",
    )
    failure = classify_exception(exc)
    assert failure.kind == "invalid_parameters"
    assert "input_sequence" in failure.message
    assert "context_overflow" not in failure.kind


def test_real_context_overflow_still_classified():
    by_code = classify_exception(
        FakeAPIError("Bad request", code="context_length_exceeded")
    )
    by_text = classify_exception(
        FakeAPIError("This model's maximum context length is 1050000 tokens.")
    )
    assert by_code.kind == "context_overflow"
    assert by_text.kind == "context_overflow"
