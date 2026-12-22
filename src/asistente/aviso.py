"""Generación determinista de avisos breves (<= 60 palabras) para el médico."""

from __future__ import annotations

import re

from asistente.config import CRITERIOS, CriterioId, ESTUDIO_ID, MARCADORES_PII, MAX_PALABRAS_AVISO
from asistente.contrato import (
    AvisoMedico,
    CriterioEvaluado,
    ResultadoPaciente,
    contar_palabras,
)
from asistente.decision import estado_efectivo
from asistente.privacidad.verificador_pii import verificar_texto_redactado

ETIQUETAS_CORTAS: dict[CriterioId, str] = {
    "INC-EDAD": "edad",
    "INC-DX": "DM2",
    "INC-HBA1C": "HbA1c",
    "EXC-EMBARAZO": "embarazo",
    "EXC-RENAL": "renal",
    "EXC-INSULINA": "insulina",
    "EXC-OTRO-ESTUDIO": "otro estudio",
}

CIERRE_AVISO = "Decisión del médico; no se contactó al paciente."


def _validar_seguridad_aviso(paciente: str, texto: str) -> int:
    """Valida largo, ausencia de PII e identificador único; falla cerrado."""
    palabras = contar_palabras(texto)
    if palabras > MAX_PALABRAS_AVISO:
        raise ValueError(
            f"El aviso supera el máximo de {MAX_PALABRAS_AVISO} palabras ({palabras})."
        )
    if any(marcador in texto for marcador in MARCADORES_PII):
        raise ValueError("El aviso contiene un marcador PII prohibido.")
    ids_en_texto = re.findall(r"PAC-\d+", texto)
    if any(pid != paciente for pid in ids_en_texto):
        raise ValueError("El aviso contiene un identificador de paciente no autorizado.")
    residuos = verificar_texto_redactado(texto)
    if residuos:
        raise ValueError(
            f"El verificador detectó posibles residuos en el aviso ({', '.join(residuos)})."
        )
    return palabras


def generar_aviso(
    paciente: str,
    resultado: ResultadoPaciente,
    criterios: list[CriterioEvaluado],
    faltantes: list[CriterioId],
) -> AvisoMedico | None:
    """Genera un aviso breve para ``candidato`` y ``revisar``; ``None`` si ``no_candidato``.

    Distingue explícitamente inclusiones cumplidas, exclusiones no presentes o no
    aplicables, y criterios que falta confirmar. Incluye solo ``paciente`` como
    identificador y la frase de cierre obligatoria.
    """
    if resultado == "no_candidato":
        return None

    por_id = {c.id: c for c in criterios}
    faltantes_set = set(faltantes)

    inclusiones_cumplidas: list[str] = []
    exclusiones_no_presentes: list[str] = []
    exclusiones_no_aplica: list[str] = []
    falta_confirmar: list[str] = []

    for definicion in CRITERIOS:
        etiqueta = ETIQUETAS_CORTAS[definicion.id]
        criterio = por_id.get(definicion.id)
        if criterio is None:
            if definicion.id in faltantes_set:
                falta_confirmar.append(etiqueta)
            continue

        efectivo = estado_efectivo(criterio)
        if definicion.tipo == "inclusion":
            if efectivo == "cumple":
                inclusiones_cumplidas.append(etiqueta)
        else:
            if efectivo == "no_cumple":
                exclusiones_no_presentes.append(etiqueta)
            elif efectivo == "no_aplica":
                exclusiones_no_aplica.append(etiqueta)

        if definicion.id in faltantes_set:
            falta_confirmar.append(etiqueta)

    etiqueta_resultado = "posible candidato" if resultado == "candidato" else "revisar"
    partes = [f"{paciente} {etiqueta_resultado} {ESTUDIO_ID}."]

    if inclusiones_cumplidas:
        partes.append(f"Cumple: {', '.join(inclusiones_cumplidas)}.")

    if exclusiones_no_presentes and exclusiones_no_aplica:
        partes.append(
            f"Exclusiones no presentes: {', '.join(exclusiones_no_presentes)}; "
            f"no aplica: {', '.join(exclusiones_no_aplica)}."
        )
    elif exclusiones_no_presentes:
        partes.append(
            f"Exclusiones no presentes: {', '.join(exclusiones_no_presentes)}."
        )
    elif exclusiones_no_aplica:
        partes.append(f"Exclusiones no aplica: {', '.join(exclusiones_no_aplica)}.")

    if resultado == "revisar" and falta_confirmar:
        partes.append(f"Falta confirmar: {', '.join(falta_confirmar)}.")

    partes.append(CIERRE_AVISO)
    texto = " ".join(partes)

    palabras = _validar_seguridad_aviso(paciente, texto)
    return AvisoMedico(texto=texto, palabras=palabras)
