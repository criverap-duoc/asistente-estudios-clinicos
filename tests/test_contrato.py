"""Pruebas unitarias de configuración, evidencia, contrato JSON, E/S y CLI."""

from dataclasses import FrozenInstanceError
from datetime import date, datetime, timezone
import json
from pathlib import Path

from pydantic import SecretStr, ValidationError
import pytest

from asistente import cli
from asistente.config import (
    CIE10_DM2,
    CRITERIOS,
    CRITERIOS_POR_COLUMNA,
    CRITERIOS_POR_ID,
    ESTUDIO_ID,
    FECHA_REFERENCIA,
    MARCADORES_PII,
    MAX_PALABRAS_AVISO,
    UMBRALES,
    VERSION_CONTRATO,
)
from asistente.contrato import (
    AvisoMedico,
    CriterioEvaluado,
    Diagnostico,
    ETIQUETAS_LEGIBLES,
    ResultadoEjecucion,
    ResultadoPacienteOut,
    ResumenPII,
    contar_palabras,
)
from asistente.evidencia import Cita, verificar_cita_literal
from asistente.io import (
    NotaClinica,
    cargar_codigos_n231,
    cargar_ejemplos_aceptacion,
    cargar_etiquetas,
    cargar_notas,
)


def _span(texto: str, fragmento: str) -> tuple[str, int, int]:
    """Devuelve (fragmento, inicio, fin) exactos para cadenas sintéticas."""
    inicio = texto.index(fragmento)
    return fragmento, inicio, inicio + len(fragmento)


def test_config_criterios_y_umbrales() -> None:
    """Verifica 3 inclusiones, 4 exclusiones, fecha de referencia e inmutabilidad."""
    assert ESTUDIO_ID == "EST-01"
    assert VERSION_CONTRATO == "1.0"
    assert FECHA_REFERENCIA == date(2026, 12, 16)
    assert CIE10_DM2 == "E11"
    assert MAX_PALABRAS_AVISO == 60

    inclusiones = [c for c in CRITERIOS if c.tipo == "inclusion"]
    exclusiones = [c for c in CRITERIOS if c.tipo == "exclusion"]
    assert len(inclusiones) == 3
    assert len(exclusiones) == 4
    assert len(CRITERIOS) == 7

    assert CRITERIOS_POR_COLUMNA["edad"].id == "INC-EDAD"
    assert CRITERIOS_POR_COLUMNA["diagnostico"].id == "INC-DX"
    assert CRITERIOS_POR_COLUMNA["hba1c"].id == "INC-HBA1C"
    assert CRITERIOS_POR_COLUMNA["embarazo"].id == "EXC-EMBARAZO"
    assert CRITERIOS_POR_COLUMNA["renal"].id == "EXC-RENAL"
    assert CRITERIOS_POR_COLUMNA["insulina"].id == "EXC-INSULINA"
    assert CRITERIOS_POR_COLUMNA["otro_estudio"].id == "EXC-OTRO-ESTUDIO"
    assert set(CRITERIOS_POR_ID.keys()) == {c.id for c in CRITERIOS}

    assert UMBRALES.edad_min == 40
    assert UMBRALES.edad_max == 75
    assert UMBRALES.dm2_meses_min == 12
    assert UMBRALES.hba1c_min == 7.5
    assert UMBRALES.hba1c_max == 10.0
    assert UMBRALES.embarazo_no_aplica_mayor_a == 50
    assert UMBRALES.sexos_embarazo_no_aplica == (1,)
    assert UMBRALES.vfg_exclusion_menor_a == 30.0
    assert UMBRALES.otro_estudio_meses == 6

    with pytest.raises(FrozenInstanceError):
        UMBRALES.edad_min = 41  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        CRITERIOS[0].columna_etiqueta = "otra"  # type: ignore[misc]


def test_etiquetas_legibles() -> None:
    """Confirma la traducción solo para capas de presentación."""
    assert ETIQUETAS_LEGIBLES["candidato"] == "posible candidato"
    assert ETIQUETAS_LEGIBLES["sin_info"] == "sin información"
    assert ETIQUETAS_LEGIBLES["no_candidato"] == "no candidato"
    assert ETIQUETAS_LEGIBLES["no_aplica"] == "no aplica"


