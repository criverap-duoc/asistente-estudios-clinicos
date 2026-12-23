"""Interfaz de línea de comandos del asistente EST-01."""

import argparse
from datetime import date
import json
import re
from collections.abc import Sequence
from pathlib import Path
import time
from typing import Any

from asistente.baseline import evaluar_baseline
from asistente.config import ESTUDIO_ID, FECHA_REFERENCIA, MAX_PALABRAS_AVISO
from asistente.contrato import (
    ResultadoEjecucion,
    ResultadoPacienteOut,
    ResumenPII,
)
from asistente.evaluacion.errores import generar_reporte_errores
from asistente.evaluacion.metricas import (
    calcular_metricas_por_particion,
    particionar_notas,
)
from asistente.informe import renderizar_informe_html
from asistente.io import NotaClinica, cargar_etiquetas, cargar_notas
from asistente.pipeline import procesar_notas
from asistente.privacidad.redactor import redactar_nota
from asistente.privacidad.verificador_pii import tiene_residuo_pii
from asistente.registro import listar_acciones, registrar_accion

ENTRADA_POR_DEFECTO = "data/raw/notas_clinicas.csv"
ETIQUETAS_POR_DEFECTO = "data/raw/etiquetas.csv"
SALIDA_REDACTAR_POR_DEFECTO = "outputs/redactado.json"
SALIDA_RESULTADOS_POR_DEFECTO = "outputs/resultados.json"
SALIDA_AVISOS_POR_DEFECTO = "outputs/avisos.json"
SALIDA_METRICAS_POR_DEFECTO = "outputs/metricas.json"
SALIDA_ERRORES_POR_DEFECTO = "outputs/errores.md"
SALIDA_INFORME_POR_DEFECTO = "outputs/informe.html"
SALIDA_INFORME_SINTETICO_POR_DEFECTO = "informe/index.html"
NOTAS_ADVERSARIAS_POR_DEFECTO = "data/synthetic/notas_adversarias.json"
REGISTRO_ACCIONES_POR_DEFECTO = "outputs/registro_acciones.jsonl"
_RE_MEDICO_ID = re.compile(r"^MED-\d{2}$")


def _crear_parser() -> argparse.ArgumentParser:
    """Construye el parser con los 5 subcomandos del asistente."""
    parser = argparse.ArgumentParser(
        prog="python -m asistente",
        description="Asistente de preselección clínica para el estudio EST-01.",
    )
    subparsers = parser.add_subparsers(dest="comando", required=True)

    redactar = subparsers.add_parser(
        "redactar",
        help="Redacta y verifica PII en las notas clínicas (falla cerrado ante residuos).",
    )
    redactar.add_argument("--entrada", default=ENTRADA_POR_DEFECTO)
    redactar.add_argument("--salida", default=SALIDA_REDACTAR_POR_DEFECTO)
    evaluar = subparsers.add_parser(
        "evaluar",
        help="Evalúa asistente y baseline sobre notas etiquetadas y genera métricas.",
    )
    evaluar.add_argument("--entrada", default=ENTRADA_POR_DEFECTO)
    evaluar.add_argument("--etiquetas", default=ETIQUETAS_POR_DEFECTO)
    evaluar.add_argument("--metricas", default=SALIDA_METRICAS_POR_DEFECTO)
    evaluar.add_argument("--errores", default=SALIDA_ERRORES_POR_DEFECTO)
    avisos = subparsers.add_parser(
        "avisos",
        help="Procesa notas y genera resultados y avisos breves para médicos.",
    )
    avisos.add_argument("--entrada", default=ENTRADA_POR_DEFECTO)
    avisos.add_argument("--resultados", default=SALIDA_RESULTADOS_POR_DEFECTO)
    avisos.add_argument("--salida", default=SALIDA_AVISOS_POR_DEFECTO)

    accion = subparsers.add_parser(
        "accion",
        help="Registra o consulta acciones del médico sobre notas en JSONL.",
    )
    accion.add_argument("--nota-id", default=None)
    accion.add_argument("--medico-id", default=None)
    accion.add_argument(
        "--accion",
        choices=("visto", "acepto_evaluar", "descarto"),
        default=None,
    )
    accion.add_argument("--paciente", default=None)
    accion.add_argument("--registro", default=REGISTRO_ACCIONES_POR_DEFECTO)
    accion.add_argument("--listar", action="store_true")

    informe = subparsers.add_parser(
        "informe",
        help="Genera un informe HTML estático autocontenido (local o demo sintética).",
    )
    informe.add_argument("--resultados", default=SALIDA_RESULTADOS_POR_DEFECTO)
    informe.add_argument("--metricas", default=SALIDA_METRICAS_POR_DEFECTO)
    informe.add_argument("--salida", default=None)
    informe.add_argument("--sintetico", action="store_true")
    return parser


