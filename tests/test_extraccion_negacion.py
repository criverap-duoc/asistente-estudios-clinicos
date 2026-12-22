"""Pruebas unitarias para utilidades de negación, contexto y fechas en español."""

from datetime import date

import pytest

from asistente.extraccion.negacion import (
    calcular_meses_diferencia,
    es_experimentador_no_paciente,
    es_hipotetico,
    es_historico_o_suspendido,
    es_meta_u_objetivo,
    esta_negado,
    extraer_clausula,
    parsear_mes_anio_es,
    tiene_doble_negacion,
)


def _span(texto: str, sub: str) -> tuple[int, int]:
    ini = texto.index(sub)
    return ini, ini + len(sub)


@pytest.mark.parametrize(
    ("texto", "termino", "esperado"),
    [
        ("No usa insulina.", "insulina", True),
        ("Sin insulina.", "insulina", True),
        ("Niega embarazo.", "embarazo", True),
        ("Descarta insuficiencia renal grave.", "insuficiencia renal grave", True),
        ("Ausencia de embarazo.", "embarazo", True),
        ("Nunca usó insulina.", "insulina", True),
        ("No refiere embarazo.", "embarazo", True),
        ("No presenta insuficiencia renal.", "insuficiencia renal", True),
        ("No utiliza insulina.", "insulina", True),
        ("No participa en otros estudios clínicos.", "otros estudios clínicos", True),
        ("No está embarazada.", "embarazada", True),
        ("No esta embarazada.", "embarazada", True),
        ("No cursa embarazo.", "embarazo", True),
        ("Test de embarazo negativo.", "embarazo", True),
        ("Prueba de embarazo negativa.", "embarazo", True),
        ("Embarazo descartado.", "Embarazo", True),
        ("Embarazo descartada.", "Embarazo", True),
        ("Insulina ausente.", "Insulina", True),
        ("Embarazo: negativo.", "Embarazo", True),
        ("Cursa embarazo de 12 semanas.", "embarazo", False),
        # Límites de cláusula: no deben contagiar la negación.
        ("No usa metformina, pero usa insulina.", "insulina", False),
        ("Sin fiebre; usa insulina basal.", "insulina", False),
        ("No refiere síntomas. Sin embargo usa insulina.", "insulina", False),
        ("No refiere tos, aunque cursa embarazo.", "embarazo", False),
        # Coma evita contagio entre hallazgos distintos.
        ("Niega dolor torácico, presenta diabetes tipo 2.", "diabetes tipo 2", False),
        ("Diabetes mellitus tipo 2, test de embarazo negativo.", "Diabetes mellitus tipo 2", False),
    ],
)
def test_esta_negado(texto: str, termino: str, esperado: bool) -> None:
    ini, fin = _span(texto, termino)
    assert esta_negado(texto, ini, fin) is esperado


@pytest.mark.parametrize(
    ("texto", "termino"),
    [
        ("No niega uso de insulina.", "insulina"),
        ("No descarta embarazo.", "embarazo"),
        ("No se descarta insuficiencia renal grave.", "insuficiencia renal grave"),
    ],
)
def test_doble_negacion_no_niega(texto: str, termino: str) -> None:
    ini, fin = _span(texto, termino)
    assert tiene_doble_negacion(texto, ini, fin) is True
    assert esta_negado(texto, ini, fin) is False


@pytest.mark.parametrize(
    ("texto", "termino", "esperado"),
    [
        ("Madre con diabetes tipo 2.", "diabetes tipo 2", True),
        ("Padre de 68 años.", "68 años", True),
        ("Hermana con DM2.", "DM2", True),
        ("Antecedentes familiares: DM2, hipertensión.", "DM2", True),
        ("Antecedentes familiares de diabetes tipo 2.", "diabetes tipo 2", True),
        ("Tía usa insulina.", "insulina", True),
        ("Tio con DM2.", "DM2", True),
        ("Madre de 72 años, paciente de 45 años.", "45 años", False),
        ("Antecedentes: DM2, madre con hipertensión.", "DM2", False),
    ],
)
def test_experimentador_no_paciente(texto: str, termino: str, esperado: bool) -> None:
    ini, fin = _span(texto, termino)
    assert es_experimentador_no_paciente(texto, ini, fin) is esperado


