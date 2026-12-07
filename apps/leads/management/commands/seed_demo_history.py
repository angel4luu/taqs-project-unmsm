"""Creates three synthetic past admission cycles (feature 002, FR-013, research R7).

Demo data only (needs DEMO_DATA_ALLOWED=true). Each cycle gets about 1,000 synthetic leads with
stage history and contact notes, calibrated on the UPG's figures (`historico-demo.json` in the
frontend): application rates 24.1 %, 26.2 % and 26.8 %, about 60 % of applicants admitted and a
median first response of about 32 hours. Training, history and projection read these leads
like any others; feature 004 replaces them with real data.

Idempotent: a cycle that already has leads is skipped. `--dry-run` reports and writes nothing.
The output never contains names, emails or lead codes.
"""

import datetime
import math
import random
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.catalog.models import AdmissionCycle
from apps.leads.domain import ConsentSource, CreatedVia, LossReason, NoteKind, Stage
from apps.leads.models import Lead
from apps.leads.services import (
    HistoricalLead,
    HistoricalNote,
    HistoricalTransition,
    insert_historical_leads,
)

LIMA = ZoneInfo("America/Lima")


@dataclass(frozen=True)
class CycleTarget:
    code: str
    opens: datetime.date
    closes: datetime.date
    application_rate: float
    admitted_share: float  # of applicants


CYCLES = [
    CycleTarget("2025-II", datetime.date(2025, 4, 1), datetime.date(2025, 7, 31), 0.241, 149 / 241),
    CycleTarget("2026-I", datetime.date(2025, 10, 1), datetime.date(2026, 1, 31), 0.262, 174 / 262),
    CycleTarget("2026-II", datetime.date(2026, 4, 1), datetime.date(2026, 7, 31), 0.268, 151 / 268),
]  # fmt: skip
TARGETS = {target.code: target for target in CYCLES}

CHANNELS = {"facebook": 30, "instagram": 22, "whatsapp": 18, "web": 12, "tiktok": 8,
            "linkedin": 5, "referral": 5}  # fmt: skip
PROGRAMS = {"mgti": 14, "msw": 14, "mia": 20, "madi": 16, "mcs": 12, "dis": 5, "ddt": 5, None: 14}
CONTACT_METHODS = {"whatsapp": 60, "email": 25, "phone": 15}
REASONS = {
    LossReason.COST: 30,
    LossReason.SCHEDULE: 20,
    LossReason.OTHER_UNIVERSITY: 15,
    LossReason.REQUIREMENTS: 10,
    LossReason.POSTPONED: 15,
    LossReason.UNRESPONSIVE: 10,
}
NOTE_KIND = {"whatsapp": NoteKind.WHATSAPP, "email": NoteKind.EMAIL, "phone": NoteKind.CALL}

# Hidden effects on the chance of applying (the model has to discover them).
CHANNEL_EFFECT = {"referral": 0.9, "linkedin": 0.4, "whatsapp": 0.2, "tiktok": -0.6,
                  "instagram": -0.4}  # fmt: skip
PROGRAM_EFFECT = {None: -1.0, "ddt": 0.5, "dis": 0.3, "mia": 0.2, "mcs": -0.2}
MEDIAN_FIRST_RESPONSE_HOURS = 32
NEVER_CONTACTED = 0.06

FIRST_NAMES = ["Ana", "Luis", "María", "José", "Rosa", "Carlos", "Lucía", "Jorge", "Elena", "Raúl"]
LAST_NAMES = ["Quispe", "Flores", "Rojas", "Huamán", "Torres", "Vargas", "Castillo", "Mendoza"]


def _pick(rng: random.Random, weights: dict):
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def _at(day: datetime.date, rng: random.Random) -> datetime.datetime:
    local = datetime.datetime.combine(day, datetime.time(rng.randint(8, 21), rng.randint(0, 59)))
    return local.replace(tzinfo=LIMA).astimezone(datetime.UTC)


@dataclass
class _Draft:
    created_at: datetime.datetime
    channel: str
    program: str | None
    contact_method: str
    message: bool
    promo: bool
    first_contact: datetime.datetime | None
    contact_times: list[datetime.datetime]
    score: float


def _draft(rng: random.Random, target: CycleTarget) -> _Draft:
    span = (target.closes - target.opens).days
    created = _at(
        target.opens + datetime.timedelta(days=int(rng.betavariate(1.1, 1.3) * span)), rng
    )
    channel = _pick(rng, CHANNELS)
    program = _pick(rng, PROGRAMS)
    method = _pick(rng, CONTACT_METHODS)
    message, promo = rng.random() < 0.55, rng.random() < 0.56

    if rng.random() < NEVER_CONTACTED:
        first, contacts, score = None, [], -math.inf
    else:
        hours = math.exp(rng.gauss(math.log(MEDIAN_FIRST_RESPONSE_HOURS), 0.9))
        first = created + datetime.timedelta(hours=hours)
        window_end = created + datetime.timedelta(days=14)
        extra = min(sum(rng.random() < 0.45 for _ in range(4)), 3)
        contacts = [first]
        if first < window_end:
            room = (window_end - first).total_seconds()
            offsets = sorted(rng.uniform(60, room) for _ in range(extra))
            contacts += [first + datetime.timedelta(seconds=s) for s in offsets]
        in_window = sum(1 for t in contacts if t <= window_end)
        score = (
            0.6 * min(in_window, 4)
            - 0.25 * math.log1p(min(hours, 336))
            + CHANNEL_EFFECT.get(channel, 0)
            + PROGRAM_EFFECT.get(program, 0)
            + 0.3 * message
            + 0.05 * promo
            + rng.gauss(0, 1.0)
        )
    return _Draft(created, channel, program, method, message, promo, first, contacts, score)


