"""Generador de informe HTML estático autocontenido para EST-01.

Solo usa biblioteca estándar de Python, sin dependencias externas, sin CDNs y
sin paso de compilación. Toda entrada clínica proviene exclusivamente de
``ResultadoEjecucion`` (ya redactado o bloqueado por contrato) y métricas
agregadas.
"""

from __future__ import annotations

from collections.abc import Sequence
import html
import json
from typing import Any

from asistente.config import CRITERIOS, MAX_PALABRAS_AVISO
from asistente.contrato import ETIQUETAS_LEGIBLES, ResultadoEjecucion

AVISO_DECISION_HUMANA = (
    "La decisión siempre es de las personas. No se contacta al paciente."
)
AVISO_MODO_SINTETICO = (
    "Demo con datos 100 % sintéticos (notas adversariales propias) + métricas "
    "agregadas — sin notas del paquete data/raw/"
)
AVISO_MODO_LOCAL = (
    "Informe local generado desde resultados redactados/bloqueados (datos "
    "ficticios del paquete data/raw/; no versionar)"
)

ERRORES_DESTACADOS_DEFECTO: tuple[dict[str, str], ...] = (
    {
        "id": "NOTA-003",
        "grupo": "Baseline (contraste)",
        "estado": "Error baseline",
        "criterio": "EXC-INSULINA / EXC-OTRO-ESTUDIO",
        "resumen": (
            "El baseline de palabras clave ignora negaciones explícitas "
            "(causa: negacion_no_manejada) y convierte a un posible candidato "
            "real en no_candidato."
        ),
    },
    {
        "id": "NOTA-035",
        "grupo": "Baseline (desarrollo)",
        "estado": "Error baseline",
        "criterio": "EXC-OTRO-ESTUDIO",
        "resumen": (
            "El baseline ignora la ventana temporal de 6 meses "
            "(causa: limite_temporal_ignorado) y marca una participación previa "
            "como exclusión presente, generando un falso negativo crítico."
        ),
    },
    {
        "id": "NOTA-047",
        "grupo": "Baseline (contraste)",
        "estado": "Error baseline",
        "criterio": "EXC-RENAL",
        "resumen": (
            "El baseline no evalúa el umbral numérico VFG < 30 mL/min "
            "(causa: umbral_numerico_no_evaluado) y deja pasar la exclusión "
            "renal como no_cumple."
        ),
    },
    {
        "id": "ADV-02",
        "grupo": "Adversarial sintético",
        "estado": "Corregido en B6b",
        "criterio": "EXC-EMBARAZO",
        "resumen": (
            "Negación seguida de adversativa clínica con alarma explícita "
            "(hallazgo H-04): antes descartaba como candidato; ahora deriva "
            "a sin información y revisión humana."
        ),
    },
    {
        "id": "ADV-07",
        "grupo": "Adversarial sintético",
        "estado": "Corregido en B6b",
        "criterio": "INC-HBA1C",
        "resumen": (
            "Decimal separado por espacios producía truncamiento numérico "
            "silencioso con cita válida (hallazgo H-03); ahora se descarta "
            "como sin información."
        ),
    },
    {
        "id": "ADV-16",
        "grupo": "Adversarial sintético",
        "estado": "Corregido en B6b",
        "criterio": "PII",
        "resumen": (
            "Nombre ficticio en minúsculas tras tratamiento formal escapaba "
            "al redactor y al verificador (hallazgo H-01); ahora se redacta "
            "como [NOMBRE]."
        ),
    },
    {
        "id": "ADV-21",
        "grupo": "Adversarial sintético",
        "estado": "Vigente (xfail)",
        "criterio": "EXC-EMBARAZO",
        "resumen": (
            "Límite vigente de H-04: una señal implícita tras adversativa no "
            "incluida en la lista de alarmas aún se evalúa como no presente. "
            "Requiere criterio humano y ampliación futura."
        ),
    },
)


def _escapar_json_para_script(payload: dict[str, Any]) -> str:
    """Serializa JSON escapando secuencias peligrosas dentro de <script>."""
    texto = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        texto.replace("</", "<\\/")
        .replace("<!--", "<\\!--")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _construir_payload(
    resultados: ResultadoEjecucion,
    metricas: dict[str, Any] | None,
    titulo: str,
    modo_demo: str,
    errores_destacados: Sequence[dict[str, str]] | None,
) -> dict[str, Any]:
    """Construye el objeto de datos sanitizado y estructurado para la UI."""
    criterios_meta = [
        {
            "id": c.id,
            "columna": c.columna_etiqueta,
            "tipo": c.tipo,
            "descripcion": c.descripcion,
        }
        for c in CRITERIOS
    ]

    pacientes_data: list[dict[str, Any]] = []
    for p in resultados.pacientes:
        pii_data = (
            {
                "tipos_redactados": list(p.pii.tipos_redactados),
                "cantidad": p.pii.cantidad,
            }
            if p.pii is not None
            else None
        )
        if p.bloqueada:
            # Defensa en profundidad: una nota bloqueada jamás expone texto ni citas.
            pacientes_data.append(
                {
                    "nota_id": p.nota_id,
                    "paciente": p.paciente,
                    "bloqueada": True,
                    "motivo_bloqueo": p.motivo_bloqueo,
                    "resultado": "revisar",
                    "diagnostico": None,
                    "criterios": [],
                    "faltantes": [],
                    "aviso": None,
                    "pii": pii_data,
                    "texto_redactado": None,
                }
            )
        else:
            pacientes_data.append(
                {
                    "nota_id": p.nota_id,
                    "paciente": p.paciente,
                    "bloqueada": False,
                    "motivo_bloqueo": None,
                    "resultado": p.resultado,
                    "diagnostico": (
                        p.diagnostico.model_dump(mode="json")
                        if p.diagnostico is not None
                        else None
                    ),
                    "criterios": [c.model_dump(mode="json") for c in p.criterios],
                    "faltantes": list(p.faltantes),
                    "aviso": (
                        p.aviso.model_dump(mode="json")
                        if p.aviso is not None
                        else None
                    ),
                    "pii": pii_data,
                    "texto_redactado": p.texto_redactado,
                }
            )

    errores_lista = (
        list(ERRORES_DESTACADOS_DEFECTO)
        if errores_destacados is None
        else [dict(item) for item in errores_destacados]
    )

    return {
        "titulo": titulo,
        "modo_demo": modo_demo,
        "estudio": resultados.estudio,
        "version": resultados.version,
        "fecha_referencia": resultados.fecha_referencia.isoformat(),
        "generado_en": resultados.generado_en.isoformat(),
        "max_palabras_aviso": MAX_PALABRAS_AVISO,
        "etiquetas_legibles": dict(ETIQUETAS_LEGIBLES),
        "criterios_meta": criterios_meta,
        "pacientes": pacientes_data,
        "metricas": metricas,
        "errores_destacados": errores_lista,
    }


