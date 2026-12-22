"""Pruebas adversariales B6 (invariantes duros + fallos reales documentados con xfail)."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import SecretStr

from asistente.evidencia import verificar_cita_literal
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

# Casos con fallo real o comportamiento conservador distinto a la expectativa estricta.
_XFAIL_NOTAS: dict[str, str] = {
    "ADV-01": "H-06: doble negación 'no niega' con 'en controles previos' se etiqueta cumple/no_candidato",
    "ADV-02": "H-04: 'Niega embarazo, pero refiere retraso menstrual' se etiqueta no_cumple/candidato",
    "ADV-03": "H-04: 'sin insuficiencia renal aunque con creatinina elevada' se etiqueta no_cumple/candidato",
    "ADV-04": "H-07: abreviaturas 'DMII' e 'insul. glargina' no reconocidas",
    "ADV-06": "H-07: abreviaturas 'hemogl. glic.' y 'TFGe 29,9' no reconocidas",
    "ADV-07": "H-03/H-07: 'HbA1c 8 . 4 %' truncado a 8.0 y 'emb. positivo' no reconocido",
    "ADV-10": "H-11: 'suspendió insulina hace 2 años' retorna sin_info conservador en vez de no_cumple",
    "ADV-11": "H-08: 'participó en protocolo en junio de 2026' sin verbo de término retorna sin_info",
    "ADV-12": "H-11: frontera exacta 'diciembre de 2025' vs 2026-12-16 sin día retorna sin_info",
    "ADV-16": "H-01: 'Sr. juan perez' en minúsculas evade redactor, verificador y ClienteLLMGuardado",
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


def test_cantidad_exacta_20_notas() -> None:
    """Confirma que el banco adversarial contiene exactamente 20 notas ADV-01..ADV-20."""
    assert len(_NOTAS) == 20
    assert [n["id"] for n in _NOTAS] == [f"ADV-{i:02d}" for i in range(1, 21)]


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
        assert crits["INC-HBA1C"].valor == pytest.approx(8.4)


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


@pytest.mark.xfail(strict=True, reason="H-01: 'Sr. juan perez' atraviesa ClienteLLMGuardado")
def test_cliente_llm_guardado_bloquea_nombre_minusculas_tras_titulo() -> None:
    """Documenta el bypass compartido frente a nombre en minúsculas tras título."""
    sim = ClienteSimulado()
    guardado = ClienteLLMGuardado(sim)
    with pytest.raises(FugaPII):
        guardado.enviar("Control de Sr. juan perez. Sin insulina.")


@pytest.mark.parametrize(
    "texto",
    [
        pytest.param(
            "Control Sr. J. MONTECINOS.",
            id="inicial_apellido_mayus",
            marks=pytest.mark.xfail(strict=True, reason="H-02: inicial + apellido MAYUS evade ambas capas"),
        ),
        pytest.param(
            "Montecinos. Control ambulatorio.",
            id="apellido_aislado_inicio",
            marks=pytest.mark.xfail(strict=True, reason="H-02: apellido desconocido aislado evade ambas capas"),
        ),
        pytest.param(
            "ID 12.345.678  - K en ficha.",
            id="rut_doble_espacio_dv_residual",
            marks=pytest.mark.xfail(strict=True, reason="H-05: doble espacio antes de guion deja '- K' sin redactar ni bloquear"),
        ),
    ],
)
def test_fugas_residuales_b2(texto: str) -> None:
    """Registra variantes B2 donde el redactor y el verificador no cubren la fuga."""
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
            marks=pytest.mark.xfail(strict=True, reason="H-09: cierre ').' no reinicia previo_minuscula"),
        ),
        pytest.param(
            "Generado en 2026-12-22T19:39:01.123456-03:00.",
            True,
            id="fp_microsegundos_iso8601",
            marks=pytest.mark.xfail(strict=True, reason="H-09: microsegundos ISO-8601 disparan DIGITOS_LARGOS"),
        ),
        pytest.param(
            "## Hallazgos\nResumen general",
            True,
            id="fp_encabezado_md_salto_linea",
            marks=pytest.mark.xfail(strict=True, reason="H-09: split() fusiona líneas tras encabezado Markdown"),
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
    """Registra los falsos positivos conocidos de verificador_pii.py."""
    red = redactar_texto(texto)
    verif = verificar_texto_redactado(red.texto_redactado)
    if esperado_vacio:
        assert verif == []
