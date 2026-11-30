"""Project-level OpenAPI hooks. Lives in `config` because it spans several apps."""

from drf_spectacular.openapi import AutoSchema
from drf_spectacular.plumbing import ComponentRegistry
from rest_framework.views import APIView

from apps.core.api.serializers import ErrorEnvelopeSerializer
from apps.leads.domain import Channel, ContactMethod, LossReason, NoteKind, Stage

SHARED_ENUMS = (Stage, Channel, ContactMethod, NoteKind, LossReason)


def add_shared_components(result, generator, request, public):
    """Publish the contract's shared components even while no endpoint references them.

    A component generated from a view always wins.
    """
    schemas = result.setdefault("components", {}).setdefault("schemas", {})
    for enum in SHARED_ENUMS:
        schemas.setdefault(enum.__name__, {"type": "string", "enum": list(enum.values)})

    auto_schema = AutoSchema()
    auto_schema.registry = ComponentRegistry()
    auto_schema.method = "GET"
    auto_schema.view = APIView()
    auto_schema.view.request = request
    auto_schema.resolve_serializer(ErrorEnvelopeSerializer, "response")
    for name, component in auto_schema.registry.build({})["schemas"].items():
        schemas.setdefault(name, component)

    result["components"]["schemas"] = dict(sorted(schemas.items()))
    return result
