"""Phase 1 smoke test: settings load, migrations apply and users can be stored in PostgreSQL."""

import uuid

import pytest
from django.contrib.auth import get_user_model
from django.db import connection


@pytest.mark.django_db
def test_user_and_superuser_are_stored_in_postgresql():
    User = get_user_model()

    user = User.objects.create_user(
        email=" Staff@Example.test ", password="not-a-real-password", display_name="Staff"
    )
    admin = User.objects.create_superuser(
        email="admin@example.test", password="not-a-real-password", display_name="Admin"
    )
    user.full_clean()

    assert connection.vendor == "postgresql"
    assert isinstance(user.pk, uuid.UUID)
    assert user.email == user.username == "staff@example.test"
    assert user.created_at and user.updated_at
    assert User.objects.get_by_natural_key("STAFF@example.test") == user
    assert admin.is_staff and admin.is_superuser
