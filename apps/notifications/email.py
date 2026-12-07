"""Configurable outbound email adapter; never log recipient or rendered content."""

import logging
from enum import StrEnum
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger("apps.notifications")


class Outcome(StrEnum):
    SENT = "sent"
    CAPTURED = "captured"
    UNDELIVERABLE = "undeliverable"
    # Returned by services, never by `send_email`: nothing to do (already handled, locked by
    # another sender, or not eligible). Not a failure.
    SKIPPED = "skipped"


def is_deliverable(address: str | None) -> bool:
    if not address or "@" not in address:
        return False
    domain = address.rsplit("@", 1)[1].casefold().strip()
    if not domain or domain == settings.PLACEHOLDER_EMAIL_DOMAIN.casefold():
        return False
    for rule in settings.NOTIFICATIONS_UNDELIVERABLE_DOMAINS:
        rule = rule.casefold().strip()
        if rule.startswith("."):
            if domain.endswith(rule):
                return False
        elif domain == rule:
            return False
    return True


def is_allowed(address: str) -> bool:
    rules = settings.EMAIL_ALLOWED_RECIPIENTS
    if not rules:
        return True
    address = address.casefold().strip()
    domain = address.rsplit("@", 1)[-1]
    for rule in rules:
        rule = rule.casefold().strip()
        if not rule:
            continue
        if rule.startswith("@"):
            allowed_domain = rule[1:]
            if domain == allowed_domain or domain.endswith("." + allowed_domain):
                return True
        elif address == rule:
            return True
    return False


def send_email(template: str, to: str, context: dict, *, ref: str) -> Outcome:
    if not is_deliverable(to):
        return Outcome.UNDELIVERABLE
    if not is_allowed(to):
        logger.info("email captured", extra={"template": template, "ref": ref})
        return Outcome.CAPTURED

    base = f"notifications/{template}"
    subject = " ".join(render_to_string(f"{base}/subject.txt", context).splitlines()).strip()
    text_body = render_to_string(f"{base}/body.txt", context)
    html_body = render_to_string(f"{base}/body.html", context)
    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to],
        reply_to=[settings.NOTIFICATIONS_REPLY_TO],
    )
    message.attach_alternative(html_body, "text/html")
    if message.send() != 1:
        raise SMTPException("email backend accepted no messages")
    return Outcome.SENT
