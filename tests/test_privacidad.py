"""Pruebas de la capa de privacidad: redactor, verificador, guardia LLM y CLI `redactar`.

Las pruebas unitarias son 100 % sintéticas. Las de integración leen `data/raw/` solo
en memoria y se omiten si faltan los archivos locales (están en .gitignore).
"""

from __future__ import annotations

import ast
import csv
import dataclasses
import json
import re
from pathlib import Path

import pytest

from asistente.cli import main
from asistente.io import NotaClinica, cargar_notas
from asistente.llm import cliente as modulo_cliente
from asistente.llm.cliente import ClienteLLMGuardado, FugaPII
from asistente.llm.simulado import ClienteSimulado
from asistente.privacidad import verificador_pii
from asistente.privacidad.redactor import ResultadoRedaccion, redactar_nota, redactar_texto
from asistente.privacidad.verificador_pii import tiene_residuo_pii, verificar_texto_redactado

RAIZ = Path(__file__).resolve().parent.parent
CSV_REAL = RAIZ / "data" / "raw" / "notas_clinicas.csv"
VERDAD_REAL = RAIZ / "data" / "raw" / "pii_verdad.json"

# --------------------------------------------------------------------------
# Redactor: RUT
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rut",
    [
        "12.345.678-5",  # DV válido
        "12.345.678-9",  # DV inválido (no se valida módulo 11)
        "12.345.678-K",
        "9.876.543-k",
        "5.123.456-0",
        "12345678-5",
        "12345678-k",
        "1234567-8",
        "12.345.678 - 5",
        "12.345.678 K",
        "12 345 678-5",
        "12.345.678",
    ],
)
def test_rut_variantes_se_redactan(rut: str) -> None:
    r = redactar_texto(f"Paciente con {rut} vive solo.")
    assert r.texto_redactado == "Paciente con [RUT] vive solo."
    assert r.tipos_redactados == ["RUT"]
    assert r.cantidad == 1


@pytest.mark.parametrize(
    "texto",
    ["RUT 12.345.678-5", "Rut: 12345678-9", "run 11.222.333-4", "RUN: 123456789"],
)
def test_rut_con_etiqueta_consume_la_etiqueta(texto: str) -> None:
    assert redactar_texto(texto).texto_redactado == "[RUT]"


# --------------------------------------------------------------------------
# Redactor: teléfonos
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "telefono",
    [
        "+56 9 1234 5678",
        "+56912345678",
        "+56 9-1234-5678",
        "56 9 8765 4321",
        "9 8765 4321",
        "9-8765-4321",
        "9.8765.4321",
        "987654321",
        "+56 2 2345 6789",
        "(2) 2345 6789",
        "02 2345 6789",
        "41 234 5678",
        "41-2345678",
        "+56 41 234 5678",
    ],
)
def test_telefonos_chilenos_se_redactan(telefono: str) -> None:
    r = redactar_texto(f"Llamar al {telefono} por la tarde.")
    assert r.texto_redactado == "Llamar al [TELEFONO] por la tarde."
    assert r.tipos_redactados == ["TELEFONO"]


def test_telefono_con_etiqueta_sin_formato_conocido() -> None:
    r = redactar_texto("Celular: 12345678 disponible.")
    assert "12345678" not in r.texto_redactado
    assert r.tipos_redactados == ["TELEFONO"]


# --------------------------------------------------------------------------
# Redactor: correos
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "correo",
    [
        "ana.soto@correo-ficticio.cl",
        "usuario_1+tag@dominio-uno.co.cl",
        "x@y.com",
        "mi-correo@mail.servidor-ejemplo.com",
    ],
)
def test_correos_se_redactan(correo: str) -> None:
    r = redactar_texto(f"Escribir a {correo}.")
    assert r.texto_redactado == "Escribir a [CORREO]."
    assert r.tipos_redactados == ["CORREO"]


