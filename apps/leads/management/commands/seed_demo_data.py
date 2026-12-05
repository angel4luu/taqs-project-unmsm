"""Loads demo users and about 60 invented leads (R17). Never for production data.

Everything goes through the services, so history stays consistent. Run it again and it does
nothing: the demo users are the marker.
"""

import random

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.accounts.services import DIRECTOR_GROUP, PERSONAL_GROUP
from apps.catalog.models import Program
from apps.leads.domain import ORIENTATION, Channel, ConsentSource, LossReason, Stage
from apps.leads.services import change_stage, register_lead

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
            self._walk(rng, lead, stage, personal, reasons[number % len(reasons)])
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
