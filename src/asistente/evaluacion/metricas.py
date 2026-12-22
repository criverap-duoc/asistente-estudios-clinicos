"""Cálculo de métricas, intervalo de Wilson y partición determinista EST-01."""

from __future__ import annotations

from collections.abc import Sequence
import hashlib
import math
import statistics
from typing import Any, Literal

from asistente.config import CRITERIOS
from asistente.contrato import ResultadoPacienteOut
from asistente.evidencia import verificar_cita_literal
from asistente.io import EtiquetaNota
from asistente.privacidad.verificador_pii import tiene_residuo_pii

ETIQUETAS_RESULTADO: tuple[str, ...] = ("candidato", "no_candidato", "revisar")
NombreParticion = Literal["desarrollo", "contraste"]
Z_95: float = 1.959963984540054


def calcular_wilson(aciertos: int, total: int, z: float = Z_95) -> tuple[float, float]:
    """Calcula el intervalo de confianza de Wilson al 95 % para una proporción."""
    if total < 0 or aciertos < 0 or aciertos > total:
        raise ValueError(
            f"Parámetros inválidos para Wilson: aciertos={aciertos}, total={total}."
        )
    if total == 0:
        return (0.0, 0.0)
    p = aciertos / total
    z2 = z * z
    denominador = 1.0 + z2 / total
    centro = (p + z2 / (2.0 * total)) / denominador
    margen = (
        z
        * math.sqrt((p * (1.0 - p)) / total + z2 / (4.0 * total * total))
        / denominador
    )
    return (max(0.0, centro - margen), min(1.0, centro + margen))


def particionar_notas(nota_ids: Sequence[str]) -> dict[str, NombreParticion]:
    """Divide de forma determinista por SHA-256 en 'desarrollo' y 'contraste'."""
    ordenadas = sorted(
        nota_ids,
        key=lambda nid: (hashlib.sha256(nid.encode("utf-8")).hexdigest(), nid),
    )
    corte = len(ordenadas) // 2
    particiones: dict[str, NombreParticion] = {}
    for idx, nota_id in enumerate(ordenadas):
        particiones[nota_id] = "desarrollo" if idx < corte else "contraste"
    return particiones


def calcular_matriz_confusion_3x3(
    pares: Sequence[tuple[str, str]],
) -> dict[str, dict[str, int]]:
    """Construye la matriz 3x3 real -> predicho para las tres clases de salida."""
    matriz: dict[str, dict[str, int]] = {
        real: {pred: 0 for pred in ETIQUETAS_RESULTADO}
        for real in ETIQUETAS_RESULTADO
    }
    for real, pred in pares:
        if real in matriz and pred in matriz[real]:
            matriz[real][pred] += 1
    return matriz


def _contar_fugas_pii(
    predicciones: Sequence[ResultadoPacienteOut],
    valores_pii_verdad: Sequence[str] | None = None,
) -> int:
    """Cuenta fugas PII detectadas por el verificador o por lista de verdad."""
    fugas = 0
    for pred in predicciones:
        textos: list[str] = []
        if pred.texto_redactado is not None:
            textos.append(pred.texto_redactado)
        if pred.diagnostico is not None:
            textos.append(pred.diagnostico.cita)
        for crit in pred.criterios:
            if crit.cita is not None:
                textos.append(crit.cita)
        if pred.aviso is not None:
            textos.append(pred.aviso.texto)
        for texto in textos:
            if tiene_residuo_pii(texto):
                fugas += 1
            elif valores_pii_verdad:
                for valor in valores_pii_verdad:
                    if valor and valor in texto:
                        fugas += 1
    return fugas


