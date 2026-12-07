"""Application predictions for the current cycle (feature 002, Story 1, research R1 and R5).

Computed on request from current lead data and the active model's stored parameters, following
the frontend's `modelo.ts` `predecir` and `pronosticar` line by line, so that demo mode and API
mode agree (FR-007). This module reads `leads`; the assistant modules never import it (R10).
"""

import datetime
import math

from django.contrib.postgres.aggregates import ArrayAgg
from django.db.models import BooleanField, ExpressionWrapper, F, Q
from django.utils import timezone

from apps.catalog.models import AdmissionCycle
from apps.core.exceptions import ModelUnavailable
from apps.ia.features import (
    FEATURES,
    WINDOW_DAYS,
    LeadFacts,
    factor_text,
    is_absent_category,
    js_round,
    vector,
)
from apps.ia.selectors import active_model
from apps.leads.domain import CONTACT_NOTE_KINDS, Stage
from apps.leads.models import Lead
from apps.leads.selectors import APPLIED_STAGES

FACTOR_THRESHOLD = 0.08
MAX_FACTORS = 4
HIGH, MEDIUM = 0.4, 0.2
LEVELS = ("alta", "media", "baja")


def prediction_facts(cycle: AdmissionCycle) -> list[LeadFacts]:
    """One `LeadFacts` per lead of the cycle, in one query. No personal data leaves the query."""
    window = datetime.timedelta(days=WINDOW_DAYS)
    contacts = Q(
        notes__kind__in=CONTACT_NOTE_KINDS,
        notes__created_at__gte=F("created_at"),
        notes__created_at__lte=F("created_at") + window,
    )
    rows = (
        Lead.objects.filter(cycle=cycle)
        .annotate(
            # Whether the message has any non-blank character; the text itself is never read.
            has_message=ExpressionWrapper(Q(message__regex=r"\S"), output_field=BooleanField()),
            contact_times=ArrayAgg(
                "notes__created_at", filter=contacts, order_by="notes__created_at", default=[]
            ),
        )
        .values(
            "public_id",
            "stage",
            "channel",
            "program__code",
            "preferred_contact",
            "has_message",
            "prospect__promo_opt_in",
            "created_at",
            "first_contacted_at",
            "contact_times",
        )
        .order_by("created_at", "public_id")
    )
    return [
        LeadFacts(
            public_id=row["public_id"],
            stage=row["stage"],
            channel=row["channel"],
            program_code=row["program__code"],
            preferred_contact=row["preferred_contact"],
            has_message=row["has_message"],
            promo_opt_in=row["prospect__promo_opt_in"],
            created_at=row["created_at"],
            first_contacted_at=row["first_contacted_at"],
            contact_times=tuple(row["contact_times"]),
        )
        for row in rows
    ]


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


def predict(facts: LeadFacts, card: dict, now: datetime.datetime) -> dict:
    """The `Prediccion` for one lead (data-model §3.1), as `modelo.ts` `predecir` computes it."""
    if facts.stage in APPLIED_STAGES:
        return {"probabilidad": 1, "nivel": "postuló", "factores": []}
    if facts.stage == Stage.LOST:
        return {"probabilidad": 0, "nivel": "cerrado", "factores": []}

    params = card["parametros"]
    values = vector(facts, now)
    contributions = [
        coef * (val - mean) / std
        for val, mean, std, coef in zip(
            values, params["media"], params["desviacion"], params["coeficientes"], strict=True
        )
    ]
    probability = _sigmoid(params["intercepto"] + sum(contributions))

    days = (now - facts.created_at).total_seconds() / 86400
    provisional = days < card["ventana_dias"]
    if provisional:
        w = max(days, 0) / card["ventana_dias"]
        probability = w * probability + (1 - w) * card["datos"]["entrenamiento"]["tasa_postulacion"]

    labels = {row["variable"]: row["etiqueta"] for row in card["importancia"]}
    ranked = sorted(zip(FEATURES, values, contributions, strict=True), key=lambda r: -abs(r[2]))
    factors = [
        {
            "factor": factor_text(name, val, labels),
            "efecto": "sube" if contribution > 0 else "baja",
            "peso": js_round(contribution, 2),
        }
        for name, val, contribution in ranked
        if abs(contribution) >= FACTOR_THRESHOLD and not is_absent_category(name, val)
    ][:MAX_FACTORS]

    if probability >= HIGH:
        level = "alta"
    elif probability >= MEDIUM:
        level = "media"
    else:
        level = "baja"
    return {
        "probabilidad": js_round(probability, 3),
        "nivel": level,
        "provisional": provisional,
        "factores": factors,
    }


def forecast(stages: dict[str, str], predictions: dict[str, dict]) -> dict:
    """The cycle forecast (data-model §3.3), as `modelo.ts` `pronosticar` computes it."""
    applied, expected, open_count = 0, 0.0, 0
    by_level = dict.fromkeys(LEVELS, 0)
    for public_id, stage in stages.items():
        prediction = predictions.get(public_id)
        if stage in APPLIED_STAGES:
            applied += 1
        elif stage not in (Stage.ADMITTED, Stage.LOST) and prediction:
            expected += prediction["probabilidad"]
            open_count += 1
            if prediction["nivel"] in by_level:
                by_level[prediction["nivel"]] += 1
    total = len(stages)
    projected = applied + expected
    return {
        "interesados": total,
        "postulantes_actuales": applied,
        "abiertos": open_count,
        "postulantes_esperados_de_abiertos": js_round(expected, 1),
        "postulantes_proyectados": int(js_round(projected)),
        "conversion_proyectada": js_round(projected / total * 100, 1) if total else 0,
        "abiertos_por_nivel": by_level,
    }


def current_predictions(now: datetime.datetime | None = None) -> dict:
    """`{pronostico, leads}` for the current cycle. Raises `ModelUnavailable` with no model."""
    model = active_model()
    if model is None:
        raise ModelUnavailable()
    now = now or timezone.now()
    cycle = AdmissionCycle.objects.filter(is_current=True).first()
    facts = prediction_facts(cycle) if cycle else []
    predictions = {f.public_id: predict(f, model.card, now) for f in facts}
    stages = {f.public_id: f.stage for f in facts}
    return {"pronostico": forecast(stages, predictions), "leads": predictions}
