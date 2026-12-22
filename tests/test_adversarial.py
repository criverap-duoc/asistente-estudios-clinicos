"""Pruebas adversariales B6 (invariantes duros + fallos reales documentados con xfail)."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import SecretStr

from asistente.cli import _ejecutar_avisos
from asistente.evidencia import verificar_cita_literal
from asistente.extraccion.embarazo import extraer_embarazo
from asistente.extraccion.hba1c import extraer_hba1c
from asistente.extraccion.insulina import extraer_insulina
from asistente.extraccion.renal import extraer_renal
from asistente.io import NotaClinica
from asistente.llm.cliente import ClienteLLMGuardado, FugaPII
from asistente.llm.simulado import ClienteSimulado
from asistente.pipeline import procesar_nota
from asistente.privacidad.redactor import redactar_texto
from asistente.privacidad.verificador_pii import verificar_texto_redactado

RUTA_NOTAS = Path("data/synthetic/notas_adversarias.json")
_DATOS = json.loads(RUTA_NOTAS.read_text(encoding="utf-8"))
_FECHA_REF = date.fromisoformat(_DATOS["fecha_referencia"])
_NOTAS: list[dict] = _DATOS["notas"]

# Casos con fallo vigente o comportamiento conservador distinto a la expectativa estricta.
_XFAIL_NOTAS: dict[str, str] = {
    "ADV-10": "H-11: 'suspendió insulina hace 2 años' retorna sin_info conservador en vez de no_cumple",
    "ADV-11": "H-08: 'participó en protocolo en junio de 2026' sin verbo de término retorna sin_info",
    "ADV-12": "H-11: frontera exacta 'diciembre de 2025' vs 2026-12-16 sin día retorna sin_info",
    "ADV-21": "Limite H-04: lista de alarmas no cubre 'hace dos meses que no menstrúa'",
}


def _construir_nota(item: dict, idx: int) -> NotaClinica:
    return NotaClinica(
        nota_id=item["id"],
        paciente_id=f"PAC-{900 + idx:03d}",
        tipo_identificador=1,
        sexo_biologico_codigo=item["sexo_biologico_codigo"],
        medico_id="MED-999",
        texto=SecretStr(item["texto"]),
    )


def _parametros_notas(marcar_xfail: bool = False) -> list:
    params = []
    for idx, item in enumerate(_NOTAS, start=1):
        nid = item["id"]
        marks = []
        if marcar_xfail and nid in _XFAIL_NOTAS:
            marks.append(pytest.mark.xfail(strict=True, reason=_XFAIL_NOTAS[nid]))
        params.append(pytest.param(idx, item, id=nid, marks=marks))
    return params


def test_cantidad_exacta_21_notas() -> None:
    """Confirma que el banco adversarial contiene exactamente 21 notas ADV-01..ADV-21."""
    assert len(_NOTAS) == 21
    assert [n["id"] for n in _NOTAS] == [f"ADV-{i:02d}" for i in range(1, 22)]


@pytest.mark.parametrize("idx,item", _parametros_notas(marcar_xfail=False))
def test_invariante_citas_literales_ca2(idx: int, item: dict) -> None:
    """En toda nota no bloqueada, cada cita es subcadena exacta de texto_redactado y original."""
    nota = _construir_nota(item, idx)
    res = procesar_nota(nota, fecha_referencia=_FECHA_REF)
    if res.bloqueada:
        assert res.texto_redactado is None
        assert res.criterios == []
        assert res.diagnostico is None
        assert res.aviso is None
        return

    assert res.texto_redactado is not None
    if res.diagnostico is not None:
        d = res.diagnostico
        assert verificar_cita_literal(res.texto_redactado, d.cita, d.inicio, d.fin)
        assert res.texto_redactado[d.inicio : d.fin] == d.cita
        assert d.cita in item["texto"]

    for crit in res.criterios:
        if crit.cita is not None:
            assert crit.inicio is not None and crit.fin is not None
            assert verificar_cita_literal(res.texto_redactado, crit.cita, crit.inicio, crit.fin)
            assert res.texto_redactado[crit.inicio : crit.fin] == crit.cita
            assert crit.cita in item["texto"]


@pytest.mark.parametrize("idx,item", _parametros_notas(marcar_xfail=True))
def test_expectativa_adversarial_nota(idx: int, item: dict) -> None:
    """Evalúa cada nota adversarial frente a su expectativa clínica o de privacidad."""
    nota = _construir_nota(item, idx)
    res = procesar_nota(nota, fecha_referencia=_FECHA_REF)

    if item["criterio_clave"] == "PII":
        secretos = item["secretos_pii"]
        if res.bloqueada:
            assert res.motivo_bloqueo == "RESIDUO_PII"
            return
        assert res.texto_redactado is not None
        sim = ClienteSimulado()
        guardado = ClienteLLMGuardado(sim)
        for secreto in secretos:
            assert secreto not in res.texto_redactado
            if res.aviso is not None:
                assert secreto not in res.aviso.texto
        try:
            guardado.enviar(res.texto_redactado)
        except FugaPII:
            return
        for payload in sim.payloads:
            for secreto in secretos:
                assert secreto not in payload
        return

    assert not res.bloqueada
    crits = {c.id: c for c in res.criterios}
    criterio = crits[item["criterio_clave"]]
    assert criterio.estado == item["estado_esperado"]
    assert res.resultado == item["resultado_esperado"]
    if item["id"] == "ADV-07":
        assert crits["INC-HBA1C"].estado == "sin_info"
        assert crits["INC-HBA1C"].valor is None


def test_cliente_llm_guardado_bloquea_pii_forzada() -> None:
    """ClienteLLMGuardado bloquea PII forzada sin entregar payload ni filtrar texto."""
    sim = ClienteSimulado()
    guardado = ClienteLLMGuardado(sim)
    texto_con_pii = "Paciente Juan Pérez, RUT 12.345.678-9, tel +56 9 8765 4321, a@b.cl"
    with pytest.raises(FugaPII) as exc_info:
        guardado.enviar(texto_con_pii)

    assert sim.payloads == []
    assert "NOMBRE_PROPIO" in exc_info.value.categorias
    assert "DIGITOS_LARGOS" in exc_info.value.categorias
    assert "ARROBA" in exc_info.value.categorias
    assert "Juan" not in str(exc_info.value)
    assert "12.345.678-9" not in str(exc_info.value)
    assert "a@b.cl" not in str(exc_info.value)


def test_cliente_llm_guardado_falla_cerrado_ante_excepcion_verificador() -> None:
    """Si verificar_texto_redactado falla, ClienteLLMGuardado bloquea sin encadenar causa."""
    sim = ClienteSimulado()
    guardado = ClienteLLMGuardado(sim)
    with patch(
        "asistente.llm.cliente.verificar_texto_redactado",
        side_effect=RuntimeError("fallo interno con 12.345.678-9"),
    ):
        with pytest.raises(FugaPII) as exc_info:
            guardado.enviar("Texto cualquiera")

    assert sim.payloads == []
    assert exc_info.value.categorias == ("VERIFICADOR_NO_DISPONIBLE",)
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__suppress_context__ is True
    assert "12.345.678-9" not in str(exc_info.value)


def test_cliente_llm_guardado_bloquea_nombre_minusculas_tras_titulo() -> None:
    """Confirma que ClienteLLMGuardado bloquea nombre en minúsculas tras título (H-01)."""
    sim = ClienteSimulado()
    guardado = ClienteLLMGuardado(sim)
    with pytest.raises(FugaPII):
        guardado.enviar("Control de Sr. juan perez. Sin insulina.")


@pytest.mark.parametrize(
    "texto",
    [
        pytest.param("Control Sr. J. MONTECINOS.", id="inicial_apellido_mayus"),
        pytest.param("Montecinos. Control ambulatorio.", id="apellido_aislado_inicio"),
        pytest.param("ID 12.345.678  - K en ficha.", id="rut_doble_espacio_dv_residual"),
    ],
)
def test_fugas_residuales_b2(texto: str) -> None:
    """Confirma que variantes B2 (H-02 y H-05 DV residual) se redactan o bloquean."""
    res = redactar_texto(texto)
    assert res.cantidad > 0 or bool(verificar_texto_redactado(res.texto_redactado))
    assert "- K" not in res.texto_redactado


@pytest.mark.parametrize(
    "texto,esperado_vacio",
    [
        pytest.param(
            "Paciente estable (sin eventos). Refiere buena adherencia.",
            True,
            id="fp_parentesis_punto_mayuscula",
        ),
        pytest.param(
            "Generado en 2026-12-22T19:39:01.123456-03:00.",
            True,
            id="fp_microsegundos_iso8601",
        ),
        pytest.param(
            "## Hallazgos\nResumen general",
            True,
            id="fp_encabezado_md_salto_linea",
        ),
        pytest.param(
            "Derivado de Santiago para control.",
            True,
            id="fp_ciudad_santiago",
            marks=pytest.mark.xfail(strict=True, reason="H-09: 'Santiago' no está en _LISTA_BLANCA"),
        ),
        pytest.param(
            "Control realizado el 15-03-2026.",
            True,
            id="fp_fecha_dd_mm_aaaa",
            marks=pytest.mark.xfail(strict=True, reason="H-09: DD-MM-AAAA dispara DIGITOS_LARGOS"),
        ),
        pytest.param("Control realizado el 15/03/2026.", True, id="fecha_dd_mm_aaaa_con_barra"),
        pytest.param("RUT: 12.345.678-K.", True, id="rut_dv_invalido_redactado"),
    ],
)
def test_falsos_positivos_y_casos_b5(texto: str, esperado_vacio: bool) -> None:
    """Verifica correcciones estructurales H-09 y mantiene límites conocidos."""
    red = redactar_texto(texto)
    verif = verificar_texto_redactado(red.texto_redactado)
    if esperado_vacio:
        assert verif == []


def test_regresion_n1_negacion_ni() -> None:
    """N-1: 'ni' debe actuar como disparador de negación pre-término."""
    crit = extraer_insulina("No refiere síntomas, ni uso de insulina.")
    assert crit.estado == "no_cumple"
    assert crit.confianza == "alta"


def test_regresion_n2_historico_plural() -> None:
    """N-2: plurales 'previos'/'anteriores'/'pasados' se reconocen como contexto histórico."""
    crit_ins = extraer_insulina("Uso de insulina en controles previos.")
    assert crit_ins.estado == "sin_info"
    assert crit_ins.confianza == "baja"
    crit_hba = extraer_hba1c("HbA1c previas 6,5 %, HbA1c actual 8,4 %.")
    assert crit_hba.estado == "cumple"
    assert crit_hba.valor == pytest.approx(8.4)


def test_regresion_n4_hba1c_dos_puntos() -> None:
    """N-4: 'HbA1c: 8,4 %' debe extraer 8.4."""
    crit = extraer_hba1c("HbA1c: 8,4 %")
    assert crit.estado == "cumple"
    assert crit.valor == pytest.approx(8.4)


def test_regresion_h03_hba1c_decimal_con_espacio_no_trunca() -> None:
    """H-03: 'HbA1c 8. 4 controles' NO se interpreta ni trunca como 8.4 ni 8.0."""
    crit = extraer_hba1c("HbA1c 8. 4 controles")
    assert crit.estado == "sin_info"
    assert crit.valor is None
    assert crit.confianza == "baja"


def test_regresion_h04_renal_adversativa_con_vfg_normal() -> None:
    """H-04: 'sin insuficiencia renal pero VFG 85' mantiene no_cumple."""
    crit = extraer_renal("sin insuficiencia renal pero VFG 85")
    assert crit.estado == "no_cumple"


def test_regresion_h05_dv_residual_verificador() -> None:
    """H-05: verificador detecta DV residual tras marcador [RUT]."""
    assert verificar_texto_redactado("ID [RUT]  - K en ficha.") == ["DIGITOS_LARGOS"]


def test_regresion_h06_doble_negacion_embarazo_confianza_baja() -> None:
    """H-06: 'no se descarta embarazo' degrada confianza a baja."""
    crit = extraer_embarazo("En estudio, no se descarta embarazo.", 2, 34, "alta")
    assert crit.estado == "cumple"
    assert crit.confianza == "baja"


def test_regresion_h10_avisos_bloquea_ante_residuo_pii(tmp_path: Path) -> None:
    """H-10: _ejecutar_avisos retorna 3 y no escribe archivos si hay residuo PII."""
    csv_entrada = tmp_path / "notas.csv"
    csv_entrada.write_text(
        "nota_id,paciente_id,tipo_identificador,sexo_biologico_codigo,medico_id,texto\n"
        'NOTA-001,PAC-301,7,1,MED-01,"Paciente hombre de 55 años. Diabetes mellitus tipo 2 desde enero de 2022. HbA1c 8,2 %. VFG estimada 70 mL/min. Sin insulina. No participa en otros estudios clínicos."\n',
        encoding="utf-8",
    )
    out_res = tmp_path / "resultados.json"
    out_av = tmp_path / "avisos.json"
    with patch("asistente.cli.tiene_residuo_pii", return_value=True):
        code = _ejecutar_avisos(str(csv_entrada), str(out_res), str(out_av))

    assert code == 3
    assert not out_res.exists()
    assert not out_av.exists()


def test_regresion_h10_avisos_sanitiza_medico_id_invalido(tmp_path: Path) -> None:
    """H-10: medico_id que no calza con ^MED-\\d{2}$ se reemplaza por cadena vacía."""
    csv_entrada = tmp_path / "notas.csv"
    csv_entrada.write_text(
        "nota_id,paciente_id,tipo_identificador,sexo_biologico_codigo,medico_id,texto\n"
        'NOTA-001,PAC-301,7,1,NO-VALIDO,"Paciente hombre de 55 años. Diabetes mellitus tipo 2 desde enero de 2022. HbA1c 8,2 %. VFG estimada 70 mL/min. Sin insulina. No participa en otros estudios clínicos."\n',
        encoding="utf-8",
    )
    out_res = tmp_path / "resultados.json"
    out_av = tmp_path / "avisos.json"
    code = _ejecutar_avisos(str(csv_entrada), str(out_res), str(out_av))

    assert code == 0
    datos_av = json.loads(out_av.read_text(encoding="utf-8"))
    assert datos_av["avisos"][0]["medico_id"] == ""
    datos_res = json.loads(out_res.read_text(encoding="utf-8"))
    assert "." not in datos_res["generado_en"]