def _css_inline() -> str:
    """Estilos CSS inline con tema clínico limpio, responsivo y alto contraste."""
    return """
:root {
  --bg: #f4f7fa;
  --surface: #ffffff;
  --surface-alt: #f8fafc;
  --border: #d9e2ec;
  --border-strong: #bcccdc;
  --text: #102a43;
  --text-secondary: #486581;
  --text-muted: #627d98;
  --primary: #0f5c6e;
  --primary-dark: #0a414e;
  --primary-soft: #e6f2f5;
  --ok-text: #0b5d40;
  --ok-bg: #e3f6ee;
  --ok-border: #8fd4b6;
  --warn-text: #824d00;
  --warn-bg: #fff5db;
  --warn-border: #e9c46a;
  --alert-text: #8f1d1d;
  --alert-bg: #fdeaea;
  --alert-border: #e29595;
  --neutral-text: #334e68;
  --neutral-bg: #edf2f7;
  --neutral-border: #cbd5e1;
  --safe-text: #1d556e;
  --safe-bg: #e7f3f8;
  --safe-border: #a9cfdf;
  --dx-bg: #ebe9fc;
  --dx-border: #b3adf0;
  --dx-text: #3c2f87;
  --radius: 10px;
  --radius-sm: 6px;
  --shadow: 0 1px 3px rgba(16, 42, 67, 0.06), 0 1px 2px rgba(16, 42, 67, 0.04);
  --mono: ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, monospace;
  --sans: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
}

*, *::before, *::after { box-sizing: border-box; }

html, body {
  margin: 0;
  padding: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--sans);
  font-size: 15px;
  line-height: 1.5;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.topbar {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 0;
  z-index: 20;
  box-shadow: 0 1px 4px rgba(16, 42, 67, 0.05);
}

.topbar-inner {
  max-width: 1220px;
  margin: 0 auto;
  padding: 14px 20px 0 20px;
}

.header-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 16px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.study-pill {
  background: var(--primary);
  color: #ffffff;
  font-family: var(--mono);
  font-weight: 700;
  font-size: 12px;
  letter-spacing: 0.04em;
  padding: 4px 10px;
  border-radius: 999px;
  flex-shrink: 0;
}

h1.app-title {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  color: var(--text);
  line-height: 1.25;
}

.header-meta {
  font-size: 12px;
  color: var(--text-muted);
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
}

.notice-bar {
  margin-top: 10px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.human-banner {
  background: var(--primary-soft);
  color: var(--primary-dark);
  border: 1px solid #b6d7df;
  border-radius: var(--radius-sm);
  padding: 5px 10px;
  font-size: 12.5px;
  font-weight: 600;
}

.mode-badge {
  border-radius: var(--radius-sm);
  padding: 5px 10px;
  font-size: 12.5px;
  font-weight: 600;
}

.mode-badge.sintetico {
  background: var(--warn-bg);
  color: var(--warn-text);
  border: 1px solid var(--warn-border);
}

.mode-badge.local {
  background: var(--neutral-bg);
  color: var(--neutral-text);
  border: 1px solid var(--neutral-border);
}

.tabs {
  display: flex;
  gap: 4px;
  margin-top: 12px;
  overflow-x: auto;
}

.tab-btn {
  appearance: none;
  border: 0;
  border-bottom: 3px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  padding: 10px 16px;
  cursor: pointer;
  white-space: nowrap;
  border-radius: var(--radius-sm) var(--radius-sm) 0 0;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.tab-btn:hover {
  background: var(--surface-alt);
  color: var(--text);
}

.tab-btn[aria-selected="true"] {
  color: var(--primary);
  border-bottom-color: var(--primary);
  background: var(--primary-soft);
}

.tab-btn:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: -2px;
}

main.container {
  max-width: 1220px;
  margin: 0 auto;
  padding: 20px;
}

.panel[hidden] { display: none; }

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.kpi-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 12px 14px;
  box-shadow: var(--shadow);
  text-align: left;
  font-family: inherit;
  color: inherit;
}

button.kpi-card {
  cursor: pointer;
  transition: border-color 0.15s ease, transform 0.1s ease;
}

button.kpi-card:hover {
  border-color: var(--primary);
}

button.kpi-card.active {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px rgba(15, 92, 110, 0.2);
}

.kpi-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.kpi-value {
  font-size: 24px;
  font-weight: 700;
  color: var(--text);
  margin-top: 2px;
  font-variant-numeric: tabular-nums;
}

.kpi-sub {
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  margin-bottom: 16px;
  overflow: hidden;
}

.card-header {
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-alt);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
}

.card-title {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text);
}

.card-body {
  padding: 16px;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
  background: var(--surface);
}

.filter-group {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.filter-btn {
  appearance: none;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  padding: 6px 11px;
  border-radius: 999px;
  cursor: pointer;
}

.filter-btn:hover { background: var(--surface-alt); color: var(--text); }

.filter-btn[aria-pressed="true"] {
  background: var(--primary);
  border-color: var(--primary);
  color: #ffffff;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.search-input, .select-input {
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  padding: 6px 10px;
  font-family: inherit;
  font-size: 13.5px;
  color: var(--text);
  background: var(--surface);
}

.search-input { min-width: 210px; }

.search-input:focus, .select-input:focus {
  outline: 2px solid var(--primary);
  outline-offset: 1px;
}

.table-wrap {
  width: 100%;
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
}

th, td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border);
  text-align: left;
  vertical-align: top;
}

th {
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  color: var(--text-secondary);
  background: var(--surface-alt);
  white-space: nowrap;
}

tbody tr:last-child td { border-bottom: 0; }

tr.row-clickable {
  cursor: pointer;
  transition: background 0.12s ease;
}

tr.row-clickable:hover,
tr.row-clickable:focus-visible {
  background: var(--primary-soft);
  outline: none;
}

tr.row-blocked {
  background: #fff7f7;
}

tr.row-pulse {
  animation: pulseRow 1.4s ease;
}

@keyframes pulseRow {
  0% { background: #fff0b3; }
  100% { background: transparent; }
}

.mono { font-family: var(--mono); font-size: 12.5px; }
.num { font-variant-numeric: tabular-nums; text-align: right; }

.badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  border: 1px solid transparent;
  white-space: nowrap;
}

.badge-ok { background: var(--ok-bg); color: var(--ok-text); border-color: var(--ok-border); }
.badge-warn { background: var(--warn-bg); color: var(--warn-text); border-color: var(--warn-border); }
.badge-alert { background: var(--alert-bg); color: var(--alert-text); border-color: var(--alert-border); }
.badge-neutral { background: var(--neutral-bg); color: var(--neutral-text); border-color: var(--neutral-border); }
.badge-safe { background: var(--safe-bg); color: var(--safe-text); border-color: var(--safe-border); }
.badge-dx { background: var(--dx-bg); color: var(--dx-text); border-color: var(--dx-border); }

.nav-btn {
  appearance: none;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  padding: 6px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.nav-btn:hover:not(:disabled) {
  background: var(--primary-soft);
  border-color: var(--primary);
  color: var(--primary-dark);
}

.nav-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.evidence-nav {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}

.evidence-nav-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.meta-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  align-items: center;
  font-size: 13.5px;
}

.aviso-box {
  background: var(--primary-soft);
  border-left: 4px solid var(--primary);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  padding: 12px 14px;
  color: var(--text);
  font-size: 14.5px;
}

.blocked-box {
  background: var(--alert-bg);
  border: 1px solid var(--alert-border);
  border-left: 5px solid #b91c1c;
  border-radius: var(--radius-sm);
  padding: 16px;
  color: var(--alert-text);
}

.blocked-box h3 {
  margin: 0 0 6px 0;
  font-size: 16px;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 10px;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.swatch {
  display: inline-block;
  width: 14px;
  height: 12px;
  border-radius: 3px;
  border: 1px solid transparent;
}

.nota-texto {
  background: #fbfdff;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 16px;
  font-size: 14.5px;
  line-height: 1.75;
  white-space: pre-wrap;
  word-break: break-word;
}

mark.hl {
  border-radius: 3px;
  padding: 1px 2px;
  cursor: pointer;
  color: inherit;
  border-bottom: 2px solid transparent;
}

mark.hl-inc-ok { background: #d4f4e4; border-bottom-color: #1b8a5a; }
mark.hl-inc-no { background: #e8eef5; border-bottom-color: #627d98; }
mark.hl-exc-alert { background: #fbd4d4; border-bottom-color: #b91c1c; font-weight: 600; }
mark.hl-exc-safe { background: #dceef7; border-bottom-color: #2b7a9b; }
mark.hl-warn { background: #ffedb8; border-bottom-color: #c27803; }
mark.hl-dx { background: #e7e4fb; border-bottom-color: #5b4bb7; }
mark.hl-active { outline: 2px solid var(--primary); outline-offset: 1px; }

.quote-btn {
  appearance: none;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 4px 8px;
  text-align: left;
  font-family: inherit;
  font-size: 13px;
  color: var(--text);
  cursor: pointer;
  display: inline-block;
  max-width: 360px;
}

.quote-btn:hover {
  border-color: var(--primary);
  background: var(--primary-soft);
}

.offset-tag {
  font-family: var(--mono);
  font-size: 11px;
  color: var(--text-muted);
  display: block;
  margin-top: 2px;
}

.two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px;
}

.cm-table th, .cm-table td {
  text-align: center;
  border: 1px solid var(--border);
  padding: 10px 8px;
}

.cm-diag {
  background: var(--ok-bg);
  color: var(--ok-text);
  font-weight: 700;
}

.cm-crit {
  background: var(--alert-bg);
  color: var(--alert-text);
  font-weight: 700;
}

.bar-track {
  background: #e2e8f0;
  border-radius: 999px;
  height: 8px;
  width: 90px;
  overflow: hidden;
  display: inline-block;
  vertical-align: middle;
  margin-right: 6px;
}

.bar-fill {
  height: 100%;
  border-radius: 999px;
  background: var(--primary);
}

.bar-fill.baseline {
  background: #829ab1;
}

.err-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
}

.err-item {
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 12px;
  background: var(--surface-alt);
}

.err-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-bottom: 6px;
}

.err-meta {
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 6px;
}

.err-desc {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
}

.empty-state {
  padding: 28px 18px;
  text-align: center;
  color: var(--text-secondary);
  font-size: 14px;
}

footer.site-footer {
  max-width: 1220px;
  margin: 8px auto 32px auto;
  padding: 16px 20px 0 20px;
  border-top: 1px solid var(--border);
  color: var(--text-secondary);
  font-size: 12.5px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 16px;
}

@media (max-width: 680px) {
  .topbar-inner { padding: 12px 14px 0 14px; }
  main.container { padding: 14px; }
  h1.app-title { font-size: 16px; }
  .search-input { min-width: 150px; width: 100%; }
}
"""


