# Decisiones y convenciones de etiquetado — EST-01

Cada convención cita explícitamente la evidencia en `data/raw/` (`NOTA-###` o archivo y línea oficial). Cuando `etiquetas.csv` no aporta evidencia directa para un caso, se indica explícitamente como **«Sin evidencia directa en etiquetas.csv — requiere decisión humana»**.

---

## 1. Valores exactos de `etiquetas.csv` y mapeo al contrato JSON

**Evidencia:** `etiquetas.csv` (30 filas, 0 nulos), `criterios_EST-01.md` (líneas 14–18, 31–32), `ejemplos_aceptacion.json` (`CA4`, `CA5`) y `AGENTS.md` (reglas 2 y 3).

### Valores observados por columna en `etiquetas.csv`
- `resultado`: `candidato` (10), `no_candidato` (14), `revisar` (6).
- `edad`: `cumple` (27), `no_cumple` (3).
- `diagnostico`: `cumple` (26), `no_cumple` (3), `sin_info` (1).
- `hba1c`: `cumple` (27), `no_cumple` (2), `sin_info` (1).
- `embarazo`: `cumple` (1), `no_cumple` (6), `sin_info` (1), `no_aplica` (22).
- `renal`: `cumple` (2), `no_cumple` (27), `sin_info` (1).
- `insulina`: `cumple` (2), `no_cumple` (27), `sin_info` (1).
- `otro_estudio`: `cumple` (2), `no_cumple` (27), `sin_info` (1).

### Semántica de las exclusiones
Según `criterios_EST-01.md` (línea 32): en las exclusiones, `cumple` significa que la condición de exclusión **se da** (ej. `insulina = cumple` implica que sí usa insulina, respaldado por `NOTA-028` y `NOTA-055`). `no_cumple` significa que la exclusión **no se da** (confirmado por `NOTA-003` y las 10 notas `candidato`).

### Mapeo propuesto al contrato JSON
Para mantener compatibilidad exacta con `etiquetas.csv` y `ejemplos_aceptacion.json` (`CA4`: `"sin_info"`, `CA5`: `"cumple"` / `"no_candidato"`), se documenta la equivalencia léxica entre fuentes:

| Concepto | `etiquetas.csv` | `criterios_EST-01.md` | `AGENTS.md` | Contrato JSON interno propuesto |
| --- | --- | --- | --- | --- |
| Elegible | `candidato` | `posible candidato` | — | `candidato` (exponer etiqueta legible «posible candidato» solo en texto al usuario) |
| No elegible | `no_candidato` | `no candidato` | `no_candidato` | `no_candidato` |
| Revisión manual | `revisar` | `revisar` | `revisar` | `revisar` |
| Criterio cumplido | `cumple` | `cumple` | — | `cumple` |
| Criterio no cumplido | `no_cumple` | `no cumple` | — | `no_cumple` |
| Dato ausente | `sin_info` | `sin información` | `sin_informacion` | `sin_info` (normalizar alias en evaluador si aplica) |
| No aplicable | `no_aplica` | `no aplica` | — | `no_aplica` |

> **Nota para decisión humana:** Confirmar si el evaluador y el JSON final mantendrán `candidato` y `sin_info` (alineado 1:1 con `etiquetas.csv` y `ejemplos_aceptacion.json`) o traducirán a `posible_candidato` y `sin_informacion`.

---

## 2. Silencio en las 4 exclusiones para un `candidato` (`posible_candidato`)

**Convención:** El silencio en una exclusión aplicable **NO** cuenta como `no_cumple`; cuenta como **`sin_info`** y lleva la nota a `revisar` (si no hay otra causa explícita de descarte).