def test_verificar_cita_literal_casos() -> None:
    """Cubre cita exacta, offsets, acentos/mayúsculas, vacíos y marcadores PII."""
    texto = "Control sintético: Diagnóstico DM2, HbA1c 8,2 %. Contacto [CORREO]."
    frag, ini, fin = _span(texto, "Diagnóstico DM2")

    assert Cita(cita=frag, inicio=ini, fin=fin).cita == frag
    assert verificar_cita_literal(texto, frag, ini, fin) is True

    # Offset corrido en 1.
    assert verificar_cita_literal(texto, frag, ini + 1, fin + 1) is False
    # Acento alterado.
    assert verificar_cita_literal(texto, "Diagnostico DM2", ini, fin) is False
    # Mayúscula alterada.
    assert verificar_cita_literal(texto, "diagnóstico DM2", ini, fin) is False
    # Cita vacía o de solo espacios.
    assert verificar_cita_literal(texto, "", 0, 0) is False
    texto_esp = "a   b"
    assert verificar_cita_literal(texto_esp, "   ", 1, 4) is False
    # Cita con salto de línea (\n o \r).
    texto_nl = "línea uno\nlínea dos"
    assert verificar_cita_literal(texto_nl, "uno\nlínea", 6, 15) is False
    texto_cr = "línea uno\rlínea dos"
    assert verificar_cita_literal(texto_cr, "uno\rlínea", 6, 15) is False
    # Offsets fuera de rango o invertidos.
    assert verificar_cita_literal(texto, frag, -1, fin) is False
    assert verificar_cita_literal(texto, frag, ini, len(texto) + 1) is False
    assert verificar_cita_literal(texto, frag, fin, ini) is False
    assert verificar_cita_literal(texto, "C", 0, 0) is False

    # Marcadores PII prohibidos dentro o parcialmente solapados con la cita.
    for marcador in MARCADORES_PII:
        texto_pii = f"Nota sintética con {marcador} en línea."
        f_pii, i_pii, e_pii = _span(texto_pii, f"con {marcador}")
        assert verificar_cita_literal(texto_pii, f_pii, i_pii, e_pii) is False

    texto_rut = "ID [RUT] registrado"
    f_rut, i_rut, e_rut = _span(texto_rut, "RUT]")
    assert verificar_cita_literal(texto_rut, f_rut, i_rut, e_rut) is False

    texto_nom = "Paciente [NOMBRE] en control"
    f_nom, i_nom, e_nom = _span(texto_nom, "[NOM")
    assert verificar_cita_literal(texto_nom, f_nom, i_nom, e_nom) is False


