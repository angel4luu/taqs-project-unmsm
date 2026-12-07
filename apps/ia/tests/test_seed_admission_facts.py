"""`seed_admission_facts` (T028): official, sourced, unapproved facts; idempotent."""

import re
from io import StringIO

import pytest
from django.core.management import call_command

from apps.ia.models import AdmissionFact, Topic
from apps.ia.selectors import public_knowledge
from apps.ia.services import validate_admission_fact

pytestmark = pytest.mark.django_db


def seed():
    out = StringIO()
    call_command("seed_admission_facts", stdout=out)
    return out.getvalue()


def test_seeds_one_sourced_fact_per_published_topic():
    seed()

    facts = list(AdmissionFact.objects.all())
    topics = {fact.topic for fact in facts}
    assert {Topic.REQUIREMENTS, Topic.MODALITY, Topic.COST_POLICY, Topic.ADMISSION_STEPS} <= topics
    for fact in facts:
        validate_admission_fact(fact)  # official HTTPS UNMSM source, limits respected
        assert fact.source_title and fact.source_checked_at


def test_seeded_facts_are_unapproved_and_not_public():
    seed()

    assert not AdmissionFact.objects.filter(approved_at__isnull=False).exists()
    assert public_knowledge().facts == ()


def test_no_schedule_fact_or_fee_is_seeded():
    """The official calendar for the catalog cycle is not published, and fees are not verified."""
    seed()

    assert not AdmissionFact.objects.filter(topic=Topic.SCHEDULE).exists()
    for body in AdmissionFact.objects.values_list("body", flat=True):
        assert not re.search(r"S/\s*\d|\d+\s*soles|US\$|\$\s*\d", body)


def test_seeding_twice_changes_nothing_and_keeps_edits():
    seed()
    count = AdmissionFact.objects.count()
    fact = AdmissionFact.objects.first()
    AdmissionFact.objects.filter(pk=fact.pk).update(body="Editado por la Dirección.")

    output = seed()

    assert AdmissionFact.objects.count() == count
    fact.refresh_from_db()
    assert fact.body == "Editado por la Dirección."
    assert "0" in output
