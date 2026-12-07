"""Loads demo users and about 60 invented leads (R17). Never for production data.

Everything goes through the services, so history stays consistent. Run it again and it does
nothing: the demo users are the marker.
"""

import math
import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import DIRECTOR_GROUP, PERSONAL_GROUP
from apps.catalog.models import Program
from apps.leads.domain import (
    CLOSED_STAGES,
    ORIENTATION,
    Channel,
    ConsentSource,
    LossReason,
    NoteKind,
    Stage,
)
from apps.leads.services import add_note, backdate_lead, change_stage, register_lead, set_follow_up

DIRECTOR_EMAIL = "director@posgrado.demo"
PERSONAL_EMAIL = "personal@posgrado.demo"

FIRST_NAMES = [
    "Lucía", "Carlos", "Rosa", "Jorge", "Milagros", "Luis", "Daniela", "Miguel", "Karen",
    "Renzo", "Paola", "Diego", "Fiorella", "Andrés", "Yesenia", "Héctor", "Mariela", "Óscar",
    "Brenda", "Walter", "Ximena", "Percy", "Noelia", "Raúl",
]  # fmt: skip
LAST_NAMES = [
    "Quispe", "Huamán", "Flores", "Rojas", "Mamani", "Condori", "Vargas", "Chávez", "Torres",
    "Ramírez", "Gutiérrez", "Paredes", "Castillo", "Salazar", "Ccopa", "Valverde", "Soto",
    "Cárdenas", "Yupanqui", "Ríos", "Palomino", "Medina",
]  # fmt: skip

# Where each demo lead ends up: (final stage, how many).
DISTRIBUTION = [
    (Stage.NEW, 14),
    (Stage.CONTACTED, 10),
    (Stage.FOLLOW_UP, 10),
    (Stage.ENROLLED, 7),
    (Stage.EXAM, 5),
    (Stage.INTERVIEW, 4),
    (Stage.ADMITTED, 4),
    (Stage.LOST, 8),
]
# The shortest walk from `new` to each stage (before an optional detour through follow_up).
PATHS = {
    Stage.NEW: [],
    Stage.CONTACTED: [Stage.CONTACTED],
    Stage.FOLLOW_UP: [Stage.CONTACTED, Stage.FOLLOW_UP],
    Stage.ENROLLED: [Stage.CONTACTED, Stage.ENROLLED],
    Stage.EXAM: [Stage.CONTACTED, Stage.ENROLLED, Stage.EXAM],
    Stage.INTERVIEW: [Stage.CONTACTED, Stage.ENROLLED, Stage.EXAM, Stage.INTERVIEW],
    Stage.ADMITTED: [Stage.CONTACTED, Stage.ENROLLED, Stage.EXAM, Stage.INTERVIEW, Stage.ADMITTED],
}
CHANNEL_WEIGHTS = {
    Channel.FACEBOOK: 20,
    Channel.INSTAGRAM: 14,
    Channel.LINKEDIN: 8,
    Channel.TIKTOK: 6,
    Channel.WHATSAPP: 30,
    Channel.WEB: 14,
    Channel.REFERRAL: 8,
}
MESSAGES = [
    "",
    "¿Tienen horarios de fin de semana?",
    "Quisiera saber el costo y las fechas de examen.",
    "Trabajo a tiempo completo, ¿la modalidad es virtual?",
    "",
]
# Invented follow-up log entries, by kind. No personal data.
NOTE_BODIES = {
    NoteKind.WHATSAPP: [
        "Se envió el brochure por WhatsApp.",
        "Respondió que revisará el brochure el fin de semana.",
        "Consultó por facilidades de pago.",
    ],
    NoteKind.CALL: [
        "Llamada: pidió detalles del plan de estudios.",
        "Llamada sin respuesta; se volverá a intentar.",
        "Llamada: confirmó interés y preguntó por el examen.",
    ],
    NoteKind.EMAIL: [
        "Se envió por correo el cronograma de admisión.",
        "Se respondió su consulta sobre requisitos por correo.",
    ],
    NoteKind.NOTE: [
        "Pendiente de confirmar horario de trabajo.",
        "Interesado en la modalidad virtual.",
        "Volver a contactar después del cierre de mes.",
    ],
}
# How the staff reached each preferred contact method.
CONTACT_NOTE_KIND = {"whatsapp": NoteKind.WHATSAPP, "email": NoteKind.EMAIL, "phone": NoteKind.CALL}


