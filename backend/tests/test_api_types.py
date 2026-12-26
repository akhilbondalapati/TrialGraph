"""The frontend's generated API types must match the running app's schema."""

from app.api.typescript import render_typescript, ts_type
from app.cli import TS_TYPES_PATH
from app.main import create_app


def test_committed_typescript_types_are_current() -> None:
    expected = render_typescript(create_app().openapi())
    assert TS_TYPES_PATH.read_text() == expected, (
        "frontend/src/api/schema.ts is stale: run `uv run trialgraph api-types`"
    )


def test_ts_type_mapping() -> None:
    assert ts_type({"anyOf": [{"type": "integer"}, {"type": "null"}]}) == "number | null"
    assert (
        ts_type({"type": "array", "items": {"$ref": "#/components/schemas/Bucket"}}) == "Bucket[]"
    )
    assert (
        ts_type({"type": "array", "items": {"anyOf": [{"type": "string"}, {"type": "null"}]}})
        == "(string | null)[]"
    )
    assert ts_type({"type": "object", "additionalProperties": {"type": "integer"}}) == (
        "Record<string, number>"
    )
    assert ts_type({"type": "object", "additionalProperties": True}) == "Record<string, unknown>"
    assert ts_type({"enum": ["a", "b"]}) == "'a' | 'b'"
