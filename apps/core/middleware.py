"""Request IDs (R15) and the request body limit (R13)."""

import io
import re
import secrets

from django.conf import settings

from apps.core.exceptions import REQUEST_TOO_LARGE, error_json
from apps.core.logging import request_id_var

REQUEST_ID_HEADER = "X-Request-ID"
# A UUID, or 8 to 64 safe characters.
VALID_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        valid = VALID_REQUEST_ID.fullmatch(incoming)
        request.request_id = incoming if valid else secrets.token_hex(4)
        token = request_id_var.set(request.request_id)
        try:
            response = self.get_response(request)
        finally:
            request_id_var.reset(token)
        response[REQUEST_ID_HEADER] = request.request_id
        return response


class BodySizeLimitMiddleware:
    """Rejects large `/api/` bodies before any view or parser reads them (R13)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info.startswith("/api/") and self._too_large(request):
            return error_json(request, 400, "validation_error", REQUEST_TOO_LARGE)
        return self.get_response(request)

    @staticmethod
    def _too_large(request) -> bool:
        # An exact path may have its own limit; every other `/api/` path keeps the default.
        overrides = getattr(settings, "BODY_SIZE_LIMIT_OVERRIDES", {})
        limit = overrides.get(request.path_info, settings.DATA_UPLOAD_MAX_MEMORY_SIZE)
        try:
            declared = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            declared = 0
        if declared > limit:
            return True
        # The header may be missing or wrong, so also count the bytes actually received.
        body = request.read(limit + 1)
        if len(body) > limit:
            return True
        # Hand the consumed body back to the parsers.
        request._body = body
        request._stream = io.BytesIO(body)
        return False
