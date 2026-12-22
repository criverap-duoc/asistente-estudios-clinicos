"""Pruebas de decisión (R4/R5), avisos (R7/CA6), registro JSONL, pipeline y CLI."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from pydantic import ValidationError
import pytest

from asistente import cli
from asistente.aviso import CIERRE_AVISO, generar_aviso
from asistente.config import CRITERIOS, MAX_PALABRAS_AVISO
from asistente.contrato import (
    AvisoMedico,
    CriterioEvaluado,
    ResultadoEjecucion,
    ResultadoPacienteOut,
)
from asistente.decision import decidir, estado_efectivo, validar_coherencia
from asistente.io import NotaClinica, cargar_notas
from asistente.pipeline import procesar_nota, procesar_notas
from asistente.privacidad.verificador_pii import verificar_texto_redactado
from asistente.registro import RegistroAccion, listar_acciones, registrar_accion

_RUTA_NOTAS = Path("data/raw/notas_clinicas.csv")
_RUTA_EJEMPLOS = Path("data/raw/ejemplos_aceptacion.json")
_FALTA_RAW = not (_RUTA_NOTAS.is_file() and _RUTA_EJEMPLOS.is_file())


def _criterio(
    criterio_id: str,
    estado: str,
    *,
    confianza: str = "alta",
    cita: str | None = "cita literal sintética",
    origen: str = "reglas",
) -> CriterioEvaluado:
    definicion = next(d for d in CRITERIOS if d.id == criterio_id)
    if origen in ("campo", "derivado"):
        cita = None
    inicio = 0 if cita is not None else None
    fin = len(cita) if cita is not None else None
    return CriterioEvaluado(
        id=definicion.id,
        tipo=definicion.tipo,
        estado=estado,  # type: ignore[arg-type]
        cita=cita,
        inicio=inicio,
        fin=fin,
        confianza=confianza,  # type: ignore[arg-type]
        origen=origen,  # type: ignore[arg-type]
    )


def _criterios_candidato_ideal(embarazo: str = "no_cumple") -> list[CriterioEvaluado]:
    return [
        _criterio("INC-EDAD", "cumple"),
        _criterio("INC-DX", "cumple"),
        _criterio("INC-HBA1C", "cumple"),
        _criterio(
            "EXC-EMBARAZO",
            embarazo,
            origen="derivado" if embarazo == "no_aplica" else "reglas",
        ),
        _criterio("EXC-RENAL", "no_cumple"),
        _criterio("EXC-INSULINA", "no_cumple"),
        _criterio("EXC-OTRO-ESTUDIO", "no_cumple"),
    ]


def _reemplazar(
    criterios: list[CriterioEvaluado],
    nuevo: CriterioEvaluado,
) -> list[CriterioEvaluado]:
    return [nuevo if c.id == nuevo.id else c for c in criterios]


# ---------------------------------------------------------------------------
# 1. Decisión determinista R4/R5 y coherencia
# ---------------------------------------------------------------------------


def test_estado_efectivo_degrada_confianza_baja() -> None:
    """Confianza baja degrada cualquier estado distinto de sin_info a sin_info."""
    assert estado_efectivo(_criterio("INC-EDAD", "cumple", confianza="baja")) == "sin_info"
    assert estado_efectivo(_criterio("INC-EDAD", "no_cumple", confianza="baja")) == "sin_info"
    assert estado_efectivo(_criterio("EXC-RENAL", "cumple", confianza="baja")) == "sin_info"
    assert estado_efectivo(_criterio("INC-EDAD", "sin_info", confianza="baja", cita=None)) == "sin_info"
    assert estado_efectivo(_criterio("INC-EDAD", "cumple", confianza="media")) == "cumple"
    assert estado_efectivo(_criterio("INC-EDAD", "cumple", confianza="alta")) == "cumple"


def test_decidir_candidato_ideal_y_embarazo_no_aplica() -> None:
    """Candidato ideal con embarazo no_cumple o no_aplica -> candidato, faltantes=[]."""
    assert decidir(_criterios_candidato_ideal("no_cumple")) == ("candidato", [])
    assert decidir(_criterios_candidato_ideal("no_aplica")) == ("candidato", [])


def test_decidir_descarte_firme_inclusion_y_exclusion() -> None:
    """Descarte con confianza alta y cita -> no_candidato."""
    base = _criterios_candidato_ideal()

    c_inc = _reemplazar(base, _criterio("INC-EDAD", "no_cumple", confianza="alta"))
    assert decidir(c_inc) == ("no_candidato", [])

    c_exc = _reemplazar(base, _criterio("EXC-INSULINA", "cumple", confianza="alta"))
    assert decidir(c_exc) == ("no_candidato", [])


def test_decidir_fallo_y_sin_info_prevalece_no_candidato() -> None:
    """Fallo firme + sin_info simultáneo -> no_candidato prevalece y reporta faltantes."""
    base = _criterios_candidato_ideal()
    casos = _reemplazar(base, _criterio("EXC-RENAL", "cumple", confianza="alta"))
    casos = _reemplazar(casos, _criterio("INC-HBA1C", "sin_info", confianza="baja", cita=None))
    casos = _reemplazar(casos, _criterio("EXC-OTRO-ESTUDIO", "sin_info", confianza="baja", cita=None))
    assert decidir(casos) == ("no_candidato", ["INC-HBA1C", "EXC-OTRO-ESTUDIO"])


def test_decidir_descartes_tentativos_van_a_revisar() -> None:
    """Sin cita o sin confianza alta nunca puede etiquetar no_candidato."""
    base = _criterios_candidato_ideal()

    # Inclusión no_cumple sin cita -> revisar
    c1 = _reemplazar(base, _criterio("INC-DX", "no_cumple", confianza="alta", cita=None))
    assert decidir(c1) == ("revisar", ["INC-DX"])

    # Inclusión no_cumple con confianza media -> revisar
    c2 = _reemplazar(base, _criterio("INC-DX", "no_cumple", confianza="media"))
    assert decidir(c2) == ("revisar", ["INC-DX"])

    # Exclusión cumple sin cita -> revisar
    c3 = _reemplazar(base, _criterio("EXC-INSULINA", "cumple", confianza="alta", cita=None))
    assert decidir(c3) == ("revisar", ["EXC-INSULINA"])

    # Exclusión cumple con confianza baja -> degradado a sin_info y revisar
    c4 = _reemplazar(base, _criterio("EXC-INSULINA", "cumple", confianza="baja"))
    assert decidir(c4) == ("revisar", ["EXC-INSULINA"])


def test_decidir_cumple_con_confianza_baja_y_criterios_faltantes() -> None:
    """cumple con confianza baja se degrada; criterios ausentes -> revisar."""
    base = _criterios_candidato_ideal()
    c_baja = _reemplazar(base, _criterio("INC-HBA1C", "cumple", confianza="baja"))
    assert decidir(c_baja) == ("revisar", ["INC-HBA1C"])

    incompleta = [c for c in base if c.id not in ("INC-DX", "EXC-RENAL")]
    assert decidir(incompleta) == ("revisar", ["INC-DX", "EXC-RENAL"])


def test_validar_coherencia_ok_e_inconsistencias() -> None:
    """validar_coherencia retorna [] en casos válidos y detecta desvíos."""
    texto = "cita literal sintética"
    criterios = _criterios_candidato_ideal("no_aplica")
    res, falt = decidir(criterios)
    aviso = generar_aviso("PAC-001", res, criterios, falt)

    ok = ResultadoPacienteOut(
        nota_id="NOTA-901",
        paciente="PAC-001",
        bloqueada=False,
        resultado=res,
        criterios=criterios,
        faltantes=falt,
        aviso=aviso,
        texto_redactado=texto,
    )
    assert validar_coherencia(ok) == []

    # Criterios incompletos
    incompleto = ResultadoPacienteOut(
        nota_id="NOTA-902",
        paciente="PAC-002",
        bloqueada=False,
        resultado="revisar",
        criterios=criterios[:-1],
        faltantes=["EXC-OTRO-ESTUDIO"],
        aviso=AvisoMedico(texto="PAC-002 revisar EST-01.", palabras=3),
        texto_redactado=texto,
    )
    assert any("Faltan criterios" in m for m in validar_coherencia(incompleto))

    # no_candidato sin descarte firme y con aviso presente
    falso_nc = ResultadoPacienteOut(
        nota_id="NOTA-903",
        paciente="PAC-003",
        bloqueada=False,
        resultado="no_candidato",
        criterios=criterios,
        faltantes=[],
        aviso=AvisoMedico(texto="PAC-003 revisar EST-01.", palabras=3),
        texto_redactado=texto,
    )
    mensajes = validar_coherencia(falso_nc)
    assert any("no coincide con decidir" in m for m in mensajes)
    assert any("requiere al menos un criterio de descarte" in m for m in mensajes)
    assert any("no debe incluir aviso" in m for m in mensajes)

    # candidato sin aviso
    sin_aviso = ResultadoPacienteOut(
        nota_id="NOTA-904",
        paciente="PAC-004",
        bloqueada=False,
        resultado="candidato",
        criterios=criterios,
        faltantes=[],
        aviso=None,
        texto_redactado=texto,
    )
    assert any("requiere aviso" in m for m in validar_coherencia(sin_aviso))


# ---------------------------------------------------------------------------
# 2. Generación de avisos (CA6)
# ---------------------------------------------------------------------------


def test_generar_aviso_candidato_revisar_y_no_candidato() -> None:
    """CA6: <= 60 palabras, sin PII, solo PAC-###, cierre fijo y None si no_candidato."""
    # Candidato
    c_cand = _criterios_candidato_ideal("no_aplica")
    aviso_cand = generar_aviso("PAC-101", "candidato", c_cand, [])
    assert aviso_cand is not None
    assert aviso_cand.palabras <= MAX_PALABRAS_AVISO
    assert "PAC-101" in aviso_cand.texto
    assert CIERRE_AVISO in aviso_cand.texto
    assert verificar_texto_redactado(aviso_cand.texto) == []
    assert "no aplica" in aviso_cand.texto

    # Revisar peor caso: los 7 criterios faltantes
    todos_faltantes = [d.id for d in CRITERIOS]
    c_rev_7 = [_criterio(cid, "sin_info", confianza="baja", cita=None) for cid in todos_faltantes]
    aviso_rev = generar_aviso("PAC-102", "revisar", c_rev_7, todos_faltantes)
    assert aviso_rev is not None
    assert aviso_rev.palabras <= MAX_PALABRAS_AVISO
    assert "PAC-102" in aviso_rev.texto
    assert CIERRE_AVISO in aviso_rev.texto
    assert verificar_texto_redactado(aviso_rev.texto) == []
    for etiqueta in ("edad", "DM2", "HbA1c", "embarazo", "renal", "insulina", "otro estudio"):
        assert etiqueta in aviso_rev.texto

    # no_candidato -> None
    c_nc = _reemplazar(c_cand, _criterio("EXC-INSULINA", "cumple", confianza="alta"))
    assert generar_aviso("PAC-103", "no_candidato", c_nc, []) is None


