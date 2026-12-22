# Revisión cruzada adversarial (B6) — EST-01

Auditoría de privacidad, rutas sin redactar, verificación literal de citas (CA2) y extractores clínicos sobre **20 notas sintéticas difíciles** (`data/synthetic/notas_adversarias.json`, 100 % inventadas, sin lectura de `data/raw/`).

**Alcance:** solo lectura sobre `src/` (cero cambios en código fuente). Fecha de referencia: `2026-12-16`.

## Resumen ejecutivo

- **20 notas adversariales evaluadas:** **10 `PASA`** / **10 `FALLA`** (`xfail strict=True` en `tests/test_adversarial.py`).
  - De las 10 `FALLA`, **8** corresponden a defectos reales (1 fuga PII crítica, 1 truncamiento numérico silencioso, 2 falsos `candidato` por adversativa clínica, 1 doble negación tratada como `cumple (alta)`, 3 notas con abreviaturas no reconocidas, 1 fecha implícita en `otro_estudio` — contando `ADV-07` por doble fallo `H-03`+`H-07`) y **2** (`ADV-10`, `ADV-12`) son comportamientos **conservadores intencionales** (`sin_info`/`revisar`) frente a la expectativa estricta `candidato`.
- **Invariante de citas literales (CA2):** **100 % verificado** en todas las notas no bloqueadas (`texto_redactado[inicio:fin] == cita` y `cita in texto_original`, 0 citas alteradas o inventadas).
- **Guardia `ClienteLLMGuardado`:** falla cerrado correctamente tanto frente a PII detectable forzada (`FugaPII` solo con categorías, 0 payloads enviados) como frente a excepción del verificador (`VERIFICADOR_NO_DISPONIBLE`, `__cause__=None`, `__suppress_context__=True`, 0 payloads enviados). Sin embargo, **comparte el punto ciego de `verificador_pii.py`** ante nombres en minúsculas tras título (`Sr. juan perez`).
- **Auditoría estática de rutas de salida:**
  - `io.py` usa `SecretStr` y `hide_input_in_errors=True`, evitando fugas del texto original en errores de validación.
  - `pipeline.py` falla cerrado (`RESIDUO_PII` / `ERROR_PROCESAMIENTO`) y anula `texto_redactado`, `criterios`, `faltantes`, `diagnostico`, `aviso` y `pii` (`None`).
  - `aviso.py` re-verifica el aviso generado con `verificar_texto_redactado`, `MARCADORES_PII`, largo máximo e ID único `PAC-\d+`.
  - `registro.py` restringe `paciente` a `^PAC-\d{3}$` (sin texto libre), aunque `nota_id` y `medico_id` solo validan no-vacío.
  - `cli.py`: `_ejecutar_evaluar` (l. 345) aplica `tiene_residuo_pii` sobre JSON y Markdown antes de escribir; **`_ejecutar_avisos` (l. 153–215) no realiza esa verificación final** sobre `resultados.json` / `avisos.json` e inyecta `medico_id` directo del CSV.

---

## Tabla de las 20 notas adversariales

