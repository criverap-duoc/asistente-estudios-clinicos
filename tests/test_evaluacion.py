"""Pruebas unitarias e integración de baseline, métricas, errores y CA1–CA3."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from asistente import cli
from asistente.baseline import evaluar_baseline, evaluar_nota_baseline
from asistente.contrato import ResultadoPacienteOut
from asistente.evaluacion.errores import generar_reporte_errores
from asistente.evaluacion.metricas import (
    calcular_matriz_confusion_3x3,
    calcular_metricas_por_particion,
    calcular_wilson,
    particionar_notas,
)
from asistente.io import EtiquetaNota, cargar_etiquetas, cargar_notas
from asistente.pipeline import procesar_notas

RUTA_NOTAS = Path("data/raw/notas_clinicas.csv")
RUTA_ETIQUETAS = Path("data/raw/etiquetas.csv")
RUTA_PII_VERDAD = Path("data/raw/pii_verdad.json")
TIENE_DATOS_RAW = RUTA_NOTAS.is_file() and RUTA_ETIQUETAS.is_file()


def test_calcular_wilson_valores_conocidos() -> None:
    """Valida el intervalo de Wilson al 95 % en casos exactos y bordes."""
    assert calcular_wilson(0, 0) == (0.0, 0.0)

    inf_10, sup_10 = calcular_wilson(10, 10)
    assert inf_10 == pytest.approx(0.7225, abs=1e-3)
    assert sup_10 == pytest.approx(1.0, abs=1e-6)

    inf_0, sup_0 = calcular_wilson(0, 10)
    assert inf_0 == pytest.approx(0.0, abs=1e-6)
    assert sup_0 == pytest.approx(0.2775, abs=1e-3)

    inf_5, sup_5 = calcular_wilson(5, 10)
    assert inf_5 == pytest.approx(0.2366, abs=1e-3)
    assert sup_5 == pytest.approx(0.7634, abs=1e-3)
    assert inf_5 < 0.5 < sup_5

    with pytest.raises(ValueError):
        calcular_wilson(11, 10)
    with pytest.raises(ValueError):
        calcular_wilson(-1, 5)


def test_particionar_notas_determinista_15_15() -> None:
    """La partición por SHA-256 es determinista y separa 30 IDs en 15 y 15."""
    ids = [f"NOTA-{i:03d}" for i in range(1, 31)]
    p1 = particionar_notas(ids)
    p2 = particionar_notas(list(reversed(ids)))
    assert p1 == p2
    des = [k for k, v in p1.items() if v == "desarrollo"]
    con = [k for k, v in p1.items() if v == "contraste"]
    assert len(des) == 15
    assert len(con) == 15
    assert set(des).isdisjoint(set(con))
    assert set(des) | set(con) == set(ids)


def test_matriz_confusion_3x3() -> None:
    """Verifica conteos exactos en las 3 clases de salida."""
    pares = [
        ("candidato", "candidato"),
        ("candidato", "revisar"),
        ("no_candidato", "no_candidato"),
        ("no_candidato", "candidato"),
        ("revisar", "revisar"),
    ]
    matriz = calcular_matriz_confusion_3x3(pares)
    assert set(matriz.keys()) == {"candidato", "no_candidato", "revisar"}
    assert matriz["candidato"] == {"candidato": 1, "no_candidato": 0, "revisar": 1}
    assert matriz["no_candidato"] == {"candidato": 1, "no_candidato": 1, "revisar": 0}
    assert matriz["revisar"] == {"candidato": 0, "no_candidato": 0, "revisar": 1}


def test_baseline_trampa_negacion_y_candidato_limpio() -> None:
    """El baseline falla ante 'no usa insulina' y acierta cuando no hay trampas."""
    texto_trampa = (
        "Paciente hombre de 58 años. Antecedentes: diabetes mellitus tipo 2 desde 2020. "
        "Exámenes: HbA1c 8,4 %. Medicamentos: metformina. No usa insulina."
    )
    res_trampa = evaluar_nota_baseline("NOTA-901", "PAC-901", texto_trampa)
    crits = {c.id: c for c in res_trampa.criterios}
    assert crits["INC-EDAD"].estado == "cumple"
    assert crits["INC-DX"].estado == "cumple"
    assert crits["INC-HBA1C"].estado == "cumple"
    assert crits["EXC-INSULINA"].estado == "cumple"  # trampa clásica sin negación
    assert crits["EXC-INSULINA"].cita == "insulina"
    assert res_trampa.resultado == "no_candidato"

    texto_limpio = (
        "Paciente hombre de 60 años. Diabetes mellitus tipo 2 desde 2021. "
        "HbA1c 7.9 %. Función renal normal."
    )
    res_limpio = evaluar_nota_baseline("NOTA-902", "PAC-902", texto_limpio)
    assert res_limpio.resultado == "candidato"
    assert all(c.cita is None or c.cita in texto_limpio for c in res_limpio.criterios)


def test_baseline_preserva_nota_bloqueada() -> None:
    """El baseline nunca procesa notas bloqueadas ni inventa texto."""
    bloqueada = ResultadoPacienteOut(
        nota_id="NOTA-903",
        paciente="PAC-903",
        bloqueada=True,
        motivo_bloqueo="RESIDUO_PII",
        resultado="revisar",
    )
    salida = evaluar_baseline([bloqueada])[0]
    assert salida.bloqueada is True
    assert salida.texto_redactado is None
    assert salida.resultado == "revisar"


def test_evaluacion_metricas_y_errores_sinteticos() -> None:
    """Prueba end-to-end sintética de métricas por partición y reporte Markdown."""
    t1 = "Hombre de 55 años. Diabetes. HbA1c 8,2 %. No usa insulina."
    t2 = "Hombre de 60 años. Diabetes. HbA1c 8,5 %."
    p1 = evaluar_nota_baseline("NOTA-S01", "PAC-901", t1)
    p2 = evaluar_nota_baseline("NOTA-S02", "PAC-902", t2)

    etiquetas = {
        "NOTA-S01": EtiquetaNota(
            nota_id="NOTA-S01",
            resultado="candidato",
            edad="cumple",
            diagnostico="cumple",
            hba1c="cumple",
            embarazo="no_aplica",
            renal="no_cumple",
            insulina="no_cumple",
            otro_estudio="no_cumple",
        ),
        "NOTA-S02": EtiquetaNota(
            nota_id="NOTA-S02",
            resultado="candidato",
            edad="cumple",
            diagnostico="cumple",
            hba1c="cumple",
            embarazo="no_aplica",
            renal="no_cumple",
            insulina="no_cumple",
            otro_estudio="no_cumple",
        ),
    }
    particiones = particionar_notas(["NOTA-S01", "NOTA-S02"])
    met = calcular_metricas_por_particion([p1, p2], etiquetas, particiones)
    assert met["total"]["n_notas"] == 2
    assert met["total"]["falsos_negativos_criticos"] == 1
    assert met["total"]["recall_candidatos"]["vp"] == 1
    assert met["total"]["recall_candidatos"]["total_reales"] == 2
    assert met["total"]["costo_usd_por_nota"] == 0.0
    assert met["total"]["tasa_citas_literales"]["valor"] == 1.0

    md, err_a, err_b = generar_reporte_errores([p1, p2], [p1, p2], etiquetas, particiones)
    assert "negacion_no_manejada" in md
    assert "NOTA-S01" in md
    assert len(err_a) >= 2
    assert len(err_b) == len(err_a)


@pytest.mark.skipif(not TIENE_DATOS_RAW, reason="Faltan data/raw/notas_clinicas.csv o etiquetas.csv")
def test_integracion_ca1_ca2_ca3_y_cli_evaluar(tmp_path: Path) -> None:
    """Verifica CA1, CA2 y CA3 sobre las 30 notas etiquetadas oficiales."""
    ruta_metricas = tmp_path / "metricas.json"
    ruta_errores = tmp_path / "errores.md"

    codigo = cli.main(
        [
            "evaluar",
            "--entrada",
            str(RUTA_NOTAS),
            "--etiquetas",
            str(RUTA_ETIQUETAS),
            "--metricas",
            str(ruta_metricas),
            "--errores",
            str(ruta_errores),
        ]
    )
    assert codigo == 0
    assert ruta_metricas.is_file()
    assert ruta_errores.is_file()

    texto_metricas = ruta_metricas.read_text(encoding="utf-8")
    texto_errores = ruta_errores.read_text(encoding="utf-8")
    metricas = json.loads(texto_metricas)

    assert metricas["n_notas_etiquetadas"] == 30
    assert len(metricas["particiones"]["desarrollo"]) == 15
    assert len(metricas["particiones"]["contraste"]) == 15

    tot_a = metricas["asistente"]["total"]
    # CA1: 0 falsos negativos críticos (ninguno de los 10 candidatos como no_candidato).
    assert tot_a["recall_candidatos"]["total_reales"] == 10
    assert tot_a["falsos_negativos_criticos"] == 0
    # CA2: 100 % citas literales.
    assert tot_a["tasa_citas_literales"]["valor"] == 1.0
    assert tot_a["tasa_citas_literales"]["verificadas"] == tot_a["tasa_citas_literales"]["emitidas"]
    # Latencia y costo.
    assert tot_a["latencia_mediana_ms"] is not None
    assert tot_a["costo_usd_por_nota"] == 0.0
    # Verificador PII interno en 0.
    assert tot_a["fugas_pii"] == 0

    # Baseline debe estar presente en las 3 particiones.
    for part in ("total", "desarrollo", "contraste"):
        assert part in metricas["asistente"]
        assert part in metricas["baseline"]

    # CA3: barrido contra pii_verdad.json["notas"] si existe.
    if RUTA_PII_VERDAD.is_file():
        pii_verdad = json.loads(RUTA_PII_VERDAD.read_text(encoding="utf-8"))
        valores_pii: list[str] = []
        for entry in pii_verdad["notas"].values():
            for val in entry:
                if isinstance(val, str) and val:
                    valores_pii.append(val)
        assert len(valores_pii) > 0
        for valor in valores_pii:
            assert valor not in texto_metricas
            assert valor not in texto_errores
