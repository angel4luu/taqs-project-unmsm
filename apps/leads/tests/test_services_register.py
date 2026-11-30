"""`register_lead`: consent, creation history and deduplication (R5, R6, R11)."""

import re
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.catalog.models import Program
from apps.leads import services
from apps.leads.domain import ConsentSource, CreatedVia, LossReason, NoteKind, Stage
from apps.leads.models import FollowUpNote, Lead, Prospect, StageTransition
from apps.leads.services import register_lead
from apps.leads.tests.factories import LeadFactory, ProspectFactory

pytestmark = pytest.mark.django_db

PUBLIC_ID = re.compile(r"^PG-[2-9A-HJKMNP-Z]{6}$")
REREGISTERED_WEB = "Se volvió a registrar vía formulario web"
REREGISTERED_STAFF = "Se volvió a registrar vía registro manual"
EMAIL = "maria@example.test"
PHONE = "+51987654321"


def registration(**overrides):
    data = {
        "first_name": "María",
        "last_name": "Quispe",
        "email": " Maria@Example.test ",
        "phone": "987 654 321",
        "program": "mia",
        "channel": "instagram",
        "preferred_contact": "whatsapp",
        "message": "Hola",
        "consent": True,
        "promo_opt_in": False,
    }
    data.update(overrides)
    return data


def register(source=ConsentSource.WEB_FORM, actor=None, **overrides):
    return register_lead(registration(**overrides), source=source, actor=actor)


def program(code):
    return Program.objects.get(code=code)


def long_ago():
    return timezone.now() - timedelta(days=3)


def system_notes(lead):
    return list(lead.notes.filter(is_system=True).values_list("body", flat=True))


def test_new_registration_creates_prospect_and_new_lead(current_cycle):
    before = timezone.now()

    result = register(utm_source="meta", utm_medium="cpc", utm_campaign="2027")

    assert result.created is True
    lead = Lead.objects.get()
    assert result.lead == lead
    assert PUBLIC_ID.match(lead.public_id)
    assert lead.stage == Stage.NEW
    assert lead.loss_reason is None
    assert lead.cycle == current_cycle
    assert lead.program == program("mia")
    assert lead.channel == "instagram"
    assert lead.preferred_contact == "whatsapp"
    assert lead.message == "Hola"
    assert (lead.utm_source, lead.utm_medium, lead.utm_campaign) == ("meta", "cpc", "2027")
    assert lead.created_via == CreatedVia.WEB_FORM
    assert lead.created_by is None
    assert lead.possible_duplicate is False
    assert lead.first_contacted_at is None
    assert lead.last_activity_at >= before

    prospect = Prospect.objects.get()
    assert lead.prospect == prospect
    assert (prospect.first_name, prospect.last_name) == ("María", "Quispe")
    assert prospect.email_normalized == EMAIL
    assert prospect.phone_e164 == PHONE
    assert before <= prospect.consent_at <= timezone.now()
    assert prospect.consent_text_version == "v1-2026-11"
    assert prospect.consent_source == ConsentSource.WEB_FORM
    assert prospect.promo_opt_in is False
    assert FollowUpNote.objects.count() == 0


def test_creation_is_recorded_in_the_stage_history():
    lead = register().lead

    transition = StageTransition.objects.get()
    assert transition.lead == lead
    assert transition.from_stage is None
    assert transition.to_stage == Stage.NEW
    assert transition.actor is None
    assert transition.actor_label == "Formulario web"


def test_the_server_ignores_consent_metadata_sent_by_the_client():
    register(consent_at="2000-01-01T00:00:00Z", consent_text_version="v0")

    prospect = Prospect.objects.get()
    assert prospect.consent_at.year != 2000
    assert prospect.consent_text_version == "v1-2026-11"


def test_registration_without_consent_stores_nothing():
    with pytest.raises(ValidationError) as error:
        register(consent=False)

    assert "consent" in error.value.message_dict
    assert Prospect.objects.count() == 0


def test_registration_without_any_contact_is_rejected():
    with pytest.raises(ValidationError):
        register(email="", phone="12345")

    assert Prospect.objects.count() == 0


def test_staff_registration_records_the_actor():
    user = UserFactory(personal=True, display_name="Mesa de admisión")

    lead = register(source=ConsentSource.STAFF, actor=user, channel="whatsapp").lead

    assert lead.created_via == CreatedVia.STAFF
    assert lead.created_by == user
    assert lead.prospect.consent_source == ConsentSource.STAFF
    transition = lead.transitions.get()
    assert transition.actor == user
    assert transition.actor_label == "Mesa de admisión"


