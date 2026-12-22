"""Lectura de archivos de entrada (CSV y JSON) sin registrar texto clínico."""

import csv
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from asistente.contrato import EstadoCriterio, ResultadoPaciente


class NotaClinica(BaseModel):
    """Fila de notas_clinicas.csv según el esquema de perfil_datos.md."""

    model_config = ConfigDict(hide_input_in_errors=True)

    nota_id: str
    paciente_id: str
    tipo_identificador: int
    sexo_biologico_codigo: int
    medico_id: str
    texto: SecretStr


class EtiquetaNota(BaseModel):
    """Fila de etiquetas.csv según el esquema de perfil_datos.md."""

    nota_id: str
    resultado: ResultadoPaciente
    edad: EstadoCriterio
    diagnostico: EstadoCriterio
    hba1c: EstadoCriterio
    embarazo: EstadoCriterio
    renal: EstadoCriterio
    insulina: EstadoCriterio
    otro_estudio: EstadoCriterio


class CodigoN231(BaseModel):
    """Fila de una tabla oficial codigos_n231/*.csv (separador ';', UTF-8 BOM)."""

    model_config = ConfigDict(populate_by_name=True)

    codigo: int = Field(alias="Código")
    valor: str = Field(alias="Valor")


def _limpiar_encabezados(lector: csv.DictReader[str]) -> None:
    """Elimina espacios sobrantes en los nombres de columna de un DictReader."""
    if lector.fieldnames is not None:
        lector.fieldnames = [campo.strip() for campo in lector.fieldnames]


def cargar_notas(ruta: Path | str) -> list[NotaClinica]:
    """Carga notas clínicas desde CSV UTF-8 (tolera BOM) separado por comas."""
    with Path(ruta).open("r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter=",")
        _limpiar_encabezados(lector)
        return [NotaClinica.model_validate(fila) for fila in lector]


def cargar_etiquetas(ruta: Path | str) -> list[EtiquetaNota]:
    """Carga etiquetas de referencia desde CSV UTF-8 (tolera BOM) separado por comas."""
    with Path(ruta).open("r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter=",")
        _limpiar_encabezados(lector)
        return [EtiquetaNota.model_validate(fila) for fila in lector]


def cargar_ejemplos_aceptacion(ruta: Path | str) -> dict[str, Any]:
    """Carga el archivo JSON de criterios y ejemplos de aceptación."""
    contenido = Path(ruta).read_text(encoding="utf-8")
    datos = json.loads(contenido)
    if not isinstance(datos, dict):
        raise ValueError("El archivo de ejemplos de aceptación debe ser un objeto JSON.")
    return datos


def cargar_codigos_n231(ruta: Path | str) -> list[CodigoN231]:
    """Carga una tabla oficial N231 en UTF-8 con BOM y separador ';'."""
    with Path(ruta).open("r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo, delimiter=";")
        _limpiar_encabezados(lector)
        return [CodigoN231.model_validate(fila) for fila in lector]