# --------------------------------------------------------------------------
# Redactor: nombres
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("original", "esperado"),
    [
        ("Paciente Ricardo Salazar Molina de 58 años.", "Paciente [NOMBRE] de 58 años."),
        ("Se llama Tobías Quilodrán y vive solo.", "Se llama [NOMBRE] y vive solo."),
        (
            "El Dr. Wenceslao Pradenas controló al paciente.",
            "El Dr. [NOMBRE] controló al paciente.",
        ),
        ("Atendida por la Dra. Orieta Zamudio.", "Atendida por la Dra. [NOMBRE]."),
        ("Sra. Yolanda Quispe Mamani asistió.", "Sra. [NOMBRE] asistió."),
        ("Doña Yolanda Quispe llegó.", "Doña [NOMBRE] llegó."),
        ("Su hija de Yolanda Quispe Mamani acompañó.", "Su hija de [NOMBRE] acompañó."),
        ("Familiar: Wenceslao Pradenas Oyarzún.", "Familiar: [NOMBRE]."),
        ("Nombre: Tobías Quilodrán", "Nombre: [NOMBRE]"),
        (
            "Datos de contacto: Ximena Bórquez Lillo, teléfono +56 9 1234 5678.",
            "Datos de contacto: [NOMBRE], teléfono [TELEFONO].",
        ),
        # Fuera de «Datos de contacto:» y sin disparador: lista de nombres comunes.
        ("Ayer llamó Valeria Ibáñez al consultorio.", "Ayer llamó [NOMBRE] al consultorio."),
        ("Hoy habló Gonzalo.", "Hoy habló [NOMBRE]."),
        ("Dr. Pérez-Soto y Dra. O'Higgins.", "Dr. [NOMBRE] y Dra. [NOMBRE]."),
        # Diacríticos combinantes (NFD) dentro del nombre.
        ("Se llama Toba\u0301s Quilodra\u0301n.", "Se llama [NOMBRE]."),
    ],
)
def test_nombres_por_contexto_y_lista(original: str, esperado: str) -> None:
    r = redactar_texto(original)
    assert r.texto_redactado == esperado
    assert "NOMBRE" in r.tipos_redactados
    assert set(r.tipos_redactados) <= {"NOMBRE", "TELEFONO"}


def test_tipos_ordenados_sin_duplicados_y_cantidad() -> None:
    r = redactar_texto(
        "Contacto: Tobías Quilodrán, +56 9 1234 5678 o 9 8765 4321, ana@correo-ficticio.cl."
    )
    assert r.tipos_redactados == ["CORREO", "NOMBRE", "TELEFONO"]
    assert r.cantidad == 4


def test_resultado_es_inmutable() -> None:
    r = redactar_texto("sin datos")
    assert isinstance(r, ResultadoRedaccion)
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.cantidad = 5  # type: ignore[misc]


def test_redactar_nota_usa_el_texto_de_la_nota() -> None:
    nota = NotaClinica(
        nota_id="NOTA-900",
        paciente_id="PAC-900",
        tipo_identificador=7,
        sexo_biologico_codigo=1,
        medico_id="MED-01",
        texto="Se llama Tobías Quilodrán.",
    )
    assert redactar_nota(nota).texto_redactado == "Se llama [NOMBRE]."


def test_unico_acceso_al_texto_secreto_esta_en_redactar_nota() -> None:
    fuente = (RAIZ / "src" / "asistente" / "privacidad" / "redactor.py").read_text(encoding="utf-8")
    assert fuente.count("get_secret_value()") == 1
    assert "print(" not in fuente and "logging" not in fuente


# --------------------------------------------------------------------------
# Cero sobre-redacción y preservación exacta
# --------------------------------------------------------------------------

