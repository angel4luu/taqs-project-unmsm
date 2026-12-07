"""Privacy (T042, FR-010, FR-011): no visitor text kept, no lead or staff data touched."""

import logging

import pytest
from django.apps import apps
from django.db import connection, models
from django.test.utils import CaptureQueriesContext

pytestmark = pytest.mark.django_db

CHAT = "/api/v1/ia/chat/"
VISITOR_TEXT = "Pregunta-unica-del-visitante-7Q2"
IP = "198.51.100.23"


def ask(client, content=VISITOR_TEXT + " ¿requisitos?"):
    return client.post(
        CHAT,
        {"messages": [{"role": "user", "content": content}]},
        content_type="application/json",
        headers={"X-Forwarded-For": IP},
    )


@pytest.mark.parametrize("mode", ["faq", "llm", "provider-error", "invalid"])
def test_logs_hold_no_visitor_text_answer_ip_or_key(client, settings, caplog, mode, request):
    settings.GEMINI_API_KEY = "secret-key-must-not-be-logged"
    if mode != "faq":
        fake = request.getfixturevalue("fake_provider")
        fake.answer = "La maestría de posgrado tiene requisitos publicados. Respuesta-unica-9Z."
        if mode == "provider-error":
            from apps.ia.providers import ProviderError

            fake.error = ProviderError(VISITOR_TEXT)
    content = VISITOR_TEXT * 40 if mode == "invalid" else VISITOR_TEXT + " ¿requisitos?"

    with caplog.at_level(logging.DEBUG):
        response = ask(client, content)

    text = caplog.text + " ".join(str(r.__dict__) for r in caplog.records)
    for secret in (VISITOR_TEXT, "Respuesta-unica-9Z", IP, "secret-key-must-not-be-logged"):
        assert secret not in text
    assert "Requisitos" not in text  # no answer text either
    if mode != "invalid":
        assert response.status_code == 200


def text_columns():
    for model in apps.get_models():
        for field in model._meta.concrete_fields:
            if isinstance(field, models.CharField | models.TextField):
                yield model, field.name


def test_no_table_stores_visitor_text_or_ip(client, fake_provider):
    ask(client)

    for model, name in text_columns():
        assert not model.objects.filter(**{f"{name}__contains": VISITOR_TEXT}).exists(), name
        assert not model.objects.filter(**{f"{name}__contains": IP}).exists(), name
    with connection.cursor() as cursor:
        cursor.execute("SELECT cache_key, value FROM cache_table")
        rows = cursor.fetchall()
    assert not any(VISITOR_TEXT in key or IP in key or VISITOR_TEXT in value for key, value in rows)


@pytest.mark.parametrize("mode", ["faq", "llm"])
def test_chat_path_never_queries_lead_prospect_or_staff_tables(client, mode, request):
    if mode == "llm":
        request.getfixturevalue("fake_provider")

    with CaptureQueriesContext(connection) as queries:
        assert ask(client).status_code == 200

    sql = " ".join(q["sql"] for q in queries).lower()
    for table in ("leads_", "intake_", "accounts_user", "auth_user", "auth_group"):
        assert table not in sql


# Feature 002 reads leads from these modules only (research R10). Every other `apps/ia` module,
# including the whole assistant, must stay free of lead, intake and account imports.
LEAD_READERS = {"predictions.py", "training.py", "train_model.py"}


def test_ia_code_imports_no_lead_or_account_module():
    from pathlib import Path

    root = Path(apps.get_app_config("ia").path)
    for path in root.rglob("*.py"):
        if "tests" in path.parts or "migrations" in path.parts or path.name in LEAD_READERS:
            continue
        source = path.read_text()
        assert "apps.leads" not in source, path
        assert "apps.intake" not in source, path
        assert "apps.accounts" not in source, path


def test_chat_modules_do_not_import_the_lead_readers():
    """The chat view and the services it calls never load 002's lead-reading modules."""
    from pathlib import Path

    root = Path(apps.get_app_config("ia").path)
    for name in ("api/views.py", "services.py", "selectors.py", "faq.py", "providers.py"):
        source = (root / name).read_text()
        assert "apps.ia.predictions" not in source, name
        assert "apps.ia.training" not in source, name
