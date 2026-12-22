"""Utilidades NegEx/ConText en español sobre índices exactos de texto_redactado.

Reglas de diseño:
- Nunca normaliza Unicode ni llama a `.lower()` sobre el texto clínico; todas
  las expresiones usan `re.IGNORECASE` o clases de caracteres explícitas sobre
  `texto_redactado` original.
- Todos los offsets `(inicio, fin)` corresponden exactamente a `texto_redactado`.
"""

from __future__ import annotations

from datetime import date
import re

from asistente.evidencia import verificar_cita_literal

# Límites de cláusula: '.', ';', '\n', '\r', ':', 'pero', 'aunque',
# 'sin embargo', 'excepto', 'salvo'. El punto decimal entre dígitos no corta.
_PATRON_LIMITE_CLAUSULA = re.compile(
    r"(?:\r\n|\r|\n|;|:|\.(?!\d)|\b(?:pero|aunque|sin[ \t]+embargo|excepto|salvo)\b)",
    re.IGNORECASE,
)

# Disparadores de negación pre-término (sin incluir 'sin embargo').
_PATRON_NEG_PRE = re.compile(
    r"\b(?:"
    r"no[ \t]+refiere|"
    r"no[ \t]+presenta|"
    r"no[ \t]+usa|"
    r"no[ \t]+utiliza|"
    r"no[ \t]+recibe|"
    r"no[ \t]+participa|"
    r"no[ \t]+est[aá]|"
    r"no[ \t]+cursa|"
    r"ausencia[ \t]+de|"
    r"negativ[oa]|"
    r"descarta|"
    r"niega|"
    r"nunca|"
    r"sin(?![ \t]+embargo\b)|"
    r"no|"
    r"ni"
    r")\b",
    re.IGNORECASE,
)

# Doble negación / excepción que neutraliza una aparente negación.
_PATRON_DOBLE_NEGACION = re.compile(
    r"\bno[ \t]+(?:se[ \t]+)?(?:niega|descarta)\b",
    re.IGNORECASE,
)

# Disparadores de negación post-término.
_PATRON_NEG_POST = re.compile(
    r"\b(?:negativ[oa]|descartad[oa]|ausente)\b",
    re.IGNORECASE,
)

# Negación inmediata tras ':' del mismo término (p. ej. "Embarazo: negativo").
_PATRON_NEG_TRAS_DOS_PUNTOS = re.compile(
    r"^[ \t]*:[ \t]*(?:negativ[oa]|descartad[oa]|ausente)\b",
    re.IGNORECASE,
)

# Experimentador distinto del paciente.
_PATRON_EXPERIMENTADOR = re.compile(
    r"\b(?:"
    r"antecedentes?[ \t]+familiares?|"
    r"historia[ \t]+familiar|"
    r"familiares?|"
    r"madre|padre|herman[oa]|abuel[oa]|t[ií]o|t[ií]a"
    r")\b",
    re.IGNORECASE,
)

# Encabezado de antecedentes familiares justo antes de ':' en la misma línea.
_PATRON_ENCABEZADO_FAMILIAR = re.compile(
    r"(?:antecedentes?[ \t]+familiares?|historia[ \t]+familiar)[ \t]*:[ \t]*$",
    re.IGNORECASE,
)

# Contexto histórico / suspendido.
_PATRON_HISTORICO = re.compile(
    r"\b(?:"
    r"suspendi[oó]|suspendid[oa]|"
    r"dej[oó]|"
    r"descontinu[oó]|descontinuad[oa]|"
    r"previ[oa]s?|previamente|"
    r"anterior(?:es)?|anteriormente|"
    r"pasad[oa]s?|"
    r"antes[ \t]+usaba|"
    r"hace[ \t]+\d+[ \t]+años?[ \t]+us[oó]"
    r")\b",
    re.IGNORECASE,
)

# Contexto hipotético / futuro.
_PATRON_HIPOTETICO = re.compile(
    r"\b(?:"
    r"si[ \t]+requiere|"
    r"eventual|eventualmente|"
    r"en[ \t]+caso[ \t]+de|"
    r"considerar|"
    r"evaluar[ \t]+inicio[ \t]+de"
    r")\b",
    re.IGNORECASE,
)

# Contexto meta / objetivo terapéutico.
_PATRON_META = re.compile(
    r"\b(?:meta|objetivo|esperad[oa]|deseable)\b",
    re.IGNORECASE,
)

MESES_ES: dict[str, int] = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_REGEX_NOMBRES_MESES = "|".join(sorted(MESES_ES.keys(), key=len, reverse=True))
PATRON_MES_ANIO_ES = re.compile(
    rf"\b(?P<mes>{_REGEX_NOMBRES_MESES})(?:[ \t]+(?:de|del))?[ \t]+(?P<anio>(?:19|20)\d{{2}})\b",
    re.IGNORECASE,
)

