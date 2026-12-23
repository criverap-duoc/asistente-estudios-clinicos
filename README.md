# Asistente de preselección clínica — Estudio ficticio EST-01

Asistente determinista y local de preselección de pacientes para el estudio clínico ficticio **EST-01** (Desafío Talento UC CHRISTUS, Problema 3).
Todos los datos del desafío son ficticios, pero el sistema se diseña y prueba bajo un principio de privacidad estricta. **La decisión clínica siempre corresponde a las personas y el sistema nunca contacta al paciente.**

---

## 1. Problema y supuestos

El sistema analiza notas clínicas en español para preseleccionar posibles participantes de **EST-01** según **3 criterios de inclusión** y **4 criterios de exclusión**, devolviendo una etiqueta por criterio, evidencia literal verificable, una recomendación (`candidato`, `no_candidato` o `revisar`) y un aviso breve para el equipo médico:

- **Inclusiones (`cumple` favorece elegibilidad):**
  - `INC-EDAD`: edad de 40 a 75 años.
  - `INC-DX`: diabetes mellitus tipo 2 (**DM2**, CIE-10 **`E11`**) diagnosticada hace 1 año o más.
  - `INC-HBA1C`: HbA1c entre 7,5 % y 10,0 %.
- **Exclusiones (semántica oficial: `cumple` significa que la exclusión ESTÁ presente):**
  - `EXC-EMBARAZO`: embarazo actual (`no_aplica` en hombres y mujeres `> 50` años; a los 50 años sí aplica).
  - `EXC-RENAL`: insuficiencia renal grave (`VFG < 30 mL/min`).
  - `EXC-INSULINA`: uso actual de insulina.
  - `EXC-OTRO-ESTUDIO`: participación en otro estudio clínico en los últimos 6 meses.

**Supuestos y estándares de referencia:**

- **Fecha de referencia del estudio:** `2026-12-16` (usada para los cálculos de 12 meses de evolución de DM2 y 6 meses de participación en otro estudio).
- **Codificación clínica:** CIE-10 **`E11`** para DM2 en el campo `diagnostico`.
- **Códigos de referencia de Norma Técnica N°231 (MINSAL/DEIS):** `tipo_identificador = 7` (Número de Historia Clínica en las 60 notas) y `sexo_biologico_codigo = 1` (Hombre) / `2` (Mujer), leídos con `utf-8-sig` y `;` desde las tablas de referencia.
- **No contacto y decisión humana:** el sistema prioriza y resume evidencia; no descarta definitivamente ni envía comunicaciones a pacientes.

---

## 2. Arquitectura

El núcleo está compuesto por módulos deterministas en Python 3.12+ (biblioteca estándar + `pydantic>=2.0`, sin red ni servicios pagados). Ningún texto sale ni se procesa hacia un modelo sin pasar antes por la capa de privacidad fail-closed:

```text
NotaClinica (texto: SecretStr)
        │
        ▼
privacidad/redactor.py ──► privacidad/verificador_pii.py ──► [residuo] ──► BLOQUEADA (RESIDUO_PII)
        │ (limpia)
        ▼
extraccion/ (7 extractores + negacion.py) ──► evidencia.py (verificación literal sin normalizar)
        │
        ▼
decision.py (función pura R4/R5) ──► contrato.py (Pydantic estricto)
        │
        ├──► aviso.py (≤ 60 palabras, solo PAC-###) ──► cli.py (guardia tiene_residuo_pii) ──► outputs/
        └──► registro.py (auditoría JSONL)
```