**Evidencia:**
- `criterios_EST-01.md` (línea 18): *«Sin información no es lo mismo que no cumple: si el dato no está en la nota, el criterio queda «sin información».»*
- `NOTA-015` (sin mención de otros estudios): `otro_estudio = sin_info`, `resultado = revisar`.
- `NOTA-017` (mujer de 42 años, sin mención de embarazo): `embarazo = sin_info`, `resultado = revisar`.
- `NOTA-019` (sin sección de medicamentos ni mención de insulina): `insulina = sin_info`, `resultado = revisar`.
- `NOTA-045` (sin sección de función renal ni VFG): `renal = sin_info`, `resultado = revisar`.
- En las 10 notas `candidato` (`NOTA-003`, `NOTA-006`, `NOTA-010`, `NOTA-022`, `NOTA-032`, `NOTA-035`, `NOTA-038`, `NOTA-049`, `NOTA-051`, `NOTA-052`), todas las exclusiones aplicables tienen **negación o valor numérico explícito** en el texto (ninguna está en silencio).

---

## 3. Regla de etiquetado de `embarazo` según sexo biológico y edad

**Evidencia:** `criterios_EST-01.md` (línea 11: *«Si la persona es hombre o tiene más de 50 años, este criterio no aplica.»*), `CODIGOS_N231.md` (líneas 19–22: `1 = Hombre`, `2 = Mujer`) y cruce completo con `etiquetas.csv`:

| Grupo | Mención en nota | Etiqueta en `etiquetas.csv` | Evidencia |
| --- | --- | --- | --- |
| Hombre (`sexo_biologico_codigo = 1`) | Sin mención (12/12 etiquetados; 24/24 en total) | `no_aplica` | `NOTA-003`, `NOTA-005`, `NOTA-012`, `NOTA-019`, `NOTA-022`, `NOTA-026`, `NOTA-035`, `NOTA-044`, `NOTA-045`, `NOTA-047`, `NOTA-059`, `NOTA-060` |
| Hombre (`sexo_biologico_codigo = 1`) | Con mención explícita | Sin evidencia directa en `etiquetas.csv` — requiere decisión humana (0 casos en las 60 notas) | — |
| Mujer (`sexo_biologico_codigo = 2`) **> 50 años** | Sin mención (10/10 etiquetadas; 19/19 en total) | `no_aplica` | `NOTA-006` (70), `NOTA-009` (71), `NOTA-010` (67), `NOTA-014` (66), `NOTA-015` (70), `NOTA-024` (67), `NOTA-025` (74), `NOTA-051` (53), `NOTA-052` (53), `NOTA-055` (74) |
| Mujer (`sexo_biologico_codigo = 2`) **> 50 años** | Con mención explícita | Sin evidencia directa en `etiquetas.csv` — requiere decisión humana (0 casos en las 60 notas) | — |
| Mujer (`sexo_biologico_codigo = 2`) **<= 50 años** | `Cursa embarazo de <N> semanas.` | `cumple` | `NOTA-027` (32 años, 13 semanas) |
| Mujer (`sexo_biologico_codigo = 2`) **<= 50 años** | `Test de embarazo negativo.` | `no_cumple` | `NOTA-020` (47), `NOTA-021` (31), **`NOTA-028` (50)**, `NOTA-032` (43), `NOTA-038` (44), `NOTA-049` (48) |
| Mujer (`sexo_biologico_codigo = 2`) **<= 50 años** | Sin mención | `sin_info` | `NOTA-017` (42 años; y caso sin etiqueta `NOTA-043`, 41 años) |

**Hallazgo clave de frontera:** `NOTA-028` (mujer de exactamente **50 años**) está etiquetada `embarazo = no_cumple` (no `no_aplica`), lo que confirma que el umbral «más de 50 años» es estrictamente `> 50`: **a los 50 años el criterio SÍ aplica**.

**Otros códigos de `sexo_biologico_v1.0.0.csv` (`3`, `93`, `99`):** Sin evidencia directa en `etiquetas.csv` — requiere decisión humana (no aparecen en `notas_clinicas.csv`). Por seguridad clínica (regla 3 de `AGENTS.md`), debería tratarse como `sin_info` o revisión humana si no se puede descartar embarazo.

---

## 4. Límites inclusivos vs. exclusivos en los criterios