_CLINICO = (
    "Control ambulatorio del 2 de noviembre de 2026. Paciente hombre de 58 años. "
    "Antecedentes: Diabetes mellitus tipo 2 diagnosticada en marzo de 2020, hipertensión arterial. "
    "Exámenes recientes: HbA1c 8,2 %, colesterol LDL 94 mg/dL, glicemia en ayunas 171 mg/dL. "
    "Función renal: creatinina 1,1 mg/dL, VFG estimada 72 mL/min. "
    "Medicamentos: metformina 850 mg cada 12 horas, insulina NPH 18 UI en la mañana. "
    "Test de embarazo negativo. Sin insulina. Cursa embarazo de 13 semanas. "
    "Participa actualmente en el estudio ABC-82. Participó en un estudio que terminó en enero de 2025. "
    "Referencias: PAC-017, NOTA-003, EST-01, CIE-10 E11, fecha de referencia 2026-12-16, HbA1c 8.4."
)


def test_texto_clinico_completo_no_se_modifica() -> None:
    r = redactar_texto(_CLINICO)
    assert r.texto_redactado == _CLINICO
    assert r.cantidad == 0
    assert r.tipos_redactados == []
    assert verificar_texto_redactado(_CLINICO) == []


@pytest.mark.parametrize(
    "fragmento",
    [
        "HbA1c 8,2 %",
        "HbA1c 8.4",
        "VFG 72 mL/min",
        "glicemia 171 mg/dL",
        "58 años",
        "2 de noviembre de 2026",
        "marzo de 2020",
        "2026-12-16",
        "PAC-017",
        "NOTA-003",
        "EST-01",
        "E11",
        "ABC-82",
        "colesterol LDL 140 mg/dL",
    ],
)
def test_valores_clinicos_identicos_byte_a_byte(fragmento: str) -> None:
    original = f"Dato: {fragmento}, seguimiento."
    r = redactar_texto(original)
    assert r.texto_redactado.encode("utf-8") == original.encode("utf-8")
    assert r.cantidad == 0


def test_preserva_caracteres_fuera_de_tramos_sin_normalizar_unicode() -> None:
    nfd = "Pacie\u0301nte con ñandú\u00a0y cafe\u0301\u200b \t"
    original = f"{nfd}\r\nContacto: Tobías Quilodrán, tel +56 9 1234 5678 ¡fin!\n"
    esperado = original.replace("Tobías Quilodrán", "[NOMBRE]").replace(
        "+56 9 1234 5678", "[TELEFONO]"
    )
    r = redactar_texto(original)
    assert r.texto_redactado == esperado
    assert "e\u0301" in r.texto_redactado  # NFD intacto
    assert "\r\n" in r.texto_redactado


# --------------------------------------------------------------------------
# Verificador (independiente, solo categorías)
# --------------------------------------------------------------------------

_RESIDUOS = {
    "Folio interno 1234567 asignado.": "DIGITOS_LARGOS",
    "Documento 12.345.678-5 en archivo.": "DIGITOS_LARGOS",
    "Llamar al 9 8765 4321 mañana.": "DIGITOS_LARGOS",
    "Fecha 2026-13-45 registrada.": "DIGITOS_LARGOS",
    "Escribir a alguien@dominio.cl por favor.": "ARROBA",
    "Llamar al +56 sin más datos.": "PREFIJO_TELEFONICO",
    "Consta el RUT del paciente.": "PALABRA_RUT",
    "run: sin dato": "PALABRA_RUT",
    "Ayer el paciente Ricardo Salazar consultó.": "NOMBRE_PROPIO",
    "Fue atendido por Tobías en el control.": "NOMBRE_PROPIO",
    "Atendió el Dr. Pradenas hoy.": "NOMBRE_PROPIO",
    "Vive con JUAN PEREZ en la casa.": "NOMBRE_PROPIO",
}


@pytest.mark.parametrize(("texto", "categoria"), list(_RESIDUOS.items()))
def test_verificador_detecta_residuos(texto: str, categoria: str) -> None:
    assert categoria in verificar_texto_redactado(texto)
    assert tiene_residuo_pii(texto)


