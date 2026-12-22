"""Reglas deterministas de decisión (R4/R5) y verificación de coherencia."""

from __future__ import annotations

from asistente.config import CRITERIOS, CriterioId
from asistente.contrato import (
    CriterioEvaluado,
    EstadoCriterio,
    ResultadoPaciente,
    ResultadoPacienteOut,
)


def estado_efectivo(criterio: CriterioEvaluado) -> EstadoCriterio:
    """Degrada a 'sin_info' cualquier criterio afirmado con confianza baja."""
    if criterio.confianza == "baja" and criterio.estado != "sin_info":
        return "sin_info"
    return criterio.estado


def _es_descarte_firme(criterio: CriterioEvaluado) -> bool:
    """True si el criterio permite descartar (alta confianza y cita literal)."""
    if criterio.confianza != "alta" or criterio.cita is None:
        return False
    if criterio.tipo == "inclusion":
        return criterio.estado == "no_cumple"
    return criterio.estado == "cumple"


def _es_descarte_tentativo(criterio: CriterioEvaluado) -> bool:
    """True si apunta a descartar pero carece de alta confianza o de cita."""
    if criterio.confianza == "alta" and criterio.cita is not None:
        return False
    if criterio.tipo == "inclusion":
        return criterio.estado == "no_cumple"
    return criterio.estado == "cumple"


def decidir(
    criterios: list[CriterioEvaluado],
) -> tuple[ResultadoPaciente, list[CriterioId]]:
    """Evalúa los 7 criterios en orden canónico según las reglas R4 y R5.

    - ``no_candidato``: al menos una inclusión ``no_cumple`` o exclusión ``cumple``
      con ``confianza == "alta"`` y ``cita is not None``.
    - ``candidato``: las 3 inclusiones en ``cumple`` y las 4 exclusiones en
      ``("no_cumple", "no_aplica")`` usando ``estado_efectivo``.
    - ``revisar``: cualquier otro caso (incluidos criterios faltantes o descartes
      tentativos sin cita o sin confianza alta).
    """
    por_id = {c.id: c for c in criterios}

    hay_descarte_firme = False
    todos_elegibles = True
    faltantes_sin_info: list[CriterioId] = []
    faltantes_revisar: list[CriterioId] = []

    for definicion in CRITERIOS:
        criterio = por_id.get(definicion.id)
        if criterio is None:
            todos_elegibles = False
            faltantes_sin_info.append(definicion.id)
            faltantes_revisar.append(definicion.id)
            continue

        efectivo = estado_efectivo(criterio)
        if _es_descarte_firme(criterio):
            hay_descarte_firme = True

        if efectivo == "sin_info":
            faltantes_sin_info.append(definicion.id)
            faltantes_revisar.append(definicion.id)
        elif _es_descarte_tentativo(criterio):
            faltantes_revisar.append(definicion.id)

        if definicion.tipo == "inclusion":
            if efectivo != "cumple":
                todos_elegibles = False
        else:
            if efectivo not in ("no_cumple", "no_aplica"):
                todos_elegibles = False

    if hay_descarte_firme:
        return "no_candidato", faltantes_sin_info

    if todos_elegibles:
        return "candidato", []

    return "revisar", faltantes_revisar


def validar_coherencia(resultado: ResultadoPacienteOut) -> list[str]:
    """Comprueba invariantes de negocio fuera del contrato Pydantic.

    Devuelve una lista de mensajes de inconsistencia (vacía si todo es coherente).
    """
    inconsistencias: list[str] = []

    if resultado.bloqueada:
        if resultado.aviso is not None:
            inconsistencias.append(
                "Una nota bloqueada no debe incluir aviso."
            )
        return inconsistencias

    # (a) Presencia de los 7 CriterioId cuando no está bloqueada.
    ids_presentes = {c.id for c in resultado.criterios}
    ids_esperados = {d.id for d in CRITERIOS}
    ids_ausentes = [d.id for d in CRITERIOS if d.id not in ids_presentes]
    if ids_ausentes:
        inconsistencias.append(
            f"Faltan criterios respecto a los 7 esperados: {', '.join(ids_ausentes)}."
        )
    elif ids_presentes != ids_esperados:
        inconsistencias.append("El conjunto de criterios no coincide con los 7 esperados.")

    # (b) Coincidencia de resultado y faltantes con decidir(criterios).
    res_esperado, faltantes_esperados = decidir(resultado.criterios)
    if resultado.resultado != res_esperado:
        inconsistencias.append(
            f"resultado='{resultado.resultado}' no coincide con decidir()='{res_esperado}'."
        )
    if resultado.faltantes != faltantes_esperados:
        inconsistencias.append(
            f"faltantes={resultado.faltantes} no coincide con decidir()={faltantes_esperados}."
        )

    # (c) Si es no_candidato, debe existir al menos un descarte firme.
    if resultado.resultado == "no_candidato" and not any(
        _es_descarte_firme(c) for c in resultado.criterios
    ):
        inconsistencias.append(
            "resultado='no_candidato' requiere al menos un criterio de descarte "
            "con confianza='alta' y cita no nula."
        )

    # (d) Presencia o ausencia esperada de aviso según resultado.
    if resultado.resultado in ("candidato", "revisar") and resultado.aviso is None:
        inconsistencias.append(
            f"resultado='{resultado.resultado}' en nota no bloqueada requiere aviso."
        )
    if resultado.resultado == "no_candidato" and resultado.aviso is not None:
        inconsistencias.append(
            "resultado='no_candidato' no debe incluir aviso."
        )

    return inconsistencias
