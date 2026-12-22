"""Verificación literal de citas sobre el texto redactado."""

from pydantic import BaseModel, ConfigDict

from asistente.config import MARCADORES_PII


class Cita(BaseModel):
    """Cita textual con desplazamientos de carácter [inicio, fin).

    No usar model_copy(update=...) sobre objetos del contrato.
    """

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    cita: str
    inicio: int
    fin: int


def verificar_cita_literal(
    texto_redactado: str,
    cita: str,
    inicio: int,
    fin: int,
) -> bool:
    """Verifica que la cita sea subcadena exacta, con offsets válidos y sin PII.

    La comparación es carácter a carácter, sin normalizar ni recortar acentos.
    Rechaza citas vacías, de solo espacios, con saltos de línea o solapadas
    con cualquier marcador en MARCADORES_PII.
    """
    if not cita or not cita.strip():
        return False
    if "\r" in cita or "\n" in cita:
        return False
    if not (0 <= inicio < fin <= len(texto_redactado)):
        return False
    if texto_redactado[inicio:fin] != cita:
        return False
    for marcador in MARCADORES_PII:
        m_inicio = texto_redactado.find(marcador)
        while m_inicio != -1:
            m_fin = m_inicio + len(marcador)
            if m_inicio < fin and inicio < m_fin:
                return False
            m_inicio = texto_redactado.find(marcador, m_inicio + 1)
    return True
