"""Back-office catalog access (FR-024, R18)."""

import pytest
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.catalog.models import AdmissionCycle, Program
from apps.catalog.selectors import get_current_cycle

from .factories import AdmissionCycleFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["director", "is_superuser"])
def manager_client(request, client):
    client.force_login(UserFactory(is_staff=True, **{request.param: True}))
    return client


@pytest.mark.parametrize("model", ["program", "admissioncycle"])
def test_manager_can_list_and_open_the_add_form(manager_client, model):
    assert manager_client.get(reverse(f"admin:catalog_{model}_changelist")).status_code == 200
    assert manager_client.get(reverse(f"admin:catalog_{model}_add")).status_code == 200


def test_manager_can_edit_a_program(manager_client):
    program = Program.objects.get(code="mia")

    response = manager_client.post(
        reverse("admin:catalog_program_change", args=[program.pk]),
        {
            "code": "mia",
            "name": program.name,
            "short_name": "IA",
            "degree": program.degree,
            "area": program.area,
            "description": program.description,
            "brochure_url": "",
            "active": "on",
        },
    )

    assert response.status_code == 302
    program.refresh_from_db()
    assert program.short_name == "IA"


def run_make_current(client, *cycles):
    return client.post(
        reverse("admin:catalog_admissioncycle_changelist"),
        {"action": "make_current", "_selected_action": [str(c.pk) for c in cycles]},
        follow=True,
    )


def test_make_current_action_changes_the_current_cycle(manager_client):
    cycle = AdmissionCycleFactory()

    response = run_make_current(manager_client, cycle)

    assert response.status_code == 200
    assert "Marcar como proceso actual" in response.content.decode()
    assert get_current_cycle() == cycle
    assert AdmissionCycle.objects.filter(is_current=True).count() == 1


def test_make_current_action_requires_exactly_one_cycle(manager_client):
    current = get_current_cycle()

    run_make_current(manager_client, AdmissionCycleFactory(), AdmissionCycleFactory())

    assert get_current_cycle() == current


def test_current_flag_cannot_be_edited_in_the_form(manager_client):
    cycle = AdmissionCycleFactory()

    response = manager_client.get(reverse("admin:catalog_admissioncycle_change", args=[cycle.pk]))

    assert "is_current" not in response.context["adminform"].form.fields


def test_catalog_entries_cannot_be_deleted(manager_client):
    program = Program.objects.get(code="mia")

    response = manager_client.post(
        reverse("admin:catalog_program_delete", args=[program.pk]), {"post": "yes"}
    )

    assert response.status_code == 403
    changelist = manager_client.get(reverse("admin:catalog_program_changelist"))
    assert "delete_selected" not in changelist.content.decode()


def test_personal_user_with_staff_flag_cannot_manage_the_catalog(client):
    client.force_login(UserFactory(personal=True, is_staff=True))

    assert client.get(reverse("admin:catalog_program_changelist")).status_code == 403
