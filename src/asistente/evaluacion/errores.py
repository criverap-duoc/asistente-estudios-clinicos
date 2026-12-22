"""Detección, clasificación de causas y reporte Markdown de errores EST-01."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from asistente.config import CRITERIOS
from asistente.contrato import ResultadoPacienteOut
from asistente.evaluacion.metricas import NombreParticion
from asistente.io import EtiquetaNota


@dataclass(frozen=True)
class ErrorEvaluacion:
    """Discrepancia individual entre una predicción y su etiqueta oficial."""

    sistema: str
    nota_id: str
    particion: NombreParticion
    criterio: str
    esperado: str
    obtenido: str
    cita: str
    causa: str


def _escapar_md(texto: str) -> str:
    """Escapa saltos de línea y tuberías para una tabla Markdown segura."""
    return texto.replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _clasificar_causa(
    criterio: str,
    esperado: str,
    obtenido: str,
    cita: str,
    texto_redactado: str,
) -> str:
    """Asigna una categoría descriptiva de error basada en evidencia redactada."""
    cita_low = cita.lower()
    texto_low = texto_redactado.lower()

    if criterio == "resultado":
        return "efecto_cascada_resultado"

    if criterio == "EXC-INSULINA":
        if esperado == "no_cumple" and obtenido == "cumple" and any(
            pat in texto_low for pat in ("sin insulina", "no usa insulina")
        ):
            return "negacion_no_manejada"
        if esperado == "sin_info":
            return "ausencia_de_dato_no_detectada"

    if criterio == "EXC-OTRO-ESTUDIO":
        if esperado == "no_cumple" and obtenido == "cumple":
            if "no participa en otros estudios" in texto_low:
                return "negacion_no_manejada"
            if "terminó en" in texto_low or "termino en" in texto_low:
                return "limite_temporal_ignorado"
        if esperado == "sin_info":
            return "ausencia_de_dato_no_detectada"

    if criterio == "EXC-EMBARAZO":
        if esperado == "no_cumple" and obtenido == "cumple" and "negativo" in texto_low:
            return "negacion_no_manejada"
        if esperado == "no_aplica":
            return "regla_sexo_edad_embarazo"
        if esperado == "sin_info" and obtenido == "no_cumple":
            return "ausencia_de_dato_no_detectada"

    if criterio == "EXC-RENAL":
        if esperado == "cumple" and obtenido == "no_cumple" and "vfg" in texto_low:
            return "umbral_numerico_no_evaluado"
        if esperado == "sin_info" and obtenido == "no_cumple":
            return "ausencia_de_dato_no_detectada"

    if criterio == "INC-DX":
        if esperado == "no_cumple" and obtenido == "cumple":
            if "tipo 1" in texto_low:
                return "tipo_de_diabetes"
            return "limite_temporal_ignorado"
        if esperado == "sin_info" and obtenido == "cumple":
            return "ausencia_de_fecha_dx"

    if criterio == "INC-HBA1C" and esperado == "sin_info":
        return "ausencia_de_dato_no_detectada"

    if cita_low and ("no " in cita_low or "sin " in cita_low or "negativo" in cita_low):
        return "negacion_no_manejada"

    return "otro"


def recolectar_errores(
    sistema: str,
    predicciones: Sequence[ResultadoPacienteOut],
    etiquetas_por_nota: dict[str, EtiquetaNota],
    particiones: dict[str, NombreParticion],
) -> list[ErrorEvaluacion]:
    """Recopila todos los errores de resultado y de cada criterio individual."""
    errores: list[ErrorEvaluacion] = []
    for pred in sorted(predicciones, key=lambda p: p.nota_id):
        etq = etiquetas_por_nota[pred.nota_id]
        particion = particiones[pred.nota_id]
        texto = pred.texto_redactado or ""

        if pred.resultado != etq.resultado:
            errores.append(
                ErrorEvaluacion(
                    sistema=sistema,
                    nota_id=pred.nota_id,
                    particion=particion,
                    criterio="resultado",
                    esperado=etq.resultado,
                    obtenido=pred.resultado,
                    cita="—",
                    causa="efecto_cascada_resultado",
                )
            )

        crits_por_id = {c.id: c for c in pred.criterios}
        for def_c in CRITERIOS:
            esperado = getattr(etq, def_c.columna_etiqueta)
            crit = crits_por_id.get(def_c.id)
            obtenido = crit.estado if crit is not None else "ausente"
            if obtenido != esperado:
                cita = crit.cita if (crit is not None and crit.cita is not None) else ""
                causa = _clasificar_causa(def_c.id, esperado, obtenido, cita, texto)
                errores.append(
                    ErrorEvaluacion(
                        sistema=sistema,
                        nota_id=pred.nota_id,
                        particion=particion,
                        criterio=def_c.id,
                        esperado=esperado,
                        obtenido=obtenido,
                        cita=_escapar_md(cita) if cita else "—",
                        causa=causa,
                    )
                )
    return errores


def _renderizar_tabla(errores: Sequence[ErrorEvaluacion]) -> list[str]:
    """Formatea una lista de errores como tabla Markdown."""
    if not errores:
        return ["Sin errores registrados.", ""]
    lineas = [
        "| nota_id | partición | criterio | esperado | obtenido | cita | causa |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for err in errores:
        lineas.append(
            f"| {err.nota_id} | {err.particion} | {err.criterio} | {err.esperado} "
            f"| {err.obtenido} | {err.cita} | {err.causa} |"
        )
    lineas.append("")
    return lineas


def generar_reporte_errores(
    pred_asistente: Sequence[ResultadoPacienteOut],
    pred_baseline: Sequence[ResultadoPacienteOut],
    etiquetas_por_nota: dict[str, EtiquetaNota],
    particiones: dict[str, NombreParticion],
) -> tuple[str, list[ErrorEvaluacion], list[ErrorEvaluacion]]:
    """Genera el contenido Markdown completo de `outputs/errores.md`."""
    err_asistente = recolectar_errores(
        "asistente", pred_asistente, etiquetas_por_nota, particiones
    )
    err_baseline = recolectar_errores(
        "baseline", pred_baseline, etiquetas_por_nota, particiones
    )

    lineas: list[str] = [
        "# Reporte de errores EST-01",
        "",
        "Evaluación sobre las 30 notas etiquetadas. Las citas provienen exclusivamente de `texto_redactado` (sin datos personales).",
        "",
        f"## Asistente ({len(err_asistente)} discrepancias)",
        "",
    ]
    lineas.extend(_renderizar_tabla(err_asistente))
    lineas.extend(
        [
            f"## Baseline de palabras clave ({len(err_baseline)} discrepancias)",
            "",
        ]
    )
    lineas.extend(_renderizar_tabla(err_baseline))

    conteo_asistente = Counter(e.causa for e in err_asistente)
    conteo_baseline = Counter(e.causa for e in err_baseline)
    todas_causas = sorted(set(conteo_asistente.keys()) | set(conteo_baseline.keys()))

    lineas.extend(
        [
            "## Resumen por tipo de error",
            "",
            "| causa | asistente | baseline |",
            "| --- | ---: | ---: |",
        ]
    )
    for causa in todas_causas:
        lineas.append(
            f"| {causa} | {conteo_asistente.get(causa, 0)} | {conteo_baseline.get(causa, 0)} |"
        )
    if not todas_causas:
        lineas.append("| sin_errores | 0 | 0 |")
    lineas.append("")

    return "\n".join(lineas), err_asistente, err_baseline
