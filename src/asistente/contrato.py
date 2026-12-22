"""Contrato JSON tipado (Pydantic v2) e invariantes de salida.

No debe usarse model_copy(update=...) sobre objetos del contrato, pues omite
la revalidación de invariantes.
"""

from datetime import date
import re
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from asistente.config import (
    CRITERIOS_POR_ID,
    CriterioId,
    MARCADORES_PII,
    MAX_PALABRAS_AVISO,
    TipoCriterio,
)
from asistente.evidencia import verificar_cita_literal

EstadoCriterio = Literal["cumple", "no_cumple", "sin_info", "no_aplica"]
ResultadoPaciente = Literal["candidato", "no_candidato", "revisar"]
Confianza = Literal["alta", "media", "baja"]
MotivoBloqueo = Literal["RESIDUO_PII", "ERROR_PROCESAMIENTO"]
TipoPII = Literal["RUT", "TELEFONO", "CORREO", "NOMBRE"]
# "derivado" aplica a criterios calculados sin cita directa (p. ej. EXC-EMBARAZO = no_aplica en mujeres > 50 años).
Origen = Literal["reglas", "campo", "derivado", "llm"]

ETIQUETAS_LEGIBLES: dict[str, str] = {
    "candidato": "posible candidato",
    "no_candidato": "no candidato",
    "revisar": "revisar",
    "cumple": "cumple",
    "no_cumple": "no cumple",
    "sin_info": "sin información",
    "no_aplica": "no aplica",
}


def contar_palabras(texto: str) -> int:
    """Cuenta palabras como secuencias no vacías separadas por espacio en blanco."""
    return len(re.findall(r"\S+", texto))


class Diagnostico(BaseModel):
    """Diagnóstico principal respaldado por una cita literal."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    cie10: str | None
    cita: str
    inicio: int
    fin: int


class CriterioEvaluado(BaseModel):
    """Resultado estructurado para un criterio de inclusión o exclusión."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    id: CriterioId
    tipo: TipoCriterio
    estado: EstadoCriterio
    valor: int | float | bool | None = None
    cita: str | None = None
    inicio: int | None = None
    fin: int | None = None
    confianza: Confianza
    origen: Origen

    @model_validator(mode="after")
    def validar_cita_y_origen(self) -> "CriterioEvaluado":
        """Valida tipo de criterio, no_aplica, consistencia de offsets y origen."""
        if CRITERIOS_POR_ID[self.id].tipo != self.tipo:
            raise ValueError(
                f"El criterio {self.id} debe tener tipo='{CRITERIOS_POR_ID[self.id].tipo}'."
            )
        if self.estado == "no_aplica" and self.id != "EXC-EMBARAZO":
            raise ValueError(
                "El estado 'no_aplica' solo está permitido para EXC-EMBARAZO."
            )
        presencia = (self.cita is None, self.inicio is None, self.fin is None)
        if not (presencia[0] == presencia[1] == presencia[2]):
            raise ValueError(
                "cita, inicio y fin deben estar todos presentes o todos en None."
            )
        if self.origen in ("campo", "derivado") and self.cita is not None:
            raise ValueError(
                f"Cuando origen es '{self.origen}', cita, inicio y fin deben ser None."
            )
        if (
            self.origen == "llm"
            and self.estado in ("cumple", "no_cumple")
            and self.cita is None
        ):
            raise ValueError(
                "Cuando origen es 'llm' y estado es 'cumple' o 'no_cumple', cita es obligatoria."
            )
        return self


class AvisoMedico(BaseModel):
    """Aviso breve dirigido al médico tratante."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    texto: str
    palabras: int = Field(ge=0, le=MAX_PALABRAS_AVISO)

    @model_validator(mode="after")
    def validar_aviso(self) -> "AvisoMedico":
        """Exige conteo exacto de palabras, tope máximo y ausencia de marcadores PII."""
        conteo = contar_palabras(self.texto)
        if self.palabras != conteo:
            raise ValueError(
                f"palabras ({self.palabras}) no coincide con el conteo real ({conteo})."
            )
        if conteo > MAX_PALABRAS_AVISO:
            raise ValueError(
                f"El aviso supera el máximo de {MAX_PALABRAS_AVISO} palabras ({conteo})."
            )
        if any(marcador in self.texto for marcador in MARCADORES_PII):
            raise ValueError("El aviso no puede contener marcadores PII.")
        return self


class ResumenPII(BaseModel):
    """Resumen cuantitativo de PII redactada sin exponer valores."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    tipos_redactados: list[TipoPII]
    cantidad: int = Field(ge=0)


