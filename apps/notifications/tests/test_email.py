import smtplib

import pytest
from django.core import mail
from django.test import override_settings

from apps.notifications.email import Outcome, send_email

CONTEXT = {"first_name": "<script>Ana</script>", "public_id": "PG-ABC234"}


@override_settings(EMAIL_ALLOWED_RECIPIENTS=[])
def test_email_has_plain_text_html_and_sender(settings):
    settings.DEFAULT_FROM_EMAIL = "Posgrado FISI <contacto@upg.pe>"
    settings.NOTIFICATIONS_REPLY_TO = "respuesta@upg.pe"
    outcome = send_email("confirmation", "ana@correo.pe", CONTEXT, ref="PG-ABC234")
    assert outcome == Outcome.SENT
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["ana@correo.pe"]
    assert message.from_email == settings.DEFAULT_FROM_EMAIL
    assert message.reply_to == [settings.NOTIFICATIONS_REPLY_TO]
    assert "<script>Ana</script>" in message.body
    assert "<script>Ana</script>" not in message.alternatives[0].content
    assert "&lt;script&gt;Ana&lt;/script&gt;" in message.alternatives[0].content


@pytest.mark.parametrize(
    "address", ["x@example.com", "x@demo.invalid", "x@a.test", "987654321@sin-correo.local"]
)
def test_reserved_domains_are_undeliverable(address):
    assert send_email("confirmation", address, CONTEXT, ref="PG-ABC234") == Outcome.UNDELIVERABLE
    assert not mail.outbox


@override_settings(EMAIL_ALLOWED_RECIPIENTS=["team@upg.pe", "@posgrado.demo"])
def test_allow_list_captures_unlisted_recipient(caplog):
    assert (
        send_email("confirmation", "random@correo.pe", CONTEXT, ref="PG-ABC234") == Outcome.CAPTURED
    )
    assert not mail.outbox
    assert "random@correo.pe" not in caplog.text
    assert "Recibimos" not in caplog.text
    assert send_email("confirmation", "TEAM@UPG.PE", CONTEXT, ref="PG-ABC234") == Outcome.SENT
    assert (
        send_email("confirmation", "personal@posgrado.demo", CONTEXT, ref="PG-ABC234")
        == Outcome.SENT
    )


@override_settings(EMAIL_ALLOWED_RECIPIENTS=[])
def test_transport_error_is_left_to_service(monkeypatch):
    def fail(*args, **kwargs):
        raise smtplib.SMTPException("private@example.com")

    monkeypatch.setattr("django.core.mail.backends.locmem.EmailBackend.send_messages", fail)
    with pytest.raises(smtplib.SMTPException):
        send_email("confirmation", "ana@correo.pe", CONTEXT, ref="PG-ABC234")


def test_zero_message_result_is_not_a_success(monkeypatch):
    monkeypatch.setattr("django.core.mail.backends.locmem.EmailBackend.send_messages", lambda *a: 0)
    with pytest.raises(smtplib.SMTPException, match="accepted no messages"):
        send_email("confirmation", "ana@correo.pe", CONTEXT, ref="PG-ABC234")