def test_round_trip_json_resultado_ejecucion() -> None:
    """Valida serialización y deserialización completa del contrato JSON."""
    texto = (
        "Nota sintética. Diabetes mellitus tipo 2 desde mayo de 2021. "
        "HbA1c 8,4 %. Sin insulina."
    )
    dx_txt, dx_i, dx_f = _span(texto, "Diabetes mellitus tipo 2")
    hba_txt, hba_i, hba_f = _span(texto, "HbA1c 8,4 %")
    ins_txt, ins_i, ins_f = _span(texto, "Sin insulina.")

    ejecucion = ResultadoEjecucion(
        version=VERSION_CONTRATO,
        estudio=ESTUDIO_ID,
        fecha_referencia=FECHA_REFERENCIA,
        generado_en=datetime(2026, 12, 16, 10, 30, 0, tzinfo=timezone.utc),
        pacientes=[
            ResultadoPacienteOut(
                nota_id="NOTA-901",
                paciente="PAC-901",
                bloqueada=False,
                resultado="candidato",
                diagnostico=Diagnostico(
                    cie10=CIE10_DM2,
                    cita=dx_txt,
                    inicio=dx_i,
                    fin=dx_f,
                ),
                criterios=[
                    CriterioEvaluado(
                        id="INC-HBA1C",
                        tipo="inclusion",
                        estado="cumple",
                        valor=8.4,
                        cita=hba_txt,
                        inicio=hba_i,
                        fin=hba_f,
                        confianza="alta",
                        origen="reglas",
                    ),
                    CriterioEvaluado(
                        id="EXC-EMBARAZO",
                        tipo="exclusion",
                        estado="no_aplica",
                        valor=1,
                        cita=None,
                        inicio=None,
                        fin=None,
                        confianza="alta",
                        origen="campo",
                    ),
                    CriterioEvaluado(
                        id="EXC-INSULINA",
                        tipo="exclusion",
                        estado="no_cumple",
                        valor=False,
                        cita=ins_txt,
                        inicio=ins_i,
                        fin=ins_f,
                        confianza="media",
                        origen="llm",
                    ),
                ],
                faltantes=[],
                aviso=AvisoMedico(
                    texto="PAC-901 cumple criterios preliminares para EST-01.",
                    palabras=6,
                ),
                pii=ResumenPII(tipos_redactados=["CORREO"], cantidad=1),
                texto_redactado=texto,
            ),
            ResultadoPacienteOut(
                nota_id="NOTA-902",
                paciente="PAC-902",
                bloqueada=True,
                motivo_bloqueo="RESIDUO_PII",
                resultado="revisar",
                pii=ResumenPII(tipos_redactados=["RUT"], cantidad=1),
            ),
        ],
        metricas={"evaluadas": 2, "bloqueadas": 1},
    )

    # Verifica que model_dump(mode="json") produce JSON serializable con json.dumps.
    datos_json = ejecucion.model_dump(mode="json")
    assert json.loads(json.dumps(datos_json)) == datos_json

    payload = ejecucion.model_dump_json()
    reconstruida = ResultadoEjecucion.model_validate_json(payload)
    assert reconstruida == ejecucion


def test_invariante_citas_en_resultado_paciente() -> None:
    """Rechaza citas no literales o con PII en diagnóstico y criterios."""
    texto = "Paciente ficticio con HbA1c 8,1 % y [NOMBRE]."
    hba_txt, hba_i, hba_f = _span(texto, "HbA1c 8,1 %")

    # Offset corrido en diagnóstico.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-910",
            paciente="PAC-910",
            bloqueada=False,
            resultado="revisar",
            diagnostico=Diagnostico(
                cie10=CIE10_DM2,
                cita=hba_txt,
                inicio=hba_i + 1,
                fin=hba_f + 1,
            ),
            texto_redactado=texto,
        )

    # Acento o mayúscula alterada en criterio.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-911",
            paciente="PAC-911",
            bloqueada=False,
            resultado="revisar",
            criterios=[
                CriterioEvaluado(
                    id="INC-HBA1C",
                    tipo="inclusion",
                    estado="cumple",
                    valor=8.1,
                    cita="hba1c 8,1 %",
                    inicio=hba_i,
                    fin=hba_f,
                    confianza="alta",
                    origen="reglas",
                )
            ],
            texto_redactado=texto,
        )

    # Marcador PII dentro de cita de criterio.
    pii_txt, pii_i, pii_f = _span(texto, "[NOMBRE]")
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-912",
            paciente="PAC-912",
            bloqueada=False,
            resultado="revisar",
            criterios=[
                CriterioEvaluado(
                    id="INC-EDAD",
                    tipo="inclusion",
                    estado="sin_info",
                    cita=pii_txt,
                    inicio=pii_i,
                    fin=pii_f,
                    confianza="baja",
                    origen="llm",
                )
            ],
            texto_redactado=texto,
        )

    # C1: bloqueada=False con texto_redactado=None (y cita inventada) falla.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-913",
            paciente="PAC-913",
            bloqueada=False,
            resultado="revisar",
            diagnostico=Diagnostico(
                cie10=CIE10_DM2,
                cita="DM2 inventada",
                inicio=0,
                fin=13,
            ),
            texto_redactado=None,
        )


