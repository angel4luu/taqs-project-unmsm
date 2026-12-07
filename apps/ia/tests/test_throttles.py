"""Visitor limits (T040, FR-012): HMAC-keyed counters in the database cache, fail closed."""

import datetime
from unittest import mock

import pytest
from django.core.cache import cache
from django.db import DatabaseError, connection

from apps.ia.throttles import visitor_key

pytestmark = pytest.mark.django_db

CHAT = "/api/v1/ia/chat/"
QUESTION = {"messages": [{"role": "user", "content": "Hola"}]}


@pytest.fixture(autouse=True)
def rates(settings):
    rates = dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"])
    rates.update({"assistant_minute": "10/min", "assistant_hour": "60/hour"})
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}


def ask(client, ip="203.0.113.7"):
    # NUM_PROXIES=1: the client is the last address the trusted proxy appended.
    return client.post(
        CHAT, QUESTION, content_type="application/json", headers={"X-Forwarded-For": ip}
    )


def test_defaults_are_ten_per_minute_and_sixty_per_hour():
    from config.settings import base

    assert base.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["assistant_minute"] == "10/min"
    assert base.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["assistant_hour"] == "60/hour"


def test_eleventh_request_in_a_minute_is_refused_in_spanish(client):
    for _ in range(10):
        assert ask(client).status_code == 200

    response = ask(client)

    assert response.status_code == 429
    error = response.json()["error"]
    assert error["code"] == "throttled"
    assert "segundos" in error["message"]
    assert 1 <= int(response.headers["Retry-After"]) <= 60


def test_limits_are_per_visitor(client):
    for _ in range(10):
        ask(client, ip="203.0.113.7")

    assert ask(client, ip="203.0.113.8").status_code == 200


def test_sixty_first_request_in_an_hour_is_refused(client):
    start = datetime.datetime(2026, 12, 6, 15, 0, 5, tzinfo=datetime.UTC).timestamp()
    for n in range(60):
        with mock.patch("apps.ia.throttles.clock", return_value=start + n * 59):
            assert ask(client).status_code == 200, n

    with mock.patch("apps.ia.throttles.clock", return_value=start + 60 * 59):
        response = ask(client)

    assert response.status_code == 429
    # Fixed hourly window: the 61st request at 15:59:05 may retry when the hour ends.
    assert response.headers["Retry-After"] == "55"


def test_counters_expire_after_the_window(client):
    start = datetime.datetime(2026, 12, 6, 15, 0, 5, tzinfo=datetime.UTC).timestamp()
    with mock.patch("apps.ia.throttles.clock", return_value=start):
        for _ in range(10):
            ask(client)
        assert ask(client).status_code == 429

    with mock.patch("apps.ia.throttles.clock", return_value=start + 61):
        assert ask(client).status_code == 200


def test_cache_keys_hold_no_raw_ip(client):
    ask(client, ip="203.0.113.77")

    with connection.cursor() as cursor:
        cursor.execute("SELECT cache_key FROM cache_table")
        keys = [row[0] for row in cursor.fetchall()]
    assert keys
    assert not any("203.0.113.77" in key for key in keys)
    assert any(visitor_key("203.0.113.77") in key for key in keys)


def test_visitor_key_is_keyed_and_rotates_daily():
    today = visitor_key("203.0.113.7", day=datetime.date(2026, 12, 6))
    tomorrow = visitor_key("203.0.113.7", day=datetime.date(2026, 12, 7))

    assert today != tomorrow
    assert today == visitor_key("203.0.113.7", day=datetime.date(2026, 12, 6))
    assert "203.0.113.7" not in today
    assert len(today) == 32


def test_visitor_key_depends_on_the_secret(settings):
    day = datetime.date(2026, 12, 6)
    first = visitor_key("203.0.113.7", day=day)
    settings.SECRET_KEY = "another-secret-key-for-this-test"

    assert visitor_key("203.0.113.7", day=day) != first


@pytest.mark.parametrize("method", ["add", "incr"])
def test_cache_failure_returns_503_without_calling_the_provider(client, fake_provider, method):
    with mock.patch.object(cache, method, side_effect=DatabaseError("cache down")):
        response = ask(client)

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "service_unavailable"
    assert error["message"] == (
        "El asistente no está disponible por ahora. Intenta de nuevo más tarde."
    )
    assert fake_provider.calls == []


def test_throttled_requests_never_reach_the_provider(client, fake_provider):
    for _ in range(10):
        ask(client)
    calls = len(fake_provider.calls)

    assert ask(client).status_code == 429
    assert len(fake_provider.calls) == calls
