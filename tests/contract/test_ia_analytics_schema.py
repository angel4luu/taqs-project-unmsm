"""The generated OpenAPI schema covers the 002 IA and reports contract (T022, T032).

Follows `test_assistant_schema.py`: the approved contract file is compared with the schema that
drf-spectacular generates, field by field, for every response of each operation.
"""

from pathlib import Path

import pytest
import yaml
from drf_spectacular.generators import SchemaGenerator

from tests.contract.test_schema_includes_contract import lookup, resolve

CONTRACT_PATH = (
    Path(__file__).resolve().parents[2] / "specs/002-ia-analytics/contracts/openapi.yaml"
)
CONTRACT = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def generated():
    return SchemaGenerator().get_schema(request=None, public=True)


def _unwrap(document, schema):
    """Resolves `$ref` and a single-item `allOf` wrapper (used for nullable references)."""
    schema = resolve(document, schema)
    if "allOf" in schema and len(schema["allOf"]) == 1:
        inner = dict(resolve(document, schema["allOf"][0]))
        inner["nullable"] = schema.get("nullable", inner.get("nullable", False))
        return inner
    return schema


def differences(expected, actual, document, where):
    """Everything in the contract schema `expected` that `actual` does not honour."""
    expected = _unwrap(CONTRACT, expected)
    actual = _unwrap(document, actual)
    found = []
    if "type" in expected and actual.get("type") != expected["type"]:
        found.append(f"{where}: type {actual.get('type')!r} != {expected['type']!r}")
    if "enum" in expected:
        values = {v for v in actual.get("enum", []) if v not in (None, "")}
        if values != set(expected["enum"]):
            found.append(f"{where}: enum {sorted(values)} != {sorted(expected['enum'])}")
    if bool(actual.get("nullable")) != bool(expected.get("nullable")):
        found.append(f"{where}: nullable should be {bool(expected.get('nullable'))}")
    for name in expected.get("required", []):
        if name not in actual.get("required", []):
            found.append(f"{where}.{name}: should be required")
    for name in actual.get("required", []):
        if name in expected.get("properties", {}) and name not in expected.get("required", []):
            found.append(f"{where}.{name}: should not be required")
    for name, prop in expected.get("properties", {}).items():
        if name not in actual.get("properties", {}):
            found.append(f"{where}.{name}: missing property")
            continue
        found += differences(prop, actual["properties"][name], document, f"{where}.{name}")
    extra_expected = expected.get("additionalProperties")
    if extra_expected is False:
        extra = set(actual.get("properties", {})) - set(expected.get("properties", {}))
        if extra:
            found.append(f"{where}: unexpected properties {sorted(extra)}")
    elif isinstance(extra_expected, dict):
        extra_actual = actual.get("additionalProperties")
        if not isinstance(extra_actual, dict):
            found.append(f"{where}: should be a map")
        else:
            found += differences(extra_expected, extra_actual, document, f"{where}{{}}")
    if "items" in expected:
        found += differences(expected["items"], actual.get("items", {}), document, f"{where}[]")
    return found


def json_schema(document, node):
    if "$ref" in node:
        node = lookup(document, node["$ref"])
    return node.get("content", {}).get("application/json", {}).get("schema")


def operation_differences(generated, path):
    expected = CONTRACT["paths"][path]["get"]
    op = generated["paths"].get(path, {}).get("get")
    if op is None:
        return [f"missing operation GET {path}"]
    found = []
    if op["operationId"] != expected["operationId"]:
        found.append(f"operationId {op['operationId']!r} != {expected['operationId']!r}")
    if not any("bearerAuth" in requirement for requirement in op.get("security", [])):
        found.append("bearer security missing")
    for status, response in expected["responses"].items():
        if status not in op["responses"]:
            found.append(f"missing response {status}")
            continue
        found += differences(
            json_schema(CONTRACT, response),
            json_schema(generated, op["responses"][status]) or {},
            generated,
            status,
        )
    return found


def test_predictions_operation_matches_the_contract(generated):
    assert operation_differences(generated, "/api/v1/ia/predictions/") == []


def test_error_codes_include_model_unavailable(generated):
    codes = resolve(generated, generated["components"]["schemas"]["ErrorDetail"])["properties"]
    enum = resolve(generated, codes["code"])["enum"]

    assert "model_unavailable" in enum


def test_model_card_operation_matches_the_contract(generated):
    assert operation_differences(generated, "/api/v1/ia/model/") == []


def test_overview_operation_matches_the_contract(generated):
    assert operation_differences(generated, "/api/v1/reports/overview/") == []