- **`privacidad/`** (`redactor.py`, `verificador_pii.py`): redacción estructural seguida de verificación independiente antes de procesar o enviar texto a un LLM. Ante residuo o error del verificador, falla cerrado (`RESIDUO_PII` / `VERIFICADOR_NO_DISPONIBLE`).
- **`evidencia.py`**: verificación carácter a carácter (`texto[inicio:fin] == cita`) sin normalizar Unicode ni recortar acentos. Si una cita no verifica, se descarta y el criterio pasa a `sin_info`.
- **`contrato.py`** e **`io.py`**: esquemas Pydantic con `extra="forbid"` y `validate_assignment=True` en `contrato.py`; `SecretStr` y `hide_input_in_errors=True` en `io.py` para evitar fugas del texto original en errores de validación.
- **`decision.py`**: función pura que aplica las reglas de decisión (`no_candidato` prevalece sobre `revisar` cuando existe evidencia explícita de incumplimiento/exclusión; ante la duda sin evidencia contraria, `revisar`).
- **`aviso.py`**: genera un aviso de máximo 60 palabras usando únicamente el código `PAC-###`. Re-verifica el texto generado antes de emitirlo.
- **`registro.py`**: persistencia local en JSONL de acciones del médico (`visto`, `acepto_evaluar`, `descarto`) restringiendo `paciente` a `^PAC-\d{3}$`.
- **`llm/`** (`cliente.py`, `simulado.py`): interfaz abstracta + `ClienteSimulado` envuelto por `ClienteLLMGuardado` (que bloquea con `FugaPII` sin encadenar causa). **Capa LLM real: no implementada ni evaluada.**

Árbol del repositorio (excluyendo `data/raw/`, `.venv/`, cachés y `egg-info`):

```text
.
├── .env.example
├── .gitignore
├── AGENTS.md
├── pyproject.toml
├── uv.lock
├── README.md
├── data/
│   └── synthetic/
│       ├── casos_criterios.json
│       └── notas_adversarias.json
├── docs/
│   ├── DECISIONES.md
│   ├── DEFENSA.md
│   ├── USO_DE_IA.md
│   └── perfil_datos.md
├── informe/
│   └── index.html              (demo 100 % sintética)
├── outputs/
│   ├── avisos.json
│   ├── errores.md
│   ├── informe.html            (en .gitignore)
│   ├── metricas.json
│   ├── redactado.json          (en .gitignore)
│   ├── resultados.json         (en .gitignore)
│   └── revision_adversaria.md
├── src/
│   └── asistente/
│       ├── __init__.py
│       ├── __main__.py
│       ├── aviso.py
│       ├── baseline.py
│       ├── cli.py
│       ├── config.py
│       ├── contrato.py
│       ├── decision.py
│       ├── evidencia.py
│       ├── informe.py
│       ├── io.py
│       ├── pipeline.py
│       ├── registro.py
│       ├── evaluacion/         (errores.py, metricas.py)
│       ├── extraccion/         (dx.py, edad.py, embarazo.py, hba1c.py, insulina.py, negacion.py, otro_estudio.py, renal.py)
│       ├── llm/                (cliente.py, simulado.py)
│       └── privacidad/         (redactor.py, verificador_pii.py)
└── tests/
    ├── test_adversarial.py
    ├── test_contrato.py
    ├── test_decision_aviso.py
    ├── test_evaluacion.py
    ├── test_extraccion_criterios.py
    ├── test_extraccion_negacion.py
    ├── test_informe.py
    └── test_privacidad.py
```

---

## 3. Decisiones técnicas clave

- **Reglas primero + verificación literal en código:** para un estudio con criterios numéricos y temporales bien acotados, los extractores deterministas garantizan trazabilidad exacta, costo cero, baja latencia y ausencia de alucinaciones antes de considerar un LLM externo.
- **Convenciones deducidas desde `docs/DECISIONES.md`:**
  - **Silencio = `sin_info`:** no mencionar una exclusión aplicable nunca se interpreta como `no_cumple`; lleva la nota a `revisar` (respaldado por `NOTA-015`, `NOTA-017`, `NOTA-019`, `NOTA-045`).
  - **Frontera de `embarazo`:** `no_aplica` en hombres (`sexo_biologico_codigo = 1`) y mujeres `> 50` años. **A los 50 años sí aplica** (confirmado por `NOTA-028`, mujer de 50 años etiquetada `no_cumple` en `etiquetas.csv`).
  - **RUT sin validación de dígito verificador:** `LEEME.txt` indica que los RUT ficticios pueden traer DV inválido, por lo que la redacción/detección es estructural y no exige módulo 11.
  - **Vocabulario interno vs. texto al médico:** el JSON interno mantiene `candidato` y `sin_info` (alineado 1:1 con `etiquetas.csv` y `ejemplos_aceptacion.json`), mientras que los textos de aviso usan las expresiones legibles «posible candidato» y «sin información».

