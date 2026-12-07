"""Retry confirmations and send the Lima-day staff digest from one cron entry."""

import logging

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.notifications.services import retry_confirmations, send_digests

logger = logging.getLogger("apps.notifications")


def _count(value, singular, plural):
    return f"{value} {singular if value == 1 else plural}"


class Command(BaseCommand):
    help = "Reintenta confirmaciones y envía el resumen diario cuando corresponde."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Mostrar conteos sin enviar")
        parser.add_argument("--digest-now", action="store_true", help="Forzar el resumen de hoy")

    def handle(self, *args, **options):
        now = timezone.now()
        dry_run = options["dry_run"]
        prefix = "(simulación) " if dry_run else ""
        failed_parts = []

        try:
            confirmations = retry_confirmations(now, dry_run=dry_run)
            self.stdout.write(
                f"{prefix}Confirmaciones: "
                f"{_count(confirmations.pending, 'pendiente', 'pendientes')} · "
                f"{_count(confirmations.sent, 'enviada', 'enviadas')} · "
                f"{_count(confirmations.captured, 'retenida', 'retenidas')} "
                f"(lista permitida) · {confirmations.undeliverable} sin correo válido · "
                f"{_count(confirmations.failed, 'fallida', 'fallidas')}"
            )
            if confirmations.failed:
                failed_parts.append(f"confirmaciones: {confirmations.failed}")
        except Exception as error:
            logger.error("confirmation job failed", extra={"error": type(error).__name__})
            self.stdout.write(f"{prefix}Confirmaciones: falló la tarea")
            failed_parts.append("confirmaciones: 1")

        try:
            digest = send_digests(now, force=options["digest_now"], dry_run=dry_run)
            if not digest.due:
                self.stdout.write(
                    f"{prefix}Resumen diario: no corresponde ahora "
                    "(lunes a sábado desde las 08:00, hora de Lima)"
                )
            else:
                self.stdout.write(
                    f"{prefix}Resumen diario: "
                    f"{_count(digest.recipients, 'destinatario', 'destinatarios')} · "
                    f"{_count(digest.sent, 'enviado', 'enviados')} · "
                    f"{digest.already_sent} ya enviado hoy · "
                    f"{_count(digest.captured, 'retenido', 'retenidos')} · "
                    f"{_count(digest.failed, 'fallido', 'fallidos')}"
                )
            if digest.failed:
                failed_parts.append(f"resumen diario: {digest.failed}")
        except Exception as error:
            logger.error("digest job failed", extra={"error": type(error).__name__})
            self.stdout.write(f"{prefix}Resumen diario: falló la tarea")
            failed_parts.append("resumen diario: 1")

        if failed_parts:
            raise CommandError("Fallaron tareas: " + "; ".join(failed_parts))
