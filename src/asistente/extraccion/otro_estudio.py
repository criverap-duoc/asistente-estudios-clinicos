"""Extractor determinista para EXC-OTRO-ESTUDIO."""

from __future__ import annotations

from datetime import date
import re

from asistente.config import FECHA_REFERENCIA, UMBRALES
from asistente.contrato import Confianza, CriterioEvaluado, EstadoCriterio
from asistente.extraccion.negacion import (
    PATRON_MES_ANIO_ES,
    calcular_meses_diferencia,
    es_experimentador_no_paciente,
    es_hipotetico,
    esta_negado,
    obtener_limites_clausula,
    parsear_mes_anio_es,
    verificar_y_extraer_clausula,
)

_PATRON_ESTUDIO = re.compile(
    r"\b(?:"
    r"otros?[ \t]+estudios?(?:[ \t]+cl[ií]nicos?)?|"
    r"estudios?[ \t]+cl[ií]nicos?|"
    r"ensayos?[ \t]+cl[ií]nicos?|"
    r"protocolos?(?:[ \t]+de[ \t]+investigaci[oó]n|[ \t]+cl[ií]nicos?)?|"
    r"estudio(?:[ \t]+[A-Z]{2,6}\-\d{1,4})?"
    r")\b",
    re.IGNORECASE,
)

_PATRON_ACTIVO = re.compile(
    r"\b(?:participa[ \t]+actualmente|en[ \t]+curso|activ[oa][ \t]+en|"
    r"incluid[oa][ \t]+en|enrolad[oa][ \t]+en|actualmente[ \t]+en)\b",
    re.IGNORECASE,
)

_PATRON_FIN_FECHA = re.compile(
    r"\b(?:termin[oó]|terminad[oa]|finaliz[oó]|finalizad[oa]|concluy[oó]|concluid[oa]|"
    r"culmin[oó]|egres[oó]|sali[oó]|hasta)"
    r"[ \t]+(?:en[ \t]+|el[ \t]+)?",
    re.IGNORECASE,
)

_PATRON_HACE_MESES = re.compile(
    r"\bhace[ \t]+(?P<n>\d+|un|una)[ \t]+(?P<unidad>mes(?:es)?|años?)\b",
    re.IGNORECASE,
)

_PATRON_PARTICIPACION_PREVIA = re.compile(
    r"\b(?:particip[oó]|previ[oa]|anterior|termin[oó]|finaliz[oó]|concluy[oó])\b",
    re.IGNORECASE,
)

_PATRON_CONTEXTO_CLINICO = re.compile(
    r"\b(?:participa|particip[oó]|participaci[oó]n|incluid[oa]|enrolad[oa]|"
    r"activ[oa]|otros?[ \t]+estudios?|estudios?[ \t]+cl[ií]nicos?|"
    r"ensayos?[ \t]+cl[ií]nicos?|protocolos?|en[ \t]+curso)\b",
    re.IGNORECASE,
)


def _a_entero_es(valor: str) -> int:
    return 1 if valor.casefold() in ("un", "una") else int(valor)


