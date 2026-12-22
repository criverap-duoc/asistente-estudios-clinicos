"""Extractor determinista para EXC-RENAL."""

from __future__ import annotations

import re

from asistente.config import UMBRALES
from asistente.contrato import CriterioEvaluado, EstadoCriterio
from asistente.extraccion.negacion import (
    alarma_tras_adversativa,
    es_experimentador_no_paciente,
    es_hipotetico,
    es_historico_o_suspendido,
    es_meta_u_objetivo,
    esta_negado,
    parsear_decimal_es,
    verificar_y_extraer_clausula,
)

_PATRON_VFG = re.compile(
    r"\b(?:VFG|eGFR|TFGe|TFG|filtraci[oó]n[ \t]+glomerular(?:[ \t]+estimada)?)"
    r"(?:[ \t]*(?:estimada|de|es|:|=))*[ \t]*"
    r"(?P<op><=|>=|<|>)?[ \t]*(?P<val>\d{1,3}(?:[.,]\d{1,2})?)"
    r"(?:[ \t]*mL/min(?:/1[.,]73[ \t]*m[²2])?)?",
    re.IGNORECASE,
)

_PATRON_ALARMA_RENAL = re.compile(
    r"creatinina[ \t]+(?:elevad|alta|aumentad)|proteinuria|albuminuria|nefropat|VFG[ \t]+(?:baja|disminuid|alterad)",
    re.IGNORECASE,
)

_PATRON_RENAL_GRAVE = re.compile(
    r"\b(?:"
    r"insuficiencia[ \t]+renal[ \t]+(?:cr[oó]nica[ \t]+)?(?:grave|severa|avanzada)|"
    r"enfermedad[ \t]+renal[ \t]+(?:cr[oó]nica[ \t]+)?(?:grave|severa|terminal|etapa[ \t]*[45])|"
    r"ERC[ \t]+(?:etapa|estadio|G)[ \t]*[45]|"
    r"hemodi[aá]lisis|"
    r"di[aá]lisis"
    r")\b",
    re.IGNORECASE,
)

_PATRON_RENAL_NORMAL_LEVE = re.compile(
    r"\b(?:"
    r"funci[oó]n[ \t]+renal[ \t]+(?:normal|conservada|preservada)|"
    r"ERC[ \t]+(?:etapa|estadio|G)[ \t]*[123][ab]?|"
    r"sin[ \t]+insuficiencia[ \t]+renal"
    r")\b",
    re.IGNORECASE,
)


def _valor_numerico(raw: str) -> int | float:
    numero = parsear_decimal_es(raw)
    if "," not in raw and "." not in raw:
        return int(numero)
    return int(numero) if numero.is_integer() and raw.endswith((".0", ",0")) else float(numero)


def _evaluar_vfg(op: str | None, val: float) -> EstadoCriterio | None:
    umbral = UMBRALES.vfg_exclusion_menor_a
    if op == "<":
        return "cumple" if val <= umbral else None
    if op == "<=":
        return "cumple" if val < umbral else None
    if op == ">":
        return "no_cumple" if val >= umbral else None
    if op == ">=":
        return "no_cumple" if val >= umbral else None
    return "cumple" if val < umbral else "no_cumple"


def extraer_renal(texto_redactado: str) -> CriterioEvaluado:
    """Extrae EXC-RENAL usando VFG/eGFR/TFG o términos cualitativos verificados."""
    # (estado, valor, ini, fin)
    cuantitativos: list[tuple[EstadoCriterio, int | float | None, int, int]] = []
    # (estado, ini, fin)
    cualitativos: list[tuple[EstadoCriterio, int, int]] = []

    for m in _PATRON_VFG.finditer(texto_redactado):
        ini, fin = m.span()
        if es_experimentador_no_paciente(texto_redactado, ini, fin):
            continue
        if es_hipotetico(texto_redactado, ini, fin):
            continue
        if es_meta_u_objetivo(texto_redactado, ini, fin):
            continue
        if es_historico_o_suspendido(texto_redactado, ini, fin):
            continue

        raw_val = m.group("val")
        op = m.group("op")
        val_float = parsear_decimal_es(raw_val)
        estado = _evaluar_vfg(op, val_float)
        if estado is None:
            continue
        valor: int | float | None = None if op in ("<", "<=", ">", ">=") else _valor_numerico(raw_val)
        cuantitativos.append((estado, valor, ini, fin))

    for m in _PATRON_RENAL_GRAVE.finditer(texto_redactado):
        ini, fin = m.span()
        if es_experimentador_no_paciente(texto_redactado, ini, fin):
            continue
        if es_hipotetico(texto_redactado, ini, fin):
            continue
        if es_historico_o_suspendido(texto_redactado, ini, fin):
            continue
        estado_cual: EstadoCriterio = (
            "no_cumple" if esta_negado(texto_redactado, ini, fin) else "cumple"
        )
        cualitativos.append((estado_cual, ini, fin))

    for m in _PATRON_RENAL_NORMAL_LEVE.finditer(texto_redactado):
        ini, fin = m.span()
        if es_experimentador_no_paciente(texto_redactado, ini, fin):
            continue
        if es_hipotetico(texto_redactado, ini, fin):
            continue
        if es_historico_o_suspendido(texto_redactado, ini, fin):
            continue
        # 'sin insuficiencia renal' ya es negativo en sí mismo.
        if m.group(0).casefold().startswith("sin"):
            cualitativos.append(("no_cumple", ini, fin))
        elif not esta_negado(texto_redactado, ini, fin):
            cualitativos.append(("no_cumple", ini, fin))

    estados_todos = {c[0] for c in cuantitativos} | {c[0] for c in cualitativos}
    if len(estados_todos) > 1:
        return CriterioEvaluado(
            id="EXC-RENAL",
            tipo="exclusion",
            estado="sin_info",
            valor=None,
            cita=None,
            inicio=None,
            fin=None,
            confianza="baja",
            origen="reglas",
        )

    if cuantitativos:
        estado, valor, ini, fin = cuantitativos[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-RENAL",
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
        if estado == "no_cumple" and alarma_tras_adversativa(
            texto_redactado, fin, _PATRON_ALARMA_RENAL
        ):
            return CriterioEvaluado(
                id="EXC-RENAL",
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
            id="EXC-RENAL",
            tipo="exclusion",
            estado=estado,
            valor=valor,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza="alta",
            origen="reglas",
        )

    if cualitativos:
        estado, ini, fin = cualitativos[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-RENAL",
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
        if estado == "no_cumple" and alarma_tras_adversativa(
            texto_redactado, fin, _PATRON_ALARMA_RENAL
        ):
            return CriterioEvaluado(
                id="EXC-RENAL",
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
            id="EXC-RENAL",
            tipo="exclusion",
            estado=estado,
            valor=None,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza="alta",
            origen="reglas",
        )

    return CriterioEvaluado(
        id="EXC-RENAL",
        tipo="exclusion",
        estado="sin_info",
        valor=None,
        cita=None,
        inicio=None,
        fin=None,
        confianza="baja",
        origen="reglas",
    )
