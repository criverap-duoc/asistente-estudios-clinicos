"""Verificador independiente y estricto de residuos de PII en texto ya redactado.

No importa nada de ``redactor.py`` (ni expresiones regulares ni listas). Devuelve
únicamente categorías: jamás el fragmento encontrado, para no filtrar PII por
logs, excepciones o salidas.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

CAT_DIGITOS = "DIGITOS_LARGOS"
CAT_ARROBA = "ARROBA"
CAT_MAS56 = "PREFIJO_TELEFONICO"
CAT_RUT = "PALABRA_RUT"
CAT_NOMBRE = "NOMBRE_PROPIO"

_MARCADORES_PERMITIDOS = ("[RUT]", "[TELEFONO]", "[TELÉFONO]", "[CORREO]", "[NOMBRE]")
_SEPARADOR_DE_TRAMO = "\x1f"

_RE_DATETIME_ISO = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"
)
_RE_FECHA_ISO = re.compile(r"(?<![\d\-])(\d{4})-(\d{2})-(\d{2})(?![\d\-])")
_RE_RACHA_DIGITOS = re.compile(r"\d(?:[ \t\u00a0\u202f.\-]*\d)*")
_RE_MAS56 = re.compile(r"\+\s*56")
_RE_RUT_RUN = re.compile(r"(?<!\w)(?:rut|run)(?!\w)", re.IGNORECASE)
_RE_DV_RESIDUAL = re.compile(r"\[RUT\][ \t]*[-–][ \t]*[\dkK](?!\w)")
_RE_TITULO_SEG = re.compile(
    r"(?i:\b(?:(?:sr|sra|srta|dr|dra)\.|(?:contacto|nombre(?:\s+completo)?)\s*:))[ \t]+"
    r"(?:[A-ZÁÉÍÓÚÜÑ]\.[ \t]+)?([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,})"
)

_MAY = "A-ZÁÉÍÓÚÜÑ"
_MIN = "a-záéíóúüñ\u0300-\u036f"  # incluye diacríticos combinantes (NFD)
_RE_CAPITALIZADA = re.compile(rf"[{_MAY}](?:['’][{_MAY}])?[{_MIN}]+(?:[-'’][{_MAY}{_MIN}]+)*")
_RE_TODO_MAYUS = re.compile(rf"[{_MAY}]{{3,}}")
_RE_INICIO_MINUSCULA = re.compile(rf"[{_MIN}]")
_PUNTUACION_FINAL = ".,;:!?)»”\"…"
_PUNTUACION_INICIAL = "(¿¡«“\"'"
_CIERRE_DE_FRASE = (".", "!", "?", "…")
_TITULOS_ABREVIADOS = frozenset({"dr", "dra", "sr", "sra", "srta"})
_PARTICULAS = frozenset({"de", "del", "la", "las", "los"})

# Lista blanca médica/clínica (términos en minúsculas; se compara con casefold).
# Construida a partir de los encabezados, términos y fármacos que describe
# docs/perfil_datos.md. No contiene nombres propios de personas.
_LISTA_BLANCA = frozenset(
    """
    enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre
    noviembre diciembre
    antecedentes control ambulatorio examen exámenes examenes físico fisico recientes
    función funcion renal medicamentos paciente pacientes presión presion arterial peso
    pies test sin no se cursa participa participó participo datos contacto nota
    diabetes mellitus tipo hipertensión hipertension hemoglobina glicosilada glicemia
    colesterol creatinina estudio estudios clínico clínicos clinico clinicos clínica
    insulina glargina metformina linagliptina losartán losartan empagliflozina
    atorvastatina semanas embarazo ayunas hombre mujer buena adherencia importancia
    refuerzo solicitud seguimiento controles hábitos habitos rutina
    además tambien también plan indicaciones observaciones motivo consulta diagnóstico
    diagnostico tratamiento evaluación evaluacion resultado resultados
    """.split()
)
_ACRONIMOS_PERMITIDOS = frozenset(
    {"LDL", "HDL", "VFG", "HBA", "EST", "ABC", "NPH", "PAC", "NOTA", "MED", "HTA", "CIE"}
)


@dataclass(frozen=True)
class _Token:
    nucleo: str
    cierre: str
    tipo: str  # "cap", "titulo", "mayus", "particula", "minuscula", "otro"


def _sustituir_permitidos(texto: str) -> str:
    """Quita marcadores exactos y fechas AAAA-MM-DD válidas (cortan las rachas)."""
    for marcador in _MARCADORES_PERMITIDOS:
        texto = texto.replace(marcador, _SEPARADOR_DE_TRAMO)

    texto = _RE_DATETIME_ISO.sub(_SEPARADOR_DE_TRAMO, texto)

    def _fecha(m: re.Match[str]) -> str:
        try:
            date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return m.group(0)
        return _SEPARADOR_DE_TRAMO

    return _RE_FECHA_ISO.sub(_fecha, texto)


def _tiene_racha_larga(texto: str) -> bool:
    return any(
        sum(c.isdigit() for c in m.group(0)) >= 7 for m in _RE_RACHA_DIGITOS.finditer(texto)
    )


def _tokenizar(texto: str) -> list[_Token]:
    tokens: list[_Token] = []
    for linea in texto.splitlines():
        for crudo in linea.split():
            sin_inicio = crudo.lstrip(_PUNTUACION_INICIAL)
            nucleo = sin_inicio.rstrip(_PUNTUACION_FINAL)
            cierre = sin_inicio[len(nucleo) :]
            if (
                nucleo.casefold() in _TITULOS_ABREVIADOS
                and cierre.startswith(".")
                and nucleo[:1].isupper()
            ):
                tipo = "titulo"
            elif _RE_CAPITALIZADA.fullmatch(nucleo):
                tipo = "cap"
            elif _RE_TODO_MAYUS.fullmatch(nucleo):
                tipo = "mayus"
            elif nucleo in _PARTICULAS:
                tipo = "particula"
            elif _RE_INICIO_MINUSCULA.match(nucleo):
                tipo = "minuscula"
            else:
                tipo = "otro"
            tokens.append(_Token(nucleo, cierre, tipo))
        tokens.append(_Token("", ".", "otro"))
    return tokens


def _corrida_sospechosa(corrida: list[_Token], precedida_de_minuscula: bool) -> bool:
    """2+ palabras capitalizadas (o 1 suelta tras minúscula) con alguna no permitida."""
    palabras = [t.nucleo for t in corrida if t.tipo == "cap"]
    ajenas = [p for p in palabras if unicodedata.normalize("NFC", p).casefold() not in _LISTA_BLANCA]
    if not ajenas:
        return False
    return len(corrida) >= 2 or precedida_de_minuscula


def _mayus_sospechosa(corrida: list[_Token]) -> bool:
    return len(corrida) >= 2 and any(t.nucleo not in _ACRONIMOS_PERMITIDOS for t in corrida)


def _tiene_nombre_propio(texto: str) -> bool:
    """Detecta nombres propios residuales por forma, sin depender del redactor."""
    tokens = _tokenizar(texto)
    if (
        tokens
        and tokens[0].tipo == "cap"
        and tokens[0].cierre.startswith(".")
        and unicodedata.normalize("NFC", tokens[0].nucleo).casefold() not in _LISTA_BLANCA
    ):
        return True
    corrida: list[_Token] = []
    mayus: list[_Token] = []
    precedida = False
    previo_minuscula = False
    for i, t in enumerate(tokens):
        if (
            corrida
            and t.tipo == "particula"
            and not t.cierre
            and i + 1 < len(tokens)
            and tokens[i + 1].tipo == "cap"
        ):
            continue  # «de», «del»… puentean una corrida de nombre

        if t.tipo in ("cap", "titulo"):
            if not corrida:
                precedida = previo_minuscula
            corrida.append(t)
            if t.cierre and t.tipo != "titulo":
                if _corrida_sospechosa(corrida, precedida):
                    return True
                corrida = []
        else:
            if corrida and _corrida_sospechosa(corrida, precedida):
                return True
            corrida = []

        if t.tipo == "mayus":
            mayus.append(t)
            if t.cierre:
                if _mayus_sospechosa(mayus):
                    return True
                mayus = []
        else:
            if _mayus_sospechosa(mayus):
                return True
            mayus = []

        previo_minuscula = t.tipo in ("minuscula", "particula") and not t.cierre.lstrip(
            ")»”\"'"
        ).startswith(_CIERRE_DE_FRASE)

    return _corrida_sospechosa(corrida, precedida) if corrida else _mayus_sospechosa(mayus)


def _tiene_nombre_tras_titulo(texto: str) -> bool:
    """Detecta nombres (incluso minúsculas o tras inicial) luego de título o etiqueta."""
    for m in _RE_TITULO_SEG.finditer(texto):
        palabra = unicodedata.normalize("NFC", m.group(1)).casefold()
        if palabra not in _LISTA_BLANCA:
            return True
    return False


def verificar_texto_redactado(texto: str) -> list[str]:
    """Devuelve las categorías de PII residual halladas (vacía si no hay). Sin fragmentos."""
    categorias: set[str] = set()
    if _RE_DV_RESIDUAL.search(texto):
        categorias.add(CAT_DIGITOS)
    if _tiene_nombre_tras_titulo(texto):
        categorias.add(CAT_NOMBRE)
    limpio = _sustituir_permitidos(texto)
    if _tiene_racha_larga(limpio):
        categorias.add(CAT_DIGITOS)
    if "@" in limpio:
        categorias.add(CAT_ARROBA)
    if _RE_MAS56.search(limpio):
        categorias.add(CAT_MAS56)
    if _RE_RUT_RUN.search(limpio):
        categorias.add(CAT_RUT)
    if _tiene_nombre_propio(limpio):
        categorias.add(CAT_NOMBRE)
    return sorted(categorias)


def tiene_residuo_pii(texto: str) -> bool:
    """Indica si el texto aún contiene algún residuo de PII."""
    return bool(verificar_texto_redactado(texto))
