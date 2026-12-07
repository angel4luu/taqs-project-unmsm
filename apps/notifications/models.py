from django.conf import settings
from django.db import models


class DigestDelivery(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="digest_deliveries",
        verbose_name="destinatario",
    )
    day = models.DateField("día")
    sent_at = models.DateTimeField("enviado el", null=True, blank=True)
    created_at = models.DateTimeField("creado el", auto_now_add=True)

    class Meta:
        verbose_name = "entrega del resumen diario"
        verbose_name_plural = "entregas del resumen diario"
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "day"], name="one_digest_per_recipient_per_day"
            )
        ]

    def __str__(self):
        return f"{self.recipient_id} · {self.day}"
