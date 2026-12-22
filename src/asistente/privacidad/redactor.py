"""Redactor de PII (RUT, teléfono, correo y nombre) para notas clínicas.

Reglas de diseño:
- No normaliza Unicode ni toca caracteres fuera de los tramos redactados.
- No valida el dígito verificador del RUT (los RUT del desafío lo traen inválido).
- No imprime ni registra el texto original ni los fragmentos redactados.
- El texto original solo se extrae de ``NotaClinica`` en ``redactar_nota``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import get_args

from asistente.config import MARCADORES_PII
from asistente.contrato import TipoPII
from asistente.io import NotaClinica

_MARCADORES: dict[TipoPII, str] = {
    "RUT": "[RUT]",
    "TELEFONO": "[TELEFONO]",
    "CORREO": "[CORREO]",
    "NOMBRE": "[NOMBRE]",
}
# Falla en la importación si el contrato y los marcadores se desalinean.
assert set(_MARCADORES) == set(get_args(TipoPII))
assert all(m in MARCADORES_PII for m in _MARCADORES.values())


@dataclass(frozen=True)
class ResultadoRedaccion:
    """Texto redactado y resumen cuantitativo (sin valores) de lo redactado."""

    texto_redactado: str
    tipos_redactados: list[TipoPII]
    cantidad: int


# --------------------------------------------------------------------------
# Correo
# --------------------------------------------------------------------------
_RE_CORREO = re.compile(r"[\w.%+\-]+@[\w\-]+(?:\.[\w\-]+)+")

# --------------------------------------------------------------------------
# RUT (sin validar dígito verificador)
# --------------------------------------------------------------------------
_RUT_PUNTOS = r"(?<![\d.])\d{1,2}\.\d{3}\.\d{3}(?:[ \t]{0,3}[-–][ \t]{0,3}[\dkK]|\s[\dkK](?!\w))?(?!\w)"
_RUT_GUION = r"(?<![\d.])(?:\d{7,8}|\d{1,2}[ ]\d{3}[ ]\d{3})[ \t]{0,3}[-–][ \t]{0,3}[\dkK](?!\w)"
_RE_RUT = re.compile(
    rf"(?i:\b(?:rut|run)\b)[ \t:.\-]*(?:{_RUT_PUNTOS}|{_RUT_GUION}|\d[\d.\-]{{6,}}[\dkK])"
    rf"|{_RUT_PUNTOS}|{_RUT_GUION}"
)

# --------------------------------------------------------------------------
# Teléfonos chilenos
# --------------------------------------------------------------------------
_SEP = r"[\s\-]?"
_PREF = rf"(?:(?:\+|00)?56{_SEP})"
_RE_TELEFONO = (
    # Cualquier cosa que empiece con +56 / 0056 y siga con 8-9 dígitos.
    re.compile(r"(?:\+|(?<!\d)00)\s?56(?:[\s\-.()]*\d){8,9}(?!\d)"),
    # Móvil: 9 XXXX XXXX, con o sin prefijo de país.
    re.compile(rf"(?<!\d){_PREF}?9[\s\-.]?\d{{4}}[\s\-.]?\d{{4}}(?!\d)"),
    # Fijo Santiago: (0)2 XXXX XXXX.
    re.compile(rf"(?<!\d){_PREF}?\(?0?2\)?{_SEP}\d{{4}}{_SEP}\d{{4}}(?!\d)"),
    # Fijo regional: código de 2 dígitos (3x-7x) + 7 dígitos.
    re.compile(rf"(?<!\d){_PREF}?\(?0?[3-7]\d\)?{_SEP}\d{{3}}{_SEP}\d{{4}}(?!\d)"),
    re.compile(rf"(?<!\d){_PREF}?\(?0?[3-7]\d\)?{_SEP}\d{{7}}(?!\d)"),
    # Número tras una etiqueta de contacto telefónico.
    re.compile(
        r"(?i:\b(?:tel[eé]fono|tel|celular|m[oó]vil|fono|fijo|whatsapp)\b)[ \t:.\-]*"
        r"\+?\d[\d \t\-()]{5,}\d"
    ),
)

# --------------------------------------------------------------------------
# Nombres
# --------------------------------------------------------------------------
_MAY = "A-ZÁÉÍÓÚÜÑ"
_MIN = "a-záéíóúüñ\u0300-\u036f"  # incluye diacríticos combinantes (NFD)
_PALABRA_NOMBRE = rf"[{_MAY}](?:['’][{_MAY}])?[{_MIN}]+(?:[-'’][{_MAY}]?[{_MIN}]+)*"
_PARTICULAS = r"(?:(?:de|del|la|las|los)[ \t]+)*"

# Palabras clínicas/encabezados que nunca forman parte de un nombre.
_NO_NOMBRE = (
    "Antecedentes|Control|Cursa|Diabetes|Examen|Exámenes|Función|HbA1c|Medicamentos|"
    "Paciente|Participa|Participó|Peso|Pies|Presión|Sin|Test|Datos|Contacto|Estudio|"
    "Hipertensión|Insulina|Metformina|Nota|Tipo|Mellitus|Dr|Dra|Sr|Sra|Srta|Don|Doña"
)
_RE_NO_NOMBRE = re.compile(rf"(?:{_NO_NOMBRE})\b")

_SECUENCIA_NOMBRE = (
    rf"{_PALABRA_NOMBRE}"
    rf"(?:[ \t]+{_PARTICULAS}(?!(?:{_NO_NOMBRE})\b){_PALABRA_NOMBRE}){{0,4}}"
)
_TITULO = r"(?i:\b(?:sr|sra|srta|dr|dra|don|doña|señor|señora|doctor|doctora)\b\.?)"
_CONTEXTO = (
    r"(?i:\b(?:se\s+llama|llamad[oa]|paciente|familiar|contacto|"
    r"nombre(?:\s+completo|\s+del\s+paciente)?|"
    r"(?:hij[oa]|espos[oa]|madre|padre|herman[oa]|pareja|cónyuge|nieto|nieta|"
    r"abuel[oa]|cuidador[a]?|apoderad[oa])(?:\s+de)?)\b)"
)
_RE_NOMBRE_TITULO = re.compile(
    rf"{_TITULO}\s+(?!(?:{_NO_NOMBRE})\b)(?P<n>{_SECUENCIA_NOMBRE})"
)
_RE_NOMBRE_CONTEXTO = re.compile(
    rf"{_CONTEXTO}(?:\s*[:\-]\s*|\s+)(?!(?:{_NO_NOMBRE})\b)(?P<n>{_SECUENCIA_NOMBRE})"
)
_PALABRA_NOMBRE_ANY = (
    rf"(?:[{_MAY}]\.|[{_MAY}{_MIN}]+(?:[-'’][{_MAY}{_MIN}]+)*)"
)
_EXCL_TITULO_ANY = r"(?i:(?:sin|no|con|tel|cel|fono|correo|dato)\b)"
_RE_NOMBRE_TITULO_ANY = re.compile(
    rf"(?i:\b(?:(?:sr|sra|srta|dr|dra)\.|(?:contacto|nombre(?:\s+completo)?)\s*:))"
    rf"[ \t]+(?!{_EXCL_TITULO_ANY})(?!(?:{_NO_NOMBRE})\b)"
    rf"(?P<n>{_PALABRA_NOMBRE_ANY}(?:[ \t]+(?!{_EXCL_TITULO_ANY})(?!(?:{_NO_NOMBRE})\b){_PALABRA_NOMBRE_ANY})?)"
)
_RE_CORRIDA_MAYUSCULAS = re.compile(
    rf"{_PALABRA_NOMBRE}(?:[ \t]+{_PARTICULAS}{_PALABRA_NOMBRE})*"
)
_RE_PALABRA_NOMBRE = re.compile(_PALABRA_NOMBRE)

# Listas pequeñas de nombres y apellidos chilenos comunes (genéricas; sin ambiguos
# con palabras comunes como «Rosa», «Paz» o «Luz»).
_NOMBRES_PILA = frozenset(
    """
    Sofía Martina Isidora Florencia Valentina Catalina Antonella Emilia Javiera Constanza
    Camila Fernanda Antonia Francisca Daniela Paula Carolina Macarena María Josefina
    Magdalena Trinidad Amanda Renata Agustina Maite Ana Marta Verónica Claudia Andrea
    Lorena Paola Gabriela Natalia Karen Marcela Soledad Teresa Elena Margarita Beatriz
    Ximena Mónica Sandra Julia Laura Cecilia Pamela Alejandra Angélica Bárbara Alicia
    Ingrid Gloria Patricia Carmen Jimena Luisa
    José Juan Luis Carlos Jorge Pedro Manuel Miguel Francisco Sebastián Matías Nicolás
    Benjamín Joaquín Vicente Diego Felipe Cristóbal Ignacio Tomás Rodrigo Patricio Claudio
    Ricardo Marcelo Andrés Gabriel Mario Héctor Roberto Eduardo Fernando Pablo Víctor Raúl
    Nelson Óscar Hugo Álvaro Sergio Gonzalo Cristian Mauricio Esteban Alberto Alejandro
    Antonio Arturo Enrique Ramón
    """.split()
)
_APELLIDOS = frozenset(
    """
    González Muñoz Rojas Díaz Pérez Soto Contreras Silva Martínez Sepúlveda Morales
    Rodríguez López Fuentes Hernández Torres Araya Flores Espinoza Valenzuela Castillo
    Tapia Reyes Gutiérrez Castro Pizarro Álvarez Vásquez Sánchez Fernández Ramírez
    Carrasco Gómez Cortés Herrera Núñez Jara Vergara Rivera Figueroa Riquelme García
    Miranda Bravo Vera Molina Vega Campos Sandoval Orellana Cárdenas Olivares Alarcón
    Gallardo Ortiz Garrido Salazar Guzmán Henríquez Saavedra Navarro Aguilera Parra
    Ibáñez Cabrera Vidal Lagos Maldonado Bustos Peña Poblete Zúñiga Leiva Godoy
    """.split()
)
_NOMBRES_CONOCIDOS = _NOMBRES_PILA | _APELLIDOS


Span = tuple[int, int, TipoPII]


def _solapa(inicio: int, fin: int, spans: list[Span]) -> bool:
    return any(inicio < f and i < fin for i, f, _ in spans)


def _agregar(spans: list[Span], inicio: int, fin: int, tipo: TipoPII) -> None:
    """Agrega un tramo solo si no se solapa con uno ya aceptado (gana el primero)."""
    if fin > inicio and not _solapa(inicio, fin, spans):
        spans.append((inicio, fin, tipo))


def _detectar_spans(texto: str) -> list[Span]:
    """Devuelve los tramos a redactar, sin solapes, en orden de prioridad de tipo."""
    spans: list[Span] = []
    for m in _RE_CORREO.finditer(texto):
        _agregar(spans, m.start(), m.end(), "CORREO")
    for m in _RE_RUT.finditer(texto):
        _agregar(spans, m.start(), m.end(), "RUT")
    for patron in _RE_TELEFONO:
        for m in patron.finditer(texto):
            _agregar(spans, m.start(), m.end(), "TELEFONO")
    for patron in (_RE_NOMBRE_TITULO, _RE_NOMBRE_CONTEXTO, _RE_NOMBRE_TITULO_ANY):
        for m in patron.finditer(texto):
            _agregar(spans, m.start("n"), m.end("n"), "NOMBRE")
    for corrida in _RE_CORRIDA_MAYUSCULAS.finditer(texto):
        grupo: list[re.Match[str]] = []
        grupos: list[list[re.Match[str]]] = []
        for palabra in _RE_PALABRA_NOMBRE.finditer(corrida.group(0)):
            if _RE_NO_NOMBRE.fullmatch(palabra.group(0)):
                if grupo:
                    grupos.append(grupo)
                grupo = []
            else:
                grupo.append(palabra)
        if grupo:
            grupos.append(grupo)
        for g in grupos:
            if any(unicodedata.normalize("NFC", p.group(0)) in _NOMBRES_CONOCIDOS for p in g):
                _agregar(
                    spans,
                    corrida.start() + g[0].start(),
                    corrida.start() + g[-1].end(),
                    "NOMBRE",
                )
    return sorted(spans)


def redactar_texto(texto_original: str) -> ResultadoRedaccion:
    """Reemplaza RUT, teléfonos, correos y nombres por marcadores; no normaliza Unicode."""
    spans = _detectar_spans(texto_original)
    partes: list[str] = []
    cursor = 0
    for inicio, fin, tipo in spans:
        partes.append(texto_original[cursor:inicio])
        partes.append(_MARCADORES[tipo])
        cursor = fin
    partes.append(texto_original[cursor:])
    tipos: list[TipoPII] = sorted({tipo for _, _, tipo in spans})
    return ResultadoRedaccion(
        texto_redactado="".join(partes),
        tipos_redactados=tipos,
        cantidad=len(spans),
    )


def redactar_nota(nota: NotaClinica) -> ResultadoRedaccion:
    """Redacta una nota; único punto del módulo que accede al texto secreto."""
    return redactar_texto(nota.texto.get_secret_value())
