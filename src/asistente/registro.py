"""Persistencia en JSONL de acciones del médico sin campos de texto libre."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

AccionMedico = Literal["visto", "acepto_evaluar", "descarto"]

_ZONA_HORARIA_DEFECTO = timezone(timedelta(hours=-3))


class RegistroAccion(BaseModel):
    """Registro estructurado de una acción del médico sobre una nota."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    nota_id: str = Field(min_length=1)
    paciente: str | None = Field(default=None, pattern=r"^PAC-\d{3}$")
    medico_id: str = Field(min_length=1)
    accion: AccionMedico
    registrado_en: AwareDatetime

    @field_validator("nota_id", "medico_id")
    @classmethod
    def no_solo_espacios(cls, valor: str) -> str:
        """Rechaza identificadores vacíos o compuestos solo por espacios."""
        if not valor.strip():
            raise ValueError("El identificador no puede estar vacío.")
        return valor


def registrar_accion(
    ruta: Path,
    nota_id: str,
    medico_id: str,
    accion: AccionMedico,
    paciente: str | None = None,
    reloj: Callable[[], datetime] | None = None,
) -> RegistroAccion:
    """Agrega una acción validada como línea JSON UTF-8 al archivo JSONL."""
    ahora = reloj() if reloj is not None else datetime.now(_ZONA_HORARIA_DEFECTO)
    registro = RegistroAccion(
        nota_id=nota_id,
        paciente=paciente,
        medico_id=medico_id,
        accion=accion,
        registrado_en=ahora,
    )
    ruta_archivo = Path(ruta)
    ruta_archivo.parent.mkdir(parents=True, exist_ok=True)
    with ruta_archivo.open("a", encoding="utf-8") as archivo:
        archivo.write(registro.model_dump_json() + "\n")
    return registro


def listar_acciones(
    ruta: Path,
    nota_id: str | None = None,
    medico_id: str | None = None,
) -> list[RegistroAccion]:
    """Lee el archivo JSONL y filtra opcionalmente por ``nota_id`` y/o ``medico_id``."""
    ruta_archivo = Path(ruta)
    if not ruta_archivo.exists():
        return []
    acciones: list[RegistroAccion] = []
    with ruta_archivo.open("r", encoding="utf-8") as archivo:
        for linea in archivo:
            linea_limpia = linea.strip()
            if not linea_limpia:
                continue
            registro = RegistroAccion.model_validate_json(linea_limpia)
            if nota_id is not None and registro.nota_id != nota_id:
                continue
            if medico_id is not None and registro.medico_id != medico_id:
                continue
            acciones.append(registro)
    return acciones
