"""Redaction before any provider call (T039, FR-009, SC-006)."""

import pytest

from apps.ia.providers import ProviderMessage
from apps.ia.redaction import DNI, EMAIL, PHONE, redact, redact_messages

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mi correo es ana.perez+posgrado@example.com.pe", f"Mi correo es {EMAIL}"),
        ("Escríbeme a ANA_P@Gmail.COM por favor", f"Escríbeme a {EMAIL} por favor"),
        ("Llámame al 987654321", f"Llámame al {PHONE}"),
        ("mi cel: 987 654 321", f"mi cel: {PHONE}"),
        ("whatsapp 987-654-321", f"whatsapp {PHONE}"),
        ("+51 987 654 321 es mi número", f"{PHONE} es mi número"),
        ("51987654321", PHONE),
        ("fijo (01) 456-7890", f"fijo {PHONE}"),
        ("fijo 01 4567890", f"fijo {PHONE}"),
        ("Mi DNI es 45678912", f"Mi DNI es {DNI}"),
        ("dni:45678912.", f"dni:{DNI}."),
    ],
)
def test_identifiers_are_replaced(text, expected):
    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "¿Qué requisitos hay para la maestría en IA?",
        "El proceso 2027-I abre el 2 de noviembre de 2026",
        "Son 8 pasos y 5 maestrías",
        "Tengo 30 años y 1234 dudas",  # short numbers are not identifiers
    ],
)
def test_harmless_text_is_unchanged(text):
    assert redact(text) == text


def test_every_message_is_redacted_in_order():
    messages = [
        ProviderMessage("user", "Soy ana@example.com"),
        ProviderMessage("assistant", "Gracias. No compartas tu DNI 45678912."),
        ProviderMessage("user", "Mi celular es 987654321"),
    ]

    redacted = redact_messages(messages)

    assert [(m.role, m.content) for m in redacted] == [
        ("user", f"Soy {EMAIL}"),
        ("assistant", f"Gracias. No compartas tu DNI {DNI}."),
        ("user", f"Mi celular es {PHONE}"),
    ]


def test_the_provider_sees_placeholders_only(client, fake_provider):
    client.post(
        "/api/v1/ia/chat/",
        {
            "messages": [
                {"role": "user", "content": "Hola, soy ana@example.com, DNI 45678912"},
                {"role": "assistant", "content": "Respuesta con 987654321 por error."},
                {"role": "user", "content": "¿Requisitos? Llámame al +51 987 654 321"},
            ]
        },
        content_type="application/json",
    )

    [call] = fake_provider.calls
    sent = " ".join(m.content for m in call["messages"]) + call["system"]
    for value in ("ana@example.com", "45678912", "987654321", "987 654 321"):
        assert value not in sent
    assert EMAIL in sent and DNI in sent and PHONE in sent
