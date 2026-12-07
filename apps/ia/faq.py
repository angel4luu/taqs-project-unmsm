"""Deterministic FAQ answers from the public knowledge snapshot (FR-006, T035).

Same topics as the frontend's built-in assistant: greeting, programs, requirements, costs,
schedules and modality, dates and admission steps. Every answer comes from the active catalog,
the current cycle (as labelled by `public_knowledge()`) and approved facts; anything else is
admitted as unknown. Every answer ends with the form invitation.
"""

import re
import unicodedata

from apps.ia.models import Topic
from apps.ia.selectors import PublicKnowledge, cycle_sentence

# Every answer, from the model or the FAQ, ends with this invitation (FR-003).
INVITATION = "Déjanos tus datos en el formulario Quiero información y te contactamos."
GENERAL = (
    "Puedo ayudarte con programas, requisitos, fechas, modalidad, costos y el proceso de "
    "admisión al posgrado de la FISI-UNMSM."
)
# Room for the invitation within the 120-word limit.
MAX_BODY_WORDS = 105

GREETING = ("hola", "buenos dias", "buenas tardes", "buenas noches", "saludos", "buen dia")
FOLLOW_UP = re.compile(r"^(y|e)\b|\by (para|el|la|los|las|en|del|de)\b")
# Checked in order: the first topic whose words appear wins.
TOPICS = [
    ("status", ("mi postulacion", "mi expediente", "mi solicitud", "ya revisaron",
                "estado de mi", "resultado de mi", "mis resultados", "me aceptaron")),
    ("unknown", ("profesor", "docente", "plana docente", "beca", "descuento", "horario exacto",
                 "horarios exactos", "convenio")),
    ("cost", ("costo", "cuesta", "precio", "pension", "pago", "pagar", "monto", "cuanto",
              "tarifa", "soles")),
    ("dates", ("fecha", "cuando", "cronograma", "plazo", "hasta que dia", "cierre", "inicio de",
               "calendario")),
    ("requirements", ("requisito", "documento", "necesito", "piden", "exigen", "constancia")),
    ("modality", ("modalidad", "horario", "presencial", "virtual", "semipresencial", "clases",
                  "distancia", "online")),
    ("steps", ("paso", "proceso de admision", "como postulo", "como postular", "postular",
               "inscribirme", "como me inscribo", "examen", "entrevista", "evaluacion")),
    ("programs", ("programa", "maestria", "maestrias", "doctorado", "doctorados", "diplomado",
                  "ofrecen", "posgrado", "estudiar", "carrera")),
]  # fmt: skip


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def faq_answer(messages: list[dict], knowledge: PublicKnowledge) -> str:
    questions = [normalize(m["content"]) for m in messages if m["role"] == "user"]
    latest = questions[-1]
    topic = _topic(latest)
    if topic in (None, "programs") and FOLLOW_UP.search(latest):
        # "¿y para el doctorado?": keep the earlier topic, with the new qualifier.
        earlier = next((t for q in reversed(questions[:-1]) if (t := _topic(q))), None)
        topic = earlier or topic
    if topic is None:
        body = _greeting() if any(g in latest for g in GREETING) else _off_topic()
    else:
        body = ANSWERS[topic](latest, knowledge)
    return f"{_bounded(body)} {INVITATION}"


def _topic(question: str) -> str | None:
    for topic, words in TOPICS:
        if any(word in question for word in words):
            return topic
    return None


def _degree(question: str) -> str | None:
    if "doctor" in question:
        return "doctor"
    if "maestr" in question or "magister" in question:
        return "maestr"
    if "diplomado" in question:
        return "diplomado"
    return None


def _bounded(text: str) -> str:
    words = text.split()
    if len(words) <= MAX_BODY_WORDS:
        return text
    return " ".join(words[:MAX_BODY_WORDS]).rstrip(",;:") + "…"


def _facts(knowledge: PublicKnowledge, topic: str, question: str = "") -> list[str]:
    facts = knowledge.facts_about(topic)
    degree = _degree(question)
    if degree:
        # The title decides ("Requisitos para doctorado" mentions "Maestro" in its body).
        by_title = [f for f in facts if degree in normalize(f.title)]
        by_body = [f for f in facts if degree in normalize(f.body)]
        facts = by_title or by_body or facts
    return [f.body for f in facts]


def _join(sentences: list[str]) -> str:
    """Whole sentences only, while they fit the word budget."""
    kept, words = [], 0
    for sentence in sentences:
        count = len(sentence.split())
        if kept and words + count > MAX_BODY_WORDS:
            break
        kept.append(sentence)
        words += count
    return " ".join(kept)


def _greeting() -> str:
    return f"¡Hola! Soy el asistente de admisión. {GENERAL}"


def _off_topic() -> str:
    return (
        "Solo puedo ayudarte con temas de admisión al posgrado de la FISI-UNMSM: programas, "
        "requisitos, fechas, modalidad, costos y pasos de admisión."
    )


def _status(question, knowledge) -> str:
    return (
        "No puedo consultar postulaciones ni datos personales desde este chat. El personal de "
        "la Unidad de Posgrado puede ayudarte con tu caso."
    )


def _unknown(question, knowledge) -> str:
    return (
        "No tengo esa información exacta. La Unidad de Posgrado puede darte el detalle actualizado."
    )


def _missing(subject: str) -> str:
    return f"No tengo información aprobada sobre {subject} por ahora."


def _cost(question, knowledge) -> str:
    facts = _facts(knowledge, Topic.COST_POLICY, question)
    if any("monto" in normalize(fact) for fact in facts):
        return _join(facts)  # the approved fact already says no amount is published
    exact = "No tengo un monto exacto confirmado de inscripción ni del programa."
    return _join([*facts, exact])


def _dates(question, knowledge) -> str:
    return cycle_sentence(knowledge.cycle)


def _requirements(question, knowledge) -> str:
    facts = _facts(knowledge, Topic.REQUIREMENTS, question)
    return _join(facts) if facts else _missing("los requisitos")


def _modality(question, knowledge) -> str:
    facts = _facts(knowledge, Topic.MODALITY, question)
    return _join(facts) if facts else _missing("la modalidad y los horarios")


def _steps(question, knowledge) -> str:
    facts = _facts(knowledge, Topic.ADMISSION_STEPS, question)
    return _join(facts) if facts else _missing("los pasos de admisión")


def _programs(question, knowledge) -> str:
    programs = list(knowledge.programs)
    if not programs:
        return _missing("los programas")
    named = [p for p in programs if _names(question, p.name)]
    if named:
        program = max(named, key=lambda p: len(p.name))
        return f"{program.name} ({program.degree}, área {program.area}): {program.description}"
    degree = _degree(question)
    if degree:
        programs = [p for p in programs if degree in normalize(p.name + p.degree)] or programs
    names = "; ".join(p.name for p in programs)
    return f"La Unidad de Posgrado de la FISI-UNMSM ofrece: {names}."


STOPWORDS = {"de", "del", "la", "el", "en", "y", "con", "e", "para", "los", "las", "mencion"}


def _names(question: str, name: str) -> bool:
    """True when the question names this program (its distinctive words, beyond the degree)."""
    words = [w for w in re.findall(r"[a-z]+", normalize(name)) if w not in STOPWORDS]
    distinctive = [w for w in words if w not in {"maestria", "doctorado", "diplomado"}]
    return bool(distinctive) and all(w in question for w in distinctive)


ANSWERS = {
    "status": _status,
    "unknown": _unknown,
    "cost": _cost,
    "dates": _dates,
    "requirements": _requirements,
    "modality": _modality,
    "steps": _steps,
    "programs": _programs,
}
