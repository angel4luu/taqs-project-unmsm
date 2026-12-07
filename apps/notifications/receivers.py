"""Bridge lead registration to confirmation delivery after commit."""

import logging

from django.db import transaction

from apps.leads.domain import ConsentSource
from apps.notifications.services import send_confirmation

logger = logging.getLogger("apps.notifications")


def on_lead_registered(sender, lead, created, source, **kwargs):
    if source != ConsentSource.WEB_FORM:
        return

    def deliver():
        try:
            send_confirmation(lead.pk, source, None)
        except Exception as error:
            logger.warning(
                "confirmation failed",
                extra={"lead": lead.public_id, "error": type(error).__name__},
            )

    transaction.on_commit(deliver)
