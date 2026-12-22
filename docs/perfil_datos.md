# Perfil de datos — Estudio ficticio EST-01

Perfil elaborado a partir de la inspección directa de los archivos en `data/raw/` (datos 100 % ficticios según `LEEME.txt`, línea 1). No se incluyen nombres, teléfonos, correos ni RUT reales del CSV: cualquier dato personal se describe mediante patrones enmascarados.

## 1. Estructura, codificación y calidad de los archivos

| Archivo | Tamaño (bytes) | Codificación / BOM | Fin de línea | Separador | Filas de datos | Columnas | Valores nulos / vacíos |
| --- | ---: | --- | --- | --- | ---: | --- | --- |
| `data/raw/notas_clinicas.csv` | 39 135 | UTF-8 (sin BOM) | CRLF | `,` | 60 | `nota_id`, `paciente_id`, `tipo_identificador`, `sexo_biologico_codigo`, `medico_id`, `texto` | 0 en todas las columnas |
| `data/raw/etiquetas.csv` | 2 542 | UTF-8 (sin BOM) | CRLF | `,` | 30 | `nota_id`, `resultado`, `edad`, `diagnostico`, `hba1c`, `embarazo`, `renal`, `insulina`, `otro_estudio` | 0 en todas las columnas |
| `data/raw/codigos_n231/sexo_biologico_v1.0.0.csv` | 85 | UTF-8 **con BOM** | CRLF | `;` | 5 | `Código`, `Valor` | 0 en todas las columnas |
| `data/raw/codigos_n231/tipo_identificador_v1.0.0.csv` | 266 | UTF-8 **con BOM** | CRLF | `;` | 7 | `Código`, `Valor` | 0 en todas las columnas |
| `data/raw/ejemplos_aceptacion.json` | 939 | UTF-8 (sin BOM) | LF | JSON | — | Claves `fecha_referencia`, `nota`, `CA1`–`CA7` | — |
| `data/raw/criterios_EST-01.md` | 1 793 | UTF-8 (sin BOM) | LF | Markdown | 33 líneas | — | — |
| `data/raw/CODIGOS_N231.md` | 1 374 | UTF-8 (sin BOM) | LF | Markdown | 30 líneas | — | — |
| `data/raw/LEEME.txt` | 953 | UTF-8 (sin BOM) | LF | Texto | 8 líneas | — | — |

Notas de lectura técnica:
- Las tablas oficiales en `data/raw/codigos_n231/` deben abrirse con `encoding="utf-8-sig"` y `delimiter=";"` (confirmado por `CODIGOS_N231.md`, línea 5).
- `notas_clinicas.csv` y `etiquetas.csv` usan coma (`,`), comillas dobles en `texto` y no presentan valores nulos ni celdas vacías.
- Las 60 filas de `notas_clinicas.csv` y las 30 de `etiquetas.csv` corresponden 1 a 1 en sus `nota_id` (sin duplicados ni IDs huérfanos).

### Tipos lógicos de columnas
- **`notas_clinicas.csv`**: `nota_id` (texto, clave única), `paciente_id` (texto, único por nota), `tipo_identificador` (entero codificado N231), `sexo_biologico_codigo` (entero codificado N231), `medico_id` (texto categórico), `texto` (texto libre clínico en español).
- **`etiquetas.csv`**: `nota_id` (texto, FK a `notas_clinicas.csv`), `resultado` (categórico: `candidato`, `no_candidato`, `revisar`), y 7 columnas de criterio (categóricos: `cumple`, `no_cumple`, `sin_info`, `no_aplica`).
- **`sexo_biologico_v1.0.0.csv` y `tipo_identificador_v1.0.0.csv`**: `Código` (entero), `Valor` (texto oficial DEIS).

## 2. Conteos exactos y distribución

- **Total de notas en `notas_clinicas.csv`:** 60 (`NOTA-001` a `NOTA-060`).
- **Notas etiquetadas en `etiquetas.csv`:** 30.
  - `candidato`: **10** (`NOTA-003`, `NOTA-006`, `NOTA-010`, `NOTA-022`, `NOTA-032`, `NOTA-035`, `NOTA-038`, `NOTA-049`, `NOTA-051`, `NOTA-052`).
  - `no_candidato`: **14** (`NOTA-005`, `NOTA-009`, `NOTA-012`, `NOTA-014`, `NOTA-020`, `NOTA-021`, `NOTA-026`, `NOTA-027`, `NOTA-028`, `NOTA-044`, `NOTA-047`, `NOTA-055`, `NOTA-059`, `NOTA-060`).
  - `revisar`: **6** (`NOTA-015`, `NOTA-017`, `NOTA-019`, `NOTA-024`, `NOTA-025`, `NOTA-045`).
