# AGENTS.md — Reglas del repositorio (leer antes de cualquier tarea)

Proyecto: asistente de preselección para el estudio clínico ficticio EST-01 (Desafío Talento UC CHRISTUS, Problema 3).
Todos los datos son ficticios, pero se trata como si fueran reales: la privacidad es un requisito de diseño.

## Reglas que nunca se rompen

1. **Privacidad primero.** Ninguna función envía texto a un modelo externo ni lo escribe en una salida sin haber pasado por el redactor y el verificador de PII. El texto original solo vive en memoria dentro del módulo de privacidad. Si el verificador detecta residuos, el sistema **falla cerrado**: bloquea la nota, no la procesa y lo registra.
2. **Citas literales.** Toda cita debe ser una subcadena exacta de la nota (comparación carácter a carácter, sin normalizar ni recortar acentos). Si una cita no verifica, se descarta y el criterio pasa a `sin_informacion`.
3. **Ante la duda, `revisar`.** Nunca se etiqueta `no_candidato` sin evidencia explícita citada. Un candidato nunca puede quedar como `no_candidato`.
4. **Nada inventado.** No inventes cifras, resultados, cobertura de pruebas ni afirmaciones sobre lo ejecutado. Si no lo corriste, dilo.
5. **Sin secretos en el repositorio.** Claves solo en variables de entorno; solo `.env.example`. El `.env` real va en `.gitignore`.
6. **Sin datos personales en pruebas, logs ni fixtures.** Las pruebas de PII usan los datos inventados del desafío solo desde `data/raw/` (que está en `.gitignore` si así se decide) o cadenas sintéticas propias.
7. **Alcance.** No contactes pacientes, no entrenes con datos reales, no construyas una interfaz elaborada antes de cerrar el núcleo.

## Cómo trabajar

- Lee solo los archivos que la tarea indica. No leas los CSV completos más de una vez: usa `docs/perfil_datos.md`.
- Escribe la prueba antes o junto con el código. No marques una tarea como terminada con pruebas en rojo.
- Python 3.12+, biblioteca estándar siempre que alcance. Dependencias permitidas: `pytest`, `pydantic`. Cualquier otra, justifícala en el reporte.
- Convenciones: paquete `src/asistente/`, tipado (`mypy --strict` no es obligatorio, pero anota tipos), docstrings cortas en español.
- Comandos estándar: `pytest -q`, `python -m asistente evaluar`, `python -m asistente avisos`.
- No toques archivos fuera del alcance de la tarea. No reformatees código ajeno.

## Registro de uso de IA

Al terminar cada tarea agrega una fila a `docs/USO_DE_IA.md` con: bloque, herramienta y modelo, qué se delegó y qué se verificó con comandos reales. **No rellenes la columna «Qué revisé yo» ni «Qué corregí»**: la completa la persona. Si un resultado de IA fue erróneo y lo detectaste, anótalo en «Fallos de la IA».

## Reporte al cerrar cada tarea (formato fijo)

1. Archivos creados o modificados.
2. Salida real de `pytest -q` y de los comandos de aceptación del bloque.
3. Decisiones tomadas y supuestos.
4. **Verificado / No verificado** (qué probaste de verdad y qué no).
5. Riesgos y preguntas abiertas para la persona.