# Mapa manual sin .lower() sobre el texto clínico (solo para nombres de mes ya acotados).
_MAPA_MESES_ORD = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def obtener_limites_clausula(
    texto: str, inicio_match: int, fin_match: int
) -> tuple[int, int]:
    """Devuelve los índices (inicio, fin) de la cláusula que contiene el match."""
    n = len(texto)
    inicio_match = max(0, min(inicio_match, n))
    fin_match = max(inicio_match, min(fin_match, n))

    inicio_clausula = 0
    for m in _PATRON_LIMITE_CLAUSULA.finditer(texto, 0, inicio_match):
        inicio_clausula = m.end()

    fin_clausula = n
    m_fin = _PATRON_LIMITE_CLAUSULA.search(texto, fin_match, n)
    if m_fin is not None:
        fin_clausula = m_fin.start()

    return inicio_clausula, fin_clausula


def extraer_clausula(
    texto: str, inicio_match: int, fin_match: int
) -> tuple[str, int, int]:
    """Recorta la cláusula de una sola línea y ajusta offsets al quitar espacios de borde."""
    inicio, fin = obtener_limites_clausula(texto, inicio_match, fin_match)

    # Resguardar una sola línea en caso de que el propio match cruce un salto.
    if "\n" in texto[inicio:fin] or "\r" in texto[inicio:fin]:
        linea_ini = max(
            texto.rfind("\n", inicio, inicio_match) + 1,
            texto.rfind("\r", inicio, inicio_match) + 1,
            inicio,
        )
        salto_n = texto.find("\n", inicio_match, fin)
        salto_r = texto.find("\r", inicio_match, fin)
        candidatos_fin = [x for x in (salto_n, salto_r) if x != -1]
        linea_fin = min(candidatos_fin) if candidatos_fin else fin
        inicio, fin = linea_ini, linea_fin

    while inicio < fin and texto[inicio] in (" ", "\t"):
        inicio += 1
    while fin > inicio and texto[fin - 1] in (" ", "\t"):
        fin -= 1

    return texto[inicio:fin], inicio, fin


def verificar_y_extraer_clausula(
    texto_redactado: str, inicio_match: int, fin_match: int
) -> tuple[str, int, int] | None:
    """Extrae la cláusula y la valida con `verificar_cita_literal`."""
    cita, inicio, fin = extraer_clausula(texto_redactado, inicio_match, fin_match)
    if not verificar_cita_literal(texto_redactado, cita, inicio, fin):
        return None
    return cita, inicio, fin


def _es_coma_decimal(texto: str, idx: int) -> bool:
    """Devuelve True si la coma en `idx` separa dígitos (p. ej. '7,5')."""
    return 0 < idx < len(texto) - 1 and texto[idx - 1].isdigit() and texto[idx + 1].isdigit()


def limites_subsegmento(
    texto: str, inicio_match: int, fin_match: int
) -> tuple[int, int]:
    """Limita al subsegmento separado por comas no decimales dentro de la cláusula."""
    c_ini, c_fin = obtener_limites_clausula(texto, inicio_match, fin_match)

    s_ini = c_ini
    pos = texto.rfind(",", c_ini, inicio_match)
    while pos != -1:
        if not _es_coma_decimal(texto, pos):
            s_ini = pos + 1
            break
        pos = texto.rfind(",", c_ini, pos)

    s_fin = c_fin
    pos = texto.find(",", fin_match, c_fin)
    while pos != -1:
        if not _es_coma_decimal(texto, pos):
            s_fin = pos
            break
        pos = texto.find(",", pos + 1, c_fin)

    return s_ini, s_fin


def _limites_subsegmento(
    texto: str, inicio_match: int, fin_match: int
) -> tuple[int, int]:
    """Alias interno para compatibilidad."""
    return limites_subsegmento(texto, inicio_match, fin_match)


def tiene_doble_negacion(texto: str, inicio_match: int, fin_match: int) -> bool:
    """Indica si antes del término en el mismo subsegmento hay 'no niega'/'no descarta'."""
    s_ini, _ = _limites_subsegmento(texto, inicio_match, fin_match)
    prefijo = texto[s_ini:inicio_match]
    return _PATRON_DOBLE_NEGACION.search(prefijo) is not None