def _js_inline() -> str:
    """Lógica cliente pura (sin innerHTML sobre datos no confiables)."""
    return r"""
(function () {
  "use strict";

  var rawEl = document.getElementById("datos-informe");
  if (!rawEl) { return; }
  var DATA = JSON.parse(rawEl.textContent || "{}");
  var PACIENTES = Array.isArray(DATA.pacientes) ? DATA.pacientes : [];
  var CRITERIOS_META = Array.isArray(DATA.criterios_meta) ? DATA.criterios_meta : [];
  var META_POR_ID = {};
  CRITERIOS_META.forEach(function (m) { META_POR_ID[m.id] = m; });

  var state = {
    tab: "bandeja",
    filtro: "todos",
    busqueda: "",
    indicePaciente: PACIENTES.length > 0 ? 0 : -1,
    particionMatriz: "total"
  };

  function el(tag, attrs, texto) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        if (k === "class") { node.className = attrs[k]; }
        else if (k === "dataset") {
          Object.keys(attrs[k]).forEach(function (dk) {
            node.dataset[dk] = String(attrs[k][dk]);
          });
        } else {
          node.setAttribute(k, String(attrs[k]));
        }
      });
    }
    if (texto !== undefined && texto !== null) {
      node.textContent = String(texto);
    }
    return node;
  }

  function clearNode(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
  }

  function badgeResultado(p) {
    if (p.bloqueada) {
      return el("span", { class: "badge badge-alert" }, "Bloqueada");
    }
    if (p.resultado === "candidato") {
      return el("span", { class: "badge badge-ok" }, "Posible candidato");
    }
    if (p.resultado === "no_candidato") {
      return el("span", { class: "badge badge-neutral" }, "No candidato");
    }
    return el("span", { class: "badge badge-warn" }, "Revisar");
  }

  function etiquetaYClaseCriterio(tipo, estado) {
    if (tipo === "exclusion") {
      if (estado === "cumple") {
        return { texto: "presente (alerta)", cls: "badge badge-alert", hl: "hl-exc-alert" };
      }
      if (estado === "no_cumple") {
        return { texto: "no presente", cls: "badge badge-safe", hl: "hl-exc-safe" };
      }
      if (estado === "no_aplica") {
        return { texto: "no aplica", cls: "badge badge-neutral", hl: "hl-inc-no" };
      }
      return { texto: "sin información", cls: "badge badge-warn", hl: "hl-warn" };
    }
    if (estado === "cumple") {
      return { texto: "cumple", cls: "badge badge-ok", hl: "hl-inc-ok" };
    }
    if (estado === "no_cumple") {
      return { texto: "no cumple", cls: "badge badge-neutral", hl: "hl-inc-no" };
    }
    if (estado === "no_aplica") {
      return { texto: "no aplica", cls: "badge badge-neutral", hl: "hl-inc-no" };
    }
    return { texto: "sin información", cls: "badge badge-warn", hl: "hl-warn" };
  }

  function fmtProp(obj, claveValor) {
    if (!obj || obj[claveValor] === null || obj[claveValor] === undefined) {
      return "N/A";
    }
    return (obj[claveValor] * 100).toFixed(1) + " %";
  }

  function setTab(nombre) {
    state.tab = nombre;
    ["bandeja", "evidencia", "metricas"].forEach(function (t) {
      var btn = document.getElementById("tab-" + t);
      var panel = document.getElementById("panel-" + t);
      var activo = (t === nombre);
      if (btn) {
        btn.setAttribute("aria-selected", activo ? "true" : "false");
        btn.setAttribute("tabindex", activo ? "0" : "-1");
      }
      if (panel) {
        panel.hidden = !activo;
      }
    });
    if (nombre === "evidencia") { renderEvidencia(); }
    if (nombre === "metricas") { renderMetricas(); }
  }

  function conteosBandeja() {
    var c = { todos: PACIENTES.length, candidato: 0, no_candidato: 0, revisar: 0, bloqueada: 0 };
    PACIENTES.forEach(function (p) {
      if (p.bloqueada) { c.bloqueada += 1; }
      else if (p.resultado === "candidato") { c.candidato += 1; }
      else if (p.resultado === "no_candidato") { c.no_candidato += 1; }
      else { c.revisar += 1; }
    });
    return c;
  }

  function pasaFiltro(p) {
    if (state.filtro === "bloqueada" && !p.bloqueada) { return false; }
    if (state.filtro === "candidato" && (p.bloqueada || p.resultado !== "candidato")) { return false; }
    if (state.filtro === "no_candidato" && (p.bloqueada || p.resultado !== "no_candidato")) { return false; }
    if (state.filtro === "revisar" && (p.bloqueada || p.resultado !== "revisar")) { return false; }

    var q = state.busqueda.trim().toLowerCase();
    if (q) {
      var matchPac = (p.paciente || "").toLowerCase().indexOf(q) !== -1;
      var matchNota = (p.nota_id || "").toLowerCase().indexOf(q) !== -1;
      if (!matchPac && !matchNota) { return false; }
    }
    return true;
  }

  function renderBandeja() {
    var kpiHost = document.getElementById("bandeja-kpis");
    var filtrosHost = document.getElementById("bandeja-filtros");
    var tbody = document.getElementById("bandeja-tbody");
    var countEl = document.getElementById("bandeja-contador");
    if (!kpiHost || !filtrosHost || !tbody || !countEl) { return; }

    var c = conteosBandeja();
    var defs = [
      { id: "todos", label: "Todos", val: c.todos, sub: "Notas en vista" },
      { id: "candidato", label: "Posible candidato", val: c.candidato, sub: "Sin exclusión presente" },
      { id: "no_candidato", label: "No candidato", val: c.no_candidato, sub: "Evidencia explícita" },
      { id: "revisar", label: "Revisar", val: c.revisar, sub: "Datos faltantes / duda" },
      { id: "bloqueada", label: "Bloqueada", val: c.bloqueada, sub: "Fallo cerrado" }
    ];

    clearNode(kpiHost);
    clearNode(filtrosHost);
    defs.forEach(function (d) {
      var card = el("button", {
        type: "button",
        class: "kpi-card" + (state.filtro === d.id ? " active" : ""),
        "aria-pressed": state.filtro === d.id ? "true" : "false"
      });
      card.appendChild(el("div", { class: "kpi-label" }, d.label));
      card.appendChild(el("div", { class: "kpi-value" }, d.val));
      card.appendChild(el("div", { class: "kpi-sub" }, d.sub));
      card.addEventListener("click", function () {
        state.filtro = d.id;
        renderBandeja();
      });
      kpiHost.appendChild(card);

      var fbtn = el("button", {
        type: "button",
        class: "filter-btn",
        "aria-pressed": state.filtro === d.id ? "true" : "false"
      }, d.label + " (" + d.val + ")");
      fbtn.addEventListener("click", function () {
        state.filtro = d.id;
        renderBandeja();
      });
      filtrosHost.appendChild(fbtn);
    });

    clearNode(tbody);
    var visibles = 0;
    PACIENTES.forEach(function (p, idx) {
      if (!pasaFiltro(p)) { return; }
      visibles += 1;
      var tr = el("tr", {
        class: "row-clickable" + (p.bloqueada ? " row-blocked" : ""),
        tabindex: "0",
        role: "button",
        "aria-label": "Ver evidencia de " + p.paciente + " (" + p.nota_id + ")"
      });
      function abrir() {
        state.indicePaciente = idx;
        setTab("evidencia");
      }
      tr.addEventListener("click", abrir);
      tr.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          abrir();
        }
      });

      tr.appendChild(el("td", { class: "mono" }, p.paciente));
      tr.appendChild(el("td", { class: "mono" }, p.nota_id));
      var tdRes = el("td");
      tdRes.appendChild(badgeResultado(p));
      tr.appendChild(tdRes);

      var cie = (!p.bloqueada && p.diagnostico && p.diagnostico.cie10) ? p.diagnostico.cie10 : "—";
      tr.appendChild(el("td", { class: "mono" }, cie));

      var falt = p.bloqueada ? "—" : String((p.faltantes || []).length);
      tr.appendChild(el("td", { class: "num" }, falt));

      var piiTxt = "Ninguna";
      if (p.pii && Array.isArray(p.pii.tipos_redactados) && p.pii.tipos_redactados.length > 0) {
        piiTxt = p.pii.tipos_redactados.join(", ") + " (" + p.pii.cantidad + ")";
      } else if (p.bloqueada) {
        piiTxt = "Bloqueado";
      }
      tr.appendChild(el("td", null, piiTxt));

      var tdBloq = el("td");
      if (p.bloqueada) {
        tdBloq.appendChild(el("span", { class: "badge badge-alert" }, p.motivo_bloqueo || "BLOQUEADA"));
      } else {
        tdBloq.appendChild(el("span", { class: "badge badge-neutral" }, "No"));
      }
      tr.appendChild(tdBloq);

      tbody.appendChild(tr);
    });

    countEl.textContent = "Mostrando " + visibles + " de " + PACIENTES.length + " notas";
    if (visibles === 0) {
      var trEmpty = el("tr");
      var tdEmpty = el("td", { colspan: "7", class: "empty-state" }, "No hay notas que coincidan con el filtro actual.");
      trEmpty.appendChild(tdEmpty);
      tbody.appendChild(trEmpty);
    }
  }

  function construirFragmentoResaltado(texto, spans) {
    var frag = document.createDocumentFragment();
    var validos = spans.filter(function (s) {
      return Number.isInteger(s.inicio) && Number.isInteger(s.fin) &&
        s.inicio >= 0 && s.fin > s.inicio && s.fin <= texto.length;
    });

    var puntosSet = {};
    puntosSet[0] = true;
    puntosSet[texto.length] = true;
    validos.forEach(function (s) {
      puntosSet[s.inicio] = true;
      puntosSet[s.fin] = true;
    });
    var puntos = Object.keys(puntosSet).map(Number).sort(function (a, b) { return a - b; });

    function prioridadClase(activos) {
      var tieneExcAlerta = false;
      var tieneWarn = false;
      var tieneIncOk = false;
      var tieneExcSafe = false;
      var tieneDx = false;
      activos.forEach(function (a) {
        if (a.hl === "hl-exc-alert") { tieneExcAlerta = true; }
        else if (a.hl === "hl-warn") { tieneWarn = true; }
        else if (a.hl === "hl-inc-ok") { tieneIncOk = true; }
        else if (a.hl === "hl-exc-safe") { tieneExcSafe = true; }
        else if (a.hl === "hl-dx") { tieneDx = true; }
      });
      if (tieneExcAlerta) { return "hl-exc-alert"; }
      if (tieneWarn) { return "hl-warn"; }
      if (tieneIncOk) { return "hl-inc-ok"; }
      if (tieneExcSafe) { return "hl-exc-safe"; }
      if (tieneDx) { return "hl-dx"; }
      return "hl-inc-no";
    }

    for (var i = 0; i < puntos.length - 1; i += 1) {
      var ini = puntos[i];
      var fin = puntos[i + 1];
      if (fin <= ini) { continue; }
      var trozo = texto.slice(ini, fin);
      var activos = validos.filter(function (s) {
        return s.inicio <= ini && s.fin >= fin;
      });
      if (activos.length === 0) {
        frag.appendChild(document.createTextNode(trozo));
      } else {
        var cls = "hl " + prioridadClase(activos);
        var ids = activos.map(function (a) { return a.id; });
        var desc = activos.map(function (a) {
          return a.id + " (" + a.etiqueta + ") [" + a.inicio + "-" + a.fin + "]";
        }).join(" | ");
        var mark = el("mark", {
          class: cls,
          title: desc,
          dataset: {
            inicio: ini,
            fin: fin,
            ids: ids.join(",")
          }
        }, trozo);
        mark.addEventListener("click", (function (targetId) {
          return function () {
            var fila = document.getElementById("crit-row-" + targetId);
            if (fila) {
              fila.classList.remove("row-pulse");
              void fila.offsetWidth;
              fila.classList.add("row-pulse");
              fila.scrollIntoView({ behavior: "smooth", block: "center" });
            }
          };
        })(ids[0]));
        frag.appendChild(mark);
      }
    }
    return frag;
  }

  function resaltarMarcaPorRango(inicio, fin) {
    var marks = document.querySelectorAll("#nota-texto-box mark.hl");
    var primero = null;
    marks.forEach(function (m) {
      var mi = Number(m.dataset.inicio);
      var mf = Number(m.dataset.fin);
      var solapa = (mi >= inicio && mf <= fin);
      if (solapa) {
        m.classList.add("hl-active");
        if (!primero) { primero = m; }
      } else {
        m.classList.remove("hl-active");
      }
    });
    if (primero) {
      primero.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  function renderEvidencia() {
    var host = document.getElementById("evidencia-contenido");
    if (!host) { return; }
    clearNode(host);

    if (PACIENTES.length === 0 || state.indicePaciente < 0) {
      host.appendChild(el("div", { class: "card empty-state" }, "No hay pacientes para mostrar."));
      return;
    }

    var p = PACIENTES[state.indicePaciente];

    // Barra de navegación
    var nav = el("div", { class: "evidence-nav" });
    var gLeft = el("div", { class: "evidence-nav-group" });
    var btnVolver = el("button", { type: "button", class: "nav-btn" }, "← Volver a Bandeja");
    btnVolver.addEventListener("click", function () { setTab("bandeja"); });
    gLeft.appendChild(btnVolver);

    var select = el("select", { class: "select-input", "aria-label": "Seleccionar paciente" });
    PACIENTES.forEach(function (item, idx) {
      var opt = el("option", { value: idx }, item.paciente + " — " + item.nota_id + (item.bloqueada ? " [BLOQUEADA]" : ""));
      if (idx === state.indicePaciente) { opt.selected = true; }
      select.appendChild(opt);
    });
    select.addEventListener("change", function () {
      state.indicePaciente = Number(select.value);
      renderEvidencia();
    });
    gLeft.appendChild(select);
    nav.appendChild(gLeft);

    var gRight = el("div", { class: "evidence-nav-group" });
    var btnPrev = el("button", { type: "button", class: "nav-btn" }, "← Anterior");
    btnPrev.disabled = (state.indicePaciente <= 0);
    btnPrev.addEventListener("click", function () {
      if (state.indicePaciente > 0) { state.indicePaciente -= 1; renderEvidencia(); }
    });
    var btnNext = el("button", { type: "button", class: "nav-btn" }, "Siguiente →");
    btnNext.disabled = (state.indicePaciente >= PACIENTES.length - 1);
    btnNext.addEventListener("click", function () {
      if (state.indicePaciente < PACIENTES.length - 1) { state.indicePaciente += 1; renderEvidencia(); }
    });
    gRight.appendChild(btnPrev);
    gRight.appendChild(btnNext);
    nav.appendChild(gRight);
    host.appendChild(nav);

    // Cabecera del paciente
    var summary = el("div", { class: "card" });
    var sBody = el("div", { class: "card-body meta-strip" });
    sBody.appendChild(el("strong", { class: "mono" }, p.paciente));
    sBody.appendChild(el("span", { class: "mono" }, p.nota_id));
    sBody.appendChild(badgeResultado(p));
    if (!p.bloqueada && p.diagnostico && p.diagnostico.cie10) {
      sBody.appendChild(el("span", { class: "badge badge-dx" }, "CIE-10: " + p.diagnostico.cie10));
    }
    if (p.pii && Array.isArray(p.pii.tipos_redactados) && p.pii.tipos_redactados.length > 0) {
      sBody.appendChild(el("span", { class: "badge badge-safe" }, "PII redactada: " + p.pii.tipos_redactados.join(", ") + " (" + p.pii.cantidad + ")"));
    }
    summary.appendChild(sBody);
    host.appendChild(summary);

    // Caso fail-closed: nota bloqueada
    if (p.bloqueada) {
      var bCard = el("div", { class: "card" });
      var bBody = el("div", { class: "card-body" });
      var bBox = el("div", { class: "blocked-box" });
      bBox.appendChild(el("h3", null, "Nota bloqueada (fallo cerrado)"));
      bBox.appendChild(el("p", null, "Motivo de bloqueo: " + (p.motivo_bloqueo || "NO_ESPECIFICADO")));
      bBox.appendChild(el("p", { style: "margin-bottom:0;" }, "Por privacidad, no se muestra texto clínico, criterios ni citas para esta nota. Requiere revisión manual."));
      bBody.appendChild(bBox);
      bCard.appendChild(bBody);
      host.appendChild(bCard);
      return;
    }

    // Aviso breve
    if (p.aviso && p.aviso.texto) {
      var aCard = el("div", { class: "card" });
      var aHead = el("div", { class: "card-header" });
      aHead.appendChild(el("h2", { class: "card-title" }, "Aviso breve para equipo médico"));
      aHead.appendChild(el("span", { class: "badge badge-safe mono" }, p.aviso.palabras + "/" + DATA.max_palabras_aviso + " palabras"));
      aCard.appendChild(aHead);
      var aBody = el("div", { class: "card-body" });
      aBody.appendChild(el("div", { class: "aviso-box" }, p.aviso.texto));
      aCard.appendChild(aBody);
      host.appendChild(aCard);
    }

    // Preparar spans strictly by [inicio, fin]
    var spans = [];
    var critPorId = {};
    (p.criterios || []).forEach(function (c) {
      critPorId[c.id] = c;
      if (c.cita !== null && c.inicio !== null && c.fin !== null) {
        var meta = META_POR_ID[c.id] || { tipo: c.tipo };
        var info = etiquetaYClaseCriterio(meta.tipo, c.estado);
        spans.push({
          id: c.id,
          inicio: c.inicio,
          fin: c.fin,
          hl: info.hl,
          etiqueta: info.texto
        });
      }
    });
    if (p.diagnostico && p.diagnostico.cita !== null && p.diagnostico.inicio !== null && p.diagnostico.fin !== null) {
      spans.push({
        id: "DIAGNOSTICO",
        inicio: p.diagnostico.inicio,
        fin: p.diagnostico.fin,
        hl: "hl-dx",
        etiqueta: p.diagnostico.cie10 ? "CIE-10 " + p.diagnostico.cie10 : "diagnóstico"
      });
    }

    // Texto redactado con resaltado
    var tCard = el("div", { class: "card" });
    var tHead = el("div", { class: "card-header" });
    tHead.appendChild(el("h2", { class: "card-title" }, "Texto redactado con citas literales (offsets exactos)"));
    tHead.appendChild(el("span", { class: "badge badge-neutral" }, spans.length + " rango(s) citado(s)"));
    tCard.appendChild(tHead);
    var tBody = el("div", { class: "card-body" });

    var legend = el("div", { class: "legend" });
    [
      { cls: "hl-inc-ok", txt: "Inclusión cumple" },
      { cls: "hl-exc-alert", txt: "Exclusión presente (alerta)" },
      { cls: "hl-exc-safe", txt: "Exclusión no presente" },
      { cls: "hl-warn", txt: "Sin información" },
      { cls: "hl-inc-no", txt: "No cumple / no aplica" },
      { cls: "hl-dx", txt: "Diagnóstico CIE-10" }
    ].forEach(function (lg) {
      var li = el("span", { class: "legend-item" });
      li.appendChild(el("span", { class: "swatch " + lg.cls }));
      li.appendChild(document.createTextNode(lg.txt));
      legend.appendChild(li);
    });
    tBody.appendChild(legend);

    var textBox = el("div", { class: "nota-texto", id: "nota-texto-box" });
    if (typeof p.texto_redactado === "string") {
      textBox.appendChild(construirFragmentoResaltado(p.texto_redactado, spans));
    } else {
      textBox.textContent = "Sin texto disponible.";
    }
    tBody.appendChild(textBox);
    tCard.appendChild(tBody);
    host.appendChild(tCard);

    // Tabla de los 7 criterios en orden canónico
    var cCard = el("div", { class: "card" });
    var cHead = el("div", { class: "card-header" });
    cHead.appendChild(el("h2", { class: "card-title" }, "Evaluación de los 7 criterios (orden canónico)"));
    if (Array.isArray(p.faltantes) && p.faltantes.length > 0) {
      cHead.appendChild(el("span", { class: "badge badge-warn" }, "Faltantes: " + p.faltantes.join(", ")));
    }
    cCard.appendChild(cHead);
    var cWrap = el("div", { class: "table-wrap" });
    var cTable = el("table");
    var cThead = el("thead");
    var cHr = el("tr");
    ["Criterio", "Estado", "Valor", "Confianza", "Origen", "Cita literal"].forEach(function (h) {
      cHr.appendChild(el("th", null, h));
    });
    cThead.appendChild(cHr);
    cTable.appendChild(cThead);

    var cTbody = el("tbody");
    CRITERIOS_META.forEach(function (meta) {
      var crit = critPorId[meta.id];
      var tr = el("tr", { id: "crit-row-" + meta.id });

      var tdId = el("td");
      tdId.appendChild(el("div", { class: "mono", style: "font-weight:700;" }, meta.id + " "));
      tdId.appendChild(el("span", { class: meta.tipo === "exclusion" ? "badge badge-warn" : "badge badge-safe" }, meta.tipo === "exclusion" ? "exclusión" : "inclusión"));
      tdId.appendChild(el("div", { style: "font-size:12px;color:#627d98;margin-top:3px;" }, meta.descripcion));
      tr.appendChild(tdId);

      var tdEst = el("td");
      if (crit) {
        var lab = etiquetaYClaseCriterio(meta.tipo, crit.estado);
        tdEst.appendChild(el("span", { class: lab.cls }, lab.texto));
      } else {
        tdEst.appendChild(el("span", { class: "badge badge-neutral" }, "no evaluado"));
      }
      tr.appendChild(tdEst);

      var valTxt = "—";
      if (crit && crit.valor !== null && crit.valor !== undefined) {
        valTxt = String(crit.valor);
      }
      tr.appendChild(el("td", { class: "mono" }, valTxt));
      tr.appendChild(el("td", null, crit ? crit.confianza : "—"));
      tr.appendChild(el("td", { class: "mono" }, crit ? crit.origen : "—"));

      var tdCita = el("td");
      if (crit && crit.cita !== null && crit.inicio !== null && crit.fin !== null) {
        var qBtn = el("button", { type: "button", class: "quote-btn", title: "Resaltar en el texto redactado" });
        qBtn.appendChild(el("span", null, "«" + crit.cita + "»"));
        qBtn.appendChild(el("span", { class: "offset-tag" }, "offsets [" + crit.inicio + ", " + crit.fin + ")"));
        qBtn.addEventListener("click", function () {
          resaltarMarcaPorRango(crit.inicio, crit.fin);
        });
        tdCita.appendChild(qBtn);
      } else {
        tdCita.appendChild(el("span", { style: "color:#627d98;" }, "—"));
      }
      tr.appendChild(tdCita);
      cTbody.appendChild(tr);
    });

    if (p.diagnostico) {
      var trDx = el("tr", { id: "crit-row-DIAGNOSTICO" });
      var tdDxId = el("td");
      tdDxId.appendChild(el("div", { class: "mono", style: "font-weight:700;" }, "DIAGNOSTICO"));
      tdDxId.appendChild(el("span", { class: "badge badge-dx" }, "CIE-10"));
      trDx.appendChild(tdDxId);
      var tdDxEst = el("td");
      tdDxEst.appendChild(el("span", { class: "badge badge-dx" }, p.diagnostico.cie10 || "sin código"));
      trDx.appendChild(tdDxEst);
      trDx.appendChild(el("td", { class: "mono" }, p.diagnostico.cie10 || "—"));
      trDx.appendChild(el("td", null, "—"));
      trDx.appendChild(el("td", { class: "mono" }, "reglas"));
      var tdDxCita = el("td");
      var qDx = el("button", { type: "button", class: "quote-btn" });
      qDx.appendChild(el("span", null, "«" + p.diagnostico.cita + "»"));
      qDx.appendChild(el("span", { class: "offset-tag" }, "offsets [" + p.diagnostico.inicio + ", " + p.diagnostico.fin + ")"));
      qDx.addEventListener("click", function () {
        resaltarMarcaPorRango(p.diagnostico.inicio, p.diagnostico.fin);
      });
      tdDxCita.appendChild(qDx);
      trDx.appendChild(tdDxCita);
      cTbody.appendChild(trDx);
    }

    cTable.appendChild(cTbody);
    cWrap.appendChild(cTable);
    cCard.appendChild(cWrap);
    host.appendChild(cCard);
  }

  function renderMetricas() {
    var host = document.getElementById("metricas-contenido");
    if (!host) { return; }
    clearNode(host);

    var m = DATA.metricas;
    if (!m || !m.asistente || !m.baseline) {
      var emptyCard = el("div", { class: "card empty-state" });
      emptyCard.appendChild(el("strong", null, "Métricas no cargadas."));
      emptyCard.appendChild(el("p", { style: "margin-bottom:0;" }, "Ejecute el CLI con --metricas outputs/metricas.json para mostrar la comparación Asistente vs. Baseline."));
      host.appendChild(emptyCard);
      renderErroresDestacados(host);
      return;
    }

    var totA = m.asistente.total;
    var totB = m.baseline.total;

    // Contexto
    var metaCard = el("div", { class: "card" });
    var metaBody = el("div", { class: "card-body meta-strip" });
    metaBody.appendChild(el("span", null, "Notas etiquetadas: " + (m.n_notas_etiquetadas || "—")));
    metaBody.appendChild(el("span", null, "Fecha referencia: " + (m.fecha_referencia || "—")));
    if (m.particiones && m.particiones.metodo) {
      metaBody.appendChild(el("span", { class: "mono" }, "Particiones: " + m.particiones.metodo));
    }
    if (m.generado_en) {
      metaBody.appendChild(el("span", { class: "mono" }, "Generado: " + m.generado_en));
    }
    metaCard.appendChild(metaBody);
    host.appendChild(metaCard);

    // KPIs principales
    var kpis = el("div", { class: "kpi-grid" });
    [
      {
        label: "Recall asistente (total)",
        val: totA.recall_candidatos.vp + "/" + totA.recall_candidatos.total_reales,
        sub: "IC 95 % [" + totA.recall_candidatos.wilson_95[0] + ", " + totA.recall_candidatos.wilson_95[1] + "]"
      },
      {
        label: "Recall baseline (total)",
        val: totB.recall_candidatos.vp + "/" + totB.recall_candidatos.total_reales,
        sub: "IC 95 % [" + totB.recall_candidatos.wilson_95[0] + ", " + totB.recall_candidatos.wilson_95[1] + "]"
      },
      {
        label: "FN críticos (CA1)",
        val: String(totA.falsos_negativos_criticos),
        sub: "Baseline: " + totB.falsos_negativos_criticos
      },
      {
        label: "Citas literales (CA2)",
        val: totA.tasa_citas_literales.verificadas + "/" + totA.tasa_citas_literales.emitidas,
        sub: fmtProp(totA.tasa_citas_literales, "valor")
      },
      {
        label: "Costo por nota",
        val: "USD " + Number(totA.costo_usd_por_nota || 0).toFixed(1),
        sub: "100 % local (sin API)"
      }
    ].forEach(function (item) {
      var kc = el("div", { class: "kpi-card" });
      kc.appendChild(el("div", { class: "kpi-label" }, item.label));
      kc.appendChild(el("div", { class: "kpi-value" }, item.val));
      kc.appendChild(el("div", { class: "kpi-sub" }, item.sub));
      kpis.appendChild(kc);
    });
    host.appendChild(kpis);

    // Tabla comparativa Asistente vs Baseline
    var cmpCard = el("div", { class: "card" });
    var cmpHead = el("div", { class: "card-header" });
    cmpHead.appendChild(el("h2", { class: "card-title" }, "Asistente vs. Baseline (total, desarrollo, contraste)"));
    cmpCard.appendChild(cmpHead);
    var cmpWrap = el("div", { class: "table-wrap" });
    var cmpTbl = el("table");
    var cTh = el("thead");
    var cTr = el("tr");
    ["Sistema", "Partición", "N", "Recall candidato (IC 95 % Wilson)", "Precisión", "Tasa revisar", "FN críticos", "Citas literales", "Latencia med.", "Costo"].forEach(function (h) {
      cTr.appendChild(el("th", null, h));
    });
    cTh.appendChild(cTr);
    cmpTbl.appendChild(cTh);

    var cTb = el("tbody");
    [
      { nombre: "Asistente", key: "asistente" },
      { nombre: "Baseline", key: "baseline" }
    ].forEach(function (sis) {
      ["total", "desarrollo", "contraste"].forEach(function (part) {
        var row = m[sis.key] && m[sis.key][part];
        if (!row) { return; }
        var tr = el("tr");
        tr.appendChild(el("td", { style: "font-weight:700;" }, sis.nombre));
        tr.appendChild(el("td", { class: "mono" }, part));
        tr.appendChild(el("td", { class: "num" }, row.n_notas));

        var rc = row.recall_candidatos;
        var wi = rc.wilson_95[0].toFixed(4);
        var ws = rc.wilson_95[1].toFixed(4);
        tr.appendChild(el("td", { class: "mono" }, rc.vp + "/" + rc.total_reales + " (" + fmtProp(rc, "valor") + ") [" + wi + ", " + ws + "]"));
        tr.appendChild(el("td", { class: "mono" }, fmtProp(row.precision_candidato, "valor")));
        tr.appendChild(el("td", { class: "mono" }, row.tasa_revisar.conteo + "/" + row.tasa_revisar.total + " (" + fmtProp(row.tasa_revisar, "valor") + ")"));

        var tdFnc = el("td", { class: "num" });
        tdFnc.appendChild(el("span", { class: row.falsos_negativos_criticos === 0 ? "badge badge-ok" : "badge badge-alert" }, String(row.falsos_negativos_criticos)));
        tr.appendChild(tdFnc);

        var ct = row.tasa_citas_literales;
        tr.appendChild(el("td", { class: "mono" }, ct.verificadas + "/" + ct.emitidas + " (" + fmtProp(ct, "valor") + ")"));
        tr.appendChild(el("td", { class: "mono num" }, row.latencia_mediana_ms !== null ? row.latencia_mediana_ms.toFixed(2) + " ms" : "N/A"));
        tr.appendChild(el("td", { class: "mono" }, "USD " + Number(row.costo_usd_por_nota || 0).toFixed(1)));
        cTb.appendChild(tr);
      });
    });
    cmpTbl.appendChild(cTb);
    cmpWrap.appendChild(cmpTbl);
    cmpCard.appendChild(cmpWrap);
    host.appendChild(cmpCard);

    // Dos columnas: matriz 3x3 + exactitud por criterio
    var two = el("div", { class: "two-col" });

    // Matriz de confusión 3x3 del asistente
    var cmCard = el("div", { class: "card" });
    var cmHead = el("div", { class: "card-header" });
    cmHead.appendChild(el("h2", { class: "card-title" }, "Matriz de confusión 3×3 (Asistente)"));
    var pBtns = el("div", { class: "filter-group" });
    ["total", "desarrollo", "contraste"].forEach(function (part) {
      var b = el("button", {
        type: "button",
        class: "filter-btn",
        "aria-pressed": state.particionMatriz === part ? "true" : "false"
      }, part);
      b.addEventListener("click", function () {
        state.particionMatriz = part;
        renderMetricas();
      });
      pBtns.appendChild(b);
    });
    cmHead.appendChild(pBtns);
    cmCard.appendChild(cmHead);
    var cmBody = el("div", { class: "card-body" });
    var cmData = m.asistente[state.particionMatriz] && m.asistente[state.particionMatriz].matriz_confusion_3x3;
    if (cmData) {
      var cmTbl = el("table", { class: "cm-table" });
      var cmTh = el("thead");
      var cmHr = el("tr");
      cmHr.appendChild(el("th", null, "Real \\ Predicho"));
      ["candidato", "no_candidato", "revisar"].forEach(function (col) {
        cmHr.appendChild(el("th", { class: "mono" }, col));
      });
      cmTh.appendChild(cmHr);
      cmTbl.appendChild(cmTh);
      var cmTb = el("tbody");
      ["candidato", "no_candidato", "revisar"].forEach(function (real) {
        var tr = el("tr");
        tr.appendChild(el("th", { class: "mono" }, real));
        ["candidato", "no_candidato", "revisar"].forEach(function (pred) {
          var v = (cmData[real] && cmData[real][pred]) || 0;
          var cls = "";
          if (real === pred) { cls = "cm-diag"; }
          else if (real === "candidato" && pred === "no_candidato" && v > 0) { cls = "cm-crit"; }
          tr.appendChild(el("td", { class: cls }, String(v)));
        });
        cmTb.appendChild(tr);
      });
      cmTbl.appendChild(cmTb);
      cmBody.appendChild(cmTbl);
    }
    cmCard.appendChild(cmBody);
    two.appendChild(cmCard);

    // Exactitud por criterio
    var exCard = el("div", { class: "card" });
    var exHead = el("div", { class: "card-header" });
    exHead.appendChild(el("h2", { class: "card-title" }, "Exactitud por criterio (total)"));
    exCard.appendChild(exHead);
    var exWrap = el("div", { class: "table-wrap" });
    var exTbl = el("table");
    var exTh = el("thead");
    var exHr = el("tr");
    ["Criterio", "Asistente", "Baseline"].forEach(function (h) {
      exHr.appendChild(el("th", null, h));
    });
    exTh.appendChild(exHr);
    exTbl.appendChild(exTh);
    var exTb = el("tbody");
    CRITERIOS_META.forEach(function (meta) {
      var a = totA.exactitud_por_criterio && totA.exactitud_por_criterio[meta.id];
      var b = totB.exactitud_por_criterio && totB.exactitud_por_criterio[meta.id];
      var tr = el("tr");
      tr.appendChild(el("td", { class: "mono" }, meta.id));
      [
        { d: a, cls: "bar-fill" },
        { d: b, cls: "bar-fill baseline" }
      ].forEach(function (col) {
        var td = el("td", { class: "mono" });
        if (col.d) {
          var pct = Math.round((col.d.valor || 0) * 100);
          var track = el("span", { class: "bar-track" });
          var fill = el("span", { class: col.cls, style: "width:" + pct + "%;" });
          track.appendChild(fill);
          td.appendChild(track);
          td.appendChild(document.createTextNode(col.d.aciertos + "/" + col.d.total + " (" + pct + "%)"));
        } else {
          td.textContent = "—";
        }
        tr.appendChild(td);
      });
      exTb.appendChild(tr);
    });
    exTbl.appendChild(exTb);
    exWrap.appendChild(exTbl);
    exCard.appendChild(exWrap);
    two.appendChild(exCard);

    host.appendChild(two);

    renderErroresDestacados(host);
  }

  function renderErroresDestacados(host) {
    var errores = Array.isArray(DATA.errores_destacados) ? DATA.errores_destacados : [];
    if (errores.length === 0) { return; }
    var card = el("div", { class: "card" });
    var head = el("div", { class: "card-header" });
    head.appendChild(el("h2", { class: "card-title" }, "Errores destacados (Baseline y casos adversariales)"));
    head.appendChild(el("span", { class: "badge badge-neutral" }, errores.length + " casos"));
    card.appendChild(head);
    var body = el("div", { class: "card-body" });
    var grid = el("div", { class: "err-grid" });
    errores.forEach(function (item) {
      var box = el("article", { class: "err-item" });
      var eh = el("div", { class: "err-head" });
      eh.appendChild(el("strong", { class: "mono" }, item.id || ""));
      var estTxt = item.estado || "";
      var estCls = "badge badge-neutral";
      if (estTxt.toLowerCase().indexOf("vigente") !== -1) { estCls = "badge badge-alert"; }
      else if (estTxt.toLowerCase().indexOf("corregido") !== -1) { estCls = "badge badge-ok"; }
      else if (estTxt.toLowerCase().indexOf("baseline") !== -1) { estCls = "badge badge-warn"; }
      eh.appendChild(el("span", { class: estCls }, estTxt));
      box.appendChild(eh);
      box.appendChild(el("div", { class: "err-meta" }, (item.grupo || "") + (item.criterio ? " · " + item.criterio : "")));
      box.appendChild(el("p", { class: "err-desc" }, item.resumen || ""));
      grid.appendChild(box);
    });
    body.appendChild(grid);
    card.appendChild(body);
    host.appendChild(card);
  }

  // Enlaces de pestañas y teclado
  var tabNames = ["bandeja", "evidencia", "metricas"];
  tabNames.forEach(function (t, i) {
    var btn = document.getElementById("tab-" + t);
    if (!btn) { return; }
    btn.addEventListener("click", function () { setTab(t); });
    btn.addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowRight") {
        ev.preventDefault();
        var next = tabNames[(i + 1) % tabNames.length];
        setTab(next);
        document.getElementById("tab-" + next).focus();
      } else if (ev.key === "ArrowLeft") {
        ev.preventDefault();
        var prev = tabNames[(i - 1 + tabNames.length) % tabNames.length];
        setTab(prev);
        document.getElementById("tab-" + prev).focus();
      }
    });
  });

  var buscador = document.getElementById("bandeja-buscar");
  if (buscador) {
    buscador.addEventListener("input", function () {
      state.busqueda = buscador.value || "";
      renderBandeja();
    });
  }

  renderBandeja();
  setTab("bandeja");
})();
"""