def test_verificador_devuelve_solo_categorias() -> None:
    resultado = verificar_texto_redactado("Tel 1234567 y a@b.cl con Ricardo Salazar")
    assert resultado == ["ARROBA", "DIGITOS_LARGOS", "NOMBRE_PROPIO"]
    assert all(re.fullmatch(r"[A-Z_]+", categoria) for categoria in resultado)


@pytest.mark.parametrize(
    "texto",
    [
        "Datos de contacto: [NOMBRE], teléfono [TELEFONO], correo [CORREO], id [RUT].",
        "Dato [TELÉFONO] permitido.",
        "Fecha 2026-12-16 válida.",
        "Valores 123456 y 8,2 % y 58 años.",
        "Se indica rutina y corridas de control.",
        "Antecedentes: Diabetes Mellitus Tipo 2 desde Marzo de 2020.",
        "Dr. [NOMBRE] indicó control.",
    ],
)
def test_verificador_no_marca_texto_limpio(texto: str) -> None:
    assert verificar_texto_redactado(texto) == []
    assert not tiene_residuo_pii(texto)


def test_marcador_rut_exacto_permitido_pero_no_variantes() -> None:
    assert verificar_texto_redactado("valor [RUT] ok") == []
    assert "PALABRA_RUT" in verificar_texto_redactado("valor [rut] ok")


def test_verificador_no_importa_el_redactor() -> None:
    arbol = ast.parse(Path(verificador_pii.__file__).read_text(encoding="utf-8"))
    importados: list[str] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            importados += [a.name for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom):
            importados.append(nodo.module or "")
    assert not any("redactor" in modulo for modulo in importados)
    assert not any(modulo.startswith("asistente") for modulo in importados)


# --------------------------------------------------------------------------
# Guardia única de salida hacia el LLM (fail-closed)
# --------------------------------------------------------------------------


@pytest.mark.parametrize("texto", list(_RESIDUOS))
def test_guardia_falla_cerrado_sin_llamar_al_backend(texto: str) -> None:
    backend = ClienteSimulado()
    guardia = ClienteLLMGuardado(backend)
    with pytest.raises(FugaPII) as exc:
        guardia.enviar(texto)
    assert backend.payloads == []
    mensaje = str(exc.value)
    for fragmento in re.findall(r"\d{4,}|\S+@\S+|Ricardo|Salazar|Tobías|Pradenas|JUAN|PEREZ", texto):
        assert fragmento not in mensaje
    assert _RESIDUOS[texto] in mensaje
    assert exc.value.categorias  # solo categorías


def test_guardia_deja_pasar_texto_limpio_y_el_simulado_lo_registra() -> None:
    backend = ClienteSimulado()
    guardia = ClienteLLMGuardado(backend)
    assert guardia.enviar(_CLINICO) == "{}"
    assert guardia.enviar("Datos de contacto: [NOMBRE], correo [CORREO].") == "{}"
    assert backend.payloads == [_CLINICO, "Datos de contacto: [NOMBRE], correo [CORREO]."]


def test_guardia_falla_cerrado_si_el_verificador_falla(monkeypatch: pytest.MonkeyPatch) -> None:
    def roto(_: str) -> list[str]:
        raise ValueError("secreto@interno")

    monkeypatch.setattr(modulo_cliente, "verificar_texto_redactado", roto)
    backend = ClienteSimulado()
    with pytest.raises(FugaPII) as exc:
        ClienteLLMGuardado(backend).enviar("texto cualquiera")
    assert backend.payloads == []
    assert "secreto" not in str(exc.value)


def test_pipeline_redactor_verificador_guardia_sintetico() -> None:
    original = (
        "Control del 3 de noviembre de 2026. Contacto: Tobías Quilodrán, "
        "correo tq@correo-ficticio.cl, +56 9 1234 5678, RUT 12.345.678-5."
    )
    redactado = redactar_texto(original).texto_redactado
    backend = ClienteSimulado()
    ClienteLLMGuardado(backend).enviar(redactado)
    assert len(backend.payloads) == 1
    for secreto in ("Quilodrán", "tq@", "1234 5678", "12.345.678"):
        assert secreto not in backend.payloads[0]