def test_orientation_means_no_program():
    lead = register(program="orientacion").lead

    assert lead.program is None


@pytest.mark.parametrize("code", ["unknown", ""])
def test_unknown_program_is_rejected(code):
    with pytest.raises(ValidationError) as error:
        register(program=code)

    assert error.value.message_dict["program"] == ["Elige un programa o la opción de orientación"]
    assert Prospect.objects.count() == 0


def test_inactive_program_is_rejected():
    Program.objects.filter(code="mia").update(active=False)

    with pytest.raises(ValidationError) as error:
        register()

    assert "program" in error.value.message_dict
    assert Lead.objects.count() == 0


@pytest.mark.parametrize(
    "second",
    [
        {"phone": "", "preferred_contact": "email"},  # email only
        {"email": ""},  # phone only
        {},  # both
        {"phone": "912345678"},  # same email, other phone
        {"email": "otra@example.test"},  # same phone, other email
    ],
    ids=["email-only", "phone-only", "both", "email-match", "phone-match"],
)
def test_same_person_does_not_get_a_second_open_lead(second):
    first = register()

    again = register(**second)

    assert again.created is False
    assert again.lead == first.lead
    assert Prospect.objects.count() == 1
    assert Lead.objects.count() == 1
    assert StageTransition.objects.count() == 1


@pytest.mark.parametrize(
    ("source", "body"),
    [(ConsentSource.WEB_FORM, REREGISTERED_WEB), (ConsentSource.STAFF, REREGISTERED_STAFF)],
)
def test_reregistration_adds_a_system_note_and_refreshes_activity(source, body):
    lead = register().lead
    Lead.objects.filter(pk=lead.pk).update(last_activity_at=long_ago())
    before = timezone.now()
    actor = UserFactory(personal=True) if source == ConsentSource.STAFF else None

    again = register(source=source, actor=actor)

    assert again.lead.public_id == lead.public_id
    note = FollowUpNote.objects.get()
    assert note.lead == lead
    assert note.body == body
    assert note.kind == NoteKind.NOTE
    assert note.is_system is True
    assert note.author is None
    assert note.author_label == "Sistema"
    lead.refresh_from_db()
    assert lead.last_activity_at >= before
    assert lead.stage == Stage.NEW
    assert lead.first_contacted_at is None


def test_reregistration_never_overwrites_prospect_or_lead_data():
    first = register()
    consent_at = first.lead.prospect.consent_at

    register(
        first_name="Otro",
        last_name="Nombre",
        phone="912345678",
        message="Otro mensaje",
        channel="tiktok",
    )

    prospect = Prospect.objects.get()
    assert (prospect.first_name, prospect.last_name) == ("María", "Quispe")
    assert prospect.email_normalized == EMAIL
    assert prospect.phone_e164 == PHONE
    assert prospect.consent_at == consent_at
    lead = Lead.objects.get()
    assert (lead.message, lead.channel) == ("Hola", "instagram")


@pytest.mark.parametrize(
    ("existing", "field", "expected"),
    [
        ({"email_normalized": None, "phone_e164": PHONE}, "email_normalized", EMAIL),
        ({"email_normalized": EMAIL, "phone_e164": None}, "phone_e164", PHONE),
    ],
    ids=["missing-email", "missing-phone"],
)
def test_empty_prospect_fields_are_filled_in(existing, field, expected):
    prospect = ProspectFactory(**existing)

    lead = register().lead

    assert lead.prospect == prospect
    prospect.refresh_from_db()
    assert getattr(prospect, field) == expected


def test_split_match_reuses_the_email_prospect_and_flags_the_lead():
    by_email = ProspectFactory(email_normalized=EMAIL, phone_e164=None)
    by_phone = ProspectFactory(email_normalized="otra@example.test", phone_e164=PHONE)

    result = register()

    assert result.created is True
    assert result.lead.prospect == by_email
    assert result.lead.possible_duplicate is True
    by_email.refresh_from_db()
    by_phone.refresh_from_db()
    # The phone belongs to someone else, so it is not copied over.
    assert by_email.phone_e164 is None
    assert by_phone.phone_e164 == PHONE
    assert Prospect.objects.count() == 2


def test_split_match_flags_an_existing_open_lead():
    by_email = ProspectFactory(email_normalized=EMAIL, phone_e164=None)
    ProspectFactory(email_normalized="otra@example.test", phone_e164=PHONE)
    lead = LeadFactory(prospect=by_email, program=program("mia"))

    result = register()

    assert result.created is False
    assert result.lead == lead
    lead.refresh_from_db()
    assert lead.possible_duplicate is True


