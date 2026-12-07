"""The 22 model features, as the frontend's `modelo.ts` computes them (feature 002, R5).

Pure Python: no database access and no lead imports, so the parity tests can run it on plain
dataclasses. Order and formulas must stay identical to `modelo.ts` (FR-003, FR-007).
"""

import datetime
import math
from dataclasses import dataclass

CHANNELS = ("facebook", "instagram", "linkedin", "tiktok", "whatsapp", "web", "referral")
PROGRAMS = ("mgti", "msw", "mia", "madi", "mcs", "dis", "ddt", "orientacion")
CONTACT_METHODS = ("whatsapp", "email", "phone")

FEATURES = (
    *(f"canal_{c}" for c in CHANNELS),
    *(f"programa_{p}" for p in PROGRAMS),
    *(f"medio_{m}" for m in CONTACT_METHODS),
    "dejo_mensaje",
    "acepta_promociones",
    "log_horas_primera_respuesta",
    "contactos_14d",
)

WINDOW_DAYS = 14

# Spanish labels for the model card's `importancia` (copied from the frontend's `modelo.json`).
LABELS = {
    "canal_facebook": "Llegó por Facebook",
    "canal_instagram": "Llegó por Instagram",
    "canal_linkedin": "Llegó por LinkedIn",
    "canal_tiktok": "Llegó por TikTok",
    "canal_whatsapp": "Llegó por WhatsApp",
    "canal_web": "Llegó por la web",
    "canal_referral": "Llegó por un referido",
    "programa_mgti": "Interés en Gestión de TI",
    "programa_msw": "Interés en Ing. de Software",
    "programa_mia": "Interés en IA",
    "programa_madi": "Interés en Analítica de Datos",
    "programa_mcs": "Interés en Ciberseguridad",
    "programa_dis": "Interés en Doctorado Ing. Sistemas",
    "programa_ddt": "Interés en Doctorado Deep Tech",
    "programa_orientacion": "Interés en solo orientación",
    "medio_whatsapp": "Prefiere WhatsApp",
    "medio_email": "Prefiere correo",
    "medio_phone": "Prefiere llamada",
    "dejo_mensaje": "Dejó un mensaje con su consulta",
    "acepta_promociones": "Aceptó recibir novedades",
    "log_horas_primera_respuesta": "Tiempo hasta la primera respuesta",
    "contactos_14d": "Conversaciones en los primeros 14 días",
}
WINDOW_HOURS = WINDOW_DAYS * 24
CATEGORY_PREFIXES = ("canal_", "programa_", "medio_")


@dataclass(frozen=True)
class LeadFacts:
    """What a prediction needs about one lead. No name, email, phone or message text."""

    public_id: str
    stage: str
    channel: str
    program_code: str | None
    preferred_contact: str
    has_message: bool
    promo_opt_in: bool
    created_at: datetime.datetime
    first_contacted_at: datetime.datetime | None
    contact_times: tuple[datetime.datetime, ...]  # contact notes, not internal notes


def js_round(x: float, digits: int = 0) -> float:
    """JavaScript's `Math.round(x * 10**d) / 10**d`: halves round up, not to even."""
    scale = 10**digits
    return math.floor(x * scale + 0.5) / scale


def _hours(delta: datetime.timedelta) -> float:
    return delta.total_seconds() / 3600


def vector(facts: LeadFacts, now: datetime.datetime) -> list[float]:
    """The 22 feature values in `FEATURES` order (`modelo.ts` `vector`)."""
    created = facts.created_at
    cut = min(created + datetime.timedelta(days=WINDOW_DAYS), now)
    first = facts.first_contacted_at
    if first is not None and first <= cut:
        hours = max(_hours(first - created), 0.0)
    else:
        hours = max(_hours(cut - created), 0.0)
    contacts = min(sum(1 for t in facts.contact_times if created <= t <= cut), 4)
    program = facts.program_code if facts.program_code in PROGRAMS else "orientacion"
    return [
        *(float(c == facts.channel) for c in CHANNELS),
        *(float(p == program) for p in PROGRAMS),
        *(float(m == facts.preferred_contact) for m in CONTACT_METHODS),
        float(facts.has_message),
        float(facts.promo_opt_in),
        math.log1p(min(hours, WINDOW_HOURS)),
        float(contacts),
    ]


def is_absent_category(name: str, val: float) -> bool:
    """A one-hot feature the lead does not have: never shown as a factor."""
    return name.startswith(CATEGORY_PREFIXES) and val == 0


def factor_text(name: str, val: float, labels: dict[str, str]) -> str:
    """The Spanish factor text the portal shows, verbatim from `modelo.ts`."""
    if name == "log_horas_primera_respuesta":
        h = math.expm1(val)
        return (
            f"Primera respuesta en {int(js_round(h))} h" if h >= 1 else "Respondido en menos de 1 h"
        )
    if name == "contactos_14d":
        return (
            f"{int(val)} conversación(es) en sus primeros 14 días"
            if val
            else "Aún sin conversaciones"
        )
    if name == "dejo_mensaje" and not val:
        return "No dejó mensaje"
    if name == "acepta_promociones" and not val:
        return "No aceptó novedades"
    return labels[name]