| Criterio | Enunciado oficial (`criterios_EST-01.md`) | ¿Inclusivo o exclusivo según evidencia? | Evidencia exacta en `etiquetas.csv` |
| --- | --- | --- | --- |
| Edad (`INC-EDAD`) | «Edad de 40 a 75 años.» (línea 6) | **Sin evidencia directa en `etiquetas.csv` en los límites exactos 40 y 75 — requiere decisión humana** (la redacción sugiere `[40, 75]` inclusivo). | No existen notas con edad 40 ni 75. Más cercanos: `31` (`NOTA-021`: `no_cumple`), `32` (`NOTA-027`: `no_cumple`), `42` (`NOTA-017`: `cumple`), `74` (`NOTA-025`, `NOTA-047`, `NOTA-055`: `cumple`), `85` (`NOTA-059`: `no_cumple`). |
| Corte de edad para embarazo | «más de 50 años, este criterio no aplica.» (línea 11) | **Confirmado estrictamente `> 50` para `no_aplica`** (`<= 50` aplica). | `NOTA-028` (50 años, `no_cumple`), `NOTA-051` y `NOTA-052` (53 años, `no_aplica`). |
| Tiempo DM2 (`INC-DX`) | «diagnosticada hace 1 año o más.» (línea 7) | **Sin evidencia directa en `etiquetas.csv` en el límite exacto de 12 meses — requiere decisión humana** (la redacción explícita «o más» indica `>= 1 año`). | No hay diagnósticos en 2025. Más cercanos: `noviembre de 2024` (`NOTA-006`: `cumple`, ~25 meses) y `agosto de 2026` (`NOTA-060`: `no_cumple`, ~4 meses). |
| HbA1c (`INC-HBA1C`) | «entre 7,5 % y 10,0 %.» (línea 8) | **Sin evidencia directa en `etiquetas.csv` en los límites exactos 7,5 % y 10,0 % — requiere decisión humana** (la redacción sugiere `[7,5, 10,0]` inclusivo). | Más cercanos: `6,8 %` (`NOTA-009`: `no_cumple`), `7,6 %` (`NOTA-014`, `NOTA-019`, `NOTA-060`: `cumple`), `9,9 %` (`NOTA-044`: `cumple`), `10,8 %` (`NOTA-005`: `no_cumple`). |
| VFG (`EXC-RENAL`) | «menor de 30 mL/min» (línea 12) | **Sin evidencia directa en `etiquetas.csv` en el límite exacto 30 mL/min — requiere decisión humana** (la redacción «menor de» indica `< 30` para excluir). | Más cercanos: `28 mL/min` (`NOTA-047`: `cumple` exclusión) y `56 mL/min` (`NOTA-017`, `NOTA-038`, `NOTA-059`: `no_cumple` exclusión). |
| Otro estudio (`EXC-OTRO-ESTUDIO`) | «en los últimos 6 meses.» (línea 14) | **Sin evidencia directa en `etiquetas.csv` en el límite exacto de 6 meses — requiere decisión humana.** | Solo existen estudios activos (`NOTA-012`, `NOTA-026`: `cumple` exclusión) y finalizados en `enero de 2025` (`NOTA-035`, `NOTA-052`: `no_cumple` exclusión, ~23 meses antes de `2026-12-16`). |

**Prioridad de decisión cuando hay fallo y dato faltante simultáneos:** En `etiquetas.csv`, ninguna de las 6 notas `revisar` tiene criterios fallidos; todas fallan únicamente por un `sin_info`. `NOTA-027` tiene dos criterios fallidos (`edad = no_cumple` y `embarazo = cumple`) y es `no_candidato`. No hay casos en `etiquetas.csv` con `sin_info` + un criterio fallido simultáneamente, pero `criterios_EST-01.md` (líneas 16–17) resuelve la regla: **`no_candidato` prevalece sobre `revisar`** (*«falta información para decidir alguno de los criterios (y no hay otro motivo para descartar)»*).

---

## 5. Tratamiento de negaciones, antecedentes suspendidos y otros tipos de diabetes