def extraer_otro_estudio(
    texto_redactado: str, fecha_referencia: date = FECHA_REFERENCIA
) -> CriterioEvaluado:
    """Extrae EXC-OTRO-ESTUDIO (últimos 6 meses). `cumple` = exclusión presente."""
    # (estado, valor, conf, ini, fin)
    hallazgos: list[tuple[EstadoCriterio, int | None, Confianza, int, int]] = []
    ambiguos: list[tuple[int, int]] = []

    for m in _PATRON_ESTUDIO.finditer(texto_redactado):
        ini, fin = m.span()
        c_ini, c_fin = obtener_limites_clausula(texto_redactado, ini, fin)
        clausula = texto_redactado[c_ini:c_fin]

        # Evitar falsos positivos con la palabra genérica "estudio" (p. ej. "estudio de imagen").
        if _PATRON_CONTEXTO_CLINICO.search(clausula) is None:
            continue
        if es_experimentador_no_paciente(texto_redactado, ini, fin):
            ambiguos.append((ini, fin))
            continue
        if es_hipotetico(texto_redactado, ini, fin):
            ambiguos.append((ini, fin))
            continue

        # 1) Negación explícita (ej. "No participa en otros estudios clínicos").
        if esta_negado(texto_redactado, ini, fin):
            hallazgos.append(("no_cumple", None, "alta", ini, fin))
            continue

        # 2) Fecha explícita de término / finalización en la cláusula.
        m_fin = _PATRON_FIN_FECHA.search(clausula)
        if m_fin is not None:
            m_fecha = PATRON_MES_ANIO_ES.search(clausula[m_fin.end() :])
            if m_fecha is not None:
                parsed = parsear_mes_anio_es(m_fecha.group(0))
                if parsed is not None:
                    anio, mes = parsed
                    meses = calcular_meses_diferencia(anio, mes, fecha_referencia)
                    if meses < 0:
                        ambiguos.append((ini, fin))
                    elif meses == UMBRALES.otro_estudio_meses:
                        hallazgos.append(("sin_info", meses, "baja", ini, fin))
                    elif meses < UMBRALES.otro_estudio_meses:
                        hallazgos.append(("cumple", meses, "alta", ini, fin))
                    else:
                        hallazgos.append(("no_cumple", meses, "alta", ini, fin))
                    continue

        # 3) Duración relativa ("hace N meses/años").
        m_hace = _PATRON_HACE_MESES.search(clausula)
        if m_hace is not None:
            n = _a_entero_es(m_hace.group("n"))
            unidad = m_hace.group("unidad").casefold()
            meses = n * 12 if unidad.startswith("año") else n
            if meses == UMBRALES.otro_estudio_meses:
                hallazgos.append(("sin_info", meses, "baja", ini, fin))
            elif meses < UMBRALES.otro_estudio_meses:
                hallazgos.append(("cumple", meses, "alta", ini, fin))
            else:
                hallazgos.append(("no_cumple", meses, "alta", ini, fin))
            continue

        # 4) Participación actual.
        if _PATRON_ACTIVO.search(clausula) is not None:
            hallazgos.append(("cumple", None, "alta", ini, fin))
            continue

        # 5) Participación previa sin fecha.
        if _PATRON_PARTICIPACION_PREVIA.search(clausula) is not None:
            ambiguos.append((ini, fin))
            continue

    if hallazgos:
        estados_decididos = {h[0] for h in hallazgos if h[0] in ("cumple", "no_cumple")}
        if len(estados_decididos) > 1:
            return CriterioEvaluado(
                id="EXC-OTRO-ESTUDIO",
                tipo="exclusion",
                estado="sin_info",
                valor=None,
                cita=None,
                inicio=None,
                fin=None,
                confianza="baja",
                origen="reglas",
            )
        estado, valor, conf, ini, fin = hallazgos[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-OTRO-ESTUDIO",
                tipo="exclusion",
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
            id="EXC-OTRO-ESTUDIO",
            tipo="exclusion",
            estado=estado,
            valor=valor,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza=conf,
            origen="reglas",
        )

    if ambiguos:
        ini, fin = ambiguos[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is not None:
            cita, c_ini, c_fin = verificada
            return CriterioEvaluado(
                id="EXC-OTRO-ESTUDIO",
                tipo="exclusion",
                estado="sin_info",
                valor=None,
                cita=cita,
                inicio=c_ini,
                fin=c_fin,
                confianza="baja",
                origen="reglas",
            )

    return CriterioEvaluado(
        id="EXC-OTRO-ESTUDIO",
        tipo="exclusion",
        estado="sin_info",
        valor=None,
        cita=None,
        inicio=None,
        fin=None,
        confianza="baja",
        origen="reglas",
    )
