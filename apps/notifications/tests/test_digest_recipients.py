import pytest
from django.contrib.auth.models import Group

from apps.accounts.services import DIRECTOR_GROUP
from apps.accounts.tests.factories import UserFactory
from apps.leads.tests.factories import LeadFactory
from apps.notifications.selectors import digest_recipients

pytestmark = pytest.mark.django_db


def staff_user(n, **kwargs):
    # The factory's default `@example.test` address is undeliverable on purpose.
    return UserFactory(personal=True, email=f"mesa{n}@upg.pe", **kwargs)


def test_assigned_and_unassigned_distribution():
    staff_a = staff_user(1)
    staff_b = staff_user(2)
    assigned = LeadFactory(assigned_to=staff_a)
    unassigned = LeadFactory()
    result = digest_recipients([assigned, unassigned])
    assert result[staff_a] == [assigned, unassigned]
    assert result[staff_b] == [unassigned]


def test_director_never_receives_even_with_dual_group():
    staff = staff_user(1)
    director = staff_user(2)
    director.groups.add(Group.objects.get(name=DIRECTOR_GROUP))
    row = LeadFactory(assigned_to=director)
    result = digest_recipients([row])
    assert director not in result
    assert result[staff] == [row]


def test_inactive_or_missing_email_assignee_is_unassigned():
    staff = staff_user(1)
    inactive = staff_user(2, is_active=False)
    row = LeadFactory(assigned_to=inactive)
    assert digest_recipients([row])[staff] == [row]


def test_no_eligible_staff_gives_no_recipient():
    assert digest_recipients([LeadFactory()]) == {}


def test_staff_with_undeliverable_address_is_not_a_recipient():
    staff = UserFactory(personal=True, email="mesa@upg.pe")
    unreachable = UserFactory(personal=True, email="helper@example.com")
    row = LeadFactory(assigned_to=unreachable)
    result = digest_recipients([row, LeadFactory()])
    assert unreachable not in result
    assert row in result[staff]
