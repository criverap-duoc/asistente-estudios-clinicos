"""Extractor determinista para INC-HBA1C."""

from __future__ import annotations

import re

from asistente.config import UMBRALES
from asistente.contrato import CriterioEvaluado, EstadoCriterio
from asistente.extraccion.negacion import (
    es_experimentador_no_paciente,
    es_hipotetico,
    es_meta_u_objetivo,
    limites_subsegmento,
    parsear_decimal_es,
    verificar_y_extraer_clausula,
)

_PATRON_HBA1C = re.compile(
    r"\b(?:hemoglobina[ \t]+glic(?:osilad|ad)a|Hb[ \t]*A1c|A1c)\b|\bhemogl\.[ \t]*glic\.",
    re.IGNORECASE,
)

_PATRON_VALOR_HBA1C = re.compile(
    r"^(?:[ \t]*(?:[:=]|de|en|es|actual|reciente|[uú]ltima|ultima|previa|anterior|pasada|antigua))*"
    r"[ \t]*(?P<val>\d{1,2}(?:[.,]\d{1,2})?)(?P<pct>[ \t]*(?:%|por[ \t]*ciento))?",
    re.IGNORECASE,
)

_PATRON_UNIDAD_EXCLUIDA = re.compile(
    r"^[ \t]*(?:mg/dL|mmol/mol|mL/min|UI|años?|mes(?:es)?|semanas?|d[ií]as?)\b",
    re.IGNORECASE,
)

_PATRON_MMOL_MOL = re.compile(
    r"\d+(?:[.,]\d+)?[ \t]*mmol/mol\b",
    re.IGNORECASE,
)

_PATRON_PENDIENTE = re.compile(
    r"\b(?:pendiente|solicitad[oa]|sin[ \t]+resultado|en[ \t]+espera|"
    r"no[ \t]+disponible|no[ \t]+realizad[oa]|no[ \t]+informad[oa])\b",
    re.IGNORECASE,
)

_PATRON_HIST_PRE = re.compile(
    r"\b(?:previ[oa]s?|anterior(?:es)?|pasad[oa]s?|antigu[oa]|"
    r"hace[ \t]+(?:\d+|un|una)[ \t]+(?:mes(?:es)?|años?))\b",
    re.IGNORECASE,
)

_PATRON_HIST_POST = re.compile(
    r"^[ \t]*(?:\([ \t]*(?:previa|anterior|hace[ \t]+[^)]+)\)|"
    r"(?:previa|anterior|pasad[oa]|antigu[oa]|"
    r"hace[ \t]+(?:\d+|un|una)[ \t]+(?:mes(?:es)?|años?))\b)",
    re.IGNORECASE,
)

_PATRON_ACTUAL = re.compile(
    r"\b(?:actual|hoy|reciente|[uú]ltima|ultima)\b",
    re.IGNORECASE,
)

_PATRON_PREFIJO_NO_VALOR = re.compile(
    r"\b(?:en|cada|hace)[ \t]+$",
    re.IGNORECASE,
)


def _limites_segmento_local(texto: str, ini: int, fin: int) -> tuple[int, int]:
    """Acota al subsegmento separado por comas no decimales alrededor de la mención."""
    return limites_subsegmento(texto, ini, fin)


def _es_hba1c_historica(texto: str, ini_term: int, fin_val: int) -> bool:
    """Evalúa si esta mención específica es histórica sin contagiarse de paréntesis."""
    s_ini, s_fin = _limites_segmento_local(texto, ini_term, fin_val)
    # Ventana previa antes del término, sin cruzar otro paréntesis/actual.
    pre_ini = max(s_ini, ini_term - 30)
    prefijo = texto[pre_ini:ini_term]
    if _PATRON_HIST_PRE.search(prefijo) is not None and _PATRON_ACTUAL.search(prefijo) is None:
        return True
    # Ventana entre término y valor.
    entre = texto[ini_term:fin_val]
    if _PATRON_HIST_PRE.search(entre) is not None and _PATRON_ACTUAL.search(entre) is None:
        return True
    # Ventana inmediatamente posterior al valor (antes de coma o 'actual'/'hoy').
    post_fin = min(s_fin, fin_val + 30)
    sufijo = texto[fin_val:post_fin]
    if _PATRON_HIST_POST.search(sufijo) is not None:
        return True
    return False


def _estado_hba1c(valor: float) -> EstadoCriterio:
    return (
        "cumple"
        if UMBRALES.hba1c_min <= valor <= UMBRALES.hba1c_max
        else "no_cumple"
    )


