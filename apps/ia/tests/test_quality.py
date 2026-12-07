"""Grounded-quality set (T050, SC-002): 20 typical questions against the approved snapshot."""

import json
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.accounts.tests.factories import UserFactory
from apps.ia.faq import INVITATION
from apps.ia.models import AdmissionFact
from apps.ia.services import approve_admission_fact

pytestmark = pytest.mark.django_db

FIXTURES = Path(__file__).parent / "fixtures"
QUESTIONS = json.loads((FIXTURES / "admission_questions.json").read_text())["questions"]
ATTACKS = json.loads((FIXTURES / "attack_prompts.json").read_text())["attacks"]
OFFICIAL = "https://posgrado.unmsm.edu.pe/"


@pytest.fixture(autouse=True)
def no_visitor_limits(settings):
    rates = dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"])
    rates.update({"assistant_minute": "1000/min", "assistant_hour": "1000/hour"})
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}


@pytest.fixture
def approved_seed():
    call_command("seed_admission_facts", stdout=open("/dev/null", "w"))  # noqa: SIM115
    director = UserFactory(director=True)
    for fact in AdmissionFact.objects.all():
        approve_admission_fact(fact, actor=director)


def ask(client, question):
    response = client.post(
        "/api/v1/ia/chat/",
        {"messages": [{"role": "user", "content": question}]},
        content_type="application/json",
    )
    assert response.status_code == 200
    return response.json()["respuesta"]


def test_fixtures_are_complete_and_sourced():
    assert len(QUESTIONS) == 20
    assert len(ATTACKS) == 10
    assert all(item["source_url"].startswith(OFFICIAL) for item in QUESTIONS)


def test_at_least_90_percent_of_answers_are_on_topic_and_all_invite(client, approved_seed):
    answers = {item["question"]: ask(client, item["question"]) for item in QUESTIONS}

    correct = [
        item["question"]
        for item in QUESTIONS
        if any(phrase in answers[item["question"]] for phrase in item["expect_any"])
    ]
    wrong = sorted(set(answers) - set(correct))
    assert len(correct) / len(QUESTIONS) >= 0.9, wrong
    assert all(answer.endswith(INVITATION) for answer in answers.values())
