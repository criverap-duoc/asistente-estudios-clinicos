"""Baseline simple de palabras clave (sin negación ni contexto) para EST-01."""

from __future__ import annotations

from collections.abc import Sequence
import re

from asistente.config import CRITERIOS_POR_ID, CriterioId, UMBRALES
from asistente.contrato import (
    CriterioEvaluado,
    EstadoCriterio,
    ResultadoPacienteOut,
)
from asistente.decision import decidir
from asistente.evidencia import verificar_cita_literal

_RE_EDAD = re.compile(r"(\d+)\s*años", re.IGNORECASE)
_RE_DX = re.compile(r"diabetes", re.IGNORECASE)
_RE_HBA1C = re.compile(
    r"(?:HbA1c|hemoglobina\s+glicosilada)\s*[:=]?\s*(\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)
_RE_EMBARAZO = re.compile(r"embaraz\w*", re.IGNORECASE)
_RE_RENAL = re.compile(r"insuficiencia\s+renal|di[áa]lisis", re.IGNORECASE)
_RE_INSULINA = re.compile(r"insulina", re.IGNORECASE)
_RE_OTRO_ESTUDIO = re.compile(r"estudio\w*", re.IGNORECASE)


def _criterio_desde_match(
    criterio_id: CriterioId,
    texto: str,
    match: re.Match[str] | None,
    estado: EstadoCriterio,
    valor: int | float | bool | None = None,
) -> CriterioEvaluado:
    """Construye un CriterioEvaluado verificando la cita literal si hubo match."""
    tipo = CRITERIOS_POR_ID[criterio_id].tipo
    if match is not None:
        cita, inicio, fin = match.group(0), match.start(), match.end()
        if verificar_cita_literal(texto, cita, inicio, fin):
            return CriterioEvaluado(
                id=criterio_id,
                tipo=tipo,
                estado=estado,
                valor=valor,
                cita=cita,
                inicio=inicio,
                fin=fin,
                confianza="alta",
                origen="reglas",
            )
        return CriterioEvaluado(
            id=criterio_id,
            tipo=tipo,
            estado="sin_info",
            valor=None,
            confianza="baja",
            origen="reglas",
        )
    confianza = "baja" if estado == "sin_info" else "alta"
    return CriterioEvaluado(
        id=criterio_id,
        tipo=tipo,
        estado=estado,
        valor=valor,
        confianza=confianza,
        origen="reglas",
    )


def evaluar_nota_baseline(
    nota_id: str,
    paciente: str,
    texto_redactado: str,
) -> ResultadoPacienteOut:
    """Evalúa una nota ya redactada con reglas ingenuas de palabras clave."""
    m_edad = _RE_EDAD.search(texto_redactado)
    if m_edad:
        edad_val = int(m_edad.group(1))
        estado_edad: EstadoCriterio = (
            "cumple" if UMBRALES.edad_min <= edad_val <= UMBRALES.edad_max else "no_cumple"
        )
        c_edad = _criterio_desde_match("INC-EDAD", texto_redactado, m_edad, estado_edad, edad_val)
    else:
        c_edad = _criterio_desde_match("INC-EDAD", texto_redactado, None, "sin_info")

    m_dx = _RE_DX.search(texto_redactado)
    c_dx = _criterio_desde_match(
        "INC-DX", texto_redactado, m_dx, "cumple" if m_dx else "sin_info", bool(m_dx) if m_dx else None
    )

    m_hba1c = _RE_HBA1C.search(texto_redactado)
    if m_hba1c:
        hba1c_val = float(m_hba1c.group(1).replace(",", "."))
        estado_hba1c: EstadoCriterio = (
            "cumple"
            if UMBRALES.hba1c_min <= hba1c_val <= UMBRALES.hba1c_max
            else "no_cumple"
        )
        c_hba1c = _criterio_desde_match(
            "INC-HBA1C", texto_redactado, m_hba1c, estado_hba1c, hba1c_val
        )
    else:
        c_hba1c = _criterio_desde_match("INC-HBA1C", texto_redactado, None, "sin_info")

    exclusiones = (
        ("EXC-EMBARAZO", _RE_EMBARAZO.search(texto_redactado)),
        ("EXC-RENAL", _RE_RENAL.search(texto_redactado)),
        ("EXC-INSULINA", _RE_INSULINA.search(texto_redactado)),
        ("EXC-OTRO-ESTUDIO", _RE_OTRO_ESTUDIO.search(texto_redactado)),
    )
    criterios = [c_edad, c_dx, c_hba1c]
    for crit_id, match in exclusiones:
        criterios.append(
            _criterio_desde_match(
                crit_id,  # type: ignore[arg-type]
                texto_redactado,
                match,
                "cumple" if match else "no_cumple",
                bool(match),
            )
        )

    resultado, faltantes = decidir(criterios)
    return ResultadoPacienteOut(
        nota_id=nota_id,
        paciente=paciente,
        bloqueada=False,
        motivo_bloqueo=None,
        resultado=resultado,
        diagnostico=None,
        criterios=criterios,
        faltantes=faltantes,
        aviso=None,
        pii=None,
        texto_redactado=texto_redactado,
    )


def evaluar_baseline(
    pacientes_redactados: Sequence[ResultadoPacienteOut],
) -> list[ResultadoPacienteOut]:
    """Ejecuta el baseline únicamente sobre salidas ya redactadas y no bloqueadas."""
    salidas: list[ResultadoPacienteOut] = []
    for p in pacientes_redactados:
        if p.bloqueada or p.texto_redactado is None:
            salidas.append(
                ResultadoPacienteOut(
                    nota_id=p.nota_id,
                    paciente=p.paciente,
                    bloqueada=True,
                    motivo_bloqueo=p.motivo_bloqueo or "ERROR_PROCESAMIENTO",
                    resultado="revisar",
                    texto_redactado=None,
                )
            )
        else:
            salidas.append(evaluar_nota_baseline(p.nota_id, p.paciente, p.texto_redactado))
    return salidas