class ResultadoPacienteOut(BaseModel):
    """Salida por nota/paciente con invariantes de privacidad y citas."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    nota_id: str
    paciente: str = Field(pattern=r"^PAC-\d{3}$")
    bloqueada: bool
    motivo_bloqueo: MotivoBloqueo | None = None
    resultado: ResultadoPaciente
    diagnostico: Diagnostico | None = None
    criterios: list[CriterioEvaluado] = Field(default_factory=list)
    faltantes: list[CriterioId] = Field(default_factory=list)
    aviso: AvisoMedico | None = None
    pii: ResumenPII | None = None
    texto_redactado: str | None = None

    @model_validator(mode="after")
    def validar_invariantes(self) -> "ResultadoPacienteOut":
        """Garantiza fallo cerrado si se bloquea y citas literales si no."""
        if self.bloqueada:
            if self.resultado != "revisar":
                raise ValueError(
                    "Una nota bloqueada debe tener resultado='revisar'."
                )
            if self.motivo_bloqueo is None:
                raise ValueError(
                    "Una nota bloqueada debe informar un motivo_bloqueo."
                )
            if self.texto_redactado is not None:
                raise ValueError(
                    "Una nota bloqueada no puede exponer texto_redactado."
                )
            if self.criterios:
                raise ValueError(
                    "Una nota bloqueada no puede incluir criterios."
                )
            if self.faltantes:
                raise ValueError(
                    "Una nota bloqueada no puede incluir faltantes."
                )
            if self.diagnostico is not None:
                raise ValueError(
                    "Una nota bloqueada no puede incluir diagnostico."
                )
            if self.aviso is not None:
                raise ValueError(
                    "Una nota bloqueada no puede incluir aviso."
                )
            return self

        if self.texto_redactado is None:
            raise ValueError(
                "Una nota no bloqueada debe incluir texto_redactado."
            )

        ids_vistos: set[CriterioId] = set()
        for criterio in self.criterios:
            if criterio.id in ids_vistos:
                raise ValueError(
                    f"El criterio {criterio.id} está duplicado en criterios."
                )
            ids_vistos.add(criterio.id)

        if self.diagnostico is not None and not verificar_cita_literal(
            self.texto_redactado,
            self.diagnostico.cita,
            self.diagnostico.inicio,
            self.diagnostico.fin,
        ):
            raise ValueError(
                "La cita de diagnostico no verifica literalmente sobre texto_redactado."
            )

        for criterio in self.criterios:
            if (
                criterio.cita is not None
                and criterio.inicio is not None
                and criterio.fin is not None
                and not verificar_cita_literal(
                    self.texto_redactado,
                    criterio.cita,
                    criterio.inicio,
                    criterio.fin,
                )
            ):
                raise ValueError(
                    f"La cita del criterio {criterio.id} no verifica literalmente sobre texto_redactado."
                )

        if self.aviso is not None:
            pacientes_en_aviso = re.findall(r"PAC-\d+", self.aviso.texto)
            if any(pid != self.paciente for pid in pacientes_en_aviso):
                raise ValueError(
                    "El aviso contiene un identificador de paciente distinto al del registro."
                )
        return self


class ResultadoEjecucion(BaseModel):
    """Envoltorio de una ejecución completa de evaluación."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    version: str
    estudio: str
    fecha_referencia: date
    generado_en: AwareDatetime
    pacientes: list[ResultadoPacienteOut]
    metricas: dict[str, Any] = Field(default_factory=dict)


__all__ = [
    "CriterioId",
    "TipoCriterio",
    "EstadoCriterio",
    "ResultadoPaciente",
    "Confianza",
    "MotivoBloqueo",
    "TipoPII",
    "Origen",
    "ETIQUETAS_LEGIBLES",
    "contar_palabras",
    "Diagnostico",
    "CriterioEvaluado",
    "AvisoMedico",
    "ResumenPII",
    "ResultadoPacienteOut",
    "ResultadoEjecucion",
]
