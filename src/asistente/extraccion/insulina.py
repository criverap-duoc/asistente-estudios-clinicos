"""Extractor determinista para EXC-INSULINA."""

from __future__ import annotations

import re

from asistente.contrato import Confianza, CriterioEvaluado
from asistente.extraccion.negacion import (
    es_experimentador_no_paciente,
    es_hipotetico,
    es_historico_o_suspendido,
    esta_negado,
    tiene_doble_negacion,
    verificar_y_extraer_clausula,
)

_PATRON_INSULINA = re.compile(
    r"\b(?:"
    r"insulinoterapia|"
    r"insulinizad[oa]|"
    r"insulina(?:[ \t]+(?:glargina|detemir|degludec|NPH|regular|cristalina|"
    r"lispro|aspart|glulisina|basal|prandial|r[aá]pida|ultralenta|lenta|intermedia))?"
    r")\b|"
    r"\binsul\.(?:[ \t]+(?:glargina|detemir|degludec|NPH|regular|cristalina|"
    r"lispro|aspart|glulisina|basal|prandial|r[aá]pida|ultralenta|lenta|intermedia)\b)?",
    re.IGNORECASE,
)


def extraer_insulina(texto_redactado: str) -> CriterioEvaluado:
    """Extrae uso actual de insulina (EXC-INSULINA). `cumple` = exclusión presente."""
    afirmativos: list[tuple[int, int]] = []
    negativos: list[tuple[int, int]] = []
    suspendidos_hipoteticos: list[tuple[int, int]] = []
    familiares: list[tuple[int, int]] = []

    for m in _PATRON_INSULINA.finditer(texto_redactado):
        ini, fin = m.span()
        if es_experimentador_no_paciente(texto_redactado, ini, fin):
            familiares.append((ini, fin))
            continue
        if (
            es_historico_o_suspendido(texto_redactado, ini, fin)
            or es_hipotetico(texto_redactado, ini, fin)
        ):
            suspendidos_hipoteticos.append((ini, fin))
            continue

        if esta_negado(texto_redactado, ini, fin):
            negativos.append((ini, fin))
        else:
            afirmativos.append((ini, fin))

    # Si hay contradicción entre uso actual y negación explícita -> sin_info.
    if afirmativos and negativos:
        return CriterioEvaluado(
            id="EXC-INSULINA",
            tipo="exclusion",
            estado="sin_info",
            valor=None,
            cita=None,
            inicio=None,
            fin=None,
            confianza="baja",
            origen="reglas",
        )

    # Si coexiste un antecedente suspendido/hipotético sin uso actual afirmativo.
    if suspendidos_hipoteticos and not afirmativos:
        ini, fin = suspendidos_hipoteticos[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-INSULINA",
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
            id="EXC-INSULINA",
            tipo="exclusion",
            estado="sin_info",
            valor=None,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza="baja",
            origen="reglas",
        )

    if afirmativos:
        ini, fin = afirmativos[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-INSULINA",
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
        conf: Confianza = (
            "baja"
            if any(
                tiene_doble_negacion(texto_redactado, a_ini, a_fin)
                for a_ini, a_fin in afirmativos
            )
            else "alta"
        )
        return CriterioEvaluado(
            id="EXC-INSULINA",
            tipo="exclusion",
            estado="cumple",
            valor=None,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza=conf,
            origen="reglas",
        )

    if negativos:
        ini, fin = negativos[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-INSULINA",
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
            id="EXC-INSULINA",
            tipo="exclusion",
            estado="no_cumple",
            valor=None,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza="alta",
            origen="reglas",
        )

    if familiares:
        ini, fin = familiares[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is not None:
            cita, c_ini, c_fin = verificada
            return CriterioEvaluado(
                id="EXC-INSULINA",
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
        id="EXC-INSULINA",
        tipo="exclusion",
        estado="sin_info",
        valor=None,
        cita=None,
        inicio=None,
        fin=None,
        confianza="baja",
        origen="reglas",
    )