class Command(BaseCommand):
    help = "Create the demo users and about 60 demo leads. Needs DEMO_DATA_ALLOWED=true."

    def handle(self, *args, **options):
        if not settings.DEMO_DATA_ALLOWED:
            raise CommandError("seed_demo_data requires DEMO_DATA_ALLOWED=true.")
        if not settings.DEMO_USER_PASSWORD:
            raise CommandError("Set DEMO_USER_PASSWORD to give the demo users a password.")
        if User.objects.filter(email=PERSONAL_EMAIL).exists():
            self.stdout.write("Demo data is already loaded; nothing to do.")
            return
        with transaction.atomic():
            personal = self._create_users()
            count = self._create_leads(personal)
        self.stdout.write(self.style.SUCCESS(f"Loaded 2 demo users and {count} demo leads."))

    def _create_users(self) -> User:
        password = settings.DEMO_USER_PASSWORD
        director = User.objects.create_user(
            DIRECTOR_EMAIL, password, display_name="Director de Posgrado", is_staff=True
        )
        personal = User.objects.create_user(
            PERSONAL_EMAIL, password, display_name="Mesa de admisión", is_staff=False
        )
        director.groups.add(Group.objects.get(name=DIRECTOR_GROUP))
        personal.groups.add(Group.objects.get(name=PERSONAL_GROUP))
        return personal

    def _create_leads(self, personal: User) -> int:
        rng = random.Random(2027)
        programs = [*Program.objects.filter(active=True).values_list("code", flat=True)]
        programs.sort()
        channels = rng.choices(
            list(CHANNEL_WEIGHTS),
            weights=CHANNEL_WEIGHTS.values(),
            k=sum(n for _, n in DISTRIBUTION),
        )
        reasons = list(LossReason)
        targets = [stage for stage, number in DISTRIBUTION for _ in range(number)]
        rng.shuffle(targets)

        for number, (stage, channel) in enumerate(zip(targets, channels, strict=True)):
            lead = self._register(rng, number, channel, programs, personal)
            self._log_contact(rng, lead, stage, personal)
            self._walk(rng, lead, stage, personal, reasons[number % len(reasons)])
            if stage == Stage.NEW and number % 3 != 0:
                age_days = rng.uniform(0.5, 1.8)
            else:
                age_days = rng.uniform(4, 21)
            first_response_hours = min(
                rng.lognormvariate(math.log(24), 0.5), age_days * 24 * 0.65, 72
            )
            backdate_lead(
                lead.public_id,
                timezone.now() - timedelta(days=age_days),
                timedelta(hours=first_response_hours),
            )
            self._schedule(rng, number, lead, stage, personal)
        return len(targets)

    def _register(self, rng, number, channel, programs, personal):
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        phone = f"9{70_000_000 + number * 7_919:08d}"
        via_staff = channel == Channel.WHATSAPP
        data = {
            "first_name": first,
            "last_name": f"{last} {rng.choice(LAST_NAMES)}",
            # Staff quick-add often has no email.
            "email": None if via_staff else f"demo.{number:03d}@example.com",
            "phone": phone,
            "program": rng.choice([*programs, ORIENTATION]),
            "channel": channel,
            "preferred_contact": "whatsapp" if via_staff else rng.choice(["whatsapp", "email"]),
            "message": rng.choice(MESSAGES),
            "consent": True,
            "promo_opt_in": rng.random() < 0.4,
        }
        if via_staff:
            return register_lead(data, source=ConsentSource.STAFF, actor=personal).lead
        return register_lead(data, source=ConsentSource.WEB_FORM).lead

    def _walk(self, rng, lead, target: Stage, personal: User, loss_reason: str) -> None:
        if target == Stage.LOST:
            # Lost from any open stage, so the funnel shows drop-outs at different points.
            path = rng.choice(
                [[], [Stage.CONTACTED], PATHS[Stage.FOLLOW_UP], PATHS[Stage.ENROLLED]]
            )
            steps = [*path, Stage.LOST]
        else:
            steps = PATHS[target]
        for step in steps:
            reason = loss_reason if step == Stage.LOST else None
            change_stage(lead.public_id, step, actor=personal, loss_reason=reason)

    def _log_contact(self, rng, lead, target: Stage, personal: User) -> None:
        """Notes as staff would write them: a contact before the lead leaves `new`."""
        if target != Stage.NEW or rng.random() < 0.5:
            # Sometimes by another means than the one the prospect preferred.
            kind = CONTACT_NOTE_KIND[lead.preferred_contact]
            if rng.random() < 0.3:
                kind = rng.choice([NoteKind.WHATSAPP, NoteKind.CALL, NoteKind.EMAIL])
            add_note(lead.public_id, kind, rng.choice(NOTE_BODIES[kind]), actor=personal)
        if rng.random() < 0.4:
            body = rng.choice(NOTE_BODIES[NoteKind.NOTE])
            add_note(lead.public_id, NoteKind.NOTE, body, actor=personal)

    def _schedule(self, rng, number: int, lead, target: Stage, personal: User) -> None:
        """A next follow-up date on most open leads; about one in four of them is overdue.

        Never before the lead was created (after backdating), so a fresh lead is not overdue.
        """
        if target in CLOSED_STAGES or rng.random() < 0.3:
            return
        offset = timedelta(days=rng.randint(1, 14), hours=rng.randint(9, 17))
        today = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        when = today - offset if number % 4 == 0 else today + offset
        lead.refresh_from_db(fields=["created_at"])
        when = max(when, lead.created_at + timedelta(hours=2))
        set_follow_up(lead.public_id, when, actor=personal)
