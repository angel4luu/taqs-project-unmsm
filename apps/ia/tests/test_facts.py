"""`AdmissionFact` rules (T016): constraints, Director-only approval, public filtering."""

import datetime

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.ia.models import AdmissionFact, Topic
from apps.ia.selectors import public_knowledge
from apps.ia.services import approve_admission_fact, revoke_admission_fact, save_admission_fact

pytestmark = pytest.mark.django_db

OFFICIAL = "https://posgrado.unmsm.edu.pe/index.php/admision/requisitos"


def new_fact(**fields):
    values = {
        "topic": Topic.REQUIREMENTS,
        "title": "Requisitos de maestría",
        "body": "Constancia SUNEDU del grado de Bachiller y documento de identidad.",
        "source_url": OFFICIAL,
        "source_title": "Requisitos para postular a un posgrado",
        "source_checked_at": datetime.date(2026, 11, 30),
    }
    values.update(fields)
    return AdmissionFact(**values)


def fact_titles():
    return {fact.title for fact in public_knowledge().facts}


def test_topics_are_the_documented_set():
    assert set(Topic.values) == {
        "requirements",
        "modality",
        "schedule",
        "cost_policy",
        "admission_steps",
        "other",
    }


def test_director_group_manages_facts_and_only_views_usage_and_models():
    from django.contrib.auth.models import Group

    def codenames(group):
        perms = Group.objects.get(name=group).permissions.filter(content_type__app_label="ia")
        return set(perms.values_list("codename", flat=True))

    assert codenames("Director") == {
        *(f"{action}_admissionfact" for action in ("add", "change", "view", "approve")),
        "view_assistantusage",
        "view_modelversion",
    }
    assert codenames("Personal UPG") == set()


def test_new_facts_start_unapproved_and_active(director):
    fact = save_admission_fact(new_fact(), actor=director)

    assert fact.pk is not None
    assert fact.approved_at is None and fact.approved_by is None
    assert fact.active is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "x" * 121),
        ("body", "x" * 2001),
        ("source_title", "x" * 201),
        ("source_url", ""),
        ("cycle_code", "x" * 11),
    ],
)
def test_field_limits_are_enforced(director, field, value):
    with pytest.raises(ValidationError) as caught:
        save_admission_fact(new_fact(**{field: value}), actor=director)

    assert field in caught.value.message_dict


@pytest.mark.parametrize(
    "url",
    [
        "http://posgrado.unmsm.edu.pe/admision",  # not HTTPS
        "https://example.com/unmsm.edu.pe",
        "https://unmsm.edu.pe.example.com/",
        "https://fakeunmsm.edu.pe/",
    ],
)
def test_source_must_be_an_official_unmsm_page(director, url):
    with pytest.raises(ValidationError) as caught:
        save_admission_fact(new_fact(source_url=url), actor=director)

    assert "source_url" in caught.value.message_dict


@pytest.mark.parametrize(
    "url", ["https://unmsm.edu.pe/", "https://posgrado.unmsm.edu.pe/index.php/admision/guia"]
)
def test_official_sources_are_accepted(director, url):
    assert save_admission_fact(new_fact(source_url=url), actor=director).pk


@pytest.mark.parametrize(
    "fields",
    [
        {"cycle_code": "2027-I"},
        {"cycle_code": "2027-I", "registration_opens": datetime.date(2026, 5, 1)},
        {"registration_closes": datetime.date(2026, 8, 31)},
    ],
)
def test_cycle_fields_go_together(director, fields):
    with pytest.raises(ValidationError):
        save_admission_fact(new_fact(topic=Topic.SCHEDULE, **fields), actor=director)


def test_cycle_fields_belong_to_schedule_facts_only(director):
    fields = {
        "cycle_code": "2027-I",
        "registration_opens": datetime.date(2026, 5, 1),
        "registration_closes": datetime.date(2026, 8, 31),
    }
    with pytest.raises(ValidationError):
        save_admission_fact(new_fact(topic=Topic.REQUIREMENTS, **fields), actor=director)

    assert save_admission_fact(new_fact(topic=Topic.SCHEDULE, **fields), actor=director).pk


def test_database_refuses_an_approved_fact_with_an_empty_body(director, admission_fact):
    fact = admission_fact()

    with pytest.raises(IntegrityError), transaction.atomic():
        AdmissionFact.objects.filter(pk=fact.pk).update(body="")


