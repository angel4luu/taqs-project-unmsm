"""Deterministic FAQ answers from the public knowledge snapshot.

US1 provides the safe general answer; US2 (T035) adds the per-topic answers.
"""

from apps.ia.selectors import PublicKnowledge

# Every answer, from the model or the FAQ, ends with this invitation (FR-003).
INVITATION = "Déjanos tus datos en el formulario Quiero información y te contactamos."
GENERAL = (
    "Puedo ayudarte con programas, requisitos, fechas, modalidad, costos y el proceso de "
    "admisión al posgrado de la FISI-UNMSM."
)


def faq_answer(messages: list[dict], knowledge: PublicKnowledge) -> str:
    return f"{GENERAL} {INVITATION}"