def calcular_metricas_subconjunto(
    predicciones: Sequence[ResultadoPacienteOut],
    etiquetas_por_nota: dict[str, EtiquetaNota],
    latencias_ms: Sequence[float] | None = None,
    valores_pii_verdad: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Calcula métricas primarias y secundarias sobre un conjunto de notas etiquetadas."""
    pares_resultado: list[tuple[str, str]] = []
    vp = 0
    fp = 0
    total_candidatos_reales = 0
    falsos_negativos_criticos = 0
    revisar_predichos = 0
    aciertos_resultado = 0
    bloqueadas = 0

    aciertos_criterio: dict[str, int] = {c.id: 0 for c in CRITERIOS}
    total_criterio: dict[str, int] = {c.id: 0 for c in CRITERIOS}

    citas_emitidas = 0
    citas_verificadas = 0

    for pred in predicciones:
        etq = etiquetas_por_nota[pred.nota_id]
        if pred.bloqueada:
            bloqueadas += 1
        pares_resultado.append((etq.resultado, pred.resultado))
        if pred.resultado == etq.resultado:
            aciertos_resultado += 1
        if pred.resultado == "revisar":
            revisar_predichos += 1

        if etq.resultado == "candidato":
            total_candidatos_reales += 1
            if pred.resultado == "candidato":
                vp += 1
            elif pred.resultado == "no_candidato":
                falsos_negativos_criticos += 1
        elif pred.resultado == "candidato":
            fp += 1

        crits_por_id = {c.id: c for c in pred.criterios}
        for def_c in CRITERIOS:
            esperado = getattr(etq, def_c.columna_etiqueta)
            crit = crits_por_id.get(def_c.id)
            obtenido = crit.estado if crit is not None else None
            total_criterio[def_c.id] += 1
            if obtenido == esperado:
                aciertos_criterio[def_c.id] += 1

        if not pred.bloqueada and pred.texto_redactado is not None:
            if pred.diagnostico is not None:
                citas_emitidas += 1
                if verificar_cita_literal(
                    pred.texto_redactado,
                    pred.diagnostico.cita,
                    pred.diagnostico.inicio,
                    pred.diagnostico.fin,
                ):
                    citas_verificadas += 1
            for crit in pred.criterios:
                if crit.cita is not None:
                    citas_emitidas += 1
                    if (
                        crit.inicio is not None
                        and crit.fin is not None
                        and verificar_cita_literal(
                            pred.texto_redactado,
                            crit.cita,
                            crit.inicio,
                            crit.fin,
                        )
                    ):
                        citas_verificadas += 1

    n = len(predicciones)
    wilson_inf, wilson_sup = calcular_wilson(vp, total_candidatos_reales)
    recall_val = vp / total_candidatos_reales if total_candidatos_reales else None
    precision_val = vp / (vp + fp) if (vp + fp) else None
    tasa_rev_val = revisar_predichos / n if n else None
    tasa_citas_val = citas_verificadas / citas_emitidas if citas_emitidas else 1.0
    exactitud_res_val = aciertos_resultado / n if n else None

    exactitud_por_criterio: dict[str, dict[str, Any]] = {}
    for def_c in CRITERIOS:
        ac = aciertos_criterio[def_c.id]
        tot = total_criterio[def_c.id]
        exactitud_por_criterio[def_c.id] = {
            "columna": def_c.columna_etiqueta,
            "aciertos": ac,
            "total": tot,
            "valor": round(ac / tot, 4) if tot else None,
        }

    latencia_mediana_ms = (
        round(float(statistics.median(latencias_ms)), 4)
        if latencias_ms
        else None
    )

    return {
        "n_notas": n,
        "bloqueadas": bloqueadas,
        "recall_candidatos": {
            "vp": vp,
            "total_reales": total_candidatos_reales,
            "valor": round(recall_val, 4) if recall_val is not None else None,
            "wilson_95": [round(wilson_inf, 4), round(wilson_sup, 4)],
        },
        "falsos_negativos_criticos": falsos_negativos_criticos,
        "matriz_confusion_3x3": calcular_matriz_confusion_3x3(pares_resultado),
        "precision_candidato": {
            "vp": vp,
            "fp": fp,
            "total_predichos": vp + fp,
            "valor": round(precision_val, 4) if precision_val is not None else None,
        },
        "tasa_revisar": {
            "conteo": revisar_predichos,
            "total": n,
            "valor": round(tasa_rev_val, 4) if tasa_rev_val is not None else None,
        },
        "exactitud_resultado": {
            "aciertos": aciertos_resultado,
            "total": n,
            "valor": round(exactitud_res_val, 4) if exactitud_res_val is not None else None,
        },
        "exactitud_por_criterio": exactitud_por_criterio,
        "tasa_citas_literales": {
            "verificadas": citas_verificadas,
            "emitidas": citas_emitidas,
            "valor": round(tasa_citas_val, 4),
        },
        "fugas_pii": _contar_fugas_pii(predicciones, valores_pii_verdad=valores_pii_verdad),
        "latencia_mediana_ms": latencia_mediana_ms,
        "costo_usd_por_nota": 0.0,
    }


def calcular_metricas_por_particion(
    predicciones: Sequence[ResultadoPacienteOut],
    etiquetas_por_nota: dict[str, EtiquetaNota],
    particiones: dict[str, NombreParticion],
    latencias_por_nota_ms: dict[str, float] | None = None,
    valores_pii_verdad: Sequence[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Calcula métricas en 'total', 'desarrollo' y 'contraste'."""
    grupos: dict[str, list[ResultadoPacienteOut]] = {
        "total": list(predicciones),
        "desarrollo": [p for p in predicciones if particiones.get(p.nota_id) == "desarrollo"],
        "contraste": [p for p in predicciones if particiones.get(p.nota_id) == "contraste"],
    }
    salida: dict[str, dict[str, Any]] = {}
    for nombre, items in grupos.items():
        latencias = (
            [latencias_por_nota_ms[p.nota_id] for p in items if p.nota_id in latencias_por_nota_ms]
            if latencias_por_nota_ms is not None
            else None
        )
        salida[nombre] = calcular_metricas_subconjunto(
            items,
            etiquetas_por_nota,
            latencias_ms=latencias,
            valores_pii_verdad=valores_pii_verdad,
        )
    return salida