def _entrada_bloqueada(
    nota_id: str, paciente: str, motivo: str
) -> dict[str, Any]:
    """Registro de nota bloqueada: sin texto clínico ni resumen de PII."""
    return {
        "nota_id": nota_id,
        "paciente": paciente,
        "bloqueada": True,
        "motivo_bloqueo": motivo,
        "pii": None,
        "texto_redactado": None,
    }


def _ejecutar_redactar(entrada: str, salida: str) -> int:
    """Redacta todas las notas, verifica y escribe el JSON; imprime solo conteos."""
    ruta_entrada = Path(entrada)
    if not ruta_entrada.is_file():
        print(f"No se encontró el archivo de entrada: {ruta_entrada}")
        return 2
    notas = cargar_notas(ruta_entrada)

    registros: list[dict[str, Any]] = []
    con_pii = 0
    bloqueadas: list[str] = []
    for nota in notas:
        try:
            resultado = redactar_nota(nota)
            residuo = tiene_residuo_pii(resultado.texto_redactado)
        except Exception:
            # Falla cerrada: nunca se informa el motivo técnico ni el texto.
            bloqueadas.append(nota.nota_id)
            registros.append(
                _entrada_bloqueada(nota.nota_id, nota.paciente_id, "ERROR_PROCESAMIENTO")
            )
            continue
        if residuo:
            bloqueadas.append(nota.nota_id)
            registros.append(_entrada_bloqueada(nota.nota_id, nota.paciente_id, "RESIDUO_PII"))
            continue
        if resultado.cantidad > 0:
            con_pii += 1
        resumen = ResumenPII(
            tipos_redactados=resultado.tipos_redactados, cantidad=resultado.cantidad
        )
        registros.append(
            {
                "nota_id": nota.nota_id,
                "paciente": nota.paciente_id,
                "bloqueada": False,
                "motivo_bloqueo": None,
                "pii": resumen.model_dump(),
                "texto_redactado": resultado.texto_redactado,
            }
        )

    ruta_salida = Path(salida)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    ruta_salida.write_text(
        json.dumps({"notas": registros}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Total procesadas: {len(notas)}")
    print(f"Con PII redactada: {con_pii}")
    print(f"Bloqueadas: {len(bloqueadas)}")
    if bloqueadas:
        print("Notas bloqueadas: " + ", ".join(bloqueadas))
    print(f"Salida escrita en: {ruta_salida}")
    return 0


def _ejecutar_avisos(entrada: str, resultados: str, salida: str) -> int:
    """Procesa notas, escribe resultados.json y avisos.json; imprime solo resumen numérico."""
    ruta_entrada = Path(entrada)
    if not ruta_entrada.is_file():
        print(f"No se encontró el archivo de entrada: {ruta_entrada}")
        return 2

    notas = cargar_notas(ruta_entrada)
    medicos_por_nota = {nota.nota_id: nota.medico_id for nota in notas}
    ejecucion = procesar_notas(notas)

    payload_resultados = ejecucion.model_dump(mode="json")
    payload_resultados["generado_en"] = ejecucion.generado_en.replace(
        microsecond=0
    ).isoformat()

    avisos_out: list[dict[str, Any]] = []
    candidatos = 0
    no_candidatos = 0
    revisar = 0
    bloqueadas = 0
    excedidos = 0
    for paciente in ejecucion.pacientes:
        if paciente.bloqueada:
            bloqueadas += 1
        elif paciente.resultado == "candidato":
            candidatos += 1
        elif paciente.resultado == "no_candidato":
            no_candidatos += 1
        else:
            revisar += 1

        if paciente.aviso is not None:
            if paciente.aviso.palabras > MAX_PALABRAS_AVISO:
                excedidos += 1
            medico_raw = medicos_por_nota.get(paciente.nota_id, "")
            medico_id = medico_raw if _RE_MEDICO_ID.fullmatch(medico_raw) else ""
            avisos_out.append(
                {
                    "nota_id": paciente.nota_id,
                    "paciente": paciente.paciente,
                    "medico_id": medico_id,
                    "resultado": paciente.resultado,
                    "texto": paciente.aviso.texto,
                    "palabras": paciente.aviso.palabras,
                    "faltantes": list(paciente.faltantes),
                }
            )

    txt_res = json.dumps(payload_resultados, ensure_ascii=False, indent=2) + "\n"
    txt_av = json.dumps({"avisos": avisos_out}, ensure_ascii=False, indent=2) + "\n"
    if tiene_residuo_pii(txt_res) or tiene_residuo_pii(txt_av):
        print("Salida bloqueada: residuo de PII")
        return 3

    ruta_resultados = Path(resultados)
    ruta_resultados.parent.mkdir(parents=True, exist_ok=True)
    ruta_resultados.write_text(txt_res, encoding="utf-8")

    ruta_salida = Path(salida)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    ruta_salida.write_text(txt_av, encoding="utf-8")

    print(f"Total procesadas: {len(ejecucion.pacientes)}")
    print(f"Candidatos: {candidatos}")
    print(f"No candidatos: {no_candidatos}")
    print(f"Revisar: {revisar}")
    print(f"Bloqueadas: {bloqueadas}")
    print(f"Avisos generados: {len(avisos_out)}")
    print(f"Avisos > {MAX_PALABRAS_AVISO} palabras: {excedidos}")
    return 0


def _ejecutar_accion(args: argparse.Namespace) -> int:
    """Registra una acción del médico o lista el historial filtrado."""
    ruta_registro = Path(args.registro)
    if args.listar:
        acciones = listar_acciones(
            ruta_registro,
            nota_id=args.nota_id,
            medico_id=args.medico_id,
        )
        print(f"Acciones encontradas: {len(acciones)}")
        for registro in acciones:
            print(registro.model_dump_json())
        return 0

    if not args.nota_id or not args.medico_id or not args.accion:
        print(
            "Para registrar una acción se requieren --nota-id, --medico-id y --accion."
        )
        return 2

    registro = registrar_accion(
        ruta=ruta_registro,
        nota_id=args.nota_id,
        medico_id=args.medico_id,
        accion=args.accion,
        paciente=args.paciente,
    )
    print(
        f"Acción registrada: nota_id={registro.nota_id} medico_id={registro.medico_id} "
        f"accion={registro.accion} registrado_en={registro.registrado_en.isoformat()}"
    )
    return 0


def _fmt_prop(valor: float | None) -> str:
    """Formatea una proporción opcional como porcentaje compacto."""
    return "N/A" if valor is None else f"{valor * 100:.1f}%"


def _ejecutar_evaluar(
    entrada: str,
    etiquetas_ruta: str,
    metricas_salida: str,
    errores_salida: str,
) -> int:
    """Evalúa asistente vs. baseline, guarda métricas/errores e imprime tabla compacta."""
    ruta_entrada = Path(entrada)
    ruta_etiquetas = Path(etiquetas_ruta)
    if not ruta_entrada.is_file():
        print(f"No se encontró el archivo de entrada: {ruta_entrada}")
        return 2
    if not ruta_etiquetas.is_file():
        print(f"No se encontró el archivo de etiquetas: {ruta_etiquetas}")
        return 2

    notas = cargar_notas(ruta_entrada)
    etiquetas = cargar_etiquetas(ruta_etiquetas)
    notas_por_id = {n.nota_id: n for n in notas}
    etiquetas_por_nota = {e.nota_id: e for e in etiquetas}

    faltantes_id = sorted(set(etiquetas_por_nota.keys()) - set(notas_por_id.keys()))
    if faltantes_id:
        print("Faltan notas referenciadas en etiquetas: " + ", ".join(faltantes_id))
        return 2

    ids_ordenados = sorted(etiquetas_por_nota.keys())
    particiones = particionar_notas(ids_ordenados)

    pred_asistente: list[ResultadoPacienteOut] = []
    latencias_asistente_ms: dict[str, float] = {}
    generado_en_iso = ""
    for nota_id in ids_ordenados:
        nota = notas_por_id[nota_id]
        t0 = time.perf_counter()
        ejecucion = procesar_notas([nota])
        t1 = time.perf_counter()
        if not generado_en_iso:
            generado_en_iso = ejecucion.generado_en.replace(microsecond=0).isoformat()
        pred_asistente.append(ejecucion.pacientes[0])
        latencias_asistente_ms[nota_id] = (t1 - t0) * 1000.0

    pred_baseline: list[ResultadoPacienteOut] = []
    latencias_baseline_ms: dict[str, float] = {}
    for paciente in pred_asistente:
        t0 = time.perf_counter()
        res_base = evaluar_baseline([paciente])[0]
        t1 = time.perf_counter()
        pred_baseline.append(res_base)
        latencias_baseline_ms[paciente.nota_id] = (t1 - t0) * 1000.0

    metricas_asistente = calcular_metricas_por_particion(
        pred_asistente,
        etiquetas_por_nota,
        particiones,
        latencias_por_nota_ms=latencias_asistente_ms,
    )
    metricas_baseline = calcular_metricas_por_particion(
        pred_baseline,
        etiquetas_por_nota,
        particiones,
        latencias_por_nota_ms=latencias_baseline_ms,
    )

    contenido_errores, _, _ = generar_reporte_errores(
        pred_asistente,
        pred_baseline,
        etiquetas_por_nota,
        particiones,
    )

    payload_metricas: dict[str, Any] = {
        "estudio": ESTUDIO_ID,
        "fecha_referencia": FECHA_REFERENCIA.isoformat(),
        "generado_en": generado_en_iso,
        "n_notas_etiquetadas": len(ids_ordenados),
        "particiones": {
            "metodo": "sha256_orden_determinista",
            "desarrollo": [nid for nid in ids_ordenados if particiones[nid] == "desarrollo"],
            "contraste": [nid for nid in ids_ordenados if particiones[nid] == "contraste"],
        },
        "asistente": metricas_asistente,
        "baseline": metricas_baseline,
    }
    texto_metricas = json.dumps(payload_metricas, ensure_ascii=False, indent=2) + "\n"

    # Fallo cerrado ante cualquier residuo PII en artefactos de salida.
    if tiene_residuo_pii(texto_metricas) or tiene_residuo_pii(contenido_errores):
        print("Bloqueo de seguridad: residuo PII detectado en salida de evaluación.")
        return 1

    ruta_metricas = Path(metricas_salida)
    ruta_metricas.parent.mkdir(parents=True, exist_ok=True)
    ruta_metricas.write_text(texto_metricas, encoding="utf-8")

    ruta_errores = Path(errores_salida)
    ruta_errores.parent.mkdir(parents=True, exist_ok=True)
    ruta_errores.write_text(contenido_errores, encoding="utf-8")

    print(
        f"{'Sistema':<10} {'Partición':<11} {'N':>3} {'Recall (IC95%)':<22} "
        f"{'Prec.':>7} {'Revisar':>11} {'FNC':>4} {'Citas':>7} {'Lat(ms)':>8}"
    )
    print("-" * 92)
    for nombre, met in (("asistente", metricas_asistente), ("baseline", metricas_baseline)):
        for part in ("total", "desarrollo", "contraste"):
            m = met[part]
            rc = m["recall_candidatos"]
            wi, ws = rc["wilson_95"]
            recall_str = (
                f"{rc['vp']}/{rc['total_reales']} [{wi:.2f},{ws:.2f}]"
            )
            prec_str = _fmt_prop(m["precision_candidato"]["valor"])
            tr = m["tasa_revisar"]
            rev_str = f"{tr['conteo']}/{tr['total']}"
            citas_str = _fmt_prop(m["tasa_citas_literales"]["valor"])
            lat = m["latencia_mediana_ms"]
            lat_str = "N/A" if lat is None else f"{lat:.2f}"
            print(
                f"{nombre:<10} {part:<11} {m['n_notas']:>3} {recall_str:<22} "
                f"{prec_str:>7} {rev_str:>11} {m['falsos_negativos_criticos']:>4} "
                f"{citas_str:>7} {lat_str:>8}"
            )

    tot_a = metricas_asistente["total"]
    print("-" * 92)
    print(f"CA1 (FN críticos asistente): {tot_a['falsos_negativos_criticos']}")
    print(
        f"CA2 (citas literales asistente): {tot_a['tasa_citas_literales']['verificadas']}/"
        f"{tot_a['tasa_citas_literales']['emitidas']} "
        f"({_fmt_prop(tot_a['tasa_citas_literales']['valor'])})"
    )
    print(f"Fugas PII (asistente): {tot_a['fugas_pii']}")
    print(f"Métricas escritas en: {ruta_metricas}")
    print(f"Errores escritos en: {ruta_errores}")
    return 0


def _ejecutar_informe(
    resultados_ruta: str,
    metricas_ruta: str,
    salida_ruta: str | None,
    sintetico: bool,
) -> int:
    """Genera el informe HTML estático autocontenido e imprime solo resumen numérico."""
    ruta_metricas = Path(metricas_ruta)
    metricas: dict[str, Any] | None = None
    if ruta_metricas.is_file():
        datos_m = json.loads(ruta_metricas.read_text(encoding="utf-8"))
        if isinstance(datos_m, dict):
            metricas = datos_m

    if sintetico:
        ruta_adv = Path(NOTAS_ADVERSARIAS_POR_DEFECTO)
        if not ruta_adv.is_file():
            print(f"No se encontró el archivo sintético: {ruta_adv}")
            return 2
        datos_adv = json.loads(ruta_adv.read_text(encoding="utf-8"))
        fecha_ref_str = datos_adv.get("fecha_referencia")
        fecha_ref = (
            date.fromisoformat(fecha_ref_str)
            if isinstance(fecha_ref_str, str)
            else FECHA_REFERENCIA
        )
        notas_sinteticas: list[NotaClinica] = []
        for idx, caso in enumerate(datos_adv.get("notas", []), start=1):
            notas_sinteticas.append(
                NotaClinica(
                    nota_id=str(caso["id"]),
                    paciente_id=f"PAC-{800 + idx:03d}",
                    tipo_identificador=7,
                    sexo_biologico_codigo=int(caso["sexo_biologico_codigo"]),
                    medico_id="MED-00",
                    texto=str(caso["texto"]),
                )
            )
        ejecucion = procesar_notas(notas_sinteticas, fecha_referencia=fecha_ref)
        modo_demo = "sintetico"
        titulo = "EST-01 — Demo sintética de preselección clínica"
        ruta_salida = Path(
            salida_ruta if salida_ruta is not None else SALIDA_INFORME_SINTETICO_POR_DEFECTO
        )
    else:
        ruta_resultados = Path(resultados_ruta)
        if not ruta_resultados.is_file():
            print(f"No se encontró el archivo de resultados: {ruta_resultados}")
            return 2
        ejecucion = ResultadoEjecucion.model_validate_json(
            ruta_resultados.read_text(encoding="utf-8")
        )
        modo_demo = "local"
        titulo = "EST-01 — Informe local de preselección clínica"
        ruta_salida = Path(
            salida_ruta if salida_ruta is not None else SALIDA_INFORME_POR_DEFECTO
        )

    html_out = renderizar_informe_html(
        resultados=ejecucion,
        metricas=metricas,
        titulo=titulo,
        modo_demo=modo_demo,
    )
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    bytes_escritos = ruta_salida.write_text(html_out, encoding="utf-8")
    bloqueadas = sum(1 for p in ejecucion.pacientes if p.bloqueada)

    print(f"Informe generado en: {ruta_salida}")
    print(f"Modo: {modo_demo}")
    print(f"Tamaño (bytes): {ruta_salida.stat().st_size}")
    print(f"Caracteres escritos: {bytes_escritos}")
    print(f"Pacientes incluidos: {len(ejecucion.pacientes)}")
    print(f"Bloqueadas: {bloqueadas}")
    print(f"Métricas cargadas: {'sí' if metricas is not None else 'no'}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada del CLI; los 5 subcomandos están operativos."""
    parser = _crear_parser()
    args = parser.parse_args(argv)
    if args.comando == "redactar":
        return _ejecutar_redactar(args.entrada, args.salida)
    if args.comando == "evaluar":
        return _ejecutar_evaluar(
            args.entrada, args.etiquetas, args.metricas, args.errores
        )
    if args.comando == "avisos":
        return _ejecutar_avisos(args.entrada, args.resultados, args.salida)
    if args.comando == "accion":
        return _ejecutar_accion(args)
    if args.comando == "informe":
        return _ejecutar_informe(
            args.resultados, args.metricas, args.salida, args.sintetico
        )
    parser.error(f"Subcomando no reconocido: {args.comando}")
    return 2
