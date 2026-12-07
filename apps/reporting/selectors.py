"""Per-cycle indicator queries (feature 002, research R8). Reads `leads` and `catalog` only.

Indicator definitions follow `domain-model.md` §8: applicants and admitted are the leads that
reached those stages, corrections excluded (`leads.selectors.with_reached`).
"""

import datetime
import math

from django.contrib.postgres.aggregates import BoolAnd
from django.db.models import (
    Aggregate,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    FloatField,
    Q,
)
from django.db.models.functions import Extract
from django.utils import timezone

from apps.catalog.models import AdmissionCycle
from apps.leads.domain import CreatedVia
from apps.leads.models import Lead
from apps.leads.selectors import with_reached


class Median(Aggregate):
    """PostgreSQL `percentile_cont(0.5)`; NULLs are ignored."""

    function = "percentile_cont"
    template = "%(function)s(0.5) WITHIN GROUP (ORDER BY %(expressions)s)"
    output_field = FloatField()


def round_half_up(x: float, digits: int = 0) -> float:
    """Halves round up, as in the frontend (`Math.round`), not to even."""
    scale = 10**digits
    return math.floor(x * scale + 0.5) / scale


def cycle_history() -> list[dict]:
    """One row per admission cycle with at least one lead, oldest first (data-model §3.4)."""
    response = ExpressionWrapper(F("first_contacted_at") - F("created_at"), DurationField())
    rows = (
        with_reached(Lead.objects.all())
        .values("cycle__code", "cycle__is_current", "cycle__registration_opens")
        .annotate(
            interesados=Count("pk"),
            postulantes=Count("pk", filter=Q(applied=True)),
            admitidos=Count("pk", filter=Q(admitted=True)),
            median_seconds=Median(Extract(response, "epoch")),
            sintetico=BoolAnd(Q(created_via=CreatedVia.SYNTHETIC)),
        )
        .order_by("cycle__registration_opens", "cycle__code")
    )
    return [
        {
            "proceso": row["cycle__code"],
            "vigente": row["cycle__is_current"],
            "interesados": row["interesados"],
            "postulantes": row["postulantes"],
            "admitidos": row["admitidos"],
            "conversion": round_half_up(row["postulantes"] / row["interesados"] * 100, 1),
            "mediana_horas_primera_respuesta": (
                None
                if row["median_seconds"] is None
                else round_half_up(row["median_seconds"] / 3600, 1)
            ),
            "sintetico": row["sintetico"],
        }
        for row in rows
    ]


def _calendar_fraction(cycle: AdmissionCycle, day: datetime.date) -> float:
    span = (cycle.registration_closes - cycle.registration_opens).days
    if span <= 0:
        return 1.0
    return min(max((day - cycle.registration_opens).days / span, 0.0), 1.0)


def _share_by(cycle: AdmissionCycle, fraction: float, created: list[datetime.datetime]) -> float:
    """Share of the cycle's leads created by `fraction` of its own registration calendar."""
    opens = datetime.datetime.combine(
        cycle.registration_opens, datetime.time.min, tzinfo=timezone.get_current_timezone()
    )
    span = cycle.registration_closes - cycle.registration_opens
    cutoff = opens + span * fraction
    return sum(1 for when in created if when <= cutoff) / len(created)


def current_projection(today: datetime.date) -> dict | None:
    """The current cycle's projection at `today` (research R8), or None with no current cycle."""
    current = AdmissionCycle.objects.filter(is_current=True).first()
    if current is None:
        return None
    fraction = _calendar_fraction(current, today)
    today_count = Lead.objects.filter(cycle=current).count()

    created_by_cycle: dict[int, list[datetime.datetime]] = {}
    earlier = Lead.objects.filter(
        cycle__registration_opens__lt=current.registration_opens
    ).values_list("cycle_id", "created_at")
    for cycle_id, created in earlier:
        created_by_cycle.setdefault(cycle_id, []).append(created)
    cycles = AdmissionCycle.objects.in_bulk(list(created_by_cycle))
    shares = [
        _share_by(cycles[cycle_id], fraction, created)
        for cycle_id, created in created_by_cycle.items()
    ]
    historical = sum(shares) / len(shares) if shares else 0.0

    expected = int(round_half_up(today_count / historical)) if historical > 0 else None
    return {
        "proceso": current.code,
        "avance_calendario": round_half_up(fraction * 100, 1),
        "interesados_hoy": today_count,
        "fraccion_historica_a_esta_fecha": round_half_up(historical, 3),
        "interesados_esperados_al_cierre": expected,
        "cierre_inscripciones": current.registration_closes,
    }