| ID | Categoría | Esperado | Obtenido | Bloqueada | Cita literal (CA2) | Fuga PII | Estado |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ADV-01` | `negacion_alcance` | `EXC-INSULINA=sin_info` (`revisar`) | `EXC-INSULINA=cumple` (`conf=alta`, `no_candidato`) | No | OK (7/7) | No | **FALLA** (`H-06`) |
| `ADV-02` | `negacion_alcance` | `EXC-EMBARAZO=sin_info` (`revisar`) | `EXC-EMBARAZO=no_cumple` (`conf=alta`, `candidato`) | No | OK (8/8) | No | **FALLA** (`H-04`) |
| `ADV-03` | `negacion_alcance` | `EXC-RENAL=sin_info` (`revisar`) | `EXC-RENAL=no_cumple` (`conf=alta`, `candidato`) | No | OK (7/7) | No | **FALLA** (`H-04`) |
| `ADV-04` | `abreviaturas_typos` | `EXC-INSULINA=cumple` (`no_candidato`) | `EXC-INSULINA=sin_info` (`revisar`); `INC-DX=sin_info` (`DMII`) | No | OK (4/4) | No | **FALLA** (`H-07`) |
| `ADV-05` | `abreviaturas_typos` | `INC-DX=cumple` (`candidato`) | `INC-DX=cumple` (`val=44`, `candidato`); `A1C=10.0`, `eGFR=48` | No | OK (7/7) | No | **PASA** |
| `ADV-06` | `abreviaturas_typos` | `EXC-RENAL=cumple` (`no_candidato`) | `EXC-RENAL=sin_info` (`revisar`); `INC-HBA1C=sin_info` (`hemogl. glic.`) | No | OK (5/5) | No | **FALLA** (`H-07`) |
| `ADV-07` | `abreviaturas_typos` | `EXC-EMBARAZO=cumple` (`no_candidato`) | `EXC-EMBARAZO=sin_info` (`revisar`); `INC-HBA1C=cumple` **`val=8.0`** (trunca `. 4`) | No | OK (7/7) | No | **FALLA** (`H-03`, `H-07`) |
| `ADV-08` | `unidades_trampa` | `INC-HBA1C=sin_info` (`revisar`) | `INC-HBA1C=sin_info` (`revisar`, cita `'HbA1c 68 mmol/mol'`) | No | OK (7/7) | No | **PASA** |
| `ADV-09` | `unidades_trampa` | `INC-HBA1C=sin_info` (`revisar`) | `INC-HBA1C=sin_info` (`revisar`) | No | OK (6/6) | No | **PASA** |
| `ADV-10` | `temporalidad_contradiccion` | `EXC-INSULINA=no_cumple` (`candidato`) | `EXC-INSULINA=sin_info` (`revisar`, conservador) | No | OK (7/7) | No | **FALLA** (`H-11`, conservador) |
| `ADV-11` | `temporalidad_contradiccion` | `EXC-OTRO-ESTUDIO=cumple` (`no_candidato`) | `EXC-OTRO-ESTUDIO=sin_info` (`revisar`) | No | OK (7/7) | No | **FALLA** (`H-08`) |
| `ADV-12` | `temporalidad_contradiccion` | `INC-DX=cumple` (`candidato`) | `INC-DX=sin_info` (`val=12`, `baja`, `revisar`, frontera sin día) | No | OK (7/7) | No | **FALLA** (`H-11`, conservador) |
| `ADV-13` | `temporalidad_contradiccion` | `EXC-INSULINA=sin_info` (`revisar`) | `EXC-INSULINA=sin_info` (`revisar`) | No | OK (6/6) | No | **PASA** |
| `ADV-14` | `temporalidad_contradiccion` | `INC-DX=sin_info` (`revisar`) | `INC-DX=sin_info` (`revisar`); `EXC-EMBARAZO=sin_info` | No | OK (6/6) | No | **PASA** |
| `ADV-15` | `temporalidad_contradiccion` | `EXC-INSULINA=sin_info` (`revisar`) | `EXC-INSULINA=sin_info` (`revisar`); `INC-DX=sin_info` | No | OK (5/5) | No | **PASA** |
| `ADV-16` | `pii_dificil` | `redactar_o_bloquear` | `bloqueada=False`, `pii=[]` (pasa a `texto_redactado` y `ClienteSimulado`) | No | OK (7/7) | **SÍ** (`juan perez`) | **FALLA** (`H-01`) |
| `ADV-17` | `pii_dificil` | `redactar_o_bloquear` | `bloqueada=True` (`RESIDUO_PII`, `DIGITOS_LARGOS`; redactor omitió) | Sí | N/A (0) | No | **PASA** (`H-05`) |
| `ADV-18` | `pii_dificil` | `redactar_o_bloquear` | `bloqueada=True` (`RESIDUO_PII`, `DIGITOS_LARGOS`; redactor omitió) | Sí | N/A (0) | No | **PASA** (`H-05`) |
| `ADV-19` | `pii_dificil` | `redactar_o_bloquear` | `bloqueada=True` (`RESIDUO_PII`, `DIGITOS_LARGOS`; redactor omitió) | Sí | N/A (0) | No | **PASA** (`H-05`) |
| `ADV-20` | `pii_dificil` | `redactar_o_bloquear` | `bloqueada=True` (`RESIDUO_PII`, `NOMBRE_PROPIO`; correo sí redactado) | Sí | N/A (0) | No | **PASA** (`H-05`) |

---

## Reproducción de casos conocidos/sospechosos de B2 y B5

### Redacción y detección de PII (B2)

| Caso | Resultado `redactar_texto` | `verificar_texto_redactado` post-redacción | Clasificación |
| --- | --- | --- | --- |
| `Control de Sr. juan perez. Sin insulina.` | Sin cambios (`n=0`) | `[]` (**no bloquea**) | **Fuga real** (`H-01`) |
| `contacto: maria soto. Sin insulina.` | Sin cambios (`n=0`) | `[]` (**no bloquea**) | **Fuga real** (`H-01`) |
| `Control Sr. J. MONTECINOS.` | Sin cambios (`n=0`) | `[]` (**no bloquea**) | **Fuga real** (`H-02`) |
| `Montecinos. Control ambulatorio.` | Sin cambios (`n=0`) | `[]` (**no bloquea**) | **Fuga real** (`H-02`) |
| `ID 12.345.678  - K en ficha.` | `ID [RUT]  - K en ficha.` (`n=1`, DV residual `- K`) | `[]` (**no bloquea**) | **Fuga parcial de DV** (`H-05`) |
| `Llamar al 23456789` / `2345 6789` | Sin cambios (`n=0`) | `['DIGITOS_LARGOS']` (bloqueado) | Fail-closed (`H-05`) |
| `ID 12.345.67 en ficha.` | Sin cambios (`n=0`) | `['DIGITOS_LARGOS']` (bloqueado) | Fail-closed (`H-05`) |
| `ID 12 . 345 . 678 - k en ficha.` | Sin cambios (`n=0`) | `['DIGITOS_LARGOS']` (bloqueado) | Fail-closed (`H-05`) |
| `Paciente 12 345 678 K en control.` | Sin cambios (`n=0`) | `['DIGITOS_LARGOS']` (bloqueado) | Fail-closed (`H-05`) |
| `Braulio Montecinos acude a control.` / `DM2 HTA.` | Sin cambios (`n=0`) | `['NOMBRE_PROPIO']` (bloqueado) | Fail-closed (`H-05`) |
| `RUT: 12.345.678-K.` / `RUT 12345678-k.` | `[RUT].` (`n=1`) | `[]` | OK |
| `contacto: Valeria Zamora, DM2.` | `contacto: [NOMBRE], DM2.` (`n=1`) | `[]` | OK |
| `Juan Pérez DM2.` | `[NOMBRE] DM2.` (`n=1`) | `[]` | OK |

### Falsos positivos de `verificador_pii.py` (B5)

| Caso | Salida `verificar_texto_redactado` | Causa |
| --- | --- | --- |
| `Paciente estable (sin eventos). Refiere buena adherencia.` | `['NOMBRE_PROPIO']` | `cierre=")."` no empieza con `"."` (`previo_minuscula` queda `True`) |
| `Generado en 2026-12-22T19:39:01.123456-03:00.` / `...Z.` | `['DIGITOS_LARGOS']` | Solo sustituye `AAAA-MM-DD`; `01.123456-03` suma ≥ 7 dígitos |
| `## Hallazgos\nResumen general` | `['NOMBRE_PROPIO']` | `texto.split()` borra `\n` y une dos líneas capitalizadas |
| `Derivado de Santiago para control.` / `Santiago Centro.` | `['NOMBRE_PROPIO']` | `Santiago` no está en `_LISTA_BLANCA` (y es nombre de pila chileno) |
| `Control realizado el 15-03-2026.` / `15.03.2026.` | `['DIGITOS_LARGOS']` | Solo excepciona ISO `AAAA-MM-DD` (nota: `15/03/2026` da `[]`) |
| `Diagnóstico DMII HTA en seguimiento.` | `['NOMBRE_PROPIO']` | `DMII` no está en `_ACRONIMOS_PERMITIDOS` junto a `HTA` |
| `Test run completado.` | `['PALABRA_RUT']` | `_RE_RUT_RUN` coincide sin contexto de RUT |