def test_approval_needs_a_non_empty_body(director):
    fact = save_admission_fact(new_fact(body=""), actor=director)

    with pytest.raises(ValidationError):
        approve_admission_fact(fact, actor=director)


@pytest.mark.parametrize("actor", ["director", "superuser"])
def test_director_or_superuser_approves(actor, director):
    user = director if actor == "director" else UserFactory(is_superuser=True)
    fact = save_admission_fact(new_fact(), actor=user)

    approve_admission_fact(fact, actor=user)

    fact.refresh_from_db()
    assert fact.approved_at is not None
    assert fact.approved_by == user


@pytest.mark.parametrize("role", ["personal", "none"])
def test_other_users_cannot_edit_or_approve(role, director):
    user = UserFactory(personal=True) if role == "personal" else UserFactory()
    fact = save_admission_fact(new_fact(), actor=director)

    with pytest.raises(PermissionDenied):
        save_admission_fact(new_fact(title="Otro"), actor=user)
    with pytest.raises(PermissionDenied):
        approve_admission_fact(fact, actor=user)
    with pytest.raises(PermissionDenied):
        revoke_admission_fact(fact, actor=user)


def test_only_active_approved_facts_are_public(admission_fact):
    admission_fact(title="Aprobado")
    admission_fact(title="Pendiente", approved=False)
    admission_fact(title="Inactivo", active=False)

    assert fact_titles() == {"Aprobado"}


def test_edits_and_revocations_apply_on_the_next_read(director, admission_fact):
    fact = admission_fact(title="Antes")
    assert fact_titles() == {"Antes"}

    fact.title = "Después"
    save_admission_fact(fact, actor=director)
    assert fact_titles() == {"Después"}

    revoke_admission_fact(fact, actor=director)
    assert fact_titles() == set()


def test_an_edit_by_an_approver_restamps_the_approval(director, admission_fact):
    other = UserFactory(director=True)
    fact = admission_fact()

    fact.body = "Texto revisado."
    save_admission_fact(fact, actor=other)

    fact.refresh_from_db()
    assert fact.approved_by == other


# Back-office (T022)


@pytest.fixture(params=["director", "is_superuser"])
def manager_client(request, client):
    client.force_login(UserFactory(is_staff=True, **{request.param: True}))
    return client


def admin_form(**fields):
    data = {
        "topic": "requirements",
        "title": "Requisitos de doctorado",
        "body": "Proyecto de investigación y constancia de idioma.",
        "source_url": OFFICIAL,
        "source_title": "Requisitos para postular a un posgrado",
        "source_checked_at": "2026-11-30",
        "cycle_code": "",
        "registration_opens": "",
        "registration_closes": "",
        "active": "on",
    }
    data.update(fields)
    return data


def test_manager_creates_a_fact_through_the_admin(manager_client):
    response = manager_client.post(reverse("admin:ia_admissionfact_add"), admin_form())

    assert response.status_code == 302
    fact = AdmissionFact.objects.get(title="Requisitos de doctorado")
    assert fact.approved_at is None
    assert fact.cycle_code is None


def test_admin_shows_the_service_validation_errors(manager_client):
    response = manager_client.post(
        reverse("admin:ia_admissionfact_add"), admin_form(source_url="https://example.com/")
    )

    assert response.status_code == 200
    assert not AdmissionFact.objects.exists()


def test_manager_approves_with_the_admin_action(manager_client, director):
    fact = save_admission_fact(new_fact(), actor=director)

    manager_client.post(
        reverse("admin:ia_admissionfact_changelist"),
        {"action": "approve", "_selected_action": [str(fact.pk)]},
    )

    fact.refresh_from_db()
    assert fact.approved_at is not None


def test_personal_staff_has_no_admin_access(client, director):
    client.force_login(UserFactory(is_staff=True, personal=True))

    assert client.get(reverse("admin:ia_admissionfact_changelist")).status_code == 403


def test_approval_fields_are_read_only_in_the_admin(manager_client, director):
    fact = save_admission_fact(new_fact(), actor=director)

    manager_client.post(
        reverse("admin:ia_admissionfact_change", args=[fact.pk]),
        admin_form(approved_at="2026-01-01 00:00:00", title="Editado"),
    )

    fact.refresh_from_db()
    assert fact.title == "Editado"
    assert fact.approved_at is None