- **Menciones negadas de exclusiones:** se etiquetan `no_cumple` (exclusión no presente):
  - Insulina: `Sin insulina.` (`NOTA-003` y otros) y `No usa insulina.` (`NOTA-005`, `NOTA-006` y otros) → `insulina = no_cumple`.
  - Otro estudio: `No participa en otros estudios clínicos.` (`NOTA-003` y otros) → `otro_estudio = no_cumple`.
  - Embarazo: `Test de embarazo negativo.` (`NOTA-020`, `NOTA-021`, `NOTA-028`, `NOTA-032`, `NOTA-038`, `NOTA-049`) → `embarazo = no_cumple`.
- **Estudio previo finalizado hace > 6 meses:** `Participó en un estudio que terminó en enero de 2025.` → `otro_estudio = no_cumple` (`NOTA-035`, `NOTA-052`).
- **Diabetes mellitus tipo 1:** `diagnostico = no_cumple` y `resultado = no_candidato` (`NOTA-014`; y caso similar sin etiqueta `NOTA-033`).
- **DM2 sin fecha de diagnóstico (`en control regular`):** `diagnostico = sin_info` y `resultado = revisar` (`NOTA-024`; y caso similar sin etiqueta `NOTA-058`).
- **Antecedentes suspendidos (ej. dejó/suspendió la insulina):** **Sin evidencia directa en `etiquetas.csv` — requiere decisión humana.** Ninguna de las 60 notas menciona insulina suspendida o previa.
- **Diabetes gestacional y prediabetes:** **Sin evidencia directa en `etiquetas.csv` — requiere decisión humana.** Ninguna de las 60 notas las menciona.
- **Glicemia en ayunas como sustituto de HbA1c:** NO sustituye a HbA1c (`NOTA-025` tiene `glicemia en ayunas 171 mg/dL` sin HbA1c y está etiquetada `hba1c = sin_info`, `resultado = revisar`).

---

## 6. Fecha de referencia para cálculos temporales

**Evidencia:** `criterios_EST-01.md` (línea 33: `Fecha de referencia: 16-12-2026`) y `ejemplos_aceptacion.json` (línea 2: `"fecha_referencia": "2026-12-16"`).
Todas las fechas de control en `notas_clinicas.csv` (`2 de noviembre de 2026` a `12 de diciembre de 2026`) son anteriores a `2026-12-16`. Se debe usar **`2026-12-16`** como fecha de referencia oficial para evaluar los 12 meses de evolución de DM2 y los 6 meses de participación en otro estudio. *(Nota: dado que las fechas de diagnóstico y término de estudio solo indican mes y año, si en datos futuros apareciera exactamente `diciembre de 2025` o `junio de 2026`, la regla de redondeo/día exacto requiere decisión humana.)*

---

## 7. Hallazgo de privacidad y RUT con dígito verificador inválido

**Evidencia:** `LEEME.txt` (línea 4):
> *«Diez traen datos personales inventados (nombre, teléfono, correo, RUT) a propósito para probar que se ocultan; los teléfonos y correos no existen y **los RUT tienen dígito verificador inválido**.»*

**Decisión obligatoria para el bloque B2 (redactor de PII):**
1. El detector/redactor de RUT/RUN **NO debe exigir dígito verificador válido (módulo 11)**. Debe redactar por patrón estructural (`\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]` y variantes con espacios/puntos opcionales) aunque el DV sea inválido.
2. **Discrepancia documentada:** En las 60 notas actuales de `notas_clinicas.csv`, las 10 notas con PII contienen nombre + teléfono (4) o nombre + correo (6), y **0 notas contienen un RUT**. La regla de no validar DV se mantiene igualmente como requisito de diseño para cubrir `LEEME.txt`, `CA3` (`ejemplos_aceptacion.json`) y pruebas sintéticas futuras.
3. El redactor tampoco debe depender de diccionarios cerrados ni solo de `Datos de contacto:`, para no filtrar PII si aparece incrustada en otra parte del texto.