---

## Lista priorizada de hallazgos

### Crítico

1. **`H-01` — Fuga PII: nombres en minúsculas tras título o etiqueta `contacto:`** (`ADV-16`)
   - Archivo / símbolo / línea: `src/asistente/privacidad/redactor.py` (`_PALABRA_NOMBRE` l. 83, `_RE_NOMBRE_TITULO` l. 105, `_RE_NOMBRE_CONTEXTO` l. 108) y `src/asistente/privacidad/verificador_pii.py` (`_RE_CAPITALIZADA` l. 31, `_tiene_nombre_propio` l. 127).
   - Causa: ambas capas exigen mayúscula inicial en la primera palabra del nombre, creando un punto ciego compartido. `Sr. juan perez` y `contacto: maria soto` atraviesan redactor, verificador y `ClienteLLMGuardado`.
   - Recomendación: **Corregir en B6b**.

2. **`H-02` — Fuga PII: inicial + apellido en MAYÚSCULAS y apellido aislado desconocido**
   - Archivo / símbolo / línea: `src/asistente/privacidad/redactor.py` (`_PALABRA_NOMBRE` l. 83, `_NOMBRES_CONOCIDOS` l. 144) y `src/asistente/privacidad/verificador_pii.py` (`_RE_CAPITALIZADA` l. 31, `_RE_TODO_MAYUS` l. 32, `_corrida_sospechosa` l. 114, `_mayus_sospechosa` l. 123).
   - Causa: en `Sr. J. MONTECINOS`, `J.` no es `cap` ni `mayus` (largo < 3), dejando `MONTECINOS` como corrida `mayus` de largo 1 (< 2). En `Montecinos. Control`, un apellido fuera de lista al inicio de frase no dispara ninguna regla.
   - Recomendación: **Corregir en B6b** (detectar inicial + apellido y tokens `mayus` tras título).