def test_pipeline_nota_bloqueada_no_genera_aviso(monkeypatch: pytest.MonkeyPatch) -> None:
    """Una nota con residuo PII o error se bloquea fail-closed y no genera aviso."""
    nota_sintetica = NotaClinica(
        nota_id="NOTA-800",
        paciente_id="PAC-800",
        tipo_identificador=7,
        sexo_biologico_codigo=1,
        medico_id="MED-01",
        texto="Control clínico sintético de prueba.",
    )

    # Simula residuo PII detectado por el verificador
    monkeypatch.setattr(
        "asistente.pipeline.verificar_texto_redactado",
        lambda _texto: ["DIGITOS_LARGOS"],
    )
    res_pii = procesar_nota(nota_sintetica)
    assert res_pii.bloqueada is True
    assert res_pii.motivo_bloqueo == "RESIDUO_PII"
    assert res_pii.resultado == "revisar"
    assert res_pii.aviso is None
    assert res_pii.texto_redactado is None
    assert res_pii.criterios == []
    assert res_pii.faltantes == []
    assert validar_coherencia(res_pii) == []

    # Simula excepción inesperada en procesamiento
    def _fallar(_texto: str) -> list[str]:
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr("asistente.pipeline.verificar_texto_redactado", _fallar)
    res_err = procesar_nota(nota_sintetica)
    assert res_err.bloqueada is True
    assert res_err.motivo_bloqueo == "ERROR_PROCESAMIENTO"
    assert res_err.resultado == "revisar"
    assert res_err.aviso is None
    assert res_err.texto_redactado is None
    assert validar_coherencia(res_err) == []


