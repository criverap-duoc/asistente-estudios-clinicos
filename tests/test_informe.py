"""Pruebas 100 % sintéticas del generador de informe HTML y subcomando CLI."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re

import pytest

from asistente import cli
from asistente.config import CIE10_DM2, ESTUDIO_ID, FECHA_REFERENCIA, VERSION_CONTRATO
from asistente.contrato import (
    AvisoMedico,
    CriterioEvaluado,
    Diagnostico,
    ResultadoEjecucion,
    ResultadoPacienteOut,
    ResumenPII,
)
from asistente.informe import (
    AVISO_DECISION_HUMANA,
    AVISO_MODO_SINTETICO,
    renderizar_informe_html,
)


def _span(texto: str, fragmento: str) -> tuple[str, int, int]:
    """Devuelve (fragmento, inicio, fin) exactos para cadenas sintéticas."""
    inicio = texto.index(fragmento)
    return fragmento, inicio, inicio + len(fragmento)


def _extraer_payload_json(html_texto: str) -> dict:
    """Extrae y parsea el bloque JSON incrustado en <script id='datos-informe'>."""
    m = re.search(
        r'<script type="application/json" id="datos-informe">(.*?)</script>',
        html_texto,
        flags=re.DOTALL,
    )
    assert m is not None, "Falta el bloque JSON datos-informe"
    crudo = m.group(1)
    assert "</script>" not in crudo.lower()
    # Revertimos escapes HTML de seguridad antes de json.loads (igual que el parser HTML5).
    desescapado = crudo.replace("<\\/", "</").replace("<\\!--", "<!--")
    return json.loads(desescapado)


def _ejecucion_sintetica(
    *,
    con_bloqueada: bool = False,
    texto_xss: str | None = None,
) -> ResultadoEjecucion:
    """Construye un ResultadoEjecucion sintético válido por contrato."""
    texto = (
        "Hombre de 52 años. Diabetes mellitus tipo 2 desde enero de 2022. "
        "HbA1c 8,5 %. Uso actual de insulina NPH. Sin otros estudios."
    )
    if texto_xss is not None:
        texto = f"{texto} Nota: {texto_xss}"

    e_txt, e_i, e_f = _span(texto, "52 años")
    d_txt, d_i, d_f = _span(texto, "Diabetes mellitus tipo 2")
    h_txt, h_i, h_f = _span(texto, "HbA1c 8,5 %")
    i_txt, i_i, i_f = _span(texto, "insulina NPH")
    o_txt, o_i, o_f = _span(texto, "Sin otros estudios")

    pacientes = [
        ResultadoPacienteOut(
            nota_id="NOTA-901",
            paciente="PAC-901",
            bloqueada=False,
            resultado="no_candidato",
            diagnostico=Diagnostico(cie10=CIE10_DM2, cita=d_txt, inicio=d_i, fin=d_f),
            criterios=[
                CriterioEvaluado(
                    id="INC-EDAD",
                    tipo="inclusion",
                    estado="cumple",
                    valor=52,
                    cita=e_txt,
                    inicio=e_i,
                    fin=e_f,
                    confianza="alta",
                    origen="reglas",
                ),
                CriterioEvaluado(
                    id="INC-DX",
                    tipo="inclusion",
                    estado="cumple",
                    valor=True,
                    cita=d_txt,
                    inicio=d_i,
                    fin=d_f,
                    confianza="alta",
                    origen="reglas",
                ),
                CriterioEvaluado(
                    id="INC-HBA1C",
                    tipo="inclusion",
                    estado="cumple",
                    valor=8.5,
                    cita=h_txt,
                    inicio=h_i,
                    fin=h_f,
                    confianza="alta",
                    origen="reglas",
                ),
                CriterioEvaluado(
                    id="EXC-EMBARAZO",
                    tipo="exclusion",
                    estado="no_aplica",
                    valor=1,
                    confianza="alta",
                    origen="campo",
                ),
                CriterioEvaluado(
                    id="EXC-RENAL",
                    tipo="exclusion",
                    estado="sin_info",
                    confianza="baja",
                    origen="reglas",
                ),
                CriterioEvaluado(
                    id="EXC-INSULINA",
                    tipo="exclusion",
                    estado="cumple",
                    valor=True,
                    cita=i_txt,
                    inicio=i_i,
                    fin=i_f,
                    confianza="alta",
                    origen="reglas",
                ),
                CriterioEvaluado(
                    id="EXC-OTRO-ESTUDIO",
                    tipo="exclusion",
                    estado="no_cumple",
                    valor=False,
                    cita=o_txt,
                    inicio=o_i,
                    fin=o_f,
                    confianza="alta",
                    origen="reglas",
                ),
            ],
            faltantes=["EXC-RENAL"],
            aviso=AvisoMedico(
                texto="PAC-901 presenta exclusión por insulina y falta dato renal.",
                palabras=9,
            ),
            pii=ResumenPII(tipos_redactados=["CORREO"], cantidad=1),
            texto_redactado=texto,
        )
    ]

    if con_bloqueada:
        pacientes.append(
            ResultadoPacienteOut(
                nota_id="NOTA-902",
                paciente="PAC-902",
                bloqueada=True,
                motivo_bloqueo="RESIDUO_PII",
                resultado="revisar",
                pii=ResumenPII(tipos_redactados=["RUT"], cantidad=1),
            )
        )

    return ResultadoEjecucion(
        version=VERSION_CONTRATO,
        estudio=ESTUDIO_ID,
        fecha_referencia=FECHA_REFERENCIA,
        generado_en=datetime(2026, 12, 22, 12, 0, 0, tzinfo=timezone.utc),
        pacientes=pacientes,
        metricas={},
    )


def test_renderizar_informe_vistas_etiquetas_y_aviso() -> None:
    """Incluye las 3 vistas, nota fija humana, etiquetas de exclusión y aviso de métricas."""
    ejecucion = _ejecucion_sintetica()
    html_out = renderizar_informe_html(
        resultados=ejecucion,
        metricas=None,
        titulo="Informe Sintético de Prueba",
        modo_demo="sintetico",
    )

    assert "<!DOCTYPE html>" in html_out
    for vista in ("Bandeja", "Evidencia", "Métricas"):
        assert vista in html_out
    assert AVISO_DECISION_HUMANA in html_out
    assert AVISO_MODO_SINTETICO in html_out
    assert "presente (alerta)" in html_out
    assert "no presente" in html_out
    assert "Métricas no cargadas" in html_out
    # Sin dependencias externas / CDNs.
    assert "http://" not in html_out
    assert "https://" not in html_out

    payload = _extraer_payload_json(html_out)
    assert len(payload["pacientes"]) == 1
    assert payload["pacientes"][0]["paciente"] == "PAC-901"
    # Verifica orden canónico de los 7 criterios en metadata.
    assert [c["id"] for c in payload["criterios_meta"]] == [
        "INC-EDAD",
        "INC-DX",
        "INC-HBA1C",
        "EXC-EMBARAZO",
        "EXC-RENAL",
        "EXC-INSULINA",
        "EXC-OTRO-ESTUDIO",
    ]


def test_nota_bloqueada_no_expone_texto_ni_citas() -> None:
    """Una nota bloqueada no expone texto clínico, criterios ni citas en el HTML."""
    ejecucion = _ejecucion_sintetica(con_bloqueada=True)
    html_out = renderizar_informe_html(
        resultados=ejecucion,
        metricas=None,
        titulo="Prueba Bloqueada",
        modo_demo="local",
    )
    payload = _extraer_payload_json(html_out)
    bloqueadas = [p for p in payload["pacientes"] if p["bloqueada"]]
    assert len(bloqueadas) == 1
    b = bloqueadas[0]
    assert b["nota_id"] == "NOTA-902"
    assert b["motivo_bloqueo"] == "RESIDUO_PII"
    assert b["texto_redactado"] is None
    assert b["criterios"] == []
    assert b["diagnostico"] is None
    assert b["aviso"] is None
    assert b["faltantes"] == []


def test_escape_seguro_xss_en_html_y_json_embebido() -> None:
    """Escapa secuencias XSS en HTML y dentro de <script id='datos-informe'>."""
    carga_xss = '<script>alert(1)</script><!--comentario-->\u2028\u2029'
    ejecucion = _ejecucion_sintetica(texto_xss=carga_xss)
    html_out = renderizar_informe_html(
        resultados=ejecucion,
        metricas=None,
        titulo='<img src=x onerror="alert(1)">',
        modo_demo="sintetico",
        errores_destacados=[
            {
                "id": "ERR-XSS",
                "grupo": "Prueba",
                "estado": "Vigente",
                "criterio": "PII",
                "resumen": "Cierre </script> y <!-- html -->",
            }
        ],
    )

    # Título escapado en HTML.
    assert '<img src=x onerror="alert(1)">' not in html_out
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html_out

    # Dentro del script JSON no debe aparecer </script>, <!-- ni U+2028/U+2029 crudos.
    m = re.search(
        r'<script type="application/json" id="datos-informe">(.*?)</script>',
        html_out,
        flags=re.DOTALL,
    )
    assert m is not None
    bloque_json = m.group(1)
    assert "<script>alert(1)</script>" not in bloque_json
    assert "</script>" not in bloque_json
    assert "<!--" not in bloque_json
    assert "\u2028" not in bloque_json
    assert "\u2029" not in bloque_json
    assert "<\\/script>" in bloque_json
    assert "<\\!--" in bloque_json

    payload = _extraer_payload_json(html_out)
    assert carga_xss in payload["pacientes"][0]["texto_redactado"]


def test_cli_informe_sintetico_sin_data_raw(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CLI informe --sintetico funciona sin data/raw/ e incluye ADV-01..ADV-21."""
    salida = tmp_path / "index.html"
    codigo = cli.main(
        [
            "informe",
            "--sintetico",
            "--metricas",
            str(tmp_path / "no_existe.json"),
            "--salida",
            str(salida),
        ]
    )
    assert codigo == 0
    assert salida.is_file()

    consola = capsys.readouterr().out
    assert "Pacientes incluidos: 21" in consola
    # No debe filtrar texto clínico en stdout.
    assert "Diabetes mellitus" not in consola

    html_out = salida.read_text(encoding="utf-8")
    payload = _extraer_payload_json(html_out)
    ids = [p["nota_id"] for p in payload["pacientes"]]
    assert ids == [f"ADV-{i:02d}" for i in range(1, 22)]
    pacientes_cod = [p["paciente"] for p in payload["pacientes"]]
    assert pacientes_cod == [f"PAC-{800 + i:03d}" for i in range(1, 22)]
    assert "PAC-3" not in html_out
    assert payload["metricas"] is None
    assert AVISO_MODO_SINTETICO in html_out


