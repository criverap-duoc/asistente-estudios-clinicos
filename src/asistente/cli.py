"""Interfaz de línea de comandos del asistente EST-01."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from asistente.config import MAX_PALABRAS_AVISO
from asistente.contrato import ResumenPII
from asistente.io import cargar_notas
from asistente.pipeline import procesar_notas
from asistente.privacidad.redactor import redactar_nota
from asistente.privacidad.verificador_pii import tiene_residuo_pii
from asistente.registro import listar_acciones, registrar_accion

_BLOQUES_PENDIENTES: dict[str, str] = {
    "evaluar": "B5",
}
ENTRADA_POR_DEFECTO = "data/raw/notas_clinicas.csv"
SALIDA_REDACTAR_POR_DEFECTO = "outputs/redactado.json"
SALIDA_RESULTADOS_POR_DEFECTO = "outputs/resultados.json"
SALIDA_AVISOS_POR_DEFECTO = "outputs/avisos.json"
REGISTRO_ACCIONES_POR_DEFECTO = "outputs/registro_acciones.jsonl"


def _crear_parser() -> argparse.ArgumentParser:
    """Construye el parser con los 4 subcomandos del asistente."""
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
    subparsers.add_parser(
        "evaluar",
        help="Evalúa criterios EST-01 y genera métricas (pendiente: B5).",
    )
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

    ruta_resultados = Path(resultados)
    ruta_resultados.parent.mkdir(parents=True, exist_ok=True)
    ruta_resultados.write_text(
        json.dumps(ejecucion.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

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
            avisos_out.append(
                {
                    "nota_id": paciente.nota_id,
                    "paciente": paciente.paciente,
                    "medico_id": medicos_por_nota.get(paciente.nota_id, ""),
                    "resultado": paciente.resultado,
                    "texto": paciente.aviso.texto,
                    "palabras": paciente.aviso.palabras,
                    "faltantes": list(paciente.faltantes),
                }
            )

    ruta_salida = Path(salida)
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    ruta_salida.write_text(
        json.dumps({"avisos": avisos_out}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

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


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada del CLI; `redactar`, `avisos` y `accion` operativos."""
    parser = _crear_parser()
    args = parser.parse_args(argv)
    if args.comando == "redactar":
        return _ejecutar_redactar(args.entrada, args.salida)
    if args.comando == "avisos":
        return _ejecutar_avisos(args.entrada, args.resultados, args.salida)
    if args.comando == "accion":
        return _ejecutar_accion(args)
    bloque = _BLOQUES_PENDIENTES[args.comando]
    print(
        f"Subcomando '{args.comando}' pendiente: se implementará en el bloque {bloque}."
    )
    return 0
