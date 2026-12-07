"""`GET /api/v1/leads/` and `POST /api/v1/leads/{id}/stage/` (quickstart S3a–S3f)."""

from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.leads.domain import LossReason, Stage
from apps.leads.models import Lead
from apps.leads.tests.factories import (
    FollowUpNoteFactory,
    LeadFactory,
    ProspectFactory,
    StageTransitionFactory,
)
from tests.contract.openapi import assert_matches_schema

pytestmark = pytest.mark.django_db

LIST_URL = "/api/v1/leads/"
LEAD_FIELDS = {
    "id", "first_name", "last_name", "email", "phone", "program", "channel", "preferred_contact",
    "message", "promo_opt_in", "stage", "loss_reason", "created_at", "last_activity_at",
    "first_contacted_at", "first_response_hours", "follow_up_at", "possible_duplicate",
    "consent", "notes", "transitions",
}  # fmt: skip


def stage_url(lead):
    return f"/api/v1/leads/{lead.public_id}/stage/"


def make_lead(stage=Stage.NEW, **fields):
    loss = {"loss_reason": LossReason.COST} if stage == Stage.LOST else {}
    lead = LeadFactory(stage=stage, **loss, **fields)
    StageTransitionFactory(lead=lead, to_stage=stage)
    return lead


@pytest.fixture
def client(staff_client):
    return staff_client("personal")


def move(client, lead, stage, loss_reason=None):
    body = {"stage": stage}
    if loss_reason is not None:
        body["loss_reason"] = loss_reason
    response = client.post(stage_url(lead), body, format="json")
    assert_matches_schema(response)
    return response


def test_s3a_list_is_an_unpaginated_array_with_every_field(client, current_cycle):
    lead = make_lead(cycle=current_cycle)
    FollowUpNoteFactory(lead=lead)

    response = client.get(LIST_URL)

    assert_matches_schema(response)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    assert set(body[0]) == LEAD_FIELDS
    assert body[0]["id"] == lead.public_id
    assert set(body[0]["consent"]) == {"at", "version"}
    assert datetime.fromisoformat(body[0]["consent"]["at"]) == lead.prospect.consent_at
    assert body[0]["consent"]["version"] == "v1-2026-11"
    assert body[0]["phone"] == lead.prospect.phone_e164
    assert body[0]["program"] == lead.program.code
    assert body[0]["message"] == ""


def test_list_is_newest_first_and_only_the_current_cycle(client, current_cycle):
    old = make_lead(cycle=current_cycle)
    Lead.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=1))
    new = make_lead(cycle=current_cycle)
    make_lead(cycle=AdmissionCycleFactory(code="2026-II"))

    ids = [item["id"] for item in client.get(LIST_URL).json()]

    assert ids == [new.public_id, old.public_id]


def test_cycle_filter(client, current_cycle):
    make_lead(cycle=current_cycle)
    other = make_lead(cycle=AdmissionCycleFactory(code="2026-II"))

    response = client.get(LIST_URL, {"cycle": "2026-II"})

    assert_matches_schema(response)
    assert [item["id"] for item in response.json()] == [other.public_id]


def test_unknown_cycle_is_not_found(client):
    response = client.get(LIST_URL, {"cycle": "1999-I"})

    assert_matches_schema(response)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_por_definir_and_missing_email_are_null(client, current_cycle):
    make_lead(cycle=current_cycle, program=None, prospect=ProspectFactory(email_normalized=None))

    item = client.get(LIST_URL).json()[0]

    assert item["program"] is None
    assert item["email"] is None


def test_first_response_hours_is_rounded_to_one_decimal_or_null(client, current_cycle):
    made = timezone.now() - timedelta(days=1)
    answered = make_lead(cycle=current_cycle, first_contacted_at=made + timedelta(minutes=261))
    pending = make_lead(cycle=current_cycle)
    Lead.objects.filter(pk__in=[answered.pk, pending.pk]).update(created_at=made)
    Lead.objects.filter(pk=answered.pk).update(first_contacted_at=made + timedelta(minutes=261))

    items = {item["id"]: item for item in client.get(LIST_URL).json()}

    assert items[answered.public_id]["first_response_hours"] == 4.3
    assert items[pending.public_id]["first_response_hours"] is None