# ---------------------------------------------------------------------------
# 3. Registro de acciones JSONL
# ---------------------------------------------------------------------------


def test_registro_acciones_jsonl_y_filtros(tmp_path: Path) -> None:
    """Registro, lectura, filtros por nota/médico y validaciones Pydantic."""
    ruta = tmp_path / "subdir" / "acciones.jsonl"
    assert listar_acciones(ruta) == []

    t0 = datetime(2026, 12, 16, 10, 0, 0, tzinfo=timezone(timedelta(hours=-3)))
    r1 = registrar_accion(
        ruta,
        nota_id="NOTA-001",
        medico_id="MED-01",
        accion="visto",
        paciente="PAC-001",
        reloj=lambda: t0,
    )
    registrar_accion(
        ruta,
        nota_id="NOTA-002",
        medico_id="MED-02",
        accion="acepto_evaluar",
        reloj=lambda: t0 + timedelta(minutes=5),
    )

    assert r1.paciente == "PAC-001"
    assert len(listar_acciones(ruta)) == 2
    assert len(listar_acciones(ruta, nota_id="NOTA-001")) == 1
    assert len(listar_acciones(ruta, medico_id="MED-02")) == 1
    assert len(listar_acciones(ruta, nota_id="NOTA-001", medico_id="MED-02")) == 0

    # Acción inválida
    with pytest.raises(ValidationError):
        registrar_accion(ruta, nota_id="NOTA-003", medico_id="MED-01", accion="llamar")  # type: ignore[arg-type]

    # Paciente mal formado
    with pytest.raises(ValidationError):
        registrar_accion(ruta, nota_id="NOTA-003", medico_id="MED-01", accion="visto", paciente="PAC-1")

    # Campo extra / texto libre rechazado
    with pytest.raises(ValidationError):
        RegistroAccion(
            nota_id="NOTA-003",
            medico_id="MED-01",
            accion="descarto",
            registrado_en=t0,
            comentario="texto libre prohibido",  # type: ignore[call-arg]
        )