def test_cli_informe_desde_resultados_sinteticos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CLI informe lee resultados.json sintético y preserva offsets literales."""
    ejecucion = _ejecucion_sintetica(con_bloqueada=True)
    ruta_res = tmp_path / "resultados.json"
    ruta_res.write_text(ejecucion.model_dump_json(indent=2), encoding="utf-8")
    salida = tmp_path / "informe.html"

    codigo = cli.main(
        [
            "informe",
            "--resultados",
            str(ruta_res),
            "--metricas",
            str(tmp_path / "sin_metricas.json"),
            "--salida",
            str(salida),
        ]
    )
    assert codigo == 0
    assert salida.is_file()

    consola = capsys.readouterr().out
    assert "Pacientes incluidos: 2" in consola
    assert "Bloqueadas: 1" in consola

    html_out = salida.read_text(encoding="utf-8")
    payload = _extraer_payload_json(html_out)
    p0 = payload["pacientes"][0]
    for crit in p0["criterios"]:
        if crit["cita"] is not None:
            ini, fin = crit["inicio"], crit["fin"]
            assert p0["texto_redactado"][ini:fin] == crit["cita"]
    assert payload["pacientes"][1]["bloqueada"] is True
    assert payload["pacientes"][1]["texto_redactado"] is None


def test_informe_index_publico_sin_pac_3xx() -> None:
    """Si existe informe/index.html, no contiene ningún código PAC-3xx de data/raw/."""
    ruta = Path("informe/index.html")
    if not ruta.is_file():
        pytest.skip("informe/index.html aún no generado")
    contenido = ruta.read_text(encoding="utf-8")
    assert "PAC-3" not in contenido
    assert AVISO_MODO_SINTETICO in contenido
    assert AVISO_DECISION_HUMANA in contenido
    payload = _extraer_payload_json(contenido)
    assert len(payload["pacientes"]) == 21
    assert all(p["paciente"].startswith("PAC-8") for p in payload["pacientes"])