def test_notes_and_transitions_are_newest_first_and_labelled(client, current_cycle):
    lead = make_lead(cycle=current_cycle)
    FollowUpNoteFactory(lead=lead, body="primera", author_label="Ana")
    FollowUpNoteFactory(lead=lead, body="segunda", author_label="Luis")
    FollowUpNoteFactory(lead=lead, body="auto", is_system=True, author_label="Sistema")

    item = client.get(LIST_URL).json()[0]

    assert [note["body"] for note in item["notes"]] == ["auto", "segunda", "primera"]
    assert [note["author"] for note in item["notes"]] == ["Sistema", "Luis", "Ana"]
    assert {note["kind"] for note in item["notes"]} == {"note"}
    # An opaque ordinal, unique within the lead.
    assert sorted(note["id"] for note in item["notes"]) == [1, 2, 3]
    assert item["transitions"][0]["actor"] == "Formulario web"


def test_anonymized_prospects_show_anonimizado(client, current_cycle):
    prospect = ProspectFactory(anonymized_at=timezone.now())
    make_lead(cycle=current_cycle, prospect=prospect)

    item = client.get(LIST_URL).json()[0]

    assert item["first_name"] == item["last_name"] == "Anonimizado"
    assert item["email"] is None
    assert item["phone"] is None
    assert prospect.first_name not in str(item)


def test_responses_are_never_cached(client, current_cycle):
    lead = make_lead(cycle=current_cycle)

    assert client.get(LIST_URL)["Cache-Control"] == "no-store"
    assert move(client, lead, "contacted")["Cache-Control"] == "no-store"


def test_s3b_new_to_contacted(client):
    lead = make_lead()

    response = move(client, lead, "contacted", "")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == lead.public_id
    assert body["stage"] == "contacted"
    assert body["first_contacted_at"] is not None
    assert body["transitions"][0]["actor"] == client.user.display_name
    assert body["transitions"][0]["from_stage"] == "new"


def test_s3c_disallowed_move_is_a_conflict(client):
    lead = make_lead(Stage.CONTACTED)

    response = move(client, lead, "admitted")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "invalid_transition"
    assert error["message"] == "No se puede mover de «Contactado» a «Admitido»."
    lead.refresh_from_db()
    assert lead.stage == Stage.CONTACTED


def test_s3d_lost_needs_a_reason_then_clears_the_follow_up(client):
    lead = make_lead(follow_up_at=timezone.now() + timedelta(days=2))

    missing = move(client, lead, "lost")
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "validation_error"
    assert missing.json()["error"]["details"]["loss_reason"] == [
        "Indica el motivo de no conversión"
    ]

    done = move(client, lead, "lost", "cost")
    assert done.status_code == 200
    assert done.json()["follow_up_at"] is None
    assert done.json()["loss_reason"] == "cost"


def test_invalid_stage_or_reason_is_a_validation_error(client):
    lead = make_lead()

    assert move(client, lead, "inventada").status_code == 400
    assert move(client, lead, "lost", "aburrimiento").status_code == 400


def test_s3e_reopen_clears_the_loss_reason(client):
    lead = make_lead(Stage.LOST)

    response = move(client, lead, "follow_up", "")

    assert response.status_code == 200
    assert response.json()["loss_reason"] is None


def test_s3f_full_walk_then_conflict(client):
    lead = make_lead()
    for stage in ("contacted", "follow_up", "enrolled", "exam", "interview", "admitted"):
        assert move(client, lead, stage).status_code == 200

    final = move(client, lead, "follow_up")
    assert final.status_code == 409
    body = client.get(LIST_URL).json()[0]
    assert [t["to_stage"] for t in body["transitions"]][::-1] == [
        "new", "contacted", "follow_up", "enrolled", "exam", "interview", "admitted",
    ]  # fmt: skip


def test_unknown_lead_is_not_found(client):
    response = client.post("/api/v1/leads/PG-222222/stage/", {"stage": "contacted"}, format="json")

    assert_matches_schema(response)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_malformed_lead_code_is_not_found(client):
    response = client.post("/api/v1/leads/xyz/stage/", {"stage": "contacted"}, format="json")

    assert response.status_code == 404


def test_without_a_token_both_endpoints_are_401(api_client):
    lead = make_lead()

    for response in (
        api_client.get(LIST_URL),
        api_client.post(stage_url(lead), {"stage": "contacted"}, format="json"),
    ):
        assert_matches_schema(response)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "not_authenticated"


def test_a_director_works_the_same(staff_client, current_cycle):
    lead = make_lead(cycle=current_cycle)
    director = staff_client("director")

    assert director.get(LIST_URL).status_code == 200
    assert move(director, lead, "contacted").status_code == 200