def _later(rng: random.Random, after: datetime.datetime, low: float, high: float):
    return after + datetime.timedelta(days=rng.uniform(low, high), minutes=1)


def _history(rng, draft: _Draft, applied: bool, admitted: bool) -> list[HistoricalTransition]:
    steps = [HistoricalTransition(Stage.NEW, draft.created_at)]
    if draft.first_contact is None:
        lost_at = _later(rng, draft.created_at, 15, 45)
        return [*steps, HistoricalTransition(Stage.LOST, lost_at, LossReason.UNRESPONSIVE)]
    steps.append(HistoricalTransition(Stage.CONTACTED, draft.first_contact))
    if rng.random() < 0.6:
        steps.append(HistoricalTransition(Stage.FOLLOW_UP, _later(rng, draft.first_contact, 1, 6)))
    if not applied:
        steps.append(HistoricalTransition(Stage.LOST, _later(rng, steps[-1].at, 5, 40), None))
        steps[-1].loss_reason = _pick(rng, REASONS)
        return steps
    funnel = [Stage.ENROLLED, Stage.EXAM, Stage.INTERVIEW, Stage.ADMITTED]
    reach = len(funnel) if admitted else rng.randint(1, 3)
    for stage in funnel[:reach]:
        steps.append(HistoricalTransition(stage, _later(rng, steps[-1].at, 7, 30)))
    if not admitted:
        reason = _pick(rng, REASONS)
        steps.append(HistoricalTransition(Stage.LOST, _later(rng, steps[-1].at, 3, 20), reason))
    return steps


def _notes(rng, draft: _Draft, steps: list[HistoricalTransition]) -> list[HistoricalNote]:
    kind = NOTE_KIND[draft.contact_method]
    times = list(draft.contact_times)
    if len(steps) > 3:  # applicants keep talking after the first two weeks
        times += [_later(rng, steps[2].at, 0, 5) for _ in range(rng.randint(1, 2))]
    notes = [
        HistoricalNote(kind, t, "Conversación de seguimiento (dato sintético).") for t in times
    ]
    if rng.random() < 0.3:
        internal = _later(rng, draft.created_at, 0, 3)
        notes.append(HistoricalNote(NoteKind.NOTE, internal, "Nota interna (dato sintético)."))
    notes.sort(key=lambda note: note.at)
    # Strictly increasing times: nudge any tie by a second.
    for before, after in zip(notes, notes[1:], strict=False):
        if after.at <= before.at:
            after.at = before.at + datetime.timedelta(seconds=1)
    return notes


def generate_records(cycle: AdmissionCycle, code: str, n: int, seed: int) -> list[HistoricalLead]:
    """`n` synthetic leads for one cycle. Same seed and code → same records."""
    target = TARGETS[code]
    rng = random.Random(f"{seed}-{code}")
    drafts = [_draft(rng, target) for _ in range(n)]

    by_score = sorted(range(n), key=lambda i: drafts[i].score, reverse=True)
    applicants = by_score[: round(target.application_rate * n)]
    admitted_count = round(target.admitted_share * len(applicants))
    admitted = set(rng.sample(applicants, admitted_count))
    applicant_set = set(applicants)

    records = []
    for i, draft in enumerate(drafts):
        steps = _history(rng, draft, i in applicant_set, i in admitted)
        records.append(
            HistoricalLead(
                first_name=rng.choice(FIRST_NAMES),
                last_name=f"{rng.choice(LAST_NAMES)} (sintético)",
                email=f"demo-{code.lower()}-{i:04d}@example.invalid",
                phone=None,
                consent_at=draft.created_at,
                consent_text_version="demo-sintetico",
                consent_source=ConsentSource.SYNTHETIC,
                promo_opt_in=draft.promo,
                program_code=draft.program,
                cycle=cycle,
                channel=draft.channel,
                preferred_contact=draft.contact_method,
                message="Quisiera información del programa." if draft.message else "",
                created_via=CreatedVia.SYNTHETIC,
                created_at=draft.created_at,
                first_contacted_at=draft.first_contact,
                transitions=steps,
                notes=_notes(rng, draft, steps),
            )
        )
    return records


def _summary(code: str, records: list[HistoricalLead]) -> str:
    stages = [[t.to_stage for t in r.transitions] for r in records]
    applied = sum(Stage.ENROLLED in path for path in stages)
    admitted = sum(Stage.ADMITTED in path for path in stages)
    return f"{code}: {len(records)} interesados, {applied} postulantes, {admitted} admitidos"


class Command(BaseCommand):
    help = "Create three synthetic past admission cycles. Demo data only."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=2026)
        parser.add_argument("--per-cycle", type=int, default=1000)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, seed, per_cycle, dry_run, **options):
        if not settings.DEMO_DATA_ALLOWED:
            raise CommandError("seed_demo_history requires DEMO_DATA_ALLOWED=true.")
        for target in CYCLES:
            existing = AdmissionCycle.objects.filter(code=target.code).first()
            if existing and Lead.objects.filter(cycle=existing).exists():
                self.stdout.write(f"{target.code} ya tiene interesados; se omite.")
                continue
            if dry_run:
                cycle = existing or AdmissionCycle(code=target.code)
                records = generate_records(cycle, target.code, per_cycle, seed)
                self.stdout.write(f"(simulación) {_summary(target.code, records)}")
                continue
            with transaction.atomic():
                cycle = existing or AdmissionCycle.objects.create(
                    code=target.code,
                    registration_opens=target.opens,
                    registration_closes=target.closes,
                )
                records = generate_records(cycle, target.code, per_cycle, seed)
                insert_historical_leads(records)
            self.stdout.write(self.style.SUCCESS(_summary(target.code, records)))
