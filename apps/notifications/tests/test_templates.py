from django.core import mail

from apps.notifications.email import send_email


def test_confirmation_template_content(settings):
    settings.EMAIL_ALLOWED_RECIPIENTS = []
    context = {
        "first_name": "<b>Ana</b>",
        "public_id": "PG-ABC234",
        "program_name": "Maestría en IA",
        "brochure_url": "https://upg.pe/brochure.pdf",
        "contact_label": "correo",
        "contact": {
            "email": "upg@unmsm.pe",
            "whatsapp": "+51 999 999 999",
            "hours": "lunes a viernes",
        },
        "privacy_url": "https://upg.pe/privacidad/",
    }
    send_email("confirmation", "ana@correo.pe", context, ref="PG-ABC234")
    message = mail.outbox[0]
    assert message.subject == "Recibimos tu solicitud · Posgrado FISI (PG-ABC234)"
    for value in [
        "PG-ABC234",
        "Maestría en IA",
        "https://upg.pe/brochure.pdf",
        "correo",
        "upg@unmsm.pe",
        "https://upg.pe/privacidad/",
    ]:
        assert value in message.body
        assert value in message.alternatives[0].content
    assert "<b>Ana</b>" in message.body
    assert "<b>Ana</b>" not in message.alternatives[0].content


def test_orientation_has_no_brochure(settings):
    settings.EMAIL_ALLOWED_RECIPIENTS = []
    send_email(
        "confirmation",
        "ana@correo.pe",
        {"first_name": "Ana", "public_id": "PG-ABC234", "program_name": None, "brochure_url": None},
        ref="PG-ABC234",
    )
    assert "un asesor te ayudará" in mail.outbox[0].body
    assert "Brochure:" not in mail.outbox[0].body


def test_digest_template_has_sections_and_escapes_names(settings):
    settings.EMAIL_ALLOWED_RECIPIENTS = []
    context = {
        "date_label": "lunes 7 de diciembre",
        "total": 1,
        "display_name": "Personal UPG",
        "n_unattended": 1,
        "n_follow_up": 0,
        "n_inactive": 0,
        "sections": [
            {
                "title": "Sin atender",
                "rows": [
                    {
                        "name": "<b>Ana</b> Prueba",
                        "program": "MIA",
                        "stage": "Nuevo",
                        "waiting": "registrado hace 3 días",
                        "url": "https://upg.pe/portal/interesado/?id=PG-ABC234",
                    }
                ],
            }
        ],
        "portal_url": "https://upg.pe/portal/",
    }
    send_email("digest", "personal@posgrado.demo", context, ref="user:1")
    message = mail.outbox[0]
    assert "lunes 7 de diciembre" in message.subject
    assert "Sin atender: 1" in message.body
    assert "PG-ABC234" in message.body
    assert "<b>Ana</b>" in message.body
    assert "<b>Ana</b>" not in message.alternatives[0].content
