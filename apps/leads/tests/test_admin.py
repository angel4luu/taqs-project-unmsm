"""The read-only lead admin, and who may enter `/gestion/` (R18, FR-024)."""

import pytest
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.leads.tests.factories import FollowUpNoteFactory, LeadFactory, StageTransitionFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def lead():
    lead = LeadFactory()
    FollowUpNoteFactory(lead=lead)
    StageTransitionFactory(lead=lead)
    return lead


@pytest.fixture
def superuser_client(client):
    client.force_login(UserFactory(is_superuser=True, is_staff=True))
    return client


def test_superuser_can_open_the_changelist_and_the_change_view(superuser_client, lead):
    changelist = superuser_client.get(reverse("admin:leads_lead_changelist"))
    change = superuser_client.get(reverse("admin:leads_lead_change", args=[lead.pk]))

    assert changelist.status_code == 200
    assert lead.public_id in changelist.content.decode()
    assert change.status_code == 200


def test_the_inlines_are_read_only(superuser_client, lead):
    response = superuser_client.get(reverse("admin:leads_lead_change", args=[lead.pk]))

    assert response.context["inline_admin_formsets"]
    for inline in response.context["inline_admin_formsets"]:
        assert not inline.formset.can_delete
        assert not inline.has_add_permission
        assert not inline.has_change_permission
    # The note body can hold personal data, but staff may read it in the support view.
    assert 'name="notes-0-body"' not in response.content.decode()


def test_nothing_can_be_added_changed_or_deleted(superuser_client, lead):
    add = superuser_client.get(reverse("admin:leads_lead_add"))
    delete = superuser_client.post(
        reverse("admin:leads_lead_delete", args=[lead.pk]), {"post": "yes"}
    )
    save = superuser_client.post(
        reverse("admin:leads_lead_change", args=[lead.pk]), {"stage": "admitted"}
    )
    changelist = superuser_client.get(reverse("admin:leads_lead_changelist"))

    assert add.status_code == 403
    assert delete.status_code == 403
    assert save.status_code == 403
    assert "delete_selected" not in changelist.content.decode()
    assert not changelist.context["cl"].model_admin.get_actions(changelist.wsgi_request)
    lead.refresh_from_db()
    assert lead.stage == "new"


def test_personal_users_cannot_log_in_to_the_admin(client):
    client.force_login(UserFactory(personal=True, is_staff=False))

    response = client.get(reverse("admin:index"))

    assert response.status_code == 302
    assert "/gestion/login/" in response["Location"]


def test_director_can_log_in_and_manage_the_catalog_but_not_users_or_leads(client, lead):
    client.force_login(UserFactory(director=True, is_staff=True))

    assert client.get(reverse("admin:index")).status_code == 200
    assert client.get(reverse("admin:catalog_program_changelist")).status_code == 200
    assert client.get(reverse("admin:catalog_admissioncycle_changelist")).status_code == 200
    assert client.get(reverse("admin:accounts_user_changelist")).status_code == 403
    assert client.get(reverse("admin:leads_lead_changelist")).status_code == 403
    assert client.get(reverse("admin:leads_lead_change", args=[lead.pk])).status_code == 403
