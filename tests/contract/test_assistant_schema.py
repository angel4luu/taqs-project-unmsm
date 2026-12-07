"""The generated OpenAPI schema covers the 006 assistant contract (T015).

Follows `test_schema_includes_contract.py`: the approved contract file is compared with the
schema drf-spectacular generates. Request component names are not compared, because
drf-spectacular suffixes request components with `Request`; the operation's request and
response bodies are compared field by field instead.
"""

from pathlib import Path

import pytest
import yaml
from drf_spectacular.generators import SchemaGenerator

from tests.contract.test_schema_includes_contract import lookup, resolve

CONTRACT_PATH = (
    Path(__file__).resolve().parents[2] / "specs/006-admission-assistant/contracts/openapi.yaml"
)
CONTRACT = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
CHAT_PATH = "/api/v1/ia/chat/"


@pytest.fixture(scope="module")
def generated():
    return SchemaGenerator().get_schema(request=None, public=True)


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
    for name in expected.get("required", []):
        if name not in actual.get("required", []):
            found.append(f"{where}.{name}: should be required")
    for name, prop in expected.get("properties", {}).items():
        if name not in actual.get("properties", {}):
            found.append(f"{where}.{name}: missing property")
            continue
        found += differences(prop, actual["properties"][name], document, f"{where}.{name}")
    if expected.get("additionalProperties") is False:
        extra = set(actual.get("properties", {})) - set(expected.get("properties", {}))
        if extra:
            found.append(f"{where}: unexpected properties {sorted(extra)}")
    if "items" in expected:
        found += differences(expected["items"], actual.get("items", {}), document, f"{where}[]")
    return found


def json_schema(document, node):
    if "$ref" in node:
        node = lookup(document, node["$ref"])
    return node.get("content", {}).get("application/json", {}).get("schema")


def operation(generated):
    return generated["paths"].get(CHAT_PATH, {}).get("post")


def test_chat_operation_exists_with_the_contract_id(generated):
    op = operation(generated)

    assert op is not None
    assert op["operationId"] == CONTRACT["paths"][CHAT_PATH]["post"]["operationId"]


def test_chat_operation_needs_no_credentials(generated):
    """`security: []` in the contract: no bearer token, and no global requirement either."""
    op = operation(generated)

    assert not generated.get("security")
    assert all(not requirement for requirement in op.get("security", []))


def test_chat_request_and_responses_match_the_contract(generated):
    expected = CONTRACT["paths"][CHAT_PATH]["post"]
    op = operation(generated)
    found = differences(
        json_schema(CONTRACT, expected["requestBody"]),
        json_schema(generated, op["requestBody"]) or {},
        generated,
        "request",
    )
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

    assert found == []


@pytest.mark.parametrize("name", ["ChatRequest", "ChatResponse", "ErrorEnvelope"])
def test_named_components_exist(generated, name):
    assert name in generated["components"]["schemas"]


def test_error_codes_include_service_unavailable(generated):
    codes = resolve(generated, generated["components"]["schemas"]["ErrorDetail"])["properties"]
    enum = resolve(generated, codes["code"])["enum"]

    assert "service_unavailable" in enum
    assert "throttled" in enum
