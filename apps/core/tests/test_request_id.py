"""Request IDs and logs (R15), and the request body limit (R13)."""

import io
import json
import logging
import re
import sys
import uuid

import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from .urls_probe import EchoView

pytestmark = pytest.mark.urls("apps.core.tests.urls_probe")

LIMIT = 10_240
TOO_LARGE = "La solicitud es demasiado grande."


@pytest.mark.parametrize("request_id", [str(uuid.uuid4()), "abcd1234", "trace_01-" + "x" * 55])
def test_valid_incoming_request_id_is_echoed(client, request_id):
    response = client.get("/api/probe/ok/", headers={"X-Request-ID": request_id})

    assert response.headers["X-Request-ID"] == request_id


@pytest.mark.parametrize("request_id", [None, "", "short", "x" * 65, "abc def ghi", "<script>1234"])
def test_invalid_or_missing_request_id_is_replaced(client, request_id):
    headers = {} if request_id is None else {"X-Request-ID": request_id}

    response = client.get("/api/probe/ok/", headers=headers)

    assert re.fullmatch(r"[0-9a-f]{8}", response.headers["X-Request-ID"])


def test_access_log_has_method_path_status_and_duration_only(client, caplog):
    with caplog.at_level(logging.INFO, logger="apps.access"):
        client.post(
            "/api/probe/echo/?email=ana@example.test",
            data={"text": "secreto"},
            content_type="application/json",
        )

    [record] = [r for r in caplog.records if r.name == "apps.access"]
    assert (record.method, record.path, record.status) == ("POST", "/api/probe/echo/", 200)
    assert record.duration_ms >= 0
    assert "ana@example.test" not in caplog.text
    assert "secreto" not in caplog.text


def test_json_log_lines_carry_the_request_id_and_no_exception_message():
    from apps.core.logging import JsonFormatter, RequestIDFilter, request_id_var

    # Built at run time, so that the traceback's source lines do not contain it.
    email = "@".join(["ana", "example.test"])
    try:
        raise RuntimeError(email)
    except RuntimeError:
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    record.request = f"<WSGIRequest: GET '/?email={email}'>"

    token = request_id_var.set("abcd1234")
    try:
        RequestIDFilter().filter(record)
        line = JsonFormatter().format(record)
    finally:
        request_id_var.reset(token)

    data = json.loads(line)
    assert data["request_id"] == "abcd1234"
    assert data["message"] == "failed"
    assert "RuntimeError" in data["exc_info"]
    assert email not in line
    assert "request" not in data


def body(size):
    empty = '{"text":""}'
    return '{"text":"' + "x" * (size - len(empty)) + '"}'


def post(client, path, size):
    return client.post(path, data=body(size), content_type="application/json")


def test_body_at_the_limit_is_accepted(client):
    response = post(client, "/api/probe/echo/", LIMIT)

    assert response.status_code == 200


def test_oversized_body_is_rejected_before_the_view_runs(client):
    EchoView.calls.clear()

    response = post(client, "/api/probe/echo/", LIMIT + 1)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == TOO_LARGE
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert EchoView.calls == []


def test_paths_outside_api_are_not_limited_by_the_middleware():
    from apps.core.middleware import BodySizeLimitMiddleware

    middleware = BodySizeLimitMiddleware(lambda request: HttpResponse("ok"))
    request = RequestFactory().post("/gestion/", body(LIMIT + 1), content_type="application/json")

    assert middleware(request).status_code == 200


@pytest.mark.parametrize(("size", "status"), [(LIMIT, 200), (LIMIT + 1, 400)])
def test_streamed_body_without_content_length_is_limited(size, status):
    from apps.core.middleware import BodySizeLimitMiddleware

    def view(request):
        return HttpResponse(str(len(request.body)))

    request = RequestFactory().generic("POST", "/api/x/", content_type="application/json")
    request.META.pop("CONTENT_LENGTH", None)
    request._stream = io.BytesIO(body(size).encode())

    response = BodySizeLimitMiddleware(view)(request)

    assert response.status_code == status
    if status == 200:
        assert response.content == str(size).encode()