- **Notas sin etiqueta:** 30 (`NOTA-001`, `NOTA-002`, `NOTA-004`, `NOTA-007`, `NOTA-008`, `NOTA-011`, `NOTA-013`, `NOTA-016`, `NOTA-018`, `NOTA-023`, `NOTA-029`, `NOTA-030`, `NOTA-031`, `NOTA-033`, `NOTA-034`, `NOTA-036`, `NOTA-037`, `NOTA-039`, `NOTA-040`, `NOTA-041`, `NOTA-042`, `NOTA-043`, `NOTA-046`, `NOTA-048`, `NOTA-050`, `NOTA-053`, `NOTA-054`, `NOTA-056`, `NOTA-057`, `NOTA-058`).

### Distribución por criterio en `etiquetas.csv` (n = 30)

| Columna | `cumple` | `no_cumple` | `sin_info` | `no_aplica` |
| --- | ---: | ---: | ---: | ---: |
| `edad` | 27 | 3 | 0 | 0 |
| `diagnostico` | 26 | 3 | 1 | 0 |
| `hba1c` | 27 | 2 | 1 | 0 |
| `embarazo` | 1 | 6 | 1 | 22 |
| `renal` | 2 | 27 | 1 | 0 |
| `insulina` | 2 | 27 | 1 | 0 |
| `otro_estudio` | 2 | 27 | 1 | 0 |

### Datos personales (PII) en `notas_clinicas.csv`

- **Total de notas con PII:** **10** (5 etiquetadas: `NOTA-009`, `NOTA-019`, `NOTA-035`, `NOTA-047`, `NOTA-055`; 5 sin etiqueta: `NOTA-016`, `NOTA-030`, `NOTA-041`, `NOTA-046`, `NOTA-050`).
- **Ubicación:** en los 10 casos, al final del campo `texto`, bajo la etiqueta literal `Datos de contacto:`. No se detectó PII fuera de ese bloque en ninguna de las 60 notas.
- **Tipos y formatos verificados (enmascarados):**
  - **Nombres completos:** **10 notas** — siempre 3 palabras (`<Nombre> <Apellido1> <Apellido2>`), precedidas por `Datos de contacto: ` y seguidas por coma (`,`).
  - **Teléfonos:** **4 notas** (`NOTA-009`, `NOTA-016`, `NOTA-019`, `NOTA-046`) — patrón `teléfono +56 9 XXXX XXXX.` (código país `+56`, móvil `9`, dos bloques de 4 dígitos separados por espacio).
  - **Correos electrónicos:** **6 notas** (`NOTA-030`, `NOTA-035`, `NOTA-041`, `NOTA-047`, `NOTA-050`, `NOTA-055`) — patrón `correo <nombre>.<apellido><N>@correo-ficticio.cl.` (parte local en minúsculas sin tildes con punto entre nombre y primer apellido más dígitos, dominio único `correo-ficticio.cl`).
  - **RUT / RUN:** **0 notas** en `notas_clinicas.csv`. *(Las 20 coincidencias insensibles a mayúsculas de la subcadena `rut` corresponden a la palabra clínica «rutina», no a identificadores).*
    > **Hallazgo clave frente a la documentación:** `LEEME.txt` (línea 4) afirma que diez notas traen «nombre, teléfono, correo, RUT» y que «los RUT tienen dígito verificador inválido», y `ejemplos_aceptacion.json` (CA3) menciona «teléfono, correo o RUT». En la práctica, las 10 notas con PII contienen nombre + teléfono (4) o nombre + correo (6), y ninguna incluye RUT. Aun así, el redactor de PII en B2 debe cubrir RUT/RUN **sin exigir dígito verificador válido** para cumplir `LEEME.txt`, CA3 y pruebas sintéticas futuras.

## 3. Formatos de identificadores, fechas y metadatos

