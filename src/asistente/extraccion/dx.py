"""Extractor determinista para INC-DX y Diagnostico (CIE-10 E11)."""

from __future__ import annotations

from datetime import date
import re

from asistente.config import CIE10_DM2, FECHA_REFERENCIA, UMBRALES
from asistente.contrato import Confianza, CriterioEvaluado, Diagnostico, EstadoCriterio
from asistente.extraccion.negacion import (
    PATRON_MES_ANIO_ES,
    calcular_meses_diferencia,
    es_experimentador_no_paciente,
    es_hipotetico,
    esta_negado,
    limites_subsegmento,
    obtener_limites_clausula,
    parsear_mes_anio_es,
    verificar_y_extraer_clausula,
)

_PATRON_DM2 = re.compile(
    r"\b(?:"
    r"diabetes[ \t]+(?:mellitus[ \t]+)?tipo[ \t]*2|"
    r"DM[ \t]+tipo[ \t]*2|"
    r"DMT[ \t]*2|"
    r"DM[ \t]*II|"
    r"DM[ \t]*2|"
    r"E11(?:\.\d+)?"
    r")\b",
    re.IGNORECASE,
)

_PATRON_DM1 = re.compile(
    r"\b(?:"
    r"diabetes[ \t]+(?:mellitus[ \t]+)?tipo[ \t]*1|"
    r"DM[ \t]+tipo[ \t]*1|"
    r"DMT[ \t]*1|"
    r"DM[ \t]*1|"
    r"E10(?:\.\d+)?"
    r")\b",
    re.IGNORECASE,
)

_PATRON_GESTACIONAL = re.compile(
    r"\b(?:diabetes[ \t]+gestacional|DMG)\b",
    re.IGNORECASE,
)

_PATRON_PREDIABETES = re.compile(
    r"\b(?:pre[\-\s]?diabetes|intolerancia[ \t]+a[ \t]+la[ \t]+glucosa|glicemia[ \t]+de[ \t]+ayuno[ \t]+alterada)\b",
    re.IGNORECASE,
)

_PATRON_RECIEN_DX = re.compile(
    r"\b(?:reci[eé]n[ \t]+diagnosticad[oa]|de[ \t]+reciente[ \t]+diagn[oó]stico|"
    r"diagn[oó]stico[ \t]+reciente|debut[ \t]+reciente)\b",
    re.IGNORECASE,
)

_PATRON_HACE_ANIOS = re.compile(
    r"\b(?:desde[ \t]+hace|hace)[ \t]+(?P<n>\d+|un|una)[ \t]+años?\b|"
    r"\b(?P<n2>\d+|un|una)[ \t]+años?[ \t]+de[ \t]+evoluci[oó]n\b",
    re.IGNORECASE,
)

_PATRON_HACE_MESES = re.compile(
    r"\b(?:desde[ \t]+hace|hace)[ \t]+(?P<n>\d+|un|una)[ \t]+mes(?:es)?\b|"
    r"\b(?P<n2>\d+|un|una)[ \t]+mes(?:es)?[ \t]+de[ \t]+evoluci[oó]n\b",
    re.IGNORECASE,
)

_PATRON_SOLO_ANIO = re.compile(
    r"\b(?:desde|diagnosticad[oa][ \t]+en|en[ \t]+el[ \t]+año)[ \t]+(?P<anio>(?:19|20)\d{2})\b",
    re.IGNORECASE,
)

_PATRON_CONTINUACION_DX = re.compile(
    r"^[ \t]*(?:diagnosticad[oa]|desde|hace|reci[eé]n[ \t]+diagnosticad[oa]|de[ \t]+\d+)",
    re.IGNORECASE,
)


def _a_entero_es(valor: str) -> int:
    cf = valor.casefold()
    if cf in ("un", "una"):
        return 1
    return int(valor)


