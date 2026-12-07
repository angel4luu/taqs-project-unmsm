from unittest import mock

import pytest
from django.db import OperationalError


def test_live_is_ok_without_database_access(client):
    # No `django_db` mark: any query would fail the test.
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_ready_is_ok_when_the_database_answers(client):
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_is_503_when_the_database_does_not_answer(client):
    with mock.patch("apps.core.views.connection.cursor", side_effect=OperationalError):
        response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
