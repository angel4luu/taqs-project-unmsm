"""Grounded, deterministic answers for the independent localhost preview."""

import json
import re
import unicodedata
from pathlib import Path


SNAPSHOT = json.loads(Path(__file__).with_name("official_snapshot.json").read_text())
INVITATION = "Déjanos tus datos en el formulario Quiero información para recibir orientación."


def normalize(value):
    value = unicodedata.normalize("NFKD", value.lower())
    return "".join(char for char in value if not unicodedata.combining(char))


def fact(topic):
    return next(item["text"] for item in SNAPSHOT["facts"] if item["topic"] == topic)


def question_topic(messages):
    """Select the public snapshot topic; return None for unsupported questions."""
    latest = normalize(messages[-1]["content"])
    previous = " ".join(normalize(m["content"]) for m in messages[:-1] if m["role"] == "user")
    contextual = previous if re.search(r"\b(y para|y el|y la|y en|y los|y las|y de)\b", latest) else ""
    question = latest + " " + contextual
    if any(word in question for word in ("costo", "cuanto cuesta", "precio", "pension", "tarifa", "pago", "monto")):
        return "cost_policy"
    if any(word in question for word in ("fecha", "cronograma", "hasta cuando", "cuando empieza", "cuando abre", "plazo")):
        return "dates"
    if any(word in question for word in ("requisito", "documento", "expediente", "necesito para postular")):
        return "requirements_doctorate" if "doctor" in question else "requirements_master"
    if any(word in question for word in ("paso", "proceso", "admision", "como postulo", "postular", "inscrib")):
        return "admission_steps"
    if any(word in question for word in ("horario", "clase")):
        return "schedule"
    if any(word in question for word in ("modalidad", "presencial", "virtual", "semipresencial")):
        return "modality"
    if any(word in question for word in ("programa", "maestr", "doctor", "inteligencia artificial", "ciberseguridad")):
        return "programs"
    return None


def answer(messages):
    latest = normalize(messages[-1]["content"])
    topic = question_topic(messages)
    if topic == "cost_policy":
        response = "No tengo un monto de inscripción o pensión confirmado. " + fact("cost_policy")
    elif topic == "dates":
        response = "No tengo fechas de inscripción confirmadas para un proceso vigente. Consulta el cronograma oficial de la UNMSM."
    elif topic in {"requirements_doctorate", "requirements_master"}:
        response = fact(topic)
    elif topic == "admission_steps":
        response = fact("admission_steps")
    elif topic == "schedule":
        response = "No tengo horarios de clases confirmados para cada programa."
    elif topic == "modality":
        response = (
            "Según la página de programas, seis opciones FISI son semipresenciales; "
            "el Doctorado en Ingeniería de Sistemas e Informática figura como presencial."
        )
    elif topic == "programs":
        if "doctor" in latest:
            selected = [p for p in SNAPSHOT["programs"] if p["name"].startswith("Doctorado")]
        elif "maestr" in latest:
            selected = [p for p in SNAPSHOT["programs"] if p["name"].startswith("Maestría")]
        else:
            selected = SNAPSHOT["programs"]
        response = "La UNMSM publica estos programas FISI: " + "; ".join(p["name"] for p in selected) + "."
    elif any(word in latest for word in ("hola", "buenos dias", "buenas tardes")):
        response = "Puedo ayudarte con programas, requisitos, modalidades y pasos de admisión."
    else:
        response = "Solo puedo orientar sobre admisión a programas de posgrado FISI."

    complete = response.strip() + " " + INVITATION
    words = complete.split()
    if len(words) > 120:
        complete = " ".join(words[: 120 - len(INVITATION.split())]) + " " + INVITATION
    return {"respuesta": complete, "fuente": "faq"}