def _subsegmento_dx(texto: str, ini: int, fin: int) -> str:
    """Devuelve el subsegmento de DM2 y adjunta la coma siguiente si continúa la fecha."""
    _, c_fin = obtener_limites_clausula(texto, ini, fin)
    s_ini, s_fin = limites_subsegmento(texto, ini, fin)

    # Permitir "DM2, diagnosticada en mayo de 2022" sin capturar "DM2, HTA desde 2018".
    if s_fin < c_fin and texto[s_fin] == ",":
        sig_ini = s_fin + 1
        sig_fin = limites_subsegmento(texto, sig_ini, sig_ini)[1]
        if _PATRON_CONTINUACION_DX.search(texto[sig_ini:sig_fin]) is not None:
            s_fin = sig_fin

    return texto[s_ini:s_fin]


def _evaluar_antiguedad_dm2(
    segmento: str, fecha_referencia: date
) -> tuple[EstadoCriterio, int | None, Confianza]:
    """Calcula el estado temporal de DM2 a partir del subsegmento clínico."""
    if _PATRON_RECIEN_DX.search(segmento) is not None:
        return "no_cumple", None, "alta"

    m_mes_anio = PATRON_MES_ANIO_ES.search(segmento)
    if m_mes_anio is not None:
        parsed = parsear_mes_anio_es(m_mes_anio.group(0))
        if parsed is not None:
            anio, mes = parsed
            meses = calcular_meses_diferencia(anio, mes, fecha_referencia)
            if meses < 0:
                return "sin_info", None, "baja"
            if meses == UMBRALES.dm2_meses_min:
                # Mes frontera exacto (ej. diciembre de 2025 vs 2026-12-16) sin día.
                return "sin_info", meses, "baja"
            if meses > UMBRALES.dm2_meses_min:
                return "cumple", meses, "alta"
            return "no_cumple", meses, "alta"

    m_anios = _PATRON_HACE_ANIOS.search(segmento)
    if m_anios is not None:
        raw = m_anios.group("n") or m_anios.group("n2")
        meses = _a_entero_es(raw) * 12
        estado: EstadoCriterio = (
            "cumple" if meses >= UMBRALES.dm2_meses_min else "no_cumple"
        )
        return estado, meses, "alta"

    m_meses = _PATRON_HACE_MESES.search(segmento)
    if m_meses is not None:
        raw = m_meses.group("n") or m_meses.group("n2")
        meses = _a_entero_es(raw)
        estado = "cumple" if meses >= UMBRALES.dm2_meses_min else "no_cumple"
        return estado, meses, "alta"

    m_anio = _PATRON_SOLO_ANIO.search(segmento)
    if m_anio is not None:
        anio = int(m_anio.group("anio"))
        diff = fecha_referencia.year - anio
        if diff >= 2:
            return "cumple", None, "alta"
        if diff == 1:
            return "sin_info", None, "baja"
        if diff == 0:
            return "no_cumple", None, "alta"
        return "sin_info", None, "baja"

    return "sin_info", None, "baja"


def _buscar_validos(texto: str, patron: re.Pattern[str]) -> list[tuple[int, int]]:
    hallazgos: list[tuple[int, int]] = []
    for m in patron.finditer(texto):
        ini, fin = m.span()
        if es_experimentador_no_paciente(texto, ini, fin):
            continue
        if es_hipotetico(texto, ini, fin):
            continue
        if esta_negado(texto, ini, fin):
            continue
        hallazgos.append((ini, fin))
    return hallazgos


