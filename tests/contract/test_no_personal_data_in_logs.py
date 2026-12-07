"""No log line carries a prospect's name, email, phone or a note body (FR-027, S5).

Runs the quickstart flows S1–S4, and a 500 inside a staff endpoint, with every logger at DEBUG.
Each record is checked both as its message and as the JSON line the project's formatter writes
to stdout. The personal data is ASCII on purpose: the JSON output escapes accents, which would
hide a leak of "María" from a plain substring search.
"""

import logging

import pytest
from rest_framework.test import APIClient

from apps.accounts.tests.factories import UserFactory
from apps.core.logging import JsonFormatter, RequestIDFilter
from apps.leads.api import views
from apps.leads.models import Lead
from apps.leads.tests.factories import LeadFactory, ProspectFactory

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fake_turnstile")]

API = "/api/v1"
FIRST_NAME = "Zoraida"
LAST_NAME = "Huamanchumo"
EMAIL = "zoraida.huamanchumo@example.com"
PHONE = "987123456"
NOTE_BODY = "Pregunto por la beca integral del programa"
QUICK_ADD_NAME = "Wenceslao"
QUICK_ADD_PHONE = "987111222"
STAFF_EMAIL = "mesa.admision@example.test"
STAFF_PASSWORD = "clave-de-prueba-123"

PERSONAL_DATA = [
    FIRST_NAME,
    LAST_NAME,
    EMAIL,
    EMAIL.split("@")[0],
    PHONE,
    NOTE_BODY,
    QUICK_ADD_NAME,
    QUICK_ADD_PHONE,
    STAFF_EMAIL,
    STAFF_PASSWORD,
]


@pytest.fixture
def all_logs(caplog):
    """Every logger at DEBUG, Django's included."""
    caplog.set_level(logging.DEBUG)
    for name in ["django", "django.request", "django.server", *logging.root.manager.loggerDict]:
        caplog.set_level(logging.DEBUG, logger=name)
    return caplog


def rendered(records) -> str:
    """Each record as its message and as the JSON line written to stdout."""
    formatter, request_id = JsonFormatter(), RequestIDFilter()
    lines = []
    for record in records:
        request_id.filter(record)
        lines += [record.getMessage(), formatter.format(record)]
    return "\n".join(lines)


def assert_no_personal_data(records):
    logged = rendered(records)
    leaked = [value for value in PERSONAL_DATA if value.lower() in logged.lower()]
    assert leaked == []


def registration(**overrides):
    return {
        "first_name": FIRST_NAME,
        "last_name": LAST_NAME,
        "email": EMAIL,
        "phone": PHONE,
        "program": "mia",
        "channel": "instagram",
        "preferred_contact": "whatsapp",
        "message": f"Hola, soy {FIRST_NAME} {LAST_NAME}",
        "consent": True,
        "promo_opt_in": False,
        "turnstile_token": "XXXX.DUMMY.TOKEN.XXXX",
        **overrides,
    }


@pytest.fixture
def staff_user(db):
    return UserFactory(
        email=STAFF_EMAIL, password=STAFF_PASSWORD, display_name="Mesa", personal=True
    )


def test_s1_to_s4_log_no_personal_data(all_logs, staff_user):
    public = APIClient()

    # S1: registration, a repeat (dedup), and invalid input.
    first = public.post(f"{API}/registrations/", registration(), format="json")
    assert first.status_code == 201
    assert public.post(f"{API}/registrations/", registration(), format="json").status_code == 201
    invalid = public.post(f"{API}/registrations/", registration(phone="12345"), format="json")
    assert invalid.status_code == 400

    # S2: a failed and a successful sign-in.
    wrong = {"username": STAFF_EMAIL, "password": "no-es-la-clave"}
    assert public.post(f"{API}/auth/token/", wrong, format="json").status_code == 401
    signed_in = public.post(
        f"{API}/auth/token/", {"username": STAFF_EMAIL, "password": STAFF_PASSWORD}, format="json"
    )
    assert signed_in.status_code == 200
    staff = APIClient()
    staff.credentials(HTTP_AUTHORIZATION=f"Bearer {signed_in.json()['access']}")

    # S3: the list, a stage change, a refused move and a quick-add.
    lead_id = first.json()["id"]
    assert staff.get(f"{API}/leads/").status_code == 200
    stage = f"{API}/leads/{lead_id}/stage/"
    assert staff.post(stage, {"stage": "contacted"}, format="json").status_code == 200
    assert staff.post(stage, {"stage": "admitted"}, format="json").status_code == 409
    quick_add = {
        "first_name": QUICK_ADD_NAME,
        "last_name": LAST_NAME,
        "email": f"{QUICK_ADD_PHONE}@sin-correo.local",
        "phone": QUICK_ADD_PHONE,
        "program": "mia",
        "channel": "whatsapp",
        "preferred_contact": "whatsapp",
        "consent": True,
    }
    assert staff.post(f"{API}/registrations/", quick_add, format="json").status_code == 201

    # S4: a note, an empty note and a follow-up date.
    notes = f"{API}/leads/{lead_id}/notes/"
    note = {"kind": "call", "body": NOTE_BODY}
    assert staff.post(notes, note, format="json").status_code == 201
    assert staff.post(notes, {"kind": "call", "body": ""}, format="json").status_code == 400
    follow_up = {"follow_up_at": "2027-01-20T14:00:00Z"}
    assert staff.patch(f"{API}/leads/{lead_id}/", follow_up, format="json").status_code == 200

    assert Lead.objects.count() == 2
    assert any(record.name == "apps.access" for record in all_logs.records)
    assert_no_personal_data(all_logs.records)


def test_a_500_logs_no_personal_data(all_logs, staff_client, current_cycle, monkeypatch):
    """An unexpected error whose message quotes the submitted note (`django.request` included)."""

    def fail(lead_id, kind, body, actor):
        raise RuntimeError(f"cannot store {body!r} for {EMAIL} / {PHONE}")

    monkeypatch.setattr(views, "add_note", fail)
    prospect = ProspectFactory(first_name=FIRST_NAME, last_name=LAST_NAME, email_normalized=EMAIL)
    lead = LeadFactory(prospect=prospect, cycle=current_cycle)

    response = staff_client("personal").post(
        f"{API}/leads/{lead.public_id}/notes/", {"kind": "call", "body": NOTE_BODY}, format="json"
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "server_error"
    names = {record.name for record in all_logs.records}
    assert {"apps.errors", "django.request"} <= names
    assert "RuntimeError" in rendered(all_logs.records)
    assert_no_personal_data(all_logs.records)
