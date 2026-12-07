"""Read-only model version list for the Director and superusers (feature 002, T013)."""

import pytest
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.ia.models import ModelVersion

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["director", "is_superuser"])
def manager_client(request, client):
    client.force_login(UserFactory(is_staff=True, **{request.param: True}))
    return client


def test_manager_sees_model_versions_read_only(manager_client, published_model):
    listing = manager_client.get(reverse("admin:ia_modelversion_changelist"))
    detail = manager_client.get(reverse("admin:ia_modelversion_change", args=[published_model.pk]))

    assert listing.status_code == 200
    assert b"20261130-2020" in listing.content
    assert b"0,754" in listing.content  # ROC AUC from the card, es-PE decimal comma
    assert detail.status_code == 200
    assert b'name="version"' not in detail.content  # no editable inputs
    assert manager_client.get(reverse("admin:ia_modelversion_add")).status_code == 403
    delete = reverse("admin:ia_modelversion_delete", args=[published_model.pk])
    assert manager_client.post(delete, {"post": "yes"}).status_code == 403
    assert ModelVersion.objects.filter(pk=published_model.pk).exists()


def test_personal_staff_cannot_see_model_versions(client, published_model):
    client.force_login(UserFactory(is_staff=True, personal=True))

    response = client.get(reverse("admin:ia_modelversion_changelist"))

    assert response.status_code == 403