def extraer_dx(
    texto_redactado: str, fecha_referencia: date = FECHA_REFERENCIA
) -> tuple[CriterioEvaluado, Diagnostico | None]:
    """Extrae diagnóstico DM2/DM1/otros (INC-DX) y `Diagnostico` CIE-10 E11."""
    dm2_matches = _buscar_validos(texto_redactado, _PATRON_DM2)
    dm1_matches = _buscar_validos(texto_redactado, _PATRON_DM1)

    if dm2_matches and dm1_matches:
        return (
            CriterioEvaluado(
                id="INC-DX",
                tipo="inclusion",
                estado="sin_info",
                valor=None,
                cita=None,
                inicio=None,
                fin=None,
                confianza="baja",
                origen="reglas",
            ),
            None,
        )

    if dm2_matches:
        ini, fin = dm2_matches[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return (
                CriterioEvaluado(
                    id="INC-DX",
                    tipo="inclusion",
                    estado="sin_info",
                    valor=None,
                    cita=None,
                    inicio=None,
                    fin=None,
                    confianza="baja",
                    origen="reglas",
                ),
                None,
            )
        cita, c_ini, c_fin = verificada
        diagnostico = Diagnostico(
            cie10=CIE10_DM2,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
        )

        # Evaluar antigüedad sobre las menciones DM2; si una trae fecha clara, usarla.
        estado_final: EstadoCriterio = "sin_info"
        valor_final: int | None = None
        confianza_final: Confianza = "baja"
        cita_dx, ini_dx, fin_dx = cita, c_ini, c_fin
        encontro_info = False

        for m_ini, m_fin in dm2_matches:
            segmento = _subsegmento_dx(texto_redactado, m_ini, m_fin)
            estado, valor, conf = _evaluar_antiguedad_dm2(segmento, fecha_referencia)
            if estado != "sin_info" or valor is not None:
                verif_m = verificar_y_extraer_clausula(texto_redactado, m_ini, m_fin)
                if verif_m is None:
                    continue
                if not encontro_info:
                    estado_final, valor_final, confianza_final = estado, valor, conf
                    cita_dx, ini_dx, fin_dx = verif_m
                    encontro_info = True
                elif estado != estado_final and estado != "sin_info" and estado_final != "sin_info":
                    return (
                        CriterioEvaluado(
                            id="INC-DX",
                            tipo="inclusion",
                            estado="sin_info",
                            valor=None,
                            cita=None,
                            inicio=None,
                            fin=None,
                            confianza="baja",
                            origen="reglas",
                        ),
                        diagnostico,
                    )

        return (
            CriterioEvaluado(
                id="INC-DX",
                tipo="inclusion",
                estado=estado_final,
                valor=valor_final,
                cita=cita_dx,
                inicio=ini_dx,
                fin=fin_dx,
                confianza=confianza_final,
                origen="reglas",
            ),
            diagnostico,
        )

    if dm1_matches:
        ini, fin = dm1_matches[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return (
                CriterioEvaluado(
                    id="INC-DX",
                    tipo="inclusion",
                    estado="sin_info",
                    confianza="baja",
                    origen="reglas",
                ),
                None,
            )
        cita, c_ini, c_fin = verificada
        return (
            CriterioEvaluado(
                id="INC-DX",
                tipo="inclusion",
                estado="no_cumple",
                valor=None,
                cita=cita,
                inicio=c_ini,
                fin=c_fin,
                confianza="alta",
                origen="reglas",
            ),
            None,
        )

    otros_matches = _buscar_validos(
        texto_redactado, _PATRON_GESTACIONAL
    ) + _buscar_validos(texto_redactado, _PATRON_PREDIABETES)
    if otros_matches:
        ini, fin = sorted(otros_matches)[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return (
                CriterioEvaluado(
                    id="INC-DX",
                    tipo="inclusion",
                    estado="sin_info",
                    confianza="baja",
                    origen="reglas",
                ),
                None,
            )
        cita, c_ini, c_fin = verificada
        return (
            CriterioEvaluado(
                id="INC-DX",
                tipo="inclusion",
                estado="sin_info",
                valor=None,
                cita=cita,
                inicio=c_ini,
                fin=c_fin,
                confianza="baja",
                origen="reglas",
            ),
            None,
        )

    return (
        CriterioEvaluado(
            id="INC-DX",
            tipo="inclusion",
            estado="sin_info",
            valor=None,
            cita=None,
            inicio=None,
            fin=None,
            confianza="baja",
            origen="reglas",
        ),
        None,
    )
