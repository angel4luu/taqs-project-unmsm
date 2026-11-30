"""The generated OpenAPI schema covers the approved contract (R19)."""

from pathlib import Path

import pytest
import yaml
from drf_spectacular.generators import SchemaGenerator

CONTRACT_PATH = (
    Path(__file__).resolve().parents[2]
    / "specs/001-frontend-integration-api/contracts/openapi.yaml"
)
CONTRACT = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
METHODS = {"get", "post", "put", "patch", "delete"}
SHARED_COMPONENTS = [
    "Stage",
    "Channel",
    "ContactMethod",
    "NoteKind",
    "LossReason",
    "ErrorEnvelope",
]
WRAPPERS = ("allOf", "oneOf", "anyOf")


@pytest.fixture(scope="module")
def generated():
    return SchemaGenerator().get_schema(request=None, public=True)


def lookup(document, ref):
    node = document
    for part in ref.removeprefix("#/").split("/"):
        node = node[part]
    return node


def resolve(document, schema):
    """Flatten `$ref`, `allOf` and nullable `oneOf` wrappers into one schema."""
    parts = [lookup(document, schema["$ref"])] if "$ref" in schema else []
    nullable = bool(schema.get("nullable"))
    for keyword in WRAPPERS:
        for part in schema.get(keyword, []):
            # drf-spectacular's placeholders for the "null" and "blank" choices of an enum.
            if part.get("$ref", "").endswith("/NullEnum"):
                nullable = True
            elif not part.get("$ref", "").endswith("/BlankEnum"):
                parts.append(part)
    merged = {}
    for part in parts:
        resolved = resolve(document, part)
        nullable = nullable or bool(resolved.get("nullable"))
        merged.update(resolved)
    merged.update({k: v for k, v in schema.items() if k not in ("$ref", *WRAPPERS)})
    if nullable:
        merged["nullable"] = True
    return merged


def differences(expected, actual, document, where):
    """Everything in the contract schema `expected` that `actual` does not honour."""
    expected = resolve(CONTRACT, expected)
    actual = resolve(document, actual)
    found = []
    if "type" in expected and actual.get("type") != expected["type"]:
        found.append(f"{where}: type {actual.get('type')!r} != {expected['type']!r}")
    if "enum" in expected:
        values = {v for v in actual.get("enum", []) if v not in (None, "")}
        if values != set(expected["enum"]):
            found.append(f"{where}: enum {sorted(values)} != {sorted(expected['enum'])}")
    if bool(actual.get("nullable")) != bool(expected.get("nullable")):
        found.append(f"{where}: nullable should be {bool(expected.get('nullable'))}")
    for name, prop in expected.get("properties", {}).items():
        if name not in actual.get("properties", {}):
            found.append(f"{where}.{name}: missing property")
            continue
        found += differences(prop, actual["properties"][name], document, f"{where}.{name}")
    if "items" in expected:
        found += differences(expected["items"], actual.get("items", {}), document, f"{where}[]")
    if isinstance(expected.get("additionalProperties"), dict):
        values = actual.get("additionalProperties") or {}
        found += differences(expected["additionalProperties"], values, document, f"{where}{{}}")
    return found


def component_differences(generated, name):
    components = generated.get("components", {}).get("schemas", {})
    if name not in components:
        return [f"component {name}: missing"]
    return differences(CONTRACT["components"]["schemas"][name], components[name], generated, name)


def json_schema(document, node):
    """The JSON body schema of a request body or response object."""
    if "$ref" in node:
        node = lookup(document, node["$ref"])
    return node.get("content", {}).get("application/json", {}).get("schema")


@pytest.mark.parametrize("name", SHARED_COMPONENTS)
def test_shared_components_match_the_contract(generated, name):
    assert component_differences(generated, name) == []


@pytest.mark.xfail(strict=False, reason="endpoints land in US1–US4; mark removed in T073")
def test_schema_includes_the_whole_contract(generated):
    found = []
    for name in CONTRACT["components"]["schemas"]:
        found += component_differences(generated, name)

    for path, item in CONTRACT["paths"].items():
        for method in sorted(METHODS & set(item)):
            where = f"{method.upper()} {path}"
            operation = generated["paths"].get(path, {}).get(method)
            if operation is None:
                found.append(f"{where}: missing")
                continue
            expected = item[method]
            if "requestBody" in expected:
                actual = json_schema(generated, operation.get("requestBody", {}))
                found += differences(
                    json_schema(CONTRACT, expected["requestBody"]),
                    actual or {},
                    generated,
                    f"{where} request",
                )
            for status, response in expected["responses"].items():
                if status not in operation["responses"]:
                    found.append(f"{where}: missing response {status}")
                    continue
                schema = json_schema(CONTRACT, response)
                if schema:
                    actual = json_schema(generated, operation["responses"][status])
                    found += differences(schema, actual or {}, generated, f"{where} {status}")

    assert found == []
