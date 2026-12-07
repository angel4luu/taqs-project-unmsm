"""Model training: dataset, logistic regression, comparison and the card (feature 002, R4).

Run through `manage.py train_model`; never imported by a web request. scikit-learn is imported
inside the functions so that importing this module stays cheap.

- Eligible cycles: every non-current admission cycle with leads, oldest first. The most recent
  one is the test set; the earlier ones the training set.
- Target: the lead applied (reached `enrolled`, corrections excluded).
- Features: the same `vector()` the predictions use, at each lead's 14-day cut-off.
- Published only if the logistic regression's test ROC AUC beats the baseline by `GATE_MARGIN`.
"""

import datetime
from dataclasses import dataclass

from django.utils import timezone

from apps.catalog.models import AdmissionCycle
from apps.ia.features import FEATURES, LABELS, WINDOW_DAYS, vector
from apps.ia.model_card import validate_card
from apps.ia.predictions import prediction_facts
from apps.leads.domain import CreatedVia
from apps.leads.models import Lead
from apps.leads.selectors import with_reached

GATE_MARGIN = 0.05  # SC-003
MIN_PER_CLASS = 30
ROC_POINTS = 25
MODEL_NAME = "Regresión logística"
FOREST_NAME = "Random Forest"
BASELINE_NAME = "Línea base (todos = tasa promedio)"
ALGORITHM = "Regresión logística (scikit-learn)"
OBJECTIVE = "Probabilidad de que el interesado postule (llegue a Inscrito)"
SYNTHETIC_ORIGIN = (
    "sintético calibrado con las cifras de la Unidad de Posgrado (reemplazable con import_excel)"
)
REAL_ORIGIN = "datos reales de la Unidad de Posgrado"

TOO_FEW_CYCLES = "Se necesitan al menos dos procesos cerrados con interesados para entrenar."
TOO_FEW_CLASSES = (
    "El conjunto de {name} necesita al menos {n} postulantes y {n} no postulantes "
    "(tiene {pos} y {neg})."
)


class TrainingError(Exception):
    """Training cannot run on the available data. The message is Spanish, safe to show."""


@dataclass
class DataSet:
    cycles: list[str]
    rows: list[list[float]]
    labels: list[int]

    @property
    def rate(self) -> float:
        return sum(self.labels) / len(self.labels)


@dataclass
class TrainingResult:
    card: dict
    model_auc: float
    baseline_auc: float
    passes_gate: bool


def _cycle_rows(cycle: AdmissionCycle) -> tuple[list[list[float]], list[int], bool]:
    applied = dict(
        with_reached(Lead.objects.filter(cycle=cycle)).values_list("public_id", "applied")
    )
    rows, labels = [], []
    for facts in prediction_facts(cycle):
        cut = facts.created_at + datetime.timedelta(days=WINDOW_DAYS)
        rows.append(vector(facts, cut))
        labels.append(int(applied[facts.public_id]))
    synthetic = Lead.objects.filter(cycle=cycle, created_via=CreatedVia.SYNTHETIC).exists()
    return rows, labels, synthetic


def build_datasets() -> tuple[DataSet, DataSet, bool]:
    """(training set, test set, any synthetic lead). Raises `TrainingError`."""
    cycles = list(
        AdmissionCycle.objects.filter(is_current=False, leads__isnull=False)
        .distinct()
        .order_by("registration_opens", "code")
    )
    if len(cycles) < 2:
        raise TrainingError(TOO_FEW_CYCLES)
    train, test = DataSet([], [], []), DataSet([], [], [])
    synthetic = False
    for cycle in cycles:
        target = test if cycle == cycles[-1] else train
        rows, labels, cycle_synthetic = _cycle_rows(cycle)
        target.cycles.append(cycle.code)
        target.rows += rows
        target.labels += labels
        synthetic |= cycle_synthetic
    for name, data in (("entrenamiento", train), ("prueba", test)):
        positives = sum(data.labels)
        negatives = len(data.labels) - positives
        if positives < MIN_PER_CLASS or negatives < MIN_PER_CLASS:
            raise TrainingError(
                TOO_FEW_CLASSES.format(name=name, n=MIN_PER_CLASS, pos=positives, neg=negatives)
            )
    return train, test, synthetic


def _r(x: float, digits: int = 3) -> float:
    return round(float(x), digits)


def _best_threshold(labels, probabilities) -> float:
    """The threshold (2 decimals) with the best F1 on these probabilities."""
    from sklearn.metrics import f1_score

    candidates = [t / 100 for t in range(5, 96)]
    scores = [
        f1_score(labels, [int(p >= t) for p in probabilities], zero_division=0) for t in candidates
    ]
    return candidates[max(range(len(candidates)), key=lambda i: (scores[i], -i))]


