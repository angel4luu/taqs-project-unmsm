"""Validation of a model card before it is published (feature 002, data-model §1.1).

Lead-free on purpose: `ia.services.publish_model` uses it, and the assistant shares that module
(research R10). Raises `ValueError` with the first problem found.
"""

import re
from numbers import Real

from apps.ia.features import FEATURES, WINDOW_DAYS

KEYS = (
    "version",
    "entrenado",
    "algoritmo",
    "objetivo",
    "ventana_dias",
    "datos",
    "umbral",
    "metricas",
    "comparacion",
    "curva_roc",
    "importancia",
    "parametros",
)
METRICS = ("accuracy", "precision", "recall", "f1", "roc_auc")
VERSION = re.compile(r"\d{8}-\d{4}")


def _number(value) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool)


def _numbers(values, name):
    if not isinstance(values, list) or len(values) != len(FEATURES):
        raise ValueError(f"parametros.{name} debe tener {len(FEATURES)} números.")
    if not all(_number(v) for v in values):
        raise ValueError(f"parametros.{name} debe contener solo números.")


def _metrics(row, where):
    for name in METRICS:
        value = row.get(name)
        if not _number(value) or not 0 <= value <= 1:
            raise ValueError(f"{where}.{name} debe estar entre 0 y 1.")


def validate_card(card: dict) -> None:
    missing = [key for key in KEYS if key not in card]
    if missing:
        raise ValueError(f"Faltan campos en la ficha del modelo: {', '.join(missing)}.")
    if not isinstance(card["version"], str) or not VERSION.fullmatch(card["version"]):
        raise ValueError("version debe tener el formato AAAAMMDD-HHMM.")
    if card["ventana_dias"] != WINDOW_DAYS:
        raise ValueError(f"ventana_dias debe ser {WINDOW_DAYS}.")
    if not _number(card["umbral"]) or not 0 <= card["umbral"] <= 1:
        raise ValueError("umbral debe estar entre 0 y 1.")

    params = card["parametros"]
    if list(params.get("variables", [])) != list(FEATURES):
        raise ValueError("parametros.variables no coincide con las 22 variables del contrato.")
    for name in ("media", "desviacion", "coeficientes"):
        _numbers(params.get(name), name)
    if any(v <= 0 for v in params["desviacion"]):
        raise ValueError("parametros.desviacion debe ser mayor que 0.")
    if not _number(params.get("intercepto")):
        raise ValueError("parametros.intercepto debe ser un número.")

    metrics = card["metricas"]
    _metrics(metrics, "metricas")
    matrix = metrics.get("matriz_confusion", {})
    cells = [matrix.get(k) for k in ("vn", "fp", "fn", "vp")]
    if not all(isinstance(c, int) and c >= 0 for c in cells):
        raise ValueError("metricas.matriz_confusion debe tener vn, fp, fn y vp enteros.")
    if sum(cells) != card["datos"]["prueba"]["n"]:
        raise ValueError("La matriz de confusión no suma el tamaño del conjunto de prueba.")

    rows = card["comparacion"]
    for row in rows:
        _metrics(row, "comparacion")
    if sum(1 for row in rows if row.get("elegido") is True) != 1:
        raise ValueError("comparacion debe tener exactamente un modelo elegido.")

    labels = {row.get("variable"): row.get("etiqueta") for row in card["importancia"]}
    if set(labels) != set(FEATURES) or not all(labels.values()):
        raise ValueError("importancia debe listar las 22 variables con su etiqueta.")