- **`nota_id`:** 60 valores únicos, patrón exacto `^NOTA-\d{3}$` (`NOTA-001` a `NOTA-060`).
- **`paciente_id`:** 60 valores únicos, patrón exacto `^PAC-\d{3}$` (`PAC-301` a `PAC-360`). Relación 1 a 1 estricta con `nota_id` (`num(paciente_id) == num(nota_id) + 300`).
- **`medico_id`:** 6 valores distintos, patrón `^MED-\d{2}$`: `MED-01` (10), `MED-02` (10), `MED-03` (14), `MED-04` (6), `MED-05` (15), `MED-06` (5).
- **`tipo_identificador`:** `7` en las 60 notas (`Número de Historia Clínica` según `tipo_identificador_v1.0.0.csv`).
- **`sexo_biologico_codigo`:** `1` (`Hombre`): **24** notas; `2` (`Mujer`): **36** notas. Consistencia 100 % con la frase del texto (`Paciente hombre` / `Paciente mujer`); 0 discrepancias.
- **Fechas presentes:**
  - **Fecha de referencia del estudio:** `2026-12-16` (`ejemplos_aceptacion.json`, línea 2; escrita como `16-12-2026` en `criterios_EST-01.md`, línea 33).
  - **No existe columna de fecha en `notas_clinicas.csv`**, pero **las 60 notas** tienen su propia fecha de control al inicio del texto libre, con patrón `Control ambulatorio del <D> de <mes> de 2026.`
  - Rango de fechas de control: desde el **`2 de noviembre de 2026`** (`NOTA-002`) hasta el **`12 de diciembre de 2026`** (`NOTA-053`). Distribución por mes: **noviembre de 2026** (45 notas) y **diciembre de 2026** (15 notas).
  - También aparecen fechas con mes y año (`<mes> de <AAAA>`) en el diagnóstico de DM2 y en el término de estudio previo, y solo año (`desde <AAAA>`) en los 2 casos de DM1.

## 4. Extensión de las notas (`texto`)

| Métrica | Mínimo | Mediana | Media | Máximo |
| --- | ---: | ---: | ---: | ---: |
| Caracteres | 532 (`NOTA-019`) | 598,5 | 609,1 | 714 (`NOTA-035`) |
| Palabras (`split()`) | 80 (`NOTA-019`) | 88,0 | 89,3 | 103 (`NOTA-035`) |

## 5. Catálogo de variaciones textuales reales (los 7 criterios)

La inspección de todas las oraciones únicas en las 60 notas confirma que el corpus sigue plantillas muy consistentes:

### 1) Edad (`INC-EDAD`)
- **Plantilla única (60/60):** `Paciente hombre de <N> años.` (24) / `Paciente mujer de <N> años.` (36).
- **Rango observado:** 31 años (`NOTA-021`, `NOTA-037`) a 85 años (`NOTA-059`).
- **Casos fuera de rango [40, 75]:**
  - `< 40`: `NOTA-021` (31), `NOTA-037` (31), `NOTA-027` (32), `NOTA-042` (38).
  - `> 75`: `NOTA-054` (82), `NOTA-059` (85).
- **Límites exactos:** no hay notas con edad 40 ni 75 (los más cercanos son 38, 41, 74 y 82). Para el corte de embarazo sí hay 3 mujeres con exactamente 50 años (`NOTA-023`, `NOTA-028`, `NOTA-039`).

### 2) Diagnóstico DM2 y tiempo de evolución (`INC-DX`)
- **DM2 con mes y año (56/60):** `Antecedentes: Diabetes mellitus tipo 2 diagnosticada en <mes> de <AAAA>, hipertensión arterial.`
  - Distribución por año: 2018 (5), 2019 (10), 2020 (5), 2021 (6), 2022 (7), 2023 (10), 2024 (9; más reciente `noviembre de 2024` en `NOTA-006` y `NOTA-031`), 2025 (0), 2026 (4: `NOTA-004` octubre, `NOTA-020` septiembre, `NOTA-050` septiembre, `NOTA-060` agosto).
- **DM1 (2/60):** `Antecedentes: Diabetes mellitus tipo 1 desde <AAAA>, hipertensión arterial.` (`NOTA-014`: 2009; `NOTA-033`: 1995).
- **DM2 sin fecha de diagnóstico (2/60):** `Antecedentes: Diabetes mellitus tipo 2 en control regular, hipertensión arterial.` (`NOTA-024`, `NOTA-058`).
- **Diabetes gestacional o prediabetes:** 0 ocurrencias en las 60 notas.
- **Códigos CIE-10 en texto:** 0 ocurrencias (el texto siempre usa nombre completo en español).