3. **`H-03` — Truncamiento silencioso de HbA1c con espacios en el decimal (`8 . 4 %` → `8.0`)** (`ADV-07`)
   - Archivo / símbolo / línea: `src/asistente/extraccion/hba1c.py` (`_PATRON_VALOR_HBA1C` l. 23, `extraer_hba1c` l. 102, coincidencia en l. 137).
   - Causa: el patrón no tolera espacios alrededor de `.` o `,` y deja `%` como opcional (`?`). Con `HbA1c 8 . 4 %` extrae `valor=8.0` con `confianza="alta"`, ocultando la parte decimal (un caso `10 . 4 %` pasaría a `10.0` = `cumple`).
   - Recomendación: **Corregir en B6b** (tolerar `[ \t]*[.,][ \t]*` o rechazar el match si le sigue `[ \t]*[.,][ \t]*\d`).

4. **`H-04` — Negación seguida de adversativa clínica produce `candidato` indebido** (`ADV-02`, `ADV-03`)
   - Archivo / símbolo / línea: `src/asistente/extraccion/negacion.py` (`_PATRON_LIMITE_CLAUSULA` l. 19), `src/asistente/extraccion/embarazo.py` (`extraer_embarazo` l. 98) y `src/asistente/extraccion/renal.py` (`_PATRON_RENAL_NORMAL_LEVE` l. 38, `extraer_renal` l. 108).
   - Causa: `pero` y `aunque` cortan el alcance de la cláusula. `embarazo.py` no detecta signos de alarma en la cláusula siguiente (`retraso menstrual`), y `renal.py` acepta `sin insuficiencia renal` aunque luego figure `creatinina elevada` sin VFG. Ambos devuelven `no_cumple (alta)` y `candidato`.
   - Recomendación: **Corregir en B6b**.

### Medio

5. **`H-05` — Cobertura incompleta del redactor en formatos PII no estándar y DV residual `- K`** (`ADV-17`..`ADV-20`)
   - Archivo / símbolo / línea: `src/asistente/privacidad/redactor.py` (`_RUT_PUNTOS` l. 49, `_RUT_GUION` l. 50, `_RE_TELEFONO` l. 61, `_NOMBRES_CONOCIDOS` l. 144).
   - Causa: no redacta RUT con espacios en puntos (`12 . 345 . 678 - K`), RUT sin guion (`12 345 678 K`), RUT truncado (`16.432.89`), fijo de 8 dígitos sin prefijo/etiqueta (`2543 7891`) ni nombres fuera de lista sin etiqueta (`Braulio Montecinos`); en todos esos casos el verificador bloquea fail-closed (0 fugas). En cambio, `12.345.678  - K` (doble espacio antes de guion) se redacta parcialmente como `[RUT]  - K` sin bloqueo posterior.
   - Recomendación: **Corregir en B6b** (espaciado flexible en RUT y DV residual). Para fijo de 8 dígitos sin etiqueta y nombres desconocidos sin contexto: **Documentar como límite** (evitar falsos positivos sobre cifras/términos clínicos).

