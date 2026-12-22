"""Subpaquete de extracción determinista de los 7 criterios de EST-01."""

from __future__ import annotations

from datetime import date

from asistente.config import FECHA_REFERENCIA
from asistente.contrato import CriterioEvaluado, Diagnostico
from asistente.extraccion.dx import extraer_dx
from asistente.extraccion.edad import extraer_edad
from asistente.extraccion.embarazo import extraer_embarazo
from asistente.extraccion.hba1c import extraer_hba1c
from asistente.extraccion.insulina import extraer_insulina
from asistente.extraccion.otro_estudio import extraer_otro_estudio
from asistente.extraccion.renal import extraer_renal


def extraer_criterios(
    texto_redactado: str,
    sexo_biologico_codigo: int,
    fecha_referencia: date = FECHA_REFERENCIA,
) -> tuple[list[CriterioEvaluado], Diagnostico | None]:
    """Ejecuta los 7 extractores en el orden canónico de `config.CRITERIOS`."""
    criterio_edad = extraer_edad(texto_redactado)
    edad_valor = (
        criterio_edad.valor
        if isinstance(criterio_edad.valor, int) and not isinstance(criterio_edad.valor, bool)
        else None
    )
    criterio_dx, diagnostico = extraer_dx(texto_redactado, fecha_referencia)
    criterio_hba1c = extraer_hba1c(texto_redactado)
    criterio_embarazo = extraer_embarazo(
        texto_redactado,
        sexo_biologico_codigo,
        edad_valor,
        criterio_edad.confianza,
    )
    criterio_renal = extraer_renal(texto_redactado)
    criterio_insulina = extraer_insulina(texto_redactado)
    criterio_otro_estudio = extraer_otro_estudio(texto_redactado, fecha_referencia)

    return (
        [
            criterio_edad,
            criterio_dx,
            criterio_hba1c,
            criterio_embarazo,
            criterio_renal,
            criterio_insulina,
            criterio_otro_estudio,
        ],
        diagnostico,
    )


__all__ = [
    "extraer_criterios",
    "extraer_edad",
    "extraer_dx",
    "extraer_hba1c",
    "extraer_embarazo",
    "extraer_renal",
    "extraer_insulina",
    "extraer_otro_estudio",
]