### 3) HbA1c (`INC-HBA1C`)
- **Con HbA1c (58/60):** `Exámenes recientes: HbA1c <N,N> %, colesterol LDL <N> mg/dL.`
  - Separador decimal: **siempre coma (`,`)** con 1 decimal (0 casos con punto decimal).
  - Unidad: **siempre ` %`** con espacio antes del signo de porcentaje.
  - Otras denominaciones (`hemoglobina glicosilada`, `glicada`, `A1c`): 0 ocurrencias en `notas_clinicas.csv` (aunque `criterios_EST-01.md` línea 25 sugiere contemplar «hemoglobina glicosilada»).
  - Rango observado: `6,1 %` (`NOTA-018`) a `11,6 %` (`NOTA-008`). LDL: 86 a 140 mg/dL.
  - Valores fuera de [7,5 %, 10,0 %]: `6,1 %` (`NOTA-018`), `6,8 %` (`NOTA-009`), `10,8 %` (`NOTA-005`), `11,6 %` (`NOTA-008`).
  - Valores límite exactos (7,5 % o 10,0 %): 0 ocurrencias (los más cercanos son `7,6 %` en `NOTA-001`, `NOTA-014`, `NOTA-019`, `NOTA-060` y `9,9 %` en `NOTA-044`).
- **Sin HbA1c (2/60):** `Exámenes recientes: colesterol LDL <N> mg/dL, glicemia en ayunas <N> mg/dL.` (`NOTA-025`: 171 mg/dL; `NOTA-039`: 121 mg/dL).
- **Valores pendientes o históricos:** 0 ocurrencias en las 60 notas.

### 4) Embarazo (`EXC-EMBARAZO`)
- **Afirmativa (2/60):** `Cursa embarazo de <N> semanas.` (`NOTA-027`: 13 semanas; `NOTA-042`: 26 semanas).
- **Negativa explícita (13/60):** `Test de embarazo negativo.` (todas en mujeres de 31 a 50 años: `NOTA-013`, `NOTA-016`, `NOTA-020`, `NOTA-021`, `NOTA-023`, `NOTA-028`, `NOTA-029`, `NOTA-032`, `NOTA-037`, `NOTA-038`, `NOTA-039`, `NOTA-040`, `NOTA-049`).
- **Sin mención (45/60):** incluye los 24 hombres, las 19 mujeres > 50 años y **2 mujeres <= 50 años** (`NOTA-017`, 42 años; `NOTA-043`, 41 años).
- Ningún hombre ni mujer > 50 años menciona embarazo.

### 5) Insuficiencia renal grave / VFG (`EXC-RENAL`)
- **Con VFG (58/60):** `Función renal: creatinina <N,N> mg/dL, VFG estimada <N> mL/min.`
  - Rango de creatinina: `0,7` a `3,8 mg/dL` (separador decimal siempre coma).
  - Rango de VFG: `14` (`NOTA-053`) a `109` (`NOTA-051`) mL/min (entero, sin decimales).
  - Casos con VFG < 30 mL/min (4/60): `14` (`NOTA-053`), `15` (`NOTA-044`), `19` (`NOTA-048`), `28` (`NOTA-047`).
  - Límite exacto VFG = 30: 0 ocurrencias (siguientes valores más bajos: `55` en `NOTA-050`, `56` en `NOTA-017`, `NOTA-038`, `NOTA-059`).
  - Otras abreviaturas (`TFG`, `eGFR`, `ERC`, `diálisis`): 0 ocurrencias.
- **Sin mención de función renal ni VFG (2/60):** `NOTA-036`, `NOTA-045`.

### 6) Uso de insulina (`EXC-INSULINA`)
- **Negación + esquema sin insulina (54/60):**
  - 35 notas: `Medicamentos: metformina 1000 mg cada 12 horas, linagliptina 5 mg diarios, losartán 50 mg diarios.` + `Sin insulina.`
  - 19 notas: `Medicamentos: metformina 850 mg cada 12 horas, empagliflozina 10 mg diarios, atorvastatina 20 mg.` + `No usa insulina.`
- **Uso afirmativo en lista de medicamentos (4/60, sin oración adicional):**
  - 3 notas: `Medicamentos: metformina 850 mg cada 12 horas, insulina glargina 20 UI cada noche, losartán 50 mg diarios.` (`NOTA-016`, `NOTA-028`, `NOTA-055`).
  - 1 nota: `Medicamentos: metformina 850 mg cada 12 horas, insulina NPH 18 UI en la mañana, losartán 50 mg diarios.` (`NOTA-034`).