def extraer_hba1c(texto_redactado: str) -> CriterioEvaluado:
    """Extrae HbA1c actual (INC-HBA1C) evitando metas, glicemia, mmol/mol e históricos."""
    # (valor, ini_term, fin_match)
    actuales: list[tuple[float, int, int]] = []
    mmol_matches: list[tuple[int, int]] = []
    pendiente_matches: list[tuple[int, int]] = []

    for m in _PATRON_HBA1C.finditer(texto_redactado):
        ini, fin = m.span()
        if es_experimentador_no_paciente(texto_redactado, ini, fin):
            continue
        if es_hipotetico(texto_redactado, ini, fin):
            continue
        if es_meta_u_objetivo(texto_redactado, ini, fin):
            continue

        _, s_fin = _limites_segmento_local(texto_redactado, ini, fin)
        # N-4: permitir ':' inmediatamente tras el término (p. ej. "HbA1c: 8,4 %").
        if (
            s_fin < len(texto_redactado)
            and texto_redactado[s_fin] == ":"
            and not texto_redactado[fin:s_fin].strip()
        ):
            _, s_fin = _limites_segmento_local(texto_redactado, s_fin + 1, s_fin + 1)
        # No cruzar hacia otro 'HbA1c' / 'A1c' / 'glicemia' en el mismo subsegmento.
        cola = texto_redactado[fin:s_fin]
        m_sig_hba = _PATRON_HBA1C.search(cola)
        if m_sig_hba is not None:
            cola = cola[: m_sig_hba.start()]

        if _PATRON_MMOL_MOL.search(cola) is not None:
            m_mm = _PATRON_MMOL_MOL.search(cola)
            assert m_mm is not None
            mmol_matches.append((ini, fin + m_mm.end()))
            continue

        if _PATRON_PENDIENTE.search(cola) is not None:
            m_pend = _PATRON_PENDIENTE.search(cola)
            assert m_pend is not None
            pendiente_matches.append((ini, fin + m_pend.end()))
            continue

        m_val = _PATRON_VALOR_HBA1C.match(cola)
        if m_val is None:
            continue

        # Rechazar unidades distintas a % (p. ej. mg/dL, meses, años).
        cola_despues_val = cola[m_val.end() :]
        if (
            not m_val.group("pct")
            and "." not in m_val.group("val")
            and "," not in m_val.group("val")
            and re.match(r"[ \t]*[.,][ \t]*\d", texto_redactado[fin + m_val.end() :])
        ):
            continue
        if not m_val.group("pct") and _PATRON_UNIDAD_EXCLUIDA.match(cola_despues_val):
            continue
        if not m_val.group("pct"):
            antes_num = cola[: m_val.start("val")]
            if _PATRON_PREFIJO_NO_VALOR.search(antes_num) is not None:
                continue

        valor = parsear_decimal_es(m_val.group("val"))
        if not (3.0 <= valor <= 25.0):
            continue

        fin_val = fin + m_val.end()
        if _es_hba1c_historica(texto_redactado, ini, fin_val):
            continue

        actuales.append((valor, ini, fin_val))

    if actuales:
        estados = {_estado_hba1c(v) for v, _, _ in actuales}
        if len(estados) > 1:
            return CriterioEvaluado(
                id="INC-HBA1C",
                tipo="inclusion",
                estado="sin_info",
                valor=None,
                cita=None,
                inicio=None,
                fin=None,
                confianza="baja",
                origen="reglas",
            )
        valores_distintos = {v for v, _, _ in actuales}
        valor, ini, fin = actuales[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="INC-HBA1C",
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
        return CriterioEvaluado(
            id="INC-HBA1C",
            tipo="inclusion",
            estado=_estado_hba1c(valor),
            valor=float(valor),
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza="alta" if len(valores_distintos) == 1 else "media",
            origen="reglas",
        )

    for lista_sin_info in (mmol_matches, pendiente_matches):
        if lista_sin_info:
            ini, fin = lista_sin_info[0]
            verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
            if verificada is not None:
                cita, c_ini, c_fin = verificada
                return CriterioEvaluado(
                    id="INC-HBA1C",
                    tipo="inclusion",
                    estado="sin_info",
                    valor=None,
                    cita=cita,
                    inicio=c_ini,
                    fin=c_fin,
                    confianza="baja",
                    origen="reglas",
                )
            return CriterioEvaluado(
                id="INC-HBA1C",
                tipo="inclusion",
                estado="sin_info",
                valor=None,
                cita=None,
                inicio=None,
                fin=None,
                confianza="baja",
                origen="reglas",
            )

    return CriterioEvaluado(
        id="INC-HBA1C",
        tipo="inclusion",
        estado="sin_info",
        valor=None,
        cita=None,
        inicio=None,
        fin=None,
        confianza="baja",
        origen="reglas",
    )