def renderizar_informe_html(
    resultados: ResultadoEjecucion,
    metricas: dict[str, Any] | None,
    titulo: str,
    modo_demo: str,
    errores_destacados: list[dict[str, str]] | None = None,
) -> str:
    """Genera un único archivo HTML autocontenido con las vistas Bandeja, Evidencia y Métricas."""
    es_sintetico = modo_demo.lower() == "sintetico"
    badge_modo_clase = "sintetico" if es_sintetico else "local"
    badge_modo_texto = AVISO_MODO_SINTETICO if es_sintetico else AVISO_MODO_LOCAL

    titulo_esc = html.escape(titulo, quote=True)
    estudio_esc = html.escape(resultados.estudio, quote=True)
    version_esc = html.escape(resultados.version, quote=True)
    fecha_ref_esc = html.escape(resultados.fecha_referencia.isoformat(), quote=True)
    generado_esc = html.escape(resultados.generado_en.isoformat(), quote=True)
    aviso_humana_esc = html.escape(AVISO_DECISION_HUMANA, quote=True)
    badge_modo_esc = html.escape(badge_modo_texto, quote=True)
    modo_esc = html.escape(modo_demo, quote=True)

    payload = _construir_payload(
        resultados=resultados,
        metricas=metricas,
        titulo=titulo,
        modo_demo=modo_demo,
        errores_destacados=errores_destacados,
    )
    json_seguro = _escapar_json_para_script(payload)

    metricas_fallback = (
        "Métricas cargadas para comparación Asistente vs. Baseline."
        if metricas is not None
        else "Métricas no cargadas."
    )
    total_notas = len(resultados.pacientes)
    total_bloqueadas = sum(1 for p in resultados.pacientes if p.bloqueada)

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{titulo_esc}</title>
  <style>{_css_inline()}</style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="header-row">
        <div class="brand">
          <span class="study-pill">{estudio_esc}</span>
          <h1 class="app-title">{titulo_esc}</h1>
        </div>
        <div class="header-meta">
          <span>Contrato v{version_esc}</span>
          <span>Ref.: {fecha_ref_esc}</span>
          <span>Notas: {total_notas} (bloqueadas: {total_bloqueadas})</span>
          <span>Modo: {modo_esc}</span>
        </div>
      </div>
      <div class="notice-bar">
        <div class="human-banner">{aviso_humana_esc}</div>
        <div class="mode-badge {badge_modo_clase}">{badge_modo_esc}</div>
      </div>
      <nav class="tabs" role="tablist" aria-label="Vistas del informe">
        <button id="tab-bandeja" class="tab-btn" type="button" role="tab" aria-selected="true" aria-controls="panel-bandeja" tabindex="0">Bandeja</button>
        <button id="tab-evidencia" class="tab-btn" type="button" role="tab" aria-selected="false" aria-controls="panel-evidencia" tabindex="-1">Evidencia</button>
        <button id="tab-metricas" class="tab-btn" type="button" role="tab" aria-selected="false" aria-controls="panel-metricas" tabindex="-1">Métricas</button>
      </nav>
    </div>
  </header>

  <main class="container">
    <section id="panel-bandeja" class="panel" role="tabpanel" aria-labelledby="tab-bandeja">
      <div id="bandeja-kpis" class="kpi-grid"></div>
      <div class="card">
        <div class="toolbar">
          <div id="bandeja-filtros" class="filter-group" aria-label="Filtrar por resultado"></div>
          <div class="search-box">
            <label for="bandeja-buscar" class="sr-only">Buscar por código de paciente o nota</label>
            <input id="bandeja-buscar" class="search-input" type="search" placeholder="Buscar PAC-### o nota_id…" autocomplete="off">
            <span id="bandeja-contador" class="mono" style="color:#627d98;"></span>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Paciente</th>
                <th>Nota</th>
                <th>Resultado</th>
                <th>CIE-10</th>
                <th class="num">Faltantes</th>
                <th>PII redactada</th>
                <th>Bloqueada</th>
              </tr>
            </thead>
            <tbody id="bandeja-tbody">
              <tr><td colspan="7" class="empty-state">Cargando bandeja ({total_notas} notas)…</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <section id="panel-evidencia" class="panel" role="tabpanel" aria-labelledby="tab-evidencia" hidden>
      <div id="evidencia-contenido">
        <div class="card empty-state">
          Seleccione una fila en <strong>Bandeja</strong> para inspeccionar su aviso, texto redactado con citas por offsets y tabla de criterios
          (exclusiones etiquetadas como <strong>presente (alerta)</strong> o <strong>no presente</strong>).
        </div>
      </div>
    </section>

    <section id="panel-metricas" class="panel" role="tabpanel" aria-labelledby="tab-metricas" hidden>
      <div id="metricas-contenido">
        <div class="card empty-state">{html.escape(metricas_fallback, quote=True)}</div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div><strong>{aviso_humana_esc}</strong></div>
    <div>{estudio_esc} · Generado: <span class="mono">{generado_esc}</span> · {badge_modo_esc}</div>
  </footer>

  <script type="application/json" id="datos-informe">{json_seguro}</script>
  <script>{_js_inline()}</script>
  <noscript>
    <div style="max-width:1220px;margin:16px auto;padding:12px 20px;background:#fff5db;border:1px solid #e9c46a;color:#824d00;">
      Este informe requiere JavaScript habilitado en el navegador para interactuar con Bandeja, Evidencia y Métricas.
      En exclusiones, <code>cumple</code> equivale a <strong>presente (alerta)</strong> y <code>no_cumple</code> a <strong>no presente</strong>.
      {html.escape(metricas_fallback, quote=True)}
    </div>
  </noscript>
</body>
</html>
"""