def test_criterio_origen_campo_derivado_llm_y_validaciones() -> None:
    """Valida origen, valor sin str, tipo correcto, no_aplica y offsets."""
    c_campo = CriterioEvaluado(
        id="EXC-EMBARAZO",
        tipo="exclusion",
        estado="no_aplica",
        valor=1,
        confianza="alta",
        origen="campo",
    )
    assert c_campo.cita is None

    # R3: origen="derivado" con cita=None pasa y con cita no nula falla.
    c_derivado = CriterioEvaluado(
        id="EXC-EMBARAZO",
        tipo="exclusion",
        estado="no_aplica",
        valor=True,
        confianza="alta",
        origen="derivado",
    )
    assert c_derivado.cita is None

    with pytest.raises(ValidationError):
        CriterioEvaluado(
            id="EXC-EMBARAZO",
            tipo="exclusion",
            estado="no_aplica",
            cita="mujer 55 años",
            inicio=0,
            fin=13,
            confianza="alta",
            origen="derivado",
        )

    with pytest.raises(ValidationError):
        CriterioEvaluado(
            id="EXC-EMBARAZO",
            tipo="exclusion",
            estado="no_aplica",
            cita="hombre",
            inicio=0,
            fin=6,
            confianza="alta",
            origen="campo",
        )

    with pytest.raises(ValidationError):
        CriterioEvaluado(
            id="INC-EDAD",
            tipo="inclusion",
            estado="cumple",
            cita="52 años",
            inicio=None,
            fin=None,
            confianza="alta",
            origen="reglas",
        )

    # R3: origen="llm" con estado="cumple" o "no_cumple" y cita=None falla.
    for estado in ("cumple", "no_cumple"):
        with pytest.raises(ValidationError):
            CriterioEvaluado(
                id="EXC-INSULINA",
                tipo="exclusion",
                estado=estado,
                confianza="media",
                origen="llm",
            )

    # R1: valor de tipo str (p. ej. nombre) falla.
    with pytest.raises(ValidationError):
        CriterioEvaluado(
            id="INC-EDAD",
            tipo="inclusion",
            estado="sin_info",
            valor="Juan Pérez",  # type: ignore[arg-type]
            confianza="baja",
            origen="campo",
        )

    # R2: tipo incompatible con id falla.
    with pytest.raises(ValidationError):
        CriterioEvaluado(
            id="INC-EDAD",
            tipo="exclusion",
            estado="sin_info",
            confianza="baja",
            origen="campo",
        )

    # R2: estado="no_aplica" solo permitido en EXC-EMBARAZO.
    with pytest.raises(ValidationError):
        CriterioEvaluado(
            id="INC-HBA1C",
            tipo="inclusion",
            estado="no_aplica",
            confianza="alta",
            origen="campo",
        )


def test_criterios_duplicados_y_patron_paciente() -> None:
    """R2: id duplicado falla; paciente debe cumplir ^PAC-\\d{3}$."""
    texto = "Nota sintética: edad 55 años."
    c_edad = CriterioEvaluado(
        id="INC-EDAD",
        tipo="inclusion",
        estado="sin_info",
        confianza="baja",
        origen="campo",
    )
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-914",
            paciente="PAC-001",
            bloqueada=False,
            resultado="revisar",
            criterios=[c_edad, c_edad],
            texto_redactado=texto,
        )

    for paciente_invalido in ("PAC-1", "Juan", "PAC-1234", "pac-001"):
        with pytest.raises(ValidationError):
            ResultadoPacienteOut(
                nota_id="NOTA-915",
                paciente=paciente_invalido,
                bloqueada=True,
                motivo_bloqueo="RESIDUO_PII",
                resultado="revisar",
            )