---

## 4. Privacidad y resguardos

- **Marcadores de redacción:** `[RUT]`, `[TELEFONO]`, `[CORREO]` y `[NOMBRE]`.
- **Fallo cerrado en doble capa:** `verificador_pii.py` inspecciona de forma independiente el texto redactado y bloquea la nota si detecta residuos (`RESIDUO_PII`), anulando `texto_redactado`, `criterios`, `diagnostico`, `aviso` y `pii` en la salida. `ClienteLLMGuardado` aplica la misma guardia antes de entregar cualquier payload y falla cerrado ante excepciones del verificador (`VERIFICADOR_NO_DISPONIBLE`).
- **Guardia final en CLI:** tanto `evaluar` como `avisos` ejecutan `tiene_residuo_pii` sobre la salida serializada antes de escribir en `outputs/` (y `avisos` sanitiza `medico_id` fuera de `^MED-\d{2}$`, corrección H-10).
- **Verificación sobre el corpus del desafío:** **0 fugas** detectadas contra `data/raw/pii_verdad.json` en `outputs/` y en el repositorio; **0/60 notas bloqueadas** en `notas_clinicas.csv` (las 10 notas con datos personales ficticios fueron redactadas sin residuo).
- **Límites honestos de las expresiones regulares:** las regex no cubren el 100 % de la PII posible en texto libre real. Quedan fuera o requieren bloqueo manual: nombres desconocidos sin título ni etiqueta, teléfonos fijos de 8 dígitos sin prefijo ni etiqueta, y RUT con espacios entre dígitos (`ADV-17`..`ADV-20`). En el lado de falsos positivos, el verificador puede marcar `Santiago` (ciudad homógrafa con nombre de pila), fechas `DD-MM-AAAA`/`DD.MM.AAAA` y la palabra `run` (`H-09`).
- **Marco normativo:** este proyecto aplica buenas prácticas técnicas de minimización y privacidad por diseño sobre datos 100 % ficticios, sin citar disposiciones legales específicas.

---

## 5. Métrica elegida y justificación

- **Métrica primaria:** **recall de `candidato`** (con intervalo de confianza de Wilson al 95 %) junto con **`falsos_negativos_criticos == 0` (CA1)**, definido como ningún `candidato` real etiquetado como `no_candidato`. En preselección clínica el costo de error es asimétrico: perder a un posible participante tiene un costo mucho mayor que derivar una nota extra a revisión humana.
- **Métricas secundarias:** matriz de confusión 3×3, precisión de `candidato`, tasa de `revisar`, exactitud por criterio (7 criterios), tasa de citas literales verificadas (CA2), fugas de PII (CA3), latencia mediana (ms) y costo estimado por nota (USD).

---

## 6. Resultados (Asistente vs. Baseline)

Evaluación sobre las **30 notas etiquetadas** (`outputs/metricas.json`, generado el `2026-12-22T20:11:28-03:00`). Particiones deterministas mediante `sha256_orden_determinista`: `desarrollo` (`n = 15`) y `contraste` (`n = 15`).