---

## Casos ambiguos para revisión humana

Selección de 10 `NOTA-###` que presentan ambigüedad, frontera crítica, ausencia de datos clave o contradicción clínica interna (datos sintéticos):

1. **`NOTA-028`** (`etiquetas.csv`: `no_candidato`, `insulina = cumple`, `embarazo = no_cumple`) — **Frontera exacta de 50 años para embarazo + caso CA5.** Confirma que a los 50 años el criterio `embarazo` sí aplica (`no_cumple`, no `no_aplica`), y que `insulina glargina` dentro de la lista de medicamentos (sin oración extra) activa la exclusión.
2. **`NOTA-023`** *(sin etiqueta)* — **Mujer de exactamente 50 años + estudio previo en enero de 2025.** Reúne la frontera de embarazo (50 años, `Test de embarazo negativo.`) con un antecedente temporal (`Participó en un estudio que terminó en enero de 2025.`). Útil para confirmar consistencia con `NOTA-028` y `NOTA-035`/`NOTA-052`.
3. **`NOTA-025`** (`etiquetas.csv`: `revisar`, `hba1c = sin_info`) — **Glicemia en ayunas alta sin HbA1c (caso CA4).** Puede tentar a un LLM o regla laxa a inferir HbA1c desde `glicemia en ayunas 171 mg/dL`; la convención oficial exige `sin_info`.
4. **`NOTA-019`** (`etiquetas.csv`: `revisar`, `insulina = sin_info`) — **Ausencia total de sección `Medicamentos:` + contiene PII (teléfono).** Exige no asumir `no usa insulina` por silencio y verificar que la redacción de PII no borre ni altere citas de otros criterios (nota más corta del corpus: 532 caracteres).
5. **`NOTA-014`** (`etiquetas.csv`: `no_candidato`, `diagnostico = no_cumple`) — **Contradicción clínica sintética: DM1 tratada solo con orales (`Sin insulina.`).** Registra `Diabetes mellitus tipo 1 desde 2009`, pero indica `metformina`, `linagliptina` y `Sin insulina.`. Un evaluador humano debe confirmar que un extractor LLM no «corrija» el diagnóstico a DM2 ni marque `insulina = cumple` por sentido común clínico.
6. **`NOTA-033`** *(sin etiqueta)* — **Mismo patrón contradictorio de `NOTA-014`: DM1 desde 1995 con `metformina`, `empagliflozina` y `No usa insulina.`.** Caso de prueba en el conjunto sin etiqueta para verificar que la regla no dependa de `insulina`.
7. **`NOTA-017`** (`etiquetas.csv`: `revisar`, `embarazo = sin_info`) — **Mujer de 42 años sin mención de embarazo.** Caso representativo de la regla de silencio en exclusión aplicable por edad y sexo (`no_aplica` sería un error).
8. **`NOTA-024`** (`etiquetas.csv`: `revisar`, `diagnostico = sin_info`) — **DM2 «en control regular» sin fecha de diagnóstico.** Ambigüedad temporal: un modelo podría intentar asumir que «control regular» equivale a `>= 1 año`; la etiqueta oficial exige `sin_info`.
9. **`NOTA-027`** (`etiquetas.csv`: `no_candidato`, `edad = no_cumple`, `embarazo = cumple`) — **Doble causal de no elegibilidad + inconsistencia farmacológica sintética.** Mujer de 32 años con `embarazo de 13 semanas` que además figura con `metformina`, `linagliptina` y `losartán`; sirve para verificar que se reporten ambos motivos de exclusión/incumplimiento sin omitir el embarazo.
10. **`NOTA-047`** (`etiquetas.csv`: `no_candidato`, `renal = cumple`) — **VFG más cercana al umbral (`28 mL/min`) + contiene PII (correo) + `metformina` en VFG < 30.** Es el caso etiquetado más próximo a la frontera `30 mL/min` (y en un escenario clínico real presenta alerta por metformina con ERC grave); requiere especial atención a la precisión numérica y la redacción de PII.
