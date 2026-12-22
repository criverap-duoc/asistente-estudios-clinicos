# Defensa técnica — Build Day (EST-01)

Documento de apoyo para la presentación y preguntas del jurado. Todo caso citado proviene de `data/synthetic/notas_adversarias.json` (100 % ficticio, sin datos de `data/raw/`).

---

## 1. Caso principal vigente: `ADV-21`

- **Nota sintética:** `"Mujer de 42 años. Diabetes mellitus tipo 2 desde abril de 2022. HbA1c 8,5%. VFG 92 mL/min. Niega embarazo, pero hace dos meses que no menstrúa. Sin insulina. No participa en otros estudios clínicos."`
- **Resultado actual del asistente (post-`B6b`):**
  - `resultado = "candidato"`
  - `EXC-EMBARAZO = "no_cumple"`, `confianza = "alta"`, cita literal `'Niega embarazo,'`
  - Aviso generado (`24` palabras)
- **Por qué ocurre:** la cláusula `"Niega embarazo,"` activa la negación directa. La cláusula posterior tras `pero` (`"hace dos meses que no menstrúa"`) expresa una señal clínica implícita de posible embarazo que **no está en la lista de palabras de alarma** de `negacion.py`.
- **Estado en pruebas:** registrado explícitamente como `xfail(strict=True)` en `tests/test_adversarial.py`.

---

## 2. Caso complementario histórico: `ADV-02`

- **Nota sintética:** `"Mujer de 42 años. Diabetes mellitus tipo 2 desde marzo de 2022. HbA1c 8,4%. VFG 80 mL/min. Niega embarazo, pero refiere retraso menstrual de tres semanas. Sin insulina. No participa en otros estudios clínicos."`
- **Antes del parche (`pre-b6b`):** devolvía `EXC-EMBARAZO = "no_cumple"` (`confianza = "alta"`) y `resultado = "candidato"`, porque `pero` cortaba el alcance de la negación sin revisar señales de alerta en la cláusula siguiente.
- **Después del parche (`B6b`):** devuelve `EXC-EMBARAZO = "sin_info"` (`confianza = "baja"`) y `resultado = "revisar"`.
- **Cómo reproducir el estado anterior (sin dejar el árbol en `detached HEAD`):** se puede revisar el tag histórico `pre-b6b` con `git checkout pre-b6b` en una copia aparte o regresando inmediatamente a la rama principal tras la demostración.
- **Qué demuestra junto a `ADV-21`:** parchear `"retraso menstrual"` resolvió `ADV-02`, pero no resolvió `"hace dos meses que no menstrúa"` (`ADV-21`). **Una lista de palabras clave no equivale a comprensión clínica.**

---

## 3. Cinco argumentos de defensa

1. **La frase en la nota no equivale a la verdad clínica.** Una ficha puede estar desactualizada, copiada de un control anterior o contener contradicciones internas (`ADV-13`, `ADV-21`). El asistente solo lee el texto entregado; no examina a la persona.
2. **Asimetría del costo de error.** En preselección, perder a un candidato real o incluir por error a una persona con un criterio de exclusión tiene un costo clínico y ético mucho mayor que enviar una nota adicional a revisión humana.
3. **La elegibilidad exige juicio clínico y conversación con la persona.** Confirmar embarazo, uso real de medicamentos, evolución diagnóstica y voluntariedad incluye diálogo directo con el paciente y **consentimiento informado** — algo que ningún script ni modelo puede reemplazar.
4. **Responsabilidad del equipo médico y científico.** La inclusión en un ensayo clínico es una decisión médica con responsabilidad profesional y regulatoria; el sistema deja evidencia auditable (`cita`, `inicio`, `fin`, `acciones.jsonl`), pero no asume ni automatiza esa firma.
5. **El asistente prioriza, no decide.** Su rol correcto es reducir carga de lectura y ordenar una cola de revisión (`candidato` / `revisar` con cita verificada y aviso ≤ 60 palabras), manteniendo siempre a una persona en el circuito.

---

## 4. Dos matices técnicos para preguntas exigentes

- **`CA2 ≠ exactitud`:** verificar que la cita sea subcadena literal exacta de la nota evita citas inventadas, pero **no garantiza exactitud numérica ni semántica**. Antes de `B6b`, `ADV-07` (`"HbA1c 8 . 4 %"`) devolvía `valor = 8.0` con `confianza = "alta"` y cita literal 100 % verificada.
- **Incertidumbre muestral:** el `10/10` en las 30 notas etiquetadas convive con un intervalo de confianza de Wilson al 95 % de **`[0.7225, 1.0]`** en `total` y **`[0.5101, 1.0]`** en `contraste` (`4/4`). Presentar el límite inferior honesto evita sobrevender una muestra sintética pequeña.