@pytest.mark.parametrize(
    ("texto", "termino", "esperado"),
    [
        ("Suspendió insulina en 2022.", "insulina", True),
        ("Suspendio insulina hace un año.", "insulina", True),
        ("Dejó la insulina.", "insulina", True),
        ("Dejo la insulina.", "insulina", True),
        ("Uso previo de insulina.", "insulina", True),
        ("Antes usaba insulina NPH.", "insulina NPH", True),
        ("Hace 3 años usó insulina.", "insulina", True),
        ("Actualmente con insulina glargina.", "insulina glargina", False),
    ],
)
def test_historico_o_suspendido(texto: str, termino: str, esperado: bool) -> None:
    ini, fin = _span(texto, termino)
    assert es_historico_o_suspendido(texto, ini, fin) is esperado


@pytest.mark.parametrize(
    ("texto", "termino", "esperado"),
    [
        ("Si requiere insulina avisar.", "insulina", True),
        ("Eventual inicio de insulina.", "insulina", True),
        ("En caso de alza evaluar inicio de insulina.", "insulina", True),
        ("Considerar insulina basal.", "insulina basal", True),
        ("Usa insulina basal.", "insulina basal", False),
    ],
)
def test_hipotetico(texto: str, termino: str, esperado: bool) -> None:
    ini, fin = _span(texto, termino)
    assert es_hipotetico(texto, ini, fin) is esperado


@pytest.mark.parametrize(
    ("texto", "termino", "esperado"),
    [
        ("Meta HbA1c < 7 %.", "HbA1c", True),
        ("Objetivo HbA1c 6,5 %.", "HbA1c", True),
        ("HbA1c esperada menor a 7 %.", "HbA1c", True),
        ("HbA1c deseable < 7 %.", "HbA1c", True),
        ("HbA1c actual 8,2 %.", "HbA1c", False),
    ],
)
def test_meta_u_objetivo(texto: str, termino: str, esperado: bool) -> None:
    ini, fin = _span(texto, termino)
    assert es_meta_u_objetivo(texto, ini, fin) is esperado


def test_extraer_clausula_offsets_exactos_y_decimal() -> None:
    texto = "Línea 1: HbA1c 8.4 %;   pero no usa insulina.\r\nLínea 2: Test negativo."
    ini_h, fin_h = _span(texto, "HbA1c 8.4 %")
    cita_h, c_ini_h, c_fin_h = extraer_clausula(texto, ini_h, fin_h)
    assert cita_h == "HbA1c 8.4 %"
    assert texto[c_ini_h:c_fin_h] == cita_h

    ini_i, fin_i = _span(texto, "insulina")
    cita_i, c_ini_i, c_fin_i = extraer_clausula(texto, ini_i, fin_i)
    assert cita_i == "no usa insulina"
    assert texto[c_ini_i:c_fin_i] == cita_i

    ini_t, fin_t = _span(texto, "Test negativo")
    cita_t, c_ini_t, c_fin_t = extraer_clausula(texto, ini_t, fin_t)
    assert cita_t == "Test negativo"
    assert texto[c_ini_t:c_fin_t] == cita_t
    assert "\r" not in cita_t and "\n" not in cita_t


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("diagnosticada en octubre de 2020", (2020, 10)),
        ("Diciembre de 2025", (2025, 12)),
        ("setiembre 2024", (2024, 9)),
        ("septiembre del 2023", (2023, 9)),
        ("sin fecha válida", None),
    ],
)
def test_parsear_mes_anio_es(entrada: str, esperado: tuple[int, int] | None) -> None:
    assert parsear_mes_anio_es(entrada) == esperado


def test_calcular_meses_diferencia() -> None:
    ref = date(2026, 12, 16)
    assert calcular_meses_diferencia(2025, 12, ref) == 12
    assert calcular_meses_diferencia(2025, 11, ref) == 13
    assert calcular_meses_diferencia(2026, 1, ref) == 11
    assert calcular_meses_diferencia(2026, 6, ref) == 6
    assert calcular_meses_diferencia(2025, 1, ref) == 23
