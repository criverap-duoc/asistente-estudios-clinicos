"""Extractor determinista para EXC-EMBARAZO."""

from __future__ import annotations

import re

from asistente.config import UMBRALES
from asistente.contrato import Confianza, CriterioEvaluado
from asistente.extraccion.negacion import (
    alarma_tras_adversativa,
    es_experimentador_no_paciente,
    es_hipotetico,
    es_historico_o_suspendido,
    esta_negado,
    tiene_doble_negacion,
    verificar_y_extraer_clausula,
)

_PATRON_DIABETES_GESTACIONAL = re.compile(
    r"\bdiabetes[ \t]+gestacional\b",
    re.IGNORECASE,
)

_PATRON_TEST_EMBARAZO = re.compile(
    r"\b(?:test|prueba|bhcg|[βb]\-?hcg|hcg)[ \t]+de[ \t]+embarazo[ \t]+(?P<res>positiv[oa]|negativ[oa])\b",
    re.IGNORECASE,
)

_PATRON_SEMANAS_GESTACION = re.compile(
    r"\b(?:embarazo[ \t]+de[ \t]+(?P<sem1>\d{1,2})[ \t]+semanas?|"
    r"(?P<sem2>\d{1,2})[ \t]+semanas?[ \t]+de[ \t]+(?:gestaci[oó]n|embarazo))\b",
    re.IGNORECASE,
)

_PATRON_EMBARAZO_GRAL = re.compile(
    r"\b(?:cursa[ \t]+(?:un[ \t]+)?embarazo|embarazad[oa]|gestante|embarazo)\b|\bemb\.",
    re.IGNORECASE,
)

_PATRON_ALARMA_EMBARAZO = re.compile(
    r"retraso[ \t]+menstrual|amenorrea|atraso|beta[- ]?hcg|gestaci",
    re.IGNORECASE,
)


def _solapa(inicio: int, fin: int, spans: list[tuple[int, int]]) -> bool:
    return any(inicio < s_fin and s_ini < fin for s_ini, s_fin in spans)


def _detectar_menciones(
    texto: str,
) -> list[tuple[bool, int | None, int, int]]:
    """Devuelve menciones explícitas válidas: `(es_positivo, semanas, ini, fin)`."""
    spans_dmg = [m.span() for m in _PATRON_DIABETES_GESTACIONAL.finditer(texto)]
    usados: list[tuple[int, int]] = []
    menciones: list[tuple[bool, int | None, int, int]] = []

    for m in _PATRON_TEST_EMBARAZO.finditer(texto):
        ini, fin = m.span()
        if _solapa(ini, fin, spans_dmg):
            continue
        if es_experimentador_no_paciente(texto, ini, fin):
            continue
        if es_hipotetico(texto, ini, fin):
            continue
        if es_historico_o_suspendido(texto, ini, fin):
            continue
        res = m.group("res").casefold()
        positivo = res.startswith("positiv")
        usados.append((ini, fin))
        menciones.append((positivo, None, ini, fin))

    for m in _PATRON_SEMANAS_GESTACION.finditer(texto):
        ini, fin = m.span()
        if _solapa(ini, fin, usados) or _solapa(ini, fin, spans_dmg):
            continue
        if es_experimentador_no_paciente(texto, ini, fin):
            continue
        if es_hipotetico(texto, ini, fin):
            continue
        if es_historico_o_suspendido(texto, ini, fin):
            continue
        sem = int(m.group("sem1") or m.group("sem2"))
        negado = esta_negado(texto, ini, fin)
        usados.append((ini, fin))
        menciones.append((not negado, None if negado else sem, ini, fin))

    for m in _PATRON_EMBARAZO_GRAL.finditer(texto):
        ini, fin = m.span()
        if _solapa(ini, fin, usados) or _solapa(ini, fin, spans_dmg):
            continue
        if es_experimentador_no_paciente(texto, ini, fin):
            continue
        if es_hipotetico(texto, ini, fin):
            continue
        if es_historico_o_suspendido(texto, ini, fin):
            continue
        negado = esta_negado(texto, ini, fin)
        usados.append((ini, fin))
        menciones.append((not negado, None, ini, fin))

    return menciones


