"""Configuración inmutable del estudio clínico EST-01 como datos."""

from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Literal, Mapping

CriterioId = Literal[
    "INC-EDAD",
    "INC-DX",
    "INC-HBA1C",
    "EXC-EMBARAZO",
    "EXC-RENAL",
    "EXC-INSULINA",
    "EXC-OTRO-ESTUDIO",
]
TipoCriterio = Literal["inclusion", "exclusion"]

ESTUDIO_ID: str = "EST-01"
VERSION_CONTRATO: str = "1.0"
FECHA_REFERENCIA: date = date(2026, 12, 16)
CIE10_DM2: str = "E11"
MAX_PALABRAS_AVISO: int = 60

MARCADORES_PII: tuple[str, ...] = (
    "[RUT]",
    "[TELÉFONO]",
    "[TELEFONO]",
    "[CORREO]",
    "[NOMBRE]",
)

# Códigos N231 (DEIS) de sexo biológico para los cuales embarazo no aplica.
SEXOS_EMBARAZO_NO_APLICA: tuple[int, ...] = (1,)  # 1 = Hombre


@dataclass(frozen=True)
class DefinicionCriterio:
    """Metadatos estáticos de un criterio de elegibilidad de EST-01."""

    id: CriterioId
    columna_etiqueta: str
    tipo: TipoCriterio
    descripcion: str


@dataclass(frozen=True)
class UmbralesEstudio:
    """Umbrales numéricos y temporales del protocolo EST-01."""

    edad_min: int = 40  # inclusivo [40, 75]
    edad_max: int = 75  # inclusivo [40, 75]
    dm2_meses_min: int = 12  # >= 12 meses
    hba1c_min: float = 7.5  # inclusivo [7.5, 10.0]
    hba1c_max: float = 10.0  # inclusivo [7.5, 10.0]
    embarazo_no_aplica_mayor_a: int = 50  # estrictamente > 50; a los 50 años sí aplica
    sexos_embarazo_no_aplica: tuple[int, ...] = SEXOS_EMBARAZO_NO_APLICA
    vfg_exclusion_menor_a: float = 30.0  # VFG < 30 mL/min excluye
    otro_estudio_meses: int = 6  # últimos 6 meses


CRITERIOS: tuple[DefinicionCriterio, ...] = (
    DefinicionCriterio(
        id="INC-EDAD",
        columna_etiqueta="edad",
        tipo="inclusion",
        descripcion="Edad entre 40 y 75 años (inclusivo).",
    ),
    DefinicionCriterio(
        id="INC-DX",
        columna_etiqueta="diagnostico",
        tipo="inclusion",
        descripcion="Diabetes mellitus tipo 2 diagnosticada hace 12 meses o más.",
    ),
    DefinicionCriterio(
        id="INC-HBA1C",
        columna_etiqueta="hba1c",
        tipo="inclusion",
        descripcion="HbA1c entre 7,5 % y 10,0 % (inclusivo).",
    ),
    DefinicionCriterio(
        id="EXC-EMBARAZO",
        columna_etiqueta="embarazo",
        tipo="exclusion",
        descripcion="Embarazo actual (no aplica a hombres ni a mujeres > 50 años).",
    ),
    DefinicionCriterio(
        id="EXC-RENAL",
        columna_etiqueta="renal",
        tipo="exclusion",
        descripcion="Insuficiencia renal grave (VFG < 30 mL/min).",
    ),
    DefinicionCriterio(
        id="EXC-INSULINA",
        columna_etiqueta="insulina",
        tipo="exclusion",
        descripcion="Uso actual de insulina.",
    ),
    DefinicionCriterio(
        id="EXC-OTRO-ESTUDIO",
        columna_etiqueta="otro_estudio",
        tipo="exclusion",
        descripcion="Participación en otro estudio clínico en los últimos 6 meses.",
    ),
)

CRITERIOS_POR_ID: Mapping[CriterioId, DefinicionCriterio] = MappingProxyType(
    {criterio.id: criterio for criterio in CRITERIOS}
)
CRITERIOS_POR_COLUMNA: Mapping[str, DefinicionCriterio] = MappingProxyType(
    {criterio.columna_etiqueta: criterio for criterio in CRITERIOS}
)

UMBRALES: UmbralesEstudio = UmbralesEstudio()
