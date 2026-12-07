"""The cycle forecast (feature 002, data-model §3.3, T019)."""

from apps.ia.predictions import forecast


def pred(nivel, probabilidad):
    return {"probabilidad": probabilidad, "nivel": nivel, "factores": []}


def test_totals_follow_the_frontend_formula():
    predictions = {
        "A": pred("postuló", 1),
        "B": pred("postuló", 1),
        "C": pred("cerrado", 0),
        "D": pred("alta", 0.45),
        "E": pred("media", 0.25),
        "F": pred("baja", 0.1),
        "G": pred("baja", 0.15),
    }
    stages = {"A": "enrolled", "B": "admitted", "C": "lost", "D": "new", "E": "contacted"}
    stages |= {"F": "follow_up", "G": "contacted"}

    result = forecast(stages, predictions)

    assert result == {
        "interesados": 7,
        "postulantes_actuales": 2,
        "abiertos": 4,
        "postulantes_esperados_de_abiertos": 1.0,  # 0.95 rounded half up
        "postulantes_proyectados": 3,  # round(2 + 0.95)
        "conversion_proyectada": 42.1,  # 2.95 / 7
        "abiertos_por_nivel": {"alta": 1, "media": 1, "baja": 2},
    }
    nivel = result["abiertos_por_nivel"]
    assert result["abiertos"] == nivel["alta"] + nivel["media"] + nivel["baja"]


def test_empty_cycle():
    assert forecast({}, {}) == {
        "interesados": 0,
        "postulantes_actuales": 0,
        "abiertos": 0,
        "postulantes_esperados_de_abiertos": 0,
        "postulantes_proyectados": 0,
        "conversion_proyectada": 0,
        "abiertos_por_nivel": {"alta": 0, "media": 0, "baja": 0},
    }


def test_half_rounds_up_like_the_frontend():
    predictions = {"A": pred("media", 0.25), "B": pred("media", 0.25)}

    result = forecast({"A": "new", "B": "new"}, predictions)

    assert result["postulantes_esperados_de_abiertos"] == 0.5
    assert result["postulantes_proyectados"] == 1  # Math.round(0.5) == 1, Python round(0.5) == 0