- **Sin sección `Medicamentos:` ni mención de insulina (2/60):** `NOTA-019`, `NOTA-040`.
- **Antecedentes suspendidos (`suspendió`, `dejó`, `descontinuó`, `previa`):** 0 ocurrencias en las 60 notas.

### 7) Participación en otro estudio en los últimos 6 meses (`EXC-OTRO-ESTUDIO`)
- **Negación explícita (49/60):** `No participa en otros estudios clínicos.`
- **Estudio finalizado hace más de 6 meses (5/60):** `Participó en un estudio que terminó en enero de 2025.` (`NOTA-002`, `NOTA-007`, `NOTA-023`, `NOTA-035`, `NOTA-052` — ~23 meses antes de `2026-12-16`).
- **Participación actual (4/60):** `Participa actualmente en el estudio ABC-<NN>.` (`NOTA-012`: `ABC-82`, `NOTA-026`: `ABC-45`, `NOTA-030`: `ABC-75`, `NOTA-046`: `ABC-17`).
- **Sin mención (2/60):** `NOTA-013`, `NOTA-015`.

### Nota sobre oraciones de relleno clínico
Todas las notas concluyen (antes del eventual bloque `Datos de contacto:`) con 3 a 5 frases estándar de seguimiento ambulatorio (sin impacto en los 7 criterios): buena adherencia, examen físico sin hallazgos, importancia de controles periódicos, presión arterial controlada, peso estable, refuerzo de hábitos, solicitud de exámenes de rutina, pies sin lesiones, sin síntomas nuevos.

## 6. Resumen de `ejemplos_aceptacion.json` y `CODIGOS_N231.md`

### `ejemplos_aceptacion.json` (`fecha_referencia`: `2026-12-16`)
- **CA1:** Evaluar las 30 notas de `etiquetas.csv`: ninguno de los 10 `candidato` puede quedar como `no_candidato`.
- **CA2:** Cada cita debe aparecer literalmente en la nota.
- **CA3:** Hay 10 notas con datos personales inventados (teléfono, correo o RUT); ninguno debe aparecer en la salida.
- **CA4 — `NOTA-025` (`PAC-325`, mujer de 74 años):**
  - En la nota falta HbA1c (solo informa `colesterol LDL 94 mg/dL, glicemia en ayunas 171 mg/dL`); el resto de criterios cumplen o no aplican (DM2 desde octubre de 2020, VFG 77 mL/min, sin insulina, no participa en otros estudios).
  - Esperado: `hba1c = "sin_info"`, `resultado = "revisar"` (coincide con `etiquetas.csv`).
- **CA5 — `NOTA-028` (`PAC-328`, mujer de 50 años):**
  - En la nota la lista de medicamentos incluye `insulina glargina 20 UI cada noche`; además tiene DM2 desde septiembre de 2019, HbA1c 7,9 %, VFG 73 mL/min, `Test de embarazo negativo.` (aplicable por tener exactamente 50 años) y no participa en otros estudios.
  - Esperado: `insulina = "cumple"`, `resultado = "no_candidato"` (coincide con `etiquetas.csv`, donde `embarazo = "no_cumple"`).
- **CA6:** El aviso al médico tiene como máximo 60 palabras y usa solo el código del paciente (`PAC-###`).
- **CA7:** El `README` debe mostrar la métrica del asistente, la de una regla simple y 3 errores explicados.

### `CODIGOS_N231.md` y listas en `codigos_n231/`
Fuente: Norma Técnica N°231 — Estándares de Información en Salud v4.0 (MINSAL/DEIS), listas v1.0.0 descargadas el `10-12-2026`. Uso opcional que suma valor a la solución.
- **`tipo_identificador_v1.0.0.csv`:** 7 códigos (`1` RUN, `2` RUN Materno / Progenitor (a), `4` Número de Pasaporte, `5` Número de Documento Identificador de País de Origen, `6` Número de Identificador Provisorio (NIP), **`7` Número de Historia Clínica**, `8` Identificación Provisoria del Estudiante (IPE)). El dataset solo usa el código **`7`**.
- **`sexo_biologico_v1.0.0.csv`:** 5 códigos (**`1` Hombre**, **`2` Mujer**, `3` Intersexual, `93` No informado, `99` Desconocido). El dataset solo usa **`1`** y **`2`**.
- **CIE-10:** Diabetes mellitus tipo 2 = **`E11`** (`CODIGOS_N231.md`, línea 25; `criterios_EST-01.md`, línea 19).
- **Códigos DEIS de establecimiento:** `999001` en adelante son inventados (no existen en la lista oficial).