def _metrics(labels, probabilities, threshold) -> dict:
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    predicted = [int(p >= threshold) for p in probabilities]
    tn, fp, fn, tp = confusion_matrix(labels, predicted, labels=[0, 1]).ravel()
    return {
        "accuracy": _r(accuracy_score(labels, predicted)),
        "precision": _r(precision_score(labels, predicted, zero_division=0)),
        "recall": _r(recall_score(labels, predicted, zero_division=0)),
        "f1": _r(f1_score(labels, predicted, zero_division=0)),
        "roc_auc": _r(roc_auc_score(labels, probabilities)),
        "matriz_confusion": {"vn": int(tn), "fp": int(fp), "fn": int(fn), "vp": int(tp)},
    }


def _roc_points(labels, probabilities) -> list[dict]:
    from sklearn.metrics import roc_curve

    fpr, tpr, _ = roc_curve(labels, probabilities)
    last = len(fpr) - 1
    if last + 1 <= ROC_POINTS:
        indices = range(last + 1)
    else:
        indices = sorted({round(i * last / (ROC_POINTS - 1)) for i in range(ROC_POINTS)})
    points = [{"fpr": _r(fpr[i]), "tpr": _r(tpr[i])} for i in indices]
    points[0], points[-1] = {"fpr": 0.0, "tpr": 0.0}, {"fpr": 1.0, "tpr": 1.0}
    return points


def _comparison_row(name, metrics, chosen) -> dict:
    row = {"modelo": name, "elegido": chosen}
    row |= {k: metrics[k] for k in ("accuracy", "precision", "recall", "f1", "roc_auc")}
    return row


def train(seed: int = 0, now: datetime.datetime | None = None) -> TrainingResult:
    """Trains, evaluates and builds the card. Raises `TrainingError`. Does not publish."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_predict
    from sklearn.preprocessing import StandardScaler

    train_set, test_set, synthetic = build_datasets()
    now = (now or timezone.now()).astimezone(datetime.UTC).replace(second=0, microsecond=0)

    scaler = StandardScaler().fit(train_set.rows)
    model = LogisticRegression(max_iter=2000, random_state=seed)
    model.fit(scaler.transform(train_set.rows), train_set.labels)
    threshold = _best_threshold(
        train_set.labels, model.predict_proba(scaler.transform(train_set.rows))[:, 1]
    )
    test_probabilities = model.predict_proba(scaler.transform(test_set.rows))[:, 1]
    metrics = _metrics(test_set.labels, test_probabilities, threshold)

    forest = RandomForestClassifier(
        n_estimators=200, min_samples_leaf=5, random_state=seed, n_jobs=1
    )
    forest_threshold = _best_threshold(
        train_set.labels,
        cross_val_predict(forest, train_set.rows, train_set.labels, cv=3, method="predict_proba")[
            :, 1
        ],
    )
    forest.fit(train_set.rows, train_set.labels)
    forest_metrics = _metrics(
        test_set.labels, forest.predict_proba(test_set.rows)[:, 1], forest_threshold
    )

    # Everyone gets the training rate: no ranking (AUC 0.5) and nobody predicted to apply.
    baseline = _metrics(test_set.labels, [train_set.rate] * len(test_set.labels), 1.01)
    baseline["roc_auc"] = 0.5

    coefficients = [_r(c, 6) for c in model.coef_[0]]
    importance = sorted(
        ({"variable": name, "etiqueta": LABELS[name], "peso": _r(coef)}
         for name, coef in zip(FEATURES, coefficients, strict=True)),
        key=lambda row: -abs(row["peso"]),
    )  # fmt: skip
    card = {
        "version": now.strftime("%Y%m%d-%H%M"),
        "entrenado": now.isoformat(),
        "algoritmo": ALGORITHM,
        "objetivo": OBJECTIVE,
        "ventana_dias": WINDOW_DAYS,
        "datos": {
            "entrenamiento": {
                "procesos": train_set.cycles,
                "n": len(train_set.labels),
                "tasa_postulacion": _r(train_set.rate),
            },
            "prueba": {
                "procesos": test_set.cycles,
                "n": len(test_set.labels),
                "tasa_postulacion": _r(test_set.rate),
            },
            "origen": SYNTHETIC_ORIGIN if synthetic else REAL_ORIGIN,
        },
        "umbral": threshold,
        "metricas": metrics,
        "comparacion": [
            _comparison_row(MODEL_NAME, metrics, True),
            _comparison_row(FOREST_NAME, forest_metrics, False),
            _comparison_row(BASELINE_NAME, baseline, False),
        ],
        "curva_roc": _roc_points(test_set.labels, test_probabilities),
        "importancia": importance,
        "parametros": {
            "variables": list(FEATURES),
            "media": [_r(m, 6) for m in scaler.mean_],
            "desviacion": [_r(s, 6) or 1.0 for s in scaler.scale_],
            "coeficientes": coefficients,
            "intercepto": _r(model.intercept_[0], 6),
        },
    }
    validate_card(card)
    model_auc = metrics["roc_auc"]
    return TrainingResult(
        card=card,
        model_auc=model_auc,
        baseline_auc=baseline["roc_auc"],
        passes_gate=model_auc >= baseline["roc_auc"] + GATE_MARGIN,
    )
