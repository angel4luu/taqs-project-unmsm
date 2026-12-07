"""JSON logs with request IDs and no personal data (R15, FR-027)."""

import logging
import time
import traceback
from contextvars import ContextVar

from pythonjsonlogger.core import RESERVED_ATTRS
from pythonjsonlogger.json import JsonFormatter as BaseJsonFormatter

request_id_var: ContextVar[str] = ContextVar("request_id", default="")

access_logger = logging.getLogger("apps.access")


def traceback_without_message(exc_type, tb) -> str:
    """The stack frames and the exception type. Exception messages can quote user data."""
    frames = "".join(traceback.format_tb(tb))
    return f"Traceback (most recent call last):\n{frames}{exc_type.__name__}"


class RequestIDFilter(logging.Filter):
    def filter(self, record):
        # Django logs 4xx and 5xx responses after the middleware has finished, so fall back to
        # the ID stored on the request.
        record.request_id = request_id_var.get() or getattr(
            getattr(record, "request", None), "request_id", ""
        )
        return True


class JsonFormatter(BaseJsonFormatter):
    def __init__(self, *args, **kwargs):
        # Django attaches the request object, whose repr includes the query string.
        kwargs.setdefault("reserved_attrs", [*RESERVED_ATTRS, "request", "server_time"])
        kwargs.setdefault("rename_fields", {"levelname": "level", "name": "logger"})
        kwargs.setdefault("timestamp", True)
        super().__init__("%(levelname)s %(name)s %(message)s", *args, **kwargs)

    def formatException(self, ei):
        return traceback_without_message(ei[0], ei[2])


class AccessLogMiddleware:
    """One line per request: method, path, status and duration. Never bodies or query strings."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.monotonic()
        response = self.get_response(request)
        access_logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000, 1),
            },
        )
        return response