def test_bloqueada_invariantes() -> None:
    """Una nota bloqueada falla cerrado y nunca expone texto ni inferencias."""
    bloqueada = ResultadoPacienteOut(
        nota_id="NOTA-920",
        paciente="PAC-920",
        bloqueada=True,
        motivo_bloqueo="RESIDUO_PII",
        resultado="revisar",
    )
    assert bloqueada.texto_redactado is None

    # C4: mutación posterior sobre nota bloqueada falla.
    with pytest.raises(ValidationError):
        bloqueada.texto_redactado = "texto"

    # C4: campo extra falla en construcción y en asignación.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-920",
            paciente="PAC-920",
            bloqueada=True,
            motivo_bloqeo="RESIDUO_PII",  # type: ignore[call-arg]
            resultado="revisar",
        )
    with pytest.raises(ValidationError):
        Cita(cita="ok", inicio=0, fin=2, extra_campo=1)  # type: ignore[call-arg]

    # C3: motivo_bloqueo libre y tipos_redactados fuera del conjunto cerrado fallan.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-923",
            paciente="PAC-923",
            bloqueada=True,
            motivo_bloqueo="residuo: 12.345.678-9",  # type: ignore[arg-type]
            resultado="revisar",
        )
    with pytest.raises(ValidationError):
        ResumenPII(tipos_redactados=["DOMICILIO"], cantidad=1)  # type: ignore[list-item]

    # No puede exponer texto_redactado.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-921",
            paciente="PAC-921",
            bloqueada=True,
            motivo_bloqueo="RESIDUO_PII",
            resultado="revisar",
            texto_redactado="texto que no debe salir",
        )

    # No puede tener resultado distinto de 'revisar'.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-922",
            paciente="PAC-922",
            bloqueada=True,
            motivo_bloqueo="RESIDUO_PII",
            resultado="no_candidato",
        )

    # C3: no puede incluir faltantes.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-923",
            paciente="PAC-923",
            bloqueada=True,
            motivo_bloqueo="ERROR_PROCESAMIENTO",
            resultado="revisar",
            faltantes=["INC-HBA1C"],
        )

    # No puede incluir criterios, diagnóstico ni aviso.
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-924",
            paciente="PAC-924",
            bloqueada=True,
            motivo_bloqueo="RESIDUO_PII",
            resultado="revisar",
            criterios=[
                CriterioEvaluado(
                    id="INC-EDAD",
                    tipo="inclusion",
                    estado="sin_info",
                    confianza="baja",
                    origen="campo",
                )
            ],
        )
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-925",
            paciente="PAC-925",
            bloqueada=True,
            motivo_bloqueo="RESIDUO_PII",
            resultado="revisar",
            diagnostico=Diagnostico(cie10="E11", cita="DM2", inicio=0, fin=3),
        )
    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-926",
            paciente="PAC-926",
            bloqueada=True,
            motivo_bloqueo="RESIDUO_PII",
            resultado="revisar",
            aviso=AvisoMedico(texto="PAC-926 revisar.", palabras=2),
        )


def test_aviso_medico_invariantes() -> None:
    """C2: conteo exacto, máximo 60 palabras, sin marcadores PII y PAC coincidente."""
    texto_60 = " ".join(["palabra"] * 60)
    assert contar_palabras(texto_60) == 60
    aviso_60 = AvisoMedico(texto=texto_60, palabras=60)
    assert aviso_60.palabras == 60

    # 80 palabras declarando 10 falla.
    with pytest.raises(ValidationError):
        AvisoMedico(texto=" ".join(["palabra"] * 80), palabras=10)

    # 61 palabras declarando 61 falla.
    with pytest.raises(ValidationError):
        AvisoMedico(texto=" ".join(["palabra"] * 61), palabras=61)

    with pytest.raises(ValidationError):
        AvisoMedico(texto="", palabras=-1)

    # Marcador PII en aviso.texto falla.
    for marcador in MARCADORES_PII:
        with pytest.raises(ValidationError):
            AvisoMedico(texto=f"Revisar paciente {marcador}.", palabras=3)

    # PAC distinto en aviso.texto falla; el propio PAC pasa.
    texto_base = "Nota sintética sin datos personales."
    aviso_ok = AvisoMedico(texto="PAC-001 revisar criterios.", palabras=3)
    ok = ResultadoPacienteOut(
        nota_id="NOTA-930",
        paciente="PAC-001",
        bloqueada=False,
        resultado="revisar",
        aviso=aviso_ok,
        texto_redactado=texto_base,
    )
    assert ok.aviso is not None

    with pytest.raises(ValidationError):
        ResultadoPacienteOut(
            nota_id="NOTA-931",
            paciente="PAC-001",
            bloqueada=False,
            resultado="revisar",
            aviso=AvisoMedico(texto="PAC-999 revisar criterios.", palabras=3),
            texto_redactado=texto_base,
        )