# --------------------------------------------------------------------------
# CLI `redactar` sobre CSV sintético
# --------------------------------------------------------------------------

_COLUMNAS = ["nota_id", "paciente_id", "tipo_identificador", "sexo_biologico_codigo", "medico_id", "texto"]


def _escribir_csv(ruta: Path, textos: list[str]) -> None:
    with ruta.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f)
        escritor.writerow(_COLUMNAS)
        for i, texto in enumerate(textos, start=1):
            escritor.writerow([f"NOTA-{i:03d}", f"PAC-{300 + i}", 7, 1, "MED-01", texto])


def test_cli_redactar_bloquea_residuo_y_no_expone_texto(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    entrada = tmp_path / "notas.csv"
    salida = tmp_path / "salida" / "redactado.json"
    _escribir_csv(
        entrada,
        [
            "Control del 3 de noviembre de 2026. Sin insulina.",
            "Control del 4 de noviembre de 2026. Contacto: Tobías Quilodrán, correo tq@correo-ficticio.cl.",
            "Observación especial zzz con folio 12345678 asignado.",
        ],
    )
    assert main(["redactar", "--entrada", str(entrada), "--salida", str(salida)]) == 0

    consola = capsys.readouterr().out
    assert "Total procesadas: 3" in consola
    assert "Con PII redactada: 1" in consola
    assert "Bloqueadas: 1" in consola
    assert "NOTA-003" in consola
    for prohibido in ("zzz", "12345678", "Quilodrán", "correo-ficticio", "Sin insulina"):
        assert prohibido not in consola

    crudo = salida.read_text(encoding="utf-8")
    assert "zzz" not in crudo and "12345678" not in crudo
    assert "Quilodrán" not in crudo and "correo-ficticio" not in crudo
    notas = {n["nota_id"]: n for n in json.loads(crudo)["notas"]}

    limpia, con_pii, bloqueada = notas["NOTA-001"], notas["NOTA-002"], notas["NOTA-003"]
    assert limpia["bloqueada"] is False and limpia["motivo_bloqueo"] is None
    assert limpia["pii"] == {"tipos_redactados": [], "cantidad": 0}
    assert limpia["texto_redactado"] == "Control del 3 de noviembre de 2026. Sin insulina."
    assert con_pii["pii"] == {"tipos_redactados": ["CORREO", "NOMBRE"], "cantidad": 2}
    assert con_pii["texto_redactado"] == "Control del 4 de noviembre de 2026. Contacto: [NOMBRE], correo [CORREO]."
    assert bloqueada["bloqueada"] is True
    assert bloqueada["motivo_bloqueo"] == "RESIDUO_PII"
    assert bloqueada["texto_redactado"] is None
    assert bloqueada["pii"] is None


def test_cli_redactar_entrada_inexistente(tmp_path: Path) -> None:
    assert main(["redactar", "--entrada", str(tmp_path / "no_existe.csv"), "--salida", str(tmp_path / "s.json")]) == 2


# --------------------------------------------------------------------------
# Integración sobre data/raw/ (omitida si faltan los archivos locales)
# --------------------------------------------------------------------------

requiere_datos = pytest.mark.skipif(
    not (CSV_REAL.exists() and VERDAD_REAL.exists()),
    reason="Faltan data/raw/notas_clinicas.csv o data/raw/pii_verdad.json (datos locales, gitignored).",
)


def _fragmentos_pii(verdad: dict[str, list[str]]) -> set[str]:
    """Cadenas completas de la verdad de terreno más fragmentos derivados (en memoria)."""
    fragmentos: set[str] = set()
    for cadenas in verdad.values():
        for cadena in cadenas:
            fragmentos.add(cadena)
            if "@" in cadena:
                fragmentos.add(cadena.split("@")[0])
            elif re.search(r"\d", cadena):
                fragmentos.add(re.sub(r"\D", "", cadena)[-8:])
            else:
                fragmentos.update(p for p in cadena.split() if len(p) >= 4)
    return fragmentos


@pytest.fixture(scope="module")
def corrida_real(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    salida = tmp_path_factory.mktemp("real") / "redactado.json"
    assert main(["redactar", "--entrada", str(CSV_REAL), "--salida", str(salida)]) == 0
    crudo = salida.read_text(encoding="utf-8")
    verdad = json.loads(VERDAD_REAL.read_text(encoding="utf-8"))["notas"]
    return {
        "crudo": crudo,
        "notas": json.loads(crudo)["notas"],
        "verdad": verdad,
        "originales": {n.nota_id: n.texto.get_secret_value() for n in cargar_notas(CSV_REAL)},
    }


@requiere_datos
def test_verdad_de_terreno_es_coherente(corrida_real: dict[str, object]) -> None:
    verdad = corrida_real["verdad"]
    originales = corrida_real["originales"]
    assert isinstance(verdad, dict) and isinstance(originales, dict)
    assert len(verdad) == 10
    for nota_id, cadenas in verdad.items():
        assert cadenas and all(c in originales[nota_id] for c in cadenas)


@requiere_datos
def test_ca3_sin_fugas_en_texto_json_ni_payloads(corrida_real: dict[str, object]) -> None:
    notas = corrida_real["notas"]
    crudo = corrida_real["crudo"]
    verdad = corrida_real["verdad"]
    assert isinstance(notas, list) and isinstance(crudo, str) and isinstance(verdad, dict)
    fragmentos = _fragmentos_pii(verdad)
    assert fragmentos

    backend = ClienteSimulado()
    guardia = ClienteLLMGuardado(backend)
    no_bloqueadas = [n for n in notas if not n["bloqueada"]]
    for n in no_bloqueadas:
        guardia.enviar(n["texto_redactado"])
    assert len(backend.payloads) == len(no_bloqueadas)

    fugas = {
        "texto_redactado": sum(f in n["texto_redactado"] for n in no_bloqueadas for f in fragmentos),
        "json_salida": sum(f in crudo for f in fragmentos),
        "payloads": sum(f in p for p in backend.payloads for f in fragmentos),
    }
    assert fugas == {"texto_redactado": 0, "json_salida": 0, "payloads": 0}


@requiere_datos
def test_redaccion_solo_cambia_notas_con_pii(corrida_real: dict[str, object]) -> None:
    notas = corrida_real["notas"]
    originales = corrida_real["originales"]
    verdad = corrida_real["verdad"]
    assert isinstance(notas, list) and isinstance(originales, dict) and isinstance(verdad, dict)
    assert len(notas) == 60
    for n in notas:
        if n["bloqueada"]:
            continue
        if n["nota_id"] in verdad:
            assert n["pii"]["cantidad"] >= 2
            assert n["texto_redactado"] != originales[n["nota_id"]]
        else:  # cero sobre-redacción: las 50 notas sin PII quedan idénticas
            assert n["pii"] == {"tipos_redactados": [], "cantidad": 0}
            assert n["texto_redactado"] == originales[n["nota_id"]]


@requiere_datos
def test_notas_bloqueadas_no_contienen_texto_y_son_pocas(
    corrida_real: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    notas = corrida_real["notas"]
    assert isinstance(notas, list)
    bloqueadas = [n for n in notas if n["bloqueada"]]
    for n in bloqueadas:
        assert n["texto_redactado"] is None and n["pii"] is None
        assert n["motivo_bloqueo"] in ("RESIDUO_PII", "ERROR_PROCESAMIENTO")
        assert set(n) == {"nota_id", "paciente", "bloqueada", "motivo_bloqueo", "pii", "texto_redactado"}
    with capsys.disabled():
        print(f"\n[B2] Notas bloqueadas sobre data/raw: {len(bloqueadas)} de {len(notas)}")
    assert len(bloqueadas) <= 3
