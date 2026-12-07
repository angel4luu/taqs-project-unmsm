"""The error envelope as documented in the OpenAPI schema."""

from drf_spectacular.utils import OpenApiResponse
from rest_framework import serializers

ERROR_CODES = [
    "validation_error",
    "captcha_failed",
    "invalid_credentials",
    "not_authenticated",
    "permission_denied",
    "not_found",
    "invalid_transition",
    "throttled",
    "server_error",
    "service_unavailable",
    "model_unavailable",
]


class ErrorDetailSerializer(serializers.Serializer):
    code = serializers.ChoiceField(choices=ERROR_CODES)
    message = serializers.CharField(help_text="Spanish, safe to show")
    details = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()), required=False
    )
    request_id = serializers.CharField()


class ErrorEnvelopeSerializer(serializers.Serializer):
    error = ErrorDetailSerializer()


_DESCRIPTIONS = {
    400: "Invalid input or failed bot check",
    401: "Missing, invalid or expired credentials",
    403: "The signed-in user has no staff role",
    404: "Unknown lead or cycle",
    409: "Move not allowed from the current stage",
    429: "Too many requests (see the Retry-After header)",
    503: "Temporarily unavailable; retry later",
}


def error_responses(*statuses: int) -> dict[int, OpenApiResponse]:
    """Error entries for `extend_schema(responses=...)`, e.g. `**error_responses(401, 404)`."""
    return {
        status: OpenApiResponse(ErrorEnvelopeSerializer, description=_DESCRIPTIONS[status])
        for status in statuses
    }