def test_generado_en_exige_zona_horaria() -> None:
    """R4: generado_en sin zona horaria falla."""
    with pytest.raises(ValidationError):
        ResultadoEjecucion(
            version=VERSION_CONTRATO,
            estudio=ESTUDIO_ID,
            fecha_referencia=FECHA_REFERENCIA,
            generado_en=datetime(2026, 12, 16, 10, 30, 0),
            pacientes=[],
        )


def test_io_lectura_csv_json_y_n231_bom(tmp_path: Path) -> None:
    """Prueba carga de notas, etiquetas, JSON y tabla N231 UTF-8 BOM con ';'."""
    notas_csv = tmp_path / "notas_clinicas.csv"
    notas_csv.write_text(
        "nota_id,paciente_id,tipo_identificador,sexo_biologico_codigo,medico_id,texto\n"
        'NOTA-900,PAC-900,7,2,MED-01,"Texto sintético de prueba, sin datos reales."\n',
        encoding="utf-8-sig",
    )
    notas = cargar_notas(notas_csv)
    assert len(notas) == 1
    assert notas[0].nota_id == "NOTA-900"
    assert notas[0].tipo_identificador == 7
    assert notas[0].sexo_biologico_codigo == 2
    assert isinstance(notas[0].texto, SecretStr)
    assert notas[0].texto.get_secret_value() == "Texto sintético de prueba, sin datos reales."
    assert "Texto sintético" not in repr(notas[0])

    # R3: ValidationError en NotaClinica no expone el texto secreto.
    secreto = "TEXTO_CONFIDENCIAL_SINTETICO_XYZ"
    with pytest.raises(ValidationError) as exc_info:
        NotaClinica(
            nota_id="NOTA-999",
            paciente_id="PAC-999",
            tipo_identificador="no_entero",  # type: ignore[arg-type]
            sexo_biologico_codigo=2,
            medico_id="MED-01",
            texto=secreto,
        )
    assert secreto not in str(exc_info.value)

    etiquetas_csv = tmp_path / "etiquetas.csv"
    etiquetas_csv.write_text(
        "nota_id,resultado,edad,diagnostico,hba1c,embarazo,renal,insulina,otro_estudio\n"
        "NOTA-900,revisar,cumple,cumple,sin_info,no_aplica,no_cumple,no_cumple,no_cumple\n",
        encoding="utf-8-sig",
    )
    etiquetas = cargar_etiquetas(etiquetas_csv)
    assert len(etiquetas) == 1
    assert etiquetas[0].resultado == "revisar"
    assert etiquetas[0].hba1c == "sin_info"
    assert etiquetas[0].embarazo == "no_aplica"

    ejemplos_json = tmp_path / "ejemplos_aceptacion.json"
    ejemplos_json.write_text(
        json.dumps({"fecha_referencia": "2026-12-16", "CA1": "regla sintética"}),
        encoding="utf-8",
    )
    ejemplos = cargar_ejemplos_aceptacion(ejemplos_json)
    assert ejemplos["fecha_referencia"] == "2026-12-16"

    # R4: BOM y espacios en encabezados de tabla N231.
    n231_csv = tmp_path / "sexo_biologico_v1.0.0.csv"
    n231_csv.write_text(
        " Código ; Valor \n1;Hombre\n2;Mujer\n",
        encoding="utf-8-sig",
    )
    codigos = cargar_codigos_n231(n231_csv)
    assert [(c.codigo, c.valor) for c in codigos] == [(1, "Hombre"), (2, "Mujer")]


def test_cli_subcomandos_en_help(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verifica que los 5 subcomandos estén registrados y sin stubs pendientes."""
    assert not hasattr(cli, "_BLOQUES_PENDIENTES")
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["--help"])
    assert exc_info.value.code == 0
    salida = capsys.readouterr().out
    for subcomando in ("redactar", "evaluar", "avisos", "accion", "informe"):
        assert subcomando in salida
    assert "pendiente:" not in salida.lower()