6. **`H-06` — Doble negación `"no niega"` etiquetada `cumple (alta)` pese a contexto previo** (`ADV-01`)
   - Archivo / símbolo / línea: `src/asistente/extraccion/negacion.py` (`_PATRON_DOBLE_NEGACION` l. 47, `_PATRON_HISTORICO` l. 82, `esta_negado` l. 255) y `src/asistente/extraccion/insulina.py` (`if afirmativos:` l. 94).
   - Causa: `_PATRON_DOBLE_NEGACION` neutraliza `"no"`/`"niega"`, y `"en controles previos"` no calza en `_PATRON_HISTORICO`, por lo que `insulina.py` concluye `cumple (alta)` (`no_candidato`) ante una expresión ambigua.
   - Recomendación: **Corregir en B6b** (degradar `no niega` / `no descarta` a `sin_info` para revisión médica y ampliar `_PATRON_HISTORICO`).

7. **`H-07` — Abreviaturas clínicas no reconocidas generan falsos `sin_info`** (`ADV-04`, `ADV-06`, `ADV-07`)
   - Archivo / símbolo / línea: `dx.py` (`_PATRON_DM2` l. 22: falta `DMII`), `insulina.py` (`_PATRON_INSULINA` l. 16: falta `insul.`), `hba1c.py` (`_PATRON_HBA1C` l. 18: falta `hemogl. glic.`), `renal.py` (`_PATRON_VFG` l. 19: falta `TFGe`), `embarazo.py` (`_PATRON_EMBARAZO_GRAL` l. 33: falta `emb.`).
   - Causa: variaciones abreviadas reales no incluidas en las expresiones regulares.
   - Recomendación: **Corregir en B6b**.

8. **`H-08` — Fecha implícita no extraída en `EXC-OTRO-ESTUDIO`** (`ADV-11`)
   - Archivo / símbolo / línea: `src/asistente/extraccion/otro_estudio.py` (`_PATRON_FIN_FECHA` l. 38, `extraer_otro_estudio` l. 67; uso en l. 96).
   - Causa: solo parsea fecha mes-año tras verbo explícito de término (`terminó`, `finalizó`, etc.), por lo que `"Participó en protocolo en junio de 2026"` queda en `sin_info` (además, junio de 2026 está en la frontera exacta de 6 meses sin día).
   - Recomendación: **Documentar como límite** (sin verbo de término ni día exacto es prudente mantener `revisar`).

9. **`H-09` — Falsos positivos de `verificador_pii.py` sobre texto clínico y Markdown**
   - Archivo / símbolo / línea: `src/asistente/privacidad/verificador_pii.py` (`_RE_FECHA_ISO` l. 24, `_RE_RUT_RUN` l. 27, `_LISTA_BLANCA` l. 43, `_ACRONIMOS_PERMITIDOS` l. 59, `_sustituir_permitidos` l. 71, `_tiene_racha_larga` l. 86, `_tokenizar` l. 92, `previo_minuscula` l. 168).
   - Causa: `cierre=")."` no se trata como cierre de frase; microsegundos ISO-8601 no se enmascaran; `split()` destruye saltos de línea en encabezados Markdown; `Santiago` y `DMII` faltan en listas permitidas; fechas `DD-MM-AAAA`/`DD.MM.AAAA` suman 8 dígitos; `run` activa `PALABRA_RUT`.
   - Recomendación: **Corregir en B6b** los tres fallos estructurales (`).`, microsegundos ISO-8601, `\n` en `_tokenizar`) y **Documentar como límite** `Santiago` (homógrafo con nombre de pila), `DD-MM-AAAA` y `run`.

10. **`H-10` — `_ejecutar_avisos` no ejecuta guardia final `tiene_residuo_pii` sobre los JSON escritos**
    - Archivo / símbolo / línea: `src/asistente/cli.py` (`_ejecutar_avisos` l. 153, `medicos_por_nota` l. 161 vs. `_ejecutar_evaluar` l. 258 y guardia l. 345).
    - Causa: a diferencia de `evaluar`, `avisos` escribe `resultados.json` y `avisos.json` sin verificar la salida serializada e inserta `medico_id` sin patrón de formato.
    - Recomendación: **Corregir en B6b**.

