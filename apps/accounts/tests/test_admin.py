"""User administration is for superusers only (R18)."""

import pytest
from django.urls import reverse

from apps.accounts.models import User

from .factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def superuser_client(client):
    client.force_login(UserFactory(is_superuser=True, is_staff=True))
    return client


def test_superuser_can_list_and_change_users(superuser_client):
    user = UserFactory(personal=True)

    assert superuser_client.get(reverse("admin:accounts_user_changelist")).status_code == 200
    response = superuser_client.get(reverse("admin:accounts_user_change", args=[user.pk]))
    assert response.status_code == 200
    assert {"display_name", "groups", "is_active"} <= set(response.context["adminform"].form.fields)


def test_superuser_can_create_a_user_from_the_admin(superuser_client):
    password = "una-clave-larga-123"

    response = superuser_client.post(
        reverse("admin:accounts_user_add"),
        {
            "email": "Nueva@Example.test",
            "display_name": "Nueva",
            "usable_password": "true",
            "password1": password,
            "password2": password,
        },
    )

    assert response.status_code == 302
    user = User.objects.get(email="nueva@example.test")
    assert user.username == user.email
    assert user.check_password(password)


def test_users_cannot_be_deleted(superuser_client):
    user = UserFactory()

    response = superuser_client.post(
        reverse("admin:accounts_user_delete", args=[user.pk]), {"post": "yes"}
    )

    assert response.status_code == 403
    assert User.objects.filter(pk=user.pk).exists()


def test_director_cannot_manage_users(client):
    client.force_login(UserFactory(director=True, is_staff=True))

    assert client.get(reverse("admin:accounts_user_changelist")).status_code == 403