# ---------------------------------------------------------------------------
# 4. CLI avisos y accion sobre datos sintéticos
# ---------------------------------------------------------------------------


def test_cli_avisos_y_accion_sinteticos(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI avisos produce JSON revalidable y accion registra/lista correctamente."""
    entrada = tmp_path / "notas.csv"
    entrada.write_text(
        "nota_id,paciente_id,tipo_identificador,sexo_biologico_codigo,medico_id,texto\n"
        'NOTA-901,PAC-901,7,1,MED-01,"Paciente hombre de 60 años. Diabetes mellitus tipo 2 desde mayo de 2021. HbA1c 8,2 %. VFG 72 mL/min. Sin insulina. No participa en otros estudios clínicos."\n'
        'NOTA-902,PAC-902,7,2,MED-02,"Paciente mujer de 42 años. Diabetes mellitus tipo 2 desde junio de 2022. VFG 65 mL/min. Sin insulina. No participa en otros estudios clínicos."\n',
        encoding="utf-8-sig",
    )
    ruta_res = tmp_path / "resultados.json"
    ruta_avi = tmp_path / "avisos.json"

    codigo = cli.main(
        [
            "avisos",
            "--entrada",
            str(entrada),
            "--resultados",
            str(ruta_res),
            "--salida",
            str(ruta_avi),
        ]
    )
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "Total procesadas: 2" in salida
    assert "Avisos > 60 palabras: 0" in salida
    # Prohibido imprimir texto clínico en consola
    assert "HbA1c" not in salida
    assert "Diabetes" not in salida

    ejecucion = ResultadoEjecucion.model_validate_json(ruta_res.read_text(encoding="utf-8"))
    assert len(ejecucion.pacientes) == 2
    for p in ejecucion.pacientes:
        assert validar_coherencia(p) == []

    avisos_data = json.loads(ruta_avi.read_text(encoding="utf-8"))
    assert len(avisos_data["avisos"]) == 2
    for item in avisos_data["avisos"]:
        assert item["palabras"] <= MAX_PALABRAS_AVISO
        assert verificar_texto_redactado(item["texto"]) == []

    ruta_reg = tmp_path / "acciones.jsonl"
    assert (
        cli.main(
            [
                "accion",
                "--nota-id",
                "NOTA-901",
                "--medico-id",
                "MED-01",
                "--accion",
                "acepto_evaluar",
                "--paciente",
                "PAC-901",
                "--registro",
                str(ruta_reg),
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        cli.main(
            [
                "accion",
                "--listar",
                "--medico-id",
                "MED-01",
                "--registro",
                str(ruta_reg),
            ]
        )
        == 0
    )
    salida_listar = capsys.readouterr().out
    assert "Acciones encontradas: 1" in salida_listar
    assert "NOTA-901" in salida_listar


# ---------------------------------------------------------------------------
# 5. Integración sobre data/raw/ (sin leer etiquetas.csv)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(_FALTA_RAW, reason="Faltan archivos en data/raw/ para integración.")
def test_integracion_ca2_ca4_ca5_ca6_sin_etiquetas() -> None:
    """Verifica CA2, CA4, CA5 y CA6 sobre las 60 notas sin leer etiquetas.csv."""
    notas = cargar_notas(_RUTA_NOTAS)
    ejecucion = procesar_notas(notas)

    # CA2: JSON completo valida ResultadoEjecucion
    revalidada = ResultadoEjecucion.model_validate_json(ejecucion.model_dump_json())
    assert len(revalidada.pacientes) == 60

    por_nota = {p.nota_id: p for p in revalidada.pacientes}

    # Coherencia en todas las notas y CA6 en todos los avisos
    for p in revalidada.pacientes:
        assert validar_coherencia(p) == [], f"Incoherencia en {p.nota_id}"
        if p.aviso is not None:
            assert p.aviso.palabras <= MAX_PALABRAS_AVISO
            assert verificar_texto_redactado(p.aviso.texto) == []

    # CA4: NOTA-025 -> INC-HBA1C == sin_info, revisar, aviso <= 60 palabras
    n025 = por_nota["NOTA-025"]
    c_hba_025 = next(c for c in n025.criterios if c.id == "INC-HBA1C")
    assert c_hba_025.estado == "sin_info"
    assert n025.resultado == "revisar"
    assert n025.aviso is not None
    assert n025.aviso.palabras <= MAX_PALABRAS_AVISO

    # CA5: NOTA-028 -> EXC-INSULINA == cumple con cita, no_candidato, aviso is None
    n028 = por_nota["NOTA-028"]
    c_ins_028 = next(c for c in n028.criterios if c.id == "EXC-INSULINA")
    assert c_ins_028.estado == "cumple"
    assert c_ins_028.cita is not None
    assert n028.resultado == "no_candidato"
    assert n028.aviso is None