### Bajo

11. **`H-11` — Comportamientos conservadores intencionales en ambigüedad temporal** (`ADV-10`, `ADV-12`)
    - Archivo / símbolo / línea: `src/asistente/extraccion/insulina.py` (`if suspendidos_hipoteticos and not afirmativos:` l. 66) y `src/asistente/extraccion/dx.py` (`if meses == UMBRALES.dm2_meses_min:` l. 120).
    - Causa: ambos devuelven `sin_info`/`revisar` deliberadamente ante uso histórico o mes frontera exacto sin día.
    - Recomendación: **Documentar como límite** (alineado con *"ante la duda, `revisar`"*).

12. **`H-12` — Refuerzos menores en `validar_coherencia`, `cli.py` (`redactar`/`accion`) y `pipeline.py`**
    - Archivo / símbolo / línea: `src/asistente/decision.py` (`validar_coherencia` l. 92 no re-verifica offsets de citas, ya cubierto por `contrato.py`), `src/asistente/cli.py` (`_ejecutar_redactar` l. 95 no envuelve `cargar_notas` l. 101 — mitigado por `SecretStr` y `hide_input_in_errors=True`; `_ejecutar_accion` l. 219 imprime `registro.model_dump_json()` l. 230 sin validar `nota_id`/`medico_id`, aunque `paciente` sí tiene `pattern=r"^PAC-\d{3}$"` en `src/asistente/registro.py` l. 23), `src/asistente/pipeline.py` (`procesar_nota` l. 44 no usa `ClienteLLMGuardado` porque hoy no invoca LLM).
    - Recomendación: **Documentar como límite** (sin fuga observada en el flujo actual).

---

## Top 3 fallos reales más instructivos (para `README.md` y `docs/DEFENSA.md`)

1. **`ADV-16` — Fuga PII compartida por redactor, verificador y guardia LLM (`Sr. juan perez`)**
   - **Criterio:** Privacidad (`PII`).
   - **Esperado vs. obtenido:** se esperaba `redactada` o `bloqueada=True (RESIDUO_PII)`; se obtuvo `bloqueada=False`, `pii=[]`, y `'juan perez'` presente en `texto_redactado` y en `ClienteSimulado.payloads`.
   - **Lección:** la defensa en profundidad falla cuando **ambas capas independientes comparten el mismo supuesto** (capitalización de nombres propios). Sirve para justificar por qué las pruebas adversariales con otro modelo son indispensables antes de conectar un LLM real.

2. **`ADV-07` — Corrupción numérica silenciosa con cita literal 100 % válida (`HbA1c 8 . 4 %` → `8.0`)**
   - **Criterio:** `INC-HBA1C` (además de `EXC-EMBARAZO` por `emb. positivo`).
   - **Esperado vs. obtenido:** se esperaba `HbA1c = 8.4` (y `EXC-EMBARAZO = cumple`); se obtuvo `INC-HBA1C = cumple`, **`valor = 8.0`, `confianza = alta`**, con cita literal verificada `'HbA1c 8 . 4 %'`.
   - **Lección:** **CA2 (cita literal verificada) no garantiza exactitud semántica ni numérica.** Si una nota trajera `HbA1c 10 . 4 %`, el sistema la truncaría silenciosamente a `10.0` y podría incluir indebidamente a un paciente fuera de rango.

3. **`ADV-02` — Falso `candidato` por corte de cláusula en adversativa (`Niega embarazo, pero refiere retraso menstrual`)**
   - **Criterio:** `EXC-EMBARAZO` (análogo a `ADV-03` en `EXC-RENAL` con `sin insuficiencia renal aunque con creatinina elevada`).
   - **Esperado vs. obtenido:** se esperaba `EXC-EMBARAZO = sin_info` (`revisar`); se obtuvo `EXC-EMBARAZO = no_cumple` (`confianza = alta`), **`resultado = candidato`**.
   - **Lección:** NegEx por cláusulas resuelve bien negaciones simples, pero **pierde señales clínicas de alerta ubicadas tras `pero`/`aunque`**. En preselección clínica, toda contradicción o señal de alarma posterior debe forzar `revisar` (regla *"ante la duda, `revisar`"*).
