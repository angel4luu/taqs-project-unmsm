"""Roles and email identity."""

import pytest
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.accounts.services import role_for

from .factories import UserFactory

pytestmark = pytest.mark.django_db


def test_superuser_is_director():
    assert role_for(UserFactory(is_superuser=True)) == "director"


def test_director_group_member_is_director():
    assert role_for(UserFactory(director=True)) == "director"


def test_personal_group_member_is_personal():
    assert role_for(UserFactory(personal=True)) == "personal"


def test_member_of_both_groups_is_director():
    assert role_for(UserFactory(director=True, personal=True)) == "director"


def test_user_without_role_group_has_no_role():
    user = UserFactory()
    user.groups.add(Group.objects.create(name="Otro"))

    assert role_for(user) is None


def test_email_is_stored_lowercase():
    user = User.objects.create_user(email=" Ana@Example.TEST ", display_name="Ana")
    user.refresh_from_db()

    assert user.email == "ana@example.test"


def test_email_is_unique_case_insensitively():
    UserFactory(email="ana@example.test")

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(email="ANA@example.test", display_name="Otra Ana")


def test_database_rejects_an_uppercase_email():
    user = UserFactory(email="ana@example.test")

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=user.pk).update(email="ANA@example.test")