def extraer_embarazo(
    texto_redactado: str,
    sexo_biologico_codigo: int,
    edad_valor: int | None,
    edad_confianza: Confianza,
) -> CriterioEvaluado:
    """Extrae EXC-EMBARAZO combinando texto explícito, sexo biológico N231 y edad."""
    menciones = _detectar_menciones(texto_redactado)

    # Hombre (código N231 = 1) o sexo en UMBRALES.sexos_embarazo_no_aplica.
    if sexo_biologico_codigo in UMBRALES.sexos_embarazo_no_aplica:
        if not menciones:
            return CriterioEvaluado(
                id="EXC-EMBARAZO",
                tipo="exclusion",
                estado="no_aplica",
                valor=None,
                cita=None,
                inicio=None,
                fin=None,
                confianza="alta",
                origen="campo",
            )
        # Mención explícita contradictoria con sexo biológico masculino.
        _, _, ini, fin = menciones[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-EMBARAZO",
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
            id="EXC-EMBARAZO",
            tipo="exclusion",
            estado="sin_info",
            valor=None,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza="baja",
            origen="reglas",
        )

    # Si hay mención explícita (mujer u otros códigos).
    if menciones:
        polaridades = {m[0] for m in menciones}
        if len(polaridades) > 1:
            return CriterioEvaluado(
                id="EXC-EMBARAZO",
                tipo="exclusion",
                estado="sin_info",
                valor=None,
                cita=None,
                inicio=None,
                fin=None,
                confianza="baja",
                origen="reglas",
            )
        positivo, semanas, ini, fin = menciones[0]
        verificada = verificar_y_extraer_clausula(texto_redactado, ini, fin)
        if verificada is None:
            return CriterioEvaluado(
                id="EXC-EMBARAZO",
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
        if not positivo and alarma_tras_adversativa(
            texto_redactado, fin, _PATRON_ALARMA_EMBARAZO
        ):
            return CriterioEvaluado(
                id="EXC-EMBARAZO",
                tipo="exclusion",
                estado="sin_info",
                valor=None,
                cita=cita,
                inicio=c_ini,
                fin=c_fin,
                confianza="baja",
                origen="reglas",
            )
        conf: Confianza = (
            "baja"
            if positivo
            and any(
                tiene_doble_negacion(texto_redactado, m_ini, m_fin)
                for m_pos, _, m_ini, m_fin in menciones
                if m_pos
            )
            else "alta"
        )
        return CriterioEvaluado(
            id="EXC-EMBARAZO",
            tipo="exclusion",
            estado="cumple" if positivo else "no_cumple",
            valor=int(semanas) if semanas is not None else None,
            cita=cita,
            inicio=c_ini,
            fin=c_fin,
            confianza=conf,
            origen="reglas",
        )

    # Mujer (código N231 = 2) sin mención explícita.
    if sexo_biologico_codigo == 2:
        if (
            edad_valor is not None
            and edad_valor > UMBRALES.embarazo_no_aplica_mayor_a
            and edad_confianza == "alta"
        ):
            return CriterioEvaluado(
                id="EXC-EMBARAZO",
                tipo="exclusion",
                estado="no_aplica",
                valor=None,
                cita=None,
                inicio=None,
                fin=None,
                confianza="alta",
                origen="derivado",
            )
        return CriterioEvaluado(
            id="EXC-EMBARAZO",
            tipo="exclusion",
            estado="sin_info",
            valor=None,
            cita=None,
            inicio=None,
            fin=None,
            confianza="baja",
            origen="reglas",
        )

    # Otros códigos (3, 93, 99, etc.) sin mención explícita.
    return CriterioEvaluado(
        id="EXC-EMBARAZO",
        tipo="exclusion",
        estado="sin_info",
        valor=None,
        cita=None,
        inicio=None,
        fin=None,
        confianza="baja",
        origen="reglas",
    )
