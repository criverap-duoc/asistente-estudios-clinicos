"""Orquestador compartido del flujo privacidad -> extracción -> decisión -> aviso."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone

from asistente.aviso import generar_aviso
from asistente.config import ESTUDIO_ID, FECHA_REFERENCIA, VERSION_CONTRATO
from asistente.contrato import (
    MotivoBloqueo,
    ResultadoEjecucion,
    ResultadoPacienteOut,
    ResumenPII,
)
from asistente.decision import decidir
from asistente.extraccion import extraer_criterios
from asistente.io import NotaClinica
from asistente.privacidad.redactor import redactar_nota
from asistente.privacidad.verificador_pii import verificar_texto_redactado

_ZONA_HORARIA_DEFECTO = timezone(timedelta(hours=-3))


def _nota_bloqueada(
    nota: NotaClinica,
    motivo: MotivoBloqueo,
) -> ResultadoPacienteOut:
    """Construye una salida bloqueada fail-closed sin texto clínico ni inferencias."""
    return ResultadoPacienteOut(
        nota_id=nota.nota_id,
        paciente=nota.paciente_id,
        bloqueada=True,
        motivo_bloqueo=motivo,
        resultado="revisar",
        texto_redactado=None,
        criterios=[],
        faltantes=[],
        diagnostico=None,
        aviso=None,
    )


def procesar_nota(
    nota: NotaClinica,
    fecha_referencia: date = FECHA_REFERENCIA,
) -> ResultadoPacienteOut:
    """Procesa una nota individual aplicando fallo cerrado ante PII o errores."""
    try:
        redaccion = redactar_nota(nota)
        residuos = verificar_texto_redactado(redaccion.texto_redactado)
        if residuos:
            return _nota_bloqueada(nota, "RESIDUO_PII")

        criterios, diagnostico = extraer_criterios(
            redaccion.texto_redactado,
            nota.sexo_biologico_codigo,
            fecha_referencia=fecha_referencia,
        )
        resultado, faltantes = decidir(criterios)
        aviso = generar_aviso(
            paciente=nota.paciente_id,
            resultado=resultado,
            criterios=criterios,
            faltantes=faltantes,
        )
        pii = ResumenPII(
            tipos_redactados=redaccion.tipos_redactados,
            cantidad=redaccion.cantidad,
        )
        return ResultadoPacienteOut(
            nota_id=nota.nota_id,
            paciente=nota.paciente_id,
            bloqueada=False,
            motivo_bloqueo=None,
            resultado=resultado,
            diagnostico=diagnostico,
            criterios=criterios,
            faltantes=faltantes,
            aviso=aviso,
            pii=pii,
            texto_redactado=redaccion.texto_redactado,
        )
    except Exception:
        return _nota_bloqueada(nota, "ERROR_PROCESAMIENTO")


def procesar_notas(
    notas: list[NotaClinica],
    fecha_referencia: date = FECHA_REFERENCIA,
    reloj: Callable[[], datetime] | None = None,
) -> ResultadoEjecucion:
    """Procesa un lote de notas y devuelve el contrato ``ResultadoEjecucion`` completo."""
    ahora = reloj() if reloj is not None else datetime.now(_ZONA_HORARIA_DEFECTO)
    pacientes = [procesar_nota(nota, fecha_referencia=fecha_referencia) for nota in notas]
    return ResultadoEjecucion(
        version=VERSION_CONTRATO,
        estudio=ESTUDIO_ID,
        fecha_referencia=fecha_referencia,
        generado_en=ahora,
        pacientes=pacientes,
        metricas={},
    )