| Sistema | Partición | N | Recall `candidato` (IC 95 % Wilson) | Precisión `candidato` | Tasa `revisar` | FN críticos (CA1) | Exactitud resultado | Citas literales | Latencia med. (ms) |
| --- | --- | ---: | --- | --- | --- | ---: | --- | --- | ---: |
| Asistente | `total` | 30 | `10/10` (`1.0`, `[0.7225, 1.0]`) | `10/10` (`1.0`) | `6/30` (`0.2`) | 0 | `30/30` (`1.0`) | `212/212` (`1.0`) | `3.1884` |
| Asistente | `desarrollo` | 15 | `6/6` (`1.0`, `[0.6097, 1.0]`) | `6/6` (`1.0`) | `2/15` (`0.1333`) | 0 | `15/15` (`1.0`) | `108/108` (`1.0`) | `3.2653` |
| Asistente | `contraste` | 15 | `4/4` (`1.0`, `[0.5101, 1.0]`) | `4/4` (`1.0`) | `4/15` (`0.2667`) | 0 | `15/15` (`1.0`) | `104/104` (`1.0`) | `3.1114` |
| Baseline | `total` | 30 | `0/10` (`0.0`, `[0.0, 0.2775]`) | N/A (`0/0`) | `0/30` (`0.0`) | 10 | `14/30` (`0.4667`) | `154/154` (`1.0`) | `0.1554` |
| Baseline | `desarrollo` | 15 | `0/6` (`0.0`, `[0.0, 0.3903]`) | N/A (`0/0`) | `0/15` (`0.0`) | 6 | `7/15` (`0.4667`) | `79/79` (`1.0`) | `0.1561` |
| Baseline | `contraste` | 15 | `0/4` (`0.0`, `[0.0, 0.4899]`) | N/A (`0/0`) | `0/15` (`0.0`) | 4 | `7/15` (`0.4667`) | `75/75` (`1.0`) | `0.1515` |

> **Capa LLM real:** **no evaluado** (no implementada en esta entrega).

### Matriz de confusión 3×3 del asistente (`total`, n = 30)

| Real \ Predicho | `candidato` | `no_candidato` | `revisar` |
| --- | ---: | ---: | ---: |
| **`candidato`** | 10 | 0 | 0 |
| **`no_candidato`** | 0 | 14 | 0 |
| **`revisar`** | 0 | 0 | 6 |

### Exactitud por criterio (`total`, n = 30)

| Criterio | Columna | Asistente | Baseline |
| --- | --- | --- | --- |
| `INC-EDAD` | `edad` | `30/30` (`1.0`) | `30/30` (`1.0`) |
| `INC-DX` | `diagnostico` | `30/30` (`1.0`) | `26/30` (`0.8667`) |
| `INC-HBA1C` | `hba1c` | `30/30` (`1.0`) | `30/30` (`1.0`) |
| `EXC-EMBARAZO` | `embarazo` | `30/30` (`1.0`) | `1/30` (`0.0333`) |
| `EXC-RENAL` | `renal` | `30/30` (`1.0`) | `27/30` (`0.9`) |
| `EXC-INSULINA` | `insulina` | `30/30` (`1.0`) | `2/30` (`0.0667`) |
| `EXC-OTRO-ESTUDIO` | `otro_estudio` | `30/30` (`1.0`) | `2/30` (`0.0667`) |

### Desglose de citas literales (sin mezclar denominadores)

- **Sobre las 30 notas etiquetadas (`outputs/metricas.json`):** **`212/212`** citas literales verificadas (`183` de `criterios` + `29` de `diagnostico` `E11`).
- **Sobre las 60 notas procesadas (`outputs/resultados.json`):** **`425/425`** citas literales verificadas (`367` de `criterios` + `58` de `diagnostico` `E11`). Las `58` citas de `diagnostico` coinciden exactamente con la cita ya registrada en `INC-DX`; por eso el conteo de solo `criterios` es `367` y la suma total de campos con cita es `425`.
- **Distribución sobre las 60 notas:** `20` `candidato`, `28` `no_candidato`, `12` `revisar`, `0` bloqueadas. Se emitieron **`32` avisos** (`20` `candidato` + `12` `revisar`) en `outputs/avisos.json`.

