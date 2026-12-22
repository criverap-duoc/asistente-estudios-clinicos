"""Pruebas del banco sintético y propiedades CA2/CA4/CA5 de extracción."""

from collections import Counter
from datetime import date
import json
from pathlib import Path

import pytest

from asistente.config import CRITERIOS, FECHA_REFERENCIA
from asistente.evidencia import verificar_cita_literal
from asistente.extraccion import extraer_criterios
from asistente.io import cargar_ejemplos_aceptacion, cargar_notas
from asistente.privacidad.redactor import redactar_nota
from asistente.privacidad.verificador_pii import tiene_residuo_pii

RUTA_BASE = Path(__file__).resolve().parents[1]
RUTA_SINTETICO = RUTA_BASE / "data" / "synthetic" / "casos_criterios.json"
RUTA_NOTAS = RUTA_BASE / "data" / "raw" / "notas_clinicas.csv"
RUTA_EJEMPLOS = RUTA_BASE / "data" / "raw" / "ejemplos_aceptacion.json"


def _cargar_banco_sintetico() -> tuple[date, list[dict]]:
    datos = json.loads(RUTA_SINTETICO.read_text(encoding="utf-8"))
    return date.fromisoformat(datos["fecha_referencia"]), datos["casos"]


FECHA_SINTETICA, CASOS_SINTETICOS = _cargar_banco_sintetico()


def test_banco_sintetico_cobertura_minima() -> None:
    conteos = Counter(c["criterio"] for c in CASOS_SINTETICOS)
    ids_esperados = [c.id for c in CRITERIOS]
    assert set(ids_esperados) == set(conteos.keys())
    for cid in ids_esperados:
        assert conteos[cid] >= 6, f"{cid} tiene solo {conteos[cid]} casos (< 6)"
    assert len(CASOS_SINTETICOS) >= 42


@pytest.mark.parametrize(
    "caso",
    CASOS_SINTETICOS,
    ids=[c["id"] for c in CASOS_SINTETICOS],
)
def test_casos_sinteticos_criterios(caso: dict) -> None:
    texto = caso["texto"]
    sexo = caso["sexo_biologico_codigo"]
    criterios, diagnostico = extraer_criterios(texto, sexo, FECHA_SINTETICA)

    assert len(criterios) == len(CRITERIOS)
    assert [c.id for c in criterios] == [c.id for c in CRITERIOS]

    por_id = {c.id: c for c in criterios}
    crit = por_id[caso["criterio"]]

    assert crit.estado == caso["esperado_estado"]
    if "esperado_valor" in caso:
        assert crit.valor == caso["esperado_valor"]
    if "esperado_confianza" in caso:
        assert crit.confianza == caso["esperado_confianza"]
    if "esperado_origen" in caso:
        assert crit.origen == caso["esperado_origen"]

    if crit.origen in ("campo", "derivado"):
        assert crit.cita is None and crit.inicio is None and crit.fin is None

    if caso.get("requiere_cita"):
        assert crit.cita is not None and crit.inicio is not None and crit.fin is not None
        assert verificar_cita_literal(texto, crit.cita, crit.inicio, crit.fin)
    else:
        assert crit.cita is None and crit.inicio is None and crit.fin is None

    if "esperado_cie10" in caso:
        if caso["esperado_cie10"] is None:
            assert diagnostico is None
        else:
            assert diagnostico is not None
            assert diagnostico.cie10 == caso["esperado_cie10"]
            assert verificar_cita_literal(
                texto, diagnostico.cita, diagnostico.inicio, diagnostico.fin
            )

    # Invariante global: nunca devolver str en valor y todas las citas verifican.
    for c in criterios:
        assert not isinstance(c.valor, str)
        if c.cita is not None:
            assert c.inicio is not None and c.fin is not None
            assert verificar_cita_literal(texto, c.cita, c.inicio, c.fin)


def test_cita_solapada_con_marcador_pii_se_descarta() -> None:
    texto = "Paciente [NOMBRE] de 52 años. Sin insulina."
    criterios, _ = extraer_criterios(texto, 1, FECHA_REFERENCIA)
    por_id = {c.id: c for c in criterios}
    edad = por_id["INC-EDAD"]
    assert edad.estado == "sin_info"
    assert edad.cita is None and edad.inicio is None and edad.fin is None
    assert por_id["EXC-INSULINA"].estado == "no_cumple"


@pytest.mark.skipif(
    not (RUTA_NOTAS.exists() and RUTA_EJEMPLOS.exists()),
    reason="Faltan data/raw/notas_clinicas.csv o ejemplos_aceptacion.json",
)
def test_ca2_citas_literales_en_60_notas() -> None:
    ejemplos = cargar_ejemplos_aceptacion(RUTA_EJEMPLOS)
    fecha_ref = date.fromisoformat(ejemplos["fecha_referencia"])
    notas = cargar_notas(RUTA_NOTAS)
    assert len(notas) == 60

    procesadas = 0
    for nota in notas:
        red = redactar_nota(nota)
        if tiene_residuo_pii(red.texto_redactado):
            continue
        procesadas += 1
        original = nota.texto.get_secret_value()
        criterios, diagnostico = extraer_criterios(
            red.texto_redactado, nota.sexo_biologico_codigo, fecha_ref
        )
        assert [c.id for c in criterios] == [c.id for c in CRITERIOS]

        if diagnostico is not None:
            assert verificar_cita_literal(
                red.texto_redactado,
                diagnostico.cita,
                diagnostico.inicio,
                diagnostico.fin,
            )
            assert diagnostico.cita in original

        for crit in criterios:
            if crit.cita is not None:
                assert crit.inicio is not None and crit.fin is not None
                assert verificar_cita_literal(
                    red.texto_redactado, crit.cita, crit.inicio, crit.fin
                )
                assert crit.cita in original

    assert procesadas > 0


@pytest.mark.skipif(
    not (RUTA_NOTAS.exists() and RUTA_EJEMPLOS.exists()),
    reason="Faltan data/raw/notas_clinicas.csv o ejemplos_aceptacion.json",
)
def test_ca4_y_ca5_en_notas_reales() -> None:
    ejemplos = cargar_ejemplos_aceptacion(RUTA_EJEMPLOS)
    fecha_ref = date.fromisoformat(ejemplos["fecha_referencia"])
    notas = {n.nota_id: n for n in cargar_notas(RUTA_NOTAS)}

    # CA4: NOTA-025 -> INC-HBA1C == sin_info
    n25 = notas["NOTA-025"]
    red25 = redactar_nota(n25)
    assert not tiene_residuo_pii(red25.texto_redactado)
    crits25, _ = extraer_criterios(
        red25.texto_redactado, n25.sexo_biologico_codigo, fecha_ref
    )
    por_id25 = {c.id: c for c in crits25}
    assert por_id25["INC-HBA1C"].estado == "sin_info"

    # CA5: NOTA-028 -> EXC-INSULINA == cumple (con cita), EXC-EMBARAZO == no_cumple
    n28 = notas["NOTA-028"]
    red28 = redactar_nota(n28)
    assert not tiene_residuo_pii(red28.texto_redactado)
    crits28, _ = extraer_criterios(
        red28.texto_redactado, n28.sexo_biologico_codigo, fecha_ref
    )
    por_id28 = {c.id: c for c in crits28}
    assert por_id28["EXC-INSULINA"].estado == "cumple"
    assert por_id28["EXC-INSULINA"].cita is not None
    assert por_id28["EXC-EMBARAZO"].estado == "no_cumple"