def esta_negado(texto: str, inicio_match: int, fin_match: int) -> bool:
    """Evalúa negación pre-término o post-término respetando doble negación."""
    s_ini, s_fin = _limites_subsegmento(texto, inicio_match, fin_match)
    prefijo = texto[s_ini:inicio_match]
    sufijo = texto[fin_match:s_fin]

    # Doble negación neutraliza disparadores previos ('no niega', 'no descarta').
    spans_doble = [m.span() for m in _PATRON_DOBLE_NEGACION.finditer(prefijo)]
    for m in _PATRON_NEG_PRE.finditer(prefijo):
        en_doble = any(d_ini <= m.start() and m.end() <= d_fin for d_ini, d_fin in spans_doble)
        if not en_doble:
            return True

    if _PATRON_NEG_POST.search(sufijo) is not None:
        return True

    # Soportar "Término: negativo" / "Término: descartado" en la misma línea.
    resto_linea_fin = len(texto)
    for sep in ("\n", "\r", ";"):
        pos = texto.find(sep, fin_match)
        if pos != -1 and pos < resto_linea_fin:
            resto_linea_fin = pos
    pos_punto = re.search(r"\.(?!\d)", texto[fin_match:resto_linea_fin])
    if pos_punto is not None:
        resto_linea_fin = fin_match + pos_punto.start()
    if _PATRON_NEG_TRAS_DOS_PUNTOS.search(texto[fin_match:resto_linea_fin]) is not None:
        return True

    return False


def es_experimentador_no_paciente(
    texto: str, inicio_match: int, fin_match: int
) -> bool:
    """Detecta mención de un familiar dentro del mismo subsegmento o encabezado."""
    c_ini, _ = obtener_limites_clausula(texto, inicio_match, fin_match)
    s_ini, s_fin = _limites_subsegmento(texto, inicio_match, fin_match)

    # Revisar encabezado tipo "Antecedentes familiares: ..." justo antes de ':'.
    if c_ini > 0 and texto[c_ini - 1] == ":":
        linea_ini = max(
            texto.rfind("\n", 0, c_ini) + 1,
            texto.rfind("\r", 0, c_ini) + 1,
            0,
        )
        if _PATRON_ENCABEZADO_FAMILIAR.search(texto[linea_ini:c_ini]) is not None:
            return True

    return _PATRON_EXPERIMENTADOR.search(texto[s_ini:s_fin]) is not None


def es_historico_o_suspendido(
    texto: str, inicio_match: int, fin_match: int
) -> bool:
    """Detecta contexto histórico o suspendido en el subsegmento del match."""
    s_ini, s_fin = _limites_subsegmento(texto, inicio_match, fin_match)
    return _PATRON_HISTORICO.search(texto[s_ini:s_fin]) is not None


def es_hipotetico(texto: str, inicio_match: int, fin_match: int) -> bool:
    """Detecta contexto hipotético o futuro en el subsegmento del match."""
    s_ini, s_fin = _limites_subsegmento(texto, inicio_match, fin_match)
    return _PATRON_HIPOTETICO.search(texto[s_ini:s_fin]) is not None


def es_meta_u_objetivo(texto: str, inicio_match: int, fin_match: int) -> bool:
    """Detecta metas u objetivos terapéuticos en el subsegmento del match."""
    s_ini, s_fin = _limites_subsegmento(texto, inicio_match, fin_match)
    return _PATRON_META.search(texto[s_ini:s_fin]) is not None


def parsear_mes_anio_es(texto: str) -> tuple[int, int] | None:
    """Extrae `(anio, mes)` desde una expresión española '<mes> [de|del] <aaaa>'."""
    m = PATRON_MES_ANIO_ES.search(texto)
    if m is None:
        return None
    mes_str = m.group("mes")
    # Comparación insensible sin transformar el texto completo de la nota.
    mes_key = mes_str.casefold()
    mes = _MAPA_MESES_ORD.get(mes_key)
    if mes is None:
        return None
    anio = int(m.group("anio"))
    return anio, mes


def calcular_meses_diferencia(anio: int, mes: int, fecha_ref: date) -> int:
    """Calcula la diferencia entera en meses calendario hasta `fecha_ref`."""
    return (fecha_ref.year - anio) * 12 + (fecha_ref.month - mes)


_PATRON_ADVERSATIVA = re.compile(
    r"\b(?:pero|aunque|sin[ \t]+embargo|salvo|excepto)\b",
    re.IGNORECASE,
)
_PATRON_FIN_ORACION = re.compile(r"(?:\.(?!\d)|;|\n|\r)")


def alarma_tras_adversativa(
    texto: str, fin_match: int, patron_alarma: re.Pattern[str]
) -> bool:
    """Indica si tras una adversativa en la misma oración hay señal de alarma."""
    m_fin = _PATRON_FIN_ORACION.search(texto, fin_match)
    limite = m_fin.start() if m_fin is not None else len(texto)
    ventana = texto[fin_match:limite]
    m_adv = _PATRON_ADVERSATIVA.search(ventana)
    if m_adv is None:
        return False
    return patron_alarma.search(ventana[m_adv.end() :]) is not None


def parsear_decimal_es(valor_texto: str) -> float:
    """Convierte una cadena numérica con coma o punto decimal a `float`."""
    return float(valor_texto.replace(",", "."))