### Cumplimiento de `CA1`–`CA7`

| Criterio | Estado | Evidencia verificada |
| --- | --- | --- |
| **CA1** — Ningún `candidato` real queda como `no_candidato` | Cumplido | `falsos_negativos_criticos = 0` (`10/10` `candidato` correctos) |
| **CA2** — Cada cita aparece literalmente en la nota | Cumplido | `212/212` en las 30 etiquetadas y `425/425` en las 60 notas (`367` criterios + `58` diagnóstico) |
| **CA3** — 0 fugas de PII en las salidas | Cumplido | `fugas_pii = 0`, `0/60` bloqueadas, barrido en memoria sobre `pii_verdad.json`: `0` fugas |
| **CA4** — `NOTA-025` (`PAC-325`): `hba1c = sin_info`, `revisar` | Cumplido | `INC-HBA1C = sin_info`, `resultado = revisar`, aviso generado (`27` palabras) |
| **CA5** — `NOTA-028` (`PAC-328`): `insulina = cumple`, `no_candidato` | Cumplido | `EXC-INSULINA = cumple`, `EXC-EMBARAZO = no_cumple`, `resultado = no_candidato` (sin aviso) |
| **CA6** — Aviso ≤ 60 palabras y solo código `PAC-###` | Cumplido | `32` avisos; rango **`24`–`27` palabras** (`0 > 60`); todos con `^PAC-\d{3}$` |
| **CA7** — Métrica del asistente, baseline y 3 errores explicados | Cumplido | Sección 6 y Sección 7 de este `README.md` + `outputs/errores.md` |

---

## 7. Errores explicados (CA7)

### (a) 3 errores del baseline en las 30 notas etiquetadas

En las 30 notas de `etiquetas.csv`, **el asistente tuvo `0` discrepancias**; el baseline de palabras clave registró **`108` discrepancias** (detalle completo en `outputs/errores.md`). Tres ejemplos representativos:

1. **`NOTA-003` (`contraste`) — negación ignorada en `EXC-INSULINA`:** el texto niega el uso de insulina, pero el baseline dispara `cumple` al encontrar la palabra `insulina` (`negacion_no_manejada`), y también falla en `EXC-OTRO-ESTUDIO` y `EXC-EMBARAZO`, arrastrando un `candidato` real a `no_candidato`.
2. **`NOTA-035` (`desarrollo`) — ventana temporal ignorada en `EXC-OTRO-ESTUDIO`:** el baseline detecta la palabra `estudio` en una participación finalizada hace ~23 meses (`enero de 2025` vs. `2026-12-16`) y la marca como `cumple` (`limite_temporal_ignorado`), convirtiendo un `candidato` en `no_candidato`.
3. **`NOTA-047` (`contraste`) — umbral numérico no evaluado en `EXC-RENAL`:** con `VFG` de `28 mL/min` (`< 30`), el baseline no compara el número y devuelve `no_cumple` (`umbral_numerico_no_evaluado`).

### (b) Fallos reales del asistente en revisión adversarial sintética (`B6` / `B6b`)

Para no quedarse solo con el `30/30` en las plantillas del corpus, en `B6` se auditaron notas sintéticas difíciles (`data/synthetic/notas_adversarias.json`, detalle en `outputs/revision_adversaria.md`). Los fallos reales más instructivos encontrados en el propio asistente fueron:

