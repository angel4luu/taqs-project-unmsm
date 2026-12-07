"""`POST /api/v1/leads/{id}/notes/` and `PATCH /api/v1/leads/{id}/` (quickstart S4)."""

from datetime import UTC, datetime, timedelta

import pytest
from django.utils import timezone

from apps.leads.domain import Stage
from apps.leads.tests.factories import FollowUpNoteFactory, LeadFactory, StageTransitionFactory
from tests.contract.openapi import assert_matches_schema

pytestmark = pytest.mark.django_db


def lead_url(lead):
    return f"/api/v1/leads/{lead.public_id}/"


def notes_url(lead):
    return f"/api/v1/leads/{lead.public_id}/notes/"


def make_lead(stage=Stage.NEW, **fields):
    lead = LeadFactory(stage=stage, **fields)
    StageTransitionFactory(lead=lead, to_stage=stage)
    return lead


@pytest.fixture
def client(staff_client):
    return staff_client("personal")


def post_note(client, lead, body):
    response = client.post(notes_url(lead), body, format="json")
    assert_matches_schema(response)
    return response


def patch(client, lead, body):
    response = client.patch(lead_url(lead), body, format="json")
    assert_matches_schema(response)
    return response


# Notes


def test_s4_a_note_returns_201_with_the_note_first(client):
    lead = make_lead(last_activity_at=timezone.now() - timedelta(days=2))
    FollowUpNoteFactory(lead=lead, body="anterior")

    response = post_note(client, lead, {"kind": "call", "body": "Se envió el brochure."})

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == lead.public_id
    first = body["notes"][0]
    assert (first["kind"], first["body"]) == ("call", "Se envió el brochure.")
    assert first["author"] == client.user.display_name
    assert first["id"] == 2
    assert [note["body"] for note in body["notes"]] == ["Se envió el brochure.", "anterior"]
    assert datetime.fromisoformat(body["last_activity_at"]) > lead.last_activity_at
    assert body["first_contacted_at"] is not None
    assert body["first_response_hours"] is not None
    assert response["Cache-Control"] == "no-store"


def test_s4_an_internal_note_on_a_new_lead_leaves_first_contact_empty(client):
    lead = make_lead()

    response = post_note(client, lead, {"kind": "note", "body": "Llamar el lunes."})

    assert response.status_code == 201
    assert response.json()["first_contacted_at"] is None
    assert response.json()["first_response_hours"] is None


@pytest.mark.parametrize("text", ["", "   "])
def test_s4_an_empty_body_is_a_validation_error(client, text):
    lead = make_lead()

    response = post_note(client, lead, {"kind": "call", "body": text})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "body" in error["details"]
    assert lead.notes.count() == 0


def test_a_body_over_the_limit_is_a_validation_error(client):
    lead = make_lead()

    response = post_note(client, lead, {"kind": "note", "body": "x" * 2001})

    assert response.status_code == 400
    assert "body" in response.json()["error"]["details"]
    assert lead.notes.count() == 0


@pytest.mark.parametrize("body", [{"kind": "sms", "body": "Hola."}, {"body": "Hola."}])
def test_an_unknown_or_missing_kind_is_a_validation_error(client, body):
    lead = make_lead()

    response = post_note(client, lead, body)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert "kind" in response.json()["error"]["details"]


def test_a_note_on_an_unknown_lead_is_not_found(client):
    response = client.post(
        "/api/v1/leads/PG-222222/notes/", {"kind": "call", "body": "Hola."}, format="json"
    )

    assert_matches_schema(response)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


# Follow-up date


def test_s4_patch_sets_the_follow_up_date(client):
    lead = make_lead()

    response = patch(client, lead, {"follow_up_at": "2027-01-20T14:00:00Z"})

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == lead.public_id
    assert datetime.fromisoformat(body["follow_up_at"]) == datetime(2027, 1, 20, 14, tzinfo=UTC)
    lead.refresh_from_db()
    assert lead.follow_up_at == datetime(2027, 1, 20, 14, tzinfo=UTC)
    assert response["Cache-Control"] == "no-store"


def test_patch_with_null_clears_the_date(client):
    lead = make_lead(follow_up_at=timezone.now() + timedelta(days=3))

    response = patch(client, lead, {"follow_up_at": None})

    assert response.status_code == 200
    assert response.json()["follow_up_at"] is None
    lead.refresh_from_db()
    assert lead.follow_up_at is None


@pytest.mark.parametrize("value", ["mañana", "2027-13-45T99:00:00Z", 12])
def test_an_invalid_datetime_is_a_validation_error(client, value):
    lead = make_lead()

    response = patch(client, lead, {"follow_up_at": value})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert "follow_up_at" in response.json()["error"]["details"]


def test_a_missing_follow_up_at_is_a_validation_error(client):
    lead = make_lead()

    response = patch(client, lead, {})

    assert response.status_code == 400
    assert "follow_up_at" in response.json()["error"]["details"]


def test_other_patch_fields_are_ignored(client):
    lead = make_lead()

    response = patch(
        client,
        lead,
        {
            "follow_up_at": "2027-01-20T14:00:00Z",
            "stage": "admitted",
            "first_name": "Otro",
            "loss_reason": "cost",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["stage"], body["loss_reason"]) == ("new", None)
    assert body["first_name"] == lead.prospect.first_name
    lead.refresh_from_db()
    assert lead.stage == Stage.NEW
    assert lead.transitions.count() == 1


def test_patch_on_an_unknown_lead_is_not_found(client):
    response = client.patch("/api/v1/leads/PG-222222/", {"follow_up_at": None}, format="json")

    assert_matches_schema(response)
    assert response.status_code == 404


# History cannot be edited or deleted (FR-028)


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_the_notes_collection_only_accepts_post(client, method):
    lead = make_lead()

    response = getattr(client, method)(notes_url(lead))

    assert response.status_code == 405


@pytest.mark.parametrize("method", ["put", "delete"])
def test_a_lead_cannot_be_replaced_or_deleted(client, method):
    lead = make_lead()

    response = getattr(client, method)(lead_url(lead), {}, format="json")

    assert response.status_code == 405
    lead.refresh_from_db()


@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
@pytest.mark.parametrize("suffix", ["notes/1/", "transitions/", "transitions/1/"])
def test_no_note_or_transition_resource_exists(client, method, suffix):
    lead = make_lead()
    FollowUpNoteFactory(lead=lead)

    response = getattr(client, method)(f"{lead_url(lead)}{suffix}", {}, format="json")

    assert response.status_code == 404
    assert lead.notes.count() == 1
    assert lead.transitions.count() == 1


def test_stage_changes_only_accept_post(client):
    lead = make_lead()

    for method in ("get", "put", "patch", "delete"):
        response = getattr(client, method)(f"{lead_url(lead)}stage/", {}, format="json")
        assert response.status_code == 405
    assert lead.transitions.count() == 1


# Authentication


def test_without_a_token_both_endpoints_are_401(api_client):
    lead = make_lead()

    for response in (
        api_client.post(notes_url(lead), {"kind": "call", "body": "Hola."}, format="json"),
        api_client.patch(lead_url(lead), {"follow_up_at": None}, format="json"),
    ):
        assert_matches_schema(response)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "not_authenticated"
    assert lead.notes.count() == 0


def test_a_director_works_the_same(staff_client):
    lead = make_lead()
    director = staff_client("director")

    assert post_note(director, lead, {"kind": "whatsapp", "body": "Hola."}).status_code == 201
    assert patch(director, lead, {"follow_up_at": None}).status_code == 200
