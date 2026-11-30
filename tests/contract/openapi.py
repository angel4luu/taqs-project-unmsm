"""Validates real API responses against the generated OpenAPI schema (R19)."""

import json
from functools import cache

from drf_spectacular.generators import SchemaGenerator
from openapi_core import OpenAPI
from openapi_core.contrib.django import DjangoOpenAPIRequest, DjangoOpenAPIResponse


@cache
def _openapi() -> OpenAPI:
    schema = SchemaGenerator().get_schema(request=None, public=True)
    return OpenAPI.from_dict(json.loads(json.dumps(schema, default=str)))


def assert_matches_schema(response) -> None:
    """Fails if the status code or body of a test-client response is not as documented."""
    _openapi().validate_response(
        DjangoOpenAPIRequest(response.wsgi_request), DjangoOpenAPIResponse(response)
    )