1. **`ADV-16` (`H-01`, corregido en `B6b`) — fuga PII compartida por minúsculas:** en `"Control de Sr. juan perez..."`, tanto `redactor.py` como `verificador_pii.py` exigían mayúscula inicial, dejando pasar `'juan perez'` incluso a través de `ClienteLLMGuardado`. Corregido en `B6b` (ahora se redacta a `[NOMBRE]`).
2. **`ADV-07` (`H-03`, corregido en `B6b`) — truncamiento numérico silencioso con cita literal válida:** en `"HbA1c 8 . 4 %"`, el regex no toleraba espacios en el decimal y devolvía `valor=8.0` con `confianza="alta"` y cita literal verificada. Corregido en `B6b` para descartar valores con decimal separado por espacios como `sin_info` (`valor=None`).
3. **`ADV-02` (`H-04`, corregido en `B6b`) y `ADV-21` (aún vigente) — adversativa clínica tras negación:** en `ADV-02` (`"Niega embarazo, pero refiere retraso menstrual..."`), el corte de cláusula en `pero` devolvía `EXC-EMBARAZO = no_cumple` (`candidato`). Se corrigió para `ADV-02` añadiendo alarmas tras adversativa (ahora da `revisar`). Sin embargo, **`ADV-21` sigue vigente**: en `"Niega embarazo, pero hace dos meses que no menstrúa."`, la señal implícita no está en la lista de alarmas y el asistente aún responde `candidato` (`EXC-EMBARAZO = no_cumple`, `confianza="alta"`). Ver [`docs/DEFENSA.md`](docs/DEFENSA.md).

**Ajustes adicionales en `negacion.py` y `hba1c.py` (`B6b`):**

- **`N-1`**: se incorporó `ni` como disparador de negación pre-término (`"No refiere síntomas, ni uso de insulina."` → `no_cumple`).
- **`N-2`**: se ampliaron plurales de contexto histórico (`previos`, `anteriores`, `pasados`) para degradar menciones pasadas a `sin_info` / evitar confundirlas con valores actuales.
- **`N-4`**: se soportó el separador con dos puntos en HbA1c (`"HbA1c: 8,4 %"` → `8.4`).

---

## 8. Costo y latencia

- **Costo por nota:** **`USD 0.0`** en asistente y baseline (`costo_usd_por_nota = 0.0` en `total`, `desarrollo` y `contraste` en `outputs/metricas.json`), al ejecutarse 100 % en local sin APIs pagadas.
- **Latencia mediana por nota:**
  - Asistente: **`3.1884 ms`** (`total`), `3.2653 ms` (`desarrollo`), `3.1114 ms` (`contraste`).
  - Baseline: **`0.1554 ms`** (`total`), `0.1561 ms` (`desarrollo`), `0.1515 ms` (`contraste`).

---

## 9. Límites honestos

- **Muestra pequeña:** `n = 30` notas etiquetadas (`10` `candidato`). Aunque el recall observado es `10/10`, el límite inferior del IC 95 % de Wilson es **`0.7225`** en `total` y **`0.5101`** en `contraste` (`4/4`).
- **Notas sintéticas con plantillas consistentes:** las 60 notas de `data/raw/` siguen redacciones muy uniformes.
- **Riesgo de sobreajuste:** las reglas se diseñaron tras perfilar el corpus (`docs/DECISIONES.md`), por lo que el `30/30` no debe extrapolarse a notas reales.
- **No probado en notas clínicas reales:** no se evaluó en fichas reales de hospitales ni se conectó un LLM real.
- **Casos adversariales abiertos (`xfail`):**
  - `ADV-21` (**defecto vigente**): `"Niega embarazo, pero hace dos meses que no menstrúa."` responde `candidato`.
  - `ADV-10` (`H-11`, conservador): `"suspendió insulina hace 2 años"` → `sin_info` / `revisar` en vez de `no_cumple`.
  - `ADV-11` (`H-08`): `"participó en protocolo en junio de 2026"` sin verbo de término → `sin_info` / `revisar`.
  - `ADV-12` (`H-11`, conservador): frontera exacta de 12 meses sin día (`diciembre de 2025` vs. `2026-12-16`) → `sin_info` / `revisar`.
- **Límites de privacidad por regex:** ver Sección 4 (`ADV-17`..`ADV-20`, `Santiago`, `DD-MM-AAAA`/`DD.MM.AAAA`, `run`).

