"""Extractor determinista para INC-EDAD."""

from __future__ import annotations

import re

from asistente.config import UMBRALES
from asistente.contrato import CriterioEvaluado
from asistente.extraccion.negacion import (
    es_experimentador_no_paciente,
    verificar_y_extraer_clausula,
)

# Patrones ordenados de mayor a menor especificidad.
_PATRON_EDAD_ETIQUETA = re.compile(
    r"\bedad[ \t]*:[ \t]*(?P<edad>\d{1,3})(?:[ \t]+años)?\b",
    re.IGNORECASE,
)
_PATRON_EDAD_PACIENTE = re.compile(
    r"\b(?:paciente(?:[ \t]+(?:hombre|mujer|masculino|femenino))?|hombre|mujer|masculino|femenino)"
    r"[ \t]+de[ \t]+(?P<edad>\d{1,3})[ \t]+años\b",
    re.IGNORECASE,
)
_PATRON_EDAD_GENERAL = re.compile(
    r"\b(?P<edad>\d{1,3})[ \t]+años\b",
    re.IGNORECASE,
)

_PREFIJO_TEMPORAL = re.compile(
    r"(?:desde[ \t]+hace|hace|durante|por|lleva|en[ \t]+los[ \t]+[uú]ltimos|"
    r"[uú]ltimos|pasados|cada|a[ \t]+los|m[aá]s[ \t]+de|menos[ \t]+de)[ \t]+$",
    re.IGNORECASE,
)
_SUFIJO_TEMPORAL = re.compile(
    r"^[ \t]+(?:de[ \t]+(?:evoluci[oó]n|antig[uü]edad|diagn[oó]stico|historia|"
    r"diabetes|dm2?|hta|tratamiento|tabaquismo|control)|"
    r"atr[aá]s|antes|us[oó]|fumador|previo|previa)\b",
    re.IGNORECASE,
)


def _es_referencia_temporal(texto: str, inicio: int, fin: int) -> bool:
    inicio_ctx = max(0, inicio - 25)
    fin_ctx = min(len(texto), fin + 35)
    if _PREFIJO_TEMPORAL.search(texto[inicio_ctx:inicio]) is not None:
        return True
    if _SUFIJO_TEMPORAL.search(texto[fin:fin_ctx]) is not None:
        return True
    return False


def _solapa(inicio: int, fin: int, usados: list[tuple[int, int]]) -> bool:
    return any(inicio < u_fin and u_ini < fin for u_ini, u_fin in usados)


def extraer_edad(texto_redactado: str) -> CriterioEvaluado:
    """Extrae la edad del paciente (INC-EDAD) verificando contexto y cita literal."""
    # (prioridad, edad, inicio, fin)
    candidatos: list[tuple[int, int, int, int]] = []
    usados: list[tuple[int, int]] = []

    patrones = (
        (1, _PATRON_EDAD_ETIQUETA),
        (2, _PATRON_EDAD_PACIENTE),
        (3, _PATRON_EDAD_GENERAL),
    )

    for prioridad, patron in patrones:
        for m in patron.finditer(texto_redactado):
            ini, fin = m.span()
            if _solapa(ini, fin, usados):
                continue
            edad = int(m.group("edad"))
            if not (0 <= edad <= 120):
                continue
            if _es_referencia_temporal(texto_redactado, ini, fin):
                continue
            if es_experimentador_no_paciente(texto_redactado, ini, fin):
                continue
            usados.append((ini, fin))
            candidatos.append((prioridad, edad, ini, fin))

    if not candidatos:
        return CriterioEvaluado(
            id="INC-EDAD",
            tipo="inclusion",
            estado="sin_info",
            confianza="baja",
            origen="reglas",
        )

    edades_distintas = {c[1] for c in candidatos}
    if len(edades_distintas) > 1:
        return CriterioEvaluado(
            id="INC-EDAD",
            tipo="inclusion",
            estado="sin_info",
            valor=None,
            cita=None,
            inicio=None,
            fin=None,
            confianza="baja",
            origen="reglas",
        )

    candidatos.sort(key=lambda c: (c[0], c[2]))
    _, edad, ini, fin = candidatos[0]
    verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
    if verificada is None:
        return CriterioEvaluado(
            id="INC-EDAD",
            tipo="inclusion",
            estado="sin_info",
            valor=None,
            cita=None,
            inicio=None,
            fin=None,
            confianza="baja",
            origen="reglas",
        )

    cita, c_ini, c_fin = verificada
    estado = (
        "cumple"
        if UMBRALES.edad_min <= edad <= UMBRALES.edad_max
        else "no_cumple"
    )
    return CriterioEvaluado(
        id="INC-EDAD",
        tipo="inclusion",
        estado=estado,
        valor=int(edad),
        cita=cita,
        inicio=c_ini,
        fin=c_fin,
        confianza="alta",
        origen="reglas",
    )
