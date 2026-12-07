"""Read queries: the approved public knowledge snapshot. Imports only `catalog` and `core`.

Rebuilt from the database on every request, so catalog and fact edits apply to the next answer.
"""

import datetime
from dataclasses import dataclass, field
from enum import StrEnum

from django.conf import settings

from apps.catalog.models import AdmissionCycle, Program
from apps.catalog.selectors import get_current_cycle
from apps.ia.models import AdmissionFact, ModelVersion, Topic

# The whole knowledge block sent to the model (and used by the FAQ) stays under this size.
MAX_PROMPT_CHARS = 8000
MAX_DESCRIPTION_CHARS = 300
MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
TOPIC_ORDER = [
    Topic.REQUIREMENTS,
    Topic.MODALITY,
    Topic.SCHEDULE,
    Topic.COST_POLICY,
    Topic.ADMISSION_STEPS,
    Topic.OTHER,
]


class CycleStatus(StrEnum):
    DEMO = "demo"  # dates from demo seed data, labelled as such
    OFFICIAL = "official"  # dates confirmed by a matching approved schedule fact
    UNVERIFIED = "unverified"  # dates withheld


@dataclass(frozen=True)
class ProgramInfo:
    code: str
    name: str
    degree: str
    area: str
    description: str


@dataclass(frozen=True)
class CycleInfo:
    code: str
    status: CycleStatus
    opens: datetime.date | None
    closes: datetime.date | None


@dataclass(frozen=True)
class FactInfo:
    topic: str
    title: str
    body: str
    source_title: str
    source_url: str


@dataclass(frozen=True)
class PublicKnowledge:
    programs: tuple[ProgramInfo, ...]
    cycle: CycleInfo | None
    facts: tuple[FactInfo, ...] = field(default=())

    def facts_about(self, topic: str) -> list[FactInfo]:
        return [fact for fact in self.facts if fact.topic == topic]

    def prompt_text(self) -> str:
        return _render(self.programs, self.cycle, self.facts)


def spanish_date(value: datetime.date) -> str:
    return f"{value.day} de {MONTHS[value.month - 1]} de {value.year}"


def cycle_sentence(cycle: CycleInfo | None) -> str:
    if cycle is None:
        return (
            "No hay un proceso de admisión vigente; las fechas del próximo proceso "
            "se publicarán pronto."
        )
    if cycle.status == CycleStatus.UNVERIFIED:
        return (
            f"Proceso de admisión {cycle.code}: no hay fechas verificadas de inscripción "
            "publicadas por ahora."
        )
    dates = f"inscripciones del {spanish_date(cycle.opens)} al {spanish_date(cycle.closes)}"
    if cycle.status == CycleStatus.DEMO:
        return (
            f"Proceso de admisión {cycle.code}: {dates} (fechas de demostración, "
            "no son fechas oficiales de la UPG)."
        )
    return f"Proceso de admisión {cycle.code}: {dates} (fechas oficiales)."


def public_knowledge() -> PublicKnowledge:
    programs = tuple(
        ProgramInfo(
            code=p.code,
            name=p.name,
            degree=p.get_degree_display(),
            area=p.area,
            description=p.description[:MAX_DESCRIPTION_CHARS],
        )
        for p in Program.objects.filter(active=True).order_by("degree", "name")
    )
    approved = list(
        AdmissionFact.objects.filter(active=True, approved_at__isnull=False).order_by("title", "id")
    )
    current = _current_cycle()
    cycle, schedule = _verified_cycle(current, approved)

    facts = [f for f in approved if f.topic != Topic.SCHEDULE]
    if schedule is not None:
        facts.append(schedule)
    facts.sort(key=lambda f: TOPIC_ORDER.index(f.topic))
    infos = [FactInfo(f.topic, f.title, f.body, f.source_title, f.source_url) for f in facts]
    return PublicKnowledge(programs, cycle, _within_budget(programs, cycle, infos))


def _current_cycle() -> AdmissionCycle | None:
    try:
        return get_current_cycle()
    except AdmissionCycle.DoesNotExist:
        return None


def _verified_cycle(current, approved):
    """The cycle with its date status, and the schedule fact that confirms it (if any)."""
    if current is None:
        return None, None
    opens, closes = current.registration_opens, current.registration_closes
    match = next(
        (
            f
            for f in approved
            if f.topic == Topic.SCHEDULE
            and (f.cycle_code, f.registration_opens, f.registration_closes)
            == (current.code, opens, closes)
        ),
        None,
    )
    if match is not None:
        return CycleInfo(current.code, CycleStatus.OFFICIAL, opens, closes), match
    if current.code in settings.ASSISTANT_DEMO_CYCLE_CODES:
        return CycleInfo(current.code, CycleStatus.DEMO, opens, closes), None
    return CycleInfo(current.code, CycleStatus.UNVERIFIED, None, None), None


def _within_budget(programs, cycle, facts):
    """Keep facts, in topic order, while the rendered prompt fits `MAX_PROMPT_CHARS`."""
    kept = []
    for fact in facts:
        if len(_render(programs, cycle, (*kept, fact))) > MAX_PROMPT_CHARS:
            break
        kept.append(fact)
    return tuple(kept)


def _render(programs, cycle, facts) -> str:
    lines = ["PROGRAMAS ACTIVOS DE LA UNIDAD DE POSGRADO FISI-UNMSM:"]
    lines += [f"- {p.name} ({p.degree}, área {p.area}): {p.description}" for p in programs]
    lines += ["", "PROCESO DE ADMISIÓN:", cycle_sentence(cycle), "", "DATOS APROBADOS:"]
    if not facts:
        lines.append("- (ninguno)")
    lines += [
        f"- [{Topic(f.topic).label}] {f.title}: {f.body} (Fuente: {f.source_title}, {f.source_url})"
        for f in facts
    ]
    return "\n".join(lines)


def active_model() -> ModelVersion | None:
    """The published model in use (feature 002), or None before the first training."""
    return ModelVersion.objects.filter(is_active=True).first()