def test_another_program_gets_its_own_lead():
    register()

    result = register(program="orientacion")

    assert result.created is True
    assert Prospect.objects.count() == 1
    assert Lead.objects.count() == 2


def test_reregistration_for_orientation_reuses_the_open_lead():
    first = register(program="orientacion")

    again = register(program="orientacion")

    assert again.created is False
    assert again.lead == first.lead


@pytest.mark.parametrize(
    "closed",
    [{"stage": Stage.LOST, "loss_reason": LossReason.COST}, {"stage": Stage.ADMITTED}],
    ids=["lost", "admitted"],
)
def test_a_closed_lead_allows_a_new_one_for_the_same_program(closed):
    first = register().lead
    Lead.objects.filter(pk=first.pk).update(**closed)

    result = register()

    assert result.created is True
    assert result.lead != first
    assert Prospect.objects.count() == 1
    assert Lead.objects.count() == 2


@pytest.mark.parametrize(("stored", "sent", "word"), [(False, True, "sí"), (True, False, "no")])
def test_opt_in_change_is_noted_but_consent_is_not_overwritten(stored, sent, word):
    first = register(promo_opt_in=stored)
    consent = Prospect.objects.values(
        "consent_at", "consent_text_version", "consent_source", "promo_opt_in"
    ).get()
    staff = UserFactory(personal=True)

    register(source=ConsentSource.STAFF, actor=staff, promo_opt_in=sent)

    assert (
        Prospect.objects.values(
            "consent_at", "consent_text_version", "consent_source", "promo_opt_in"
        ).get()
        == consent
    )
    assert sorted(system_notes(first.lead)) == sorted(
        [
            REREGISTERED_STAFF,
            f"En un nuevo registro se indicó «acepta promociones: {word}». "
            "El valor guardado no se modificó.",
        ]
    )


def test_opt_in_change_is_noted_on_a_new_lead_of_a_known_prospect():
    register(promo_opt_in=False)

    result = register(program="orientacion", promo_opt_in=True)

    notes = system_notes(result.lead)
    assert len(notes) == 1
    assert "acepta promociones: sí" in notes[0]


def _miss_once(monkeypatch, name):
    """Makes a lookup find nothing the first time, as if a concurrent insert had not landed."""
    real = getattr(services, name)
    calls = []

    def lookup(*args, **kwargs):
        calls.append(args)
        return None if len(calls) == 1 else real(*args, **kwargs)

    monkeypatch.setattr(services, name, lookup)
    return calls


def test_lead_race_is_retried_and_returns_the_concurrent_lead(monkeypatch):
    concurrent = register().lead
    calls = _miss_once(monkeypatch, "find_open_lead")

    result = register()

    assert len(calls) == 2
    assert result.created is False
    assert result.lead == concurrent
    assert Lead.objects.count() == 1
    assert system_notes(concurrent) == [REREGISTERED_WEB]


def test_prospect_race_is_retried(monkeypatch):
    concurrent = register().lead
    calls = _miss_once(monkeypatch, "find_prospect_by_email")
    monkeypatch.setattr(services, "find_prospect_by_phone", lambda phone: None)

    result = register(phone="")

    assert len(calls) == 2
    assert result.created is False
    assert result.lead == concurrent
    assert Prospect.objects.count() == 1


def test_a_race_is_retried_only_once(monkeypatch):
    register()
    monkeypatch.setattr(services, "find_open_lead", lambda *args, **kwargs: None)

    with pytest.raises(IntegrityError):
        register()

    assert Lead.objects.count() == 1


def test_public_id_collision_is_retried(monkeypatch):
    LeadFactory(public_id="PG-222222")
    ids = iter(["PG-222222", "PG-222222", "PG-333333"])
    monkeypatch.setattr(services, "generate_public_id", lambda: next(ids))

    lead = register().lead

    assert lead.public_id == "PG-333333"


def test_public_id_collisions_give_up_after_five_retries(monkeypatch):
    LeadFactory(public_id="PG-222222")
    calls = []

    def colliding_id():
        calls.append(1)
        return "PG-222222"

    monkeypatch.setattr(services, "generate_public_id", colliding_id)

    with pytest.raises(IntegrityError):
        register()

    assert len(calls) == 6
    # Only the factory's rows: the new prospect was rolled back with the failed lead.
    assert (Prospect.objects.count(), Lead.objects.count()) == (1, 1)
