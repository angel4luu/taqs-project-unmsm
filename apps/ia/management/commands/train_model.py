"""Trains a prediction model and publishes it if it beats the baseline (feature 002, Story 3).

`--dry-run` prints the card summary and publishes nothing. A run whose logistic regression
does not beat the baseline's ROC AUC by 0.05 on the test cycle fails and leaves the active model
as it was. The output holds aggregates only: no names, emails or lead codes.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.ia import training
from apps.ia.models import ModelVersion
from apps.ia.services import publish_model

GATE_FAILED = (
    "La regresión logística (ROC AUC {model:.3f}) no supera a la línea base ({baseline:.3f}) "
    "por {margin}; no se publica."
)
VERSION_TAKEN = "Ya existe la versión {version}. Espera un minuto y vuelve a entrenar."


class Command(BaseCommand):
    help = (
        "Train the application model on the closed cycles and publish it if it beats the baseline."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report only; do not publish.")
        parser.add_argument("--seed", type=int, default=0)

    def handle(self, *args, dry_run, seed, **options):
        try:
            result = training.train(seed=seed)
        except training.TrainingError as error:
            raise CommandError(str(error)) from error
        card = result.card
        self._summary(card)
        if dry_run:
            self.stdout.write("Simulación: no se publicó ninguna versión.")
            return
        if not result.passes_gate:
            raise CommandError(
                GATE_FAILED.format(
                    model=result.model_auc,
                    baseline=result.baseline_auc,
                    margin=training.GATE_MARGIN,
                )
            )
        if ModelVersion.objects.filter(version=card["version"]).exists():
            raise CommandError(VERSION_TAKEN.format(version=card["version"]))
        model = publish_model(card)
        self.stdout.write(self.style.SUCCESS(f"Publicada y activa: versión {model.version}"))

    def _summary(self, card):
        data = card["datos"]
        for name, key in (("Entrenamiento", "entrenamiento"), ("Prueba", "prueba")):
            part = data[key]
            self.stdout.write(
                f"{name}: {', '.join(part['procesos'])} "
                f"(n={part['n']}, tasa de postulación {part['tasa_postulacion']:.3f})"
            )
        self.stdout.write(f"Origen de los datos: {data['origen']}")
        aucs = " · ".join(f"{row['modelo']}: {row['roc_auc']:.3f}" for row in card["comparacion"])
        self.stdout.write(f"ROC AUC en prueba — {aucs}")
        self.stdout.write(f"Umbral de decisión: {card['umbral']:.2f}")
