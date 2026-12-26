"""Render the API's response schemas as TypeScript interfaces for the frontend.

`trialgraph api-types` writes them to frontend/src/api/schema.ts, and a test fails when the
committed file no longer matches the app, so the frontend's types cannot drift silently.

Every property is emitted as required: the API only has GET endpoints, and FastAPI
serializes every field of a response model (no ``exclude_unset``), so a field with a default
is still always present in a response. Nullable fields are ``T | null``.
"""

from typing import Any

HEADER = """\
// Generated from the FastAPI OpenAPI schema by `trialgraph api-types`. Do not edit by hand.
// backend/tests/test_api_types.py fails when this file is out of date.
"""


def _name(ref: str) -> str:
    return ref.rsplit("/", 1)[-1]


def ts_type(s: dict[str, Any]) -> str:
    if "$ref" in s:
        return _name(s["$ref"])
    if "anyOf" in s:
        parts = [ts_type(x) for x in s["anyOf"]]
        return " | ".join(dict.fromkeys(parts))
    if "enum" in s:
        return " | ".join(f"'{v}'" if isinstance(v, str) else str(v) for v in s["enum"])
    if "const" in s:
        v = s["const"]
        return f"'{v}'" if isinstance(v, str) else str(v)
    t = s.get("type")
    if t == "string":
        return "string"
    if t in ("integer", "number"):
        return "number"
    if t == "boolean":
        return "boolean"
    if t == "null":
        return "null"
    if t == "array":
        inner = ts_type(s.get("items", {}))
        return f"({inner})[]" if " " in inner else f"{inner}[]"
    if t == "object" or "properties" in s:
        if "properties" in s:
            return _inline(s)
        extra = s.get("additionalProperties")
        if isinstance(extra, dict) and extra:
            return f"Record<string, {ts_type(extra)}>"
        return "Record<string, unknown>"
    return "unknown"


def _inline(s: dict[str, Any]) -> str:
    fields = "; ".join(f"{_key(k)}: {ts_type(v)}" for k, v in s["properties"].items())
    return "{ " + fields + " }"


def _key(k: str) -> str:
    return k if k.isidentifier() else f"'{k}'"


def _doc(s: dict[str, Any], indent: str) -> list[str]:
    d = s.get("description")
    if not d:
        return []
    text = " ".join(d.split()).replace("*/", "* /")
    return [f"{indent}/** {text} */"]


def render_typescript(openapi: dict[str, Any]) -> str:
    out = [HEADER]
    for name, s in sorted(openapi["components"]["schemas"].items()):
        out.extend(_doc(s, ""))
        if "properties" in s:
            out.append(f"export interface {name} {{")
            for k, v in s["properties"].items():
                out.extend(_doc(v, "  "))
                out.append(f"  {_key(k)}: {ts_type(v)}")
            out.append("}")
        else:
            out.append(f"export type {name} = {ts_type(s)}")
        out.append("")
    return "\n".join(out)