---

## 10. Cómo reproducir

Requisitos: Python `>= 3.12` y [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
uv run pytest -q -rs
uv run python -m asistente redactar
uv run python -m asistente avisos
uv run python -m asistente evaluar
uv run python -m asistente informe --sintetico --salida informe/index.html
uv run python -m asistente informe --resultados outputs/resultados.json --metricas outputs/metricas.json --salida outputs/informe.html
```

El subcomando `informe` genera un único archivo HTML estático autocontenido (sin CDNs ni paso de compilación):

- Con `--sintetico` ignora `--resultados`, procesa las 21 notas de `data/synthetic/notas_adversarias.json` (`PAC-801`..`PAC-821`) y escribe `informe/index.html` (apto para versionar / GitHub Pages).
- En modo local genera `outputs/informe.html` desde `outputs/resultados.json` y `outputs/metricas.json`. Tanto `outputs/resultados.json` como `outputs/informe.html` están en `.gitignore` y se regeneran localmente con `data/raw/`.

Ejemplo de registro de acción del médico en JSONL:

```bash
uv run python -m asistente accion --nota-id NOTA-003 --paciente PAC-303 --medico-id MED-01 --accion visto --registro outputs/acciones.jsonl
uv run python -m asistente accion --listar --registro outputs/acciones.jsonl
```

**Si clonas el repositorio sin `data/raw/`:** `data/raw/` está en `.gitignore`. Las pruebas unitarias, de contrato, de negación y adversariales sintéticas se ejecutan normalmente; las pruebas de integración que dependen de `data/raw/` (`test_privacidad.py`, `test_extraccion_criterios.py`, `test_decision_aviso.py` y `test_evaluacion.py`) se omiten limpiamente con `skipif`. Los subcomandos `redactar`, `avisos` y `evaluar` requieren que `data/raw/` esté presente (o pasar rutas mediante `--entrada` / `--etiquetas`).

---

## 11. Cómo se probó

Ejecución real de la suite tras añadir el generador de informe HTML y `tests/test_informe.py`:

```text
uv run pytest -q -rs
339 passed, 6 xfailed in 2.33s
```

Verificación previa ejecutada en clon limpio sin `data/raw/`:

```text
325 passed, 8 skipped, 6 xfailed in 2.43s
```

(`325 + 8 = 333` pruebas antes de incorporar las 6 pruebas sintéticas de `tests/test_informe.py`.)

Los **6 `xfail(strict=True)`** corresponden a límites conocidos y explícitos en `tests/test_adversarial.py`:

1. `ADV-10` (`H-11`): uso histórico de insulina retorna `sin_info` conservador.
2. `ADV-11` (`H-08`): `"participó en protocolo en junio de 2026"` sin verbo de término retorna `sin_info`.
3. `ADV-12` (`H-11`): frontera exacta de 12 meses (`diciembre de 2025`) sin día retorna `sin_info`.
4. `ADV-21` (límite `H-04`): `"hace dos meses que no menstrúa"` no está en la lista de alarmas tras adversativa.
5. `fp_ciudad_santiago` (`H-09`): `Santiago` no está en `_LISTA_BLANCA`.
6. `fp_fecha_dd_mm_aaaa` (`H-09`): `DD-MM-AAAA` activa `DIGITOS_LARGOS`.

---

## 12. Uso de IA

El desarrollo se apoyó en herramientas de IA con trazabilidad por bloque (`B0`–`B8`), incluyendo auditoría adversarial cruzada (`B6`) y parches posteriores (`B6b`). El detalle factual de qué se delegó y qué comandos se ejecutaron está en [`docs/USO_DE_IA.md`](docs/USO_DE_IA.md).

> [COMPLETAR POR EL AUTOR antes de enviar: redactar con tus palabras qué delegaste, qué revisaste, qué errores de la IA detectaste/corregiste y cómo validaste los resultados.]
