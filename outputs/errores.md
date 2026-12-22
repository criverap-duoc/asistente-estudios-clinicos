# Reporte de errores EST-01

Evaluación sobre las 30 notas etiquetadas. Las citas provienen exclusivamente de `texto_redactado` (sin datos personales).

## Asistente (0 discrepancias)

Sin errores registrados.

## Baseline de palabras clave (108 discrepancias)

| nota_id | partición | criterio | esperado | obtenido | cita | causa |
| --- | --- | --- | --- | --- | --- | --- |
| NOTA-003 | contraste | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-003 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-003 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-003 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-005 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-005 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-005 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-006 | contraste | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-006 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-006 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-006 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-009 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-009 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-009 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-010 | contraste | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-010 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-010 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-010 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-012 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-012 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-014 | desarrollo | INC-DX | no_cumple | cumple | Diabetes | tipo_de_diabetes |
| NOTA-014 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-014 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-014 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-015 | contraste | resultado | revisar | no_candidato | — | efecto_cascada_resultado |
| NOTA-015 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-015 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-015 | contraste | EXC-OTRO-ESTUDIO | sin_info | no_cumple | — | ausencia_de_dato_no_detectada |
| NOTA-017 | desarrollo | resultado | revisar | no_candidato | — | efecto_cascada_resultado |
| NOTA-017 | desarrollo | EXC-EMBARAZO | sin_info | no_cumple | — | ausencia_de_dato_no_detectada |
| NOTA-017 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-017 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-019 | contraste | resultado | revisar | no_candidato | — | efecto_cascada_resultado |
| NOTA-019 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-019 | contraste | EXC-INSULINA | sin_info | no_cumple | — | ausencia_de_dato_no_detectada |
| NOTA-019 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-020 | contraste | INC-DX | no_cumple | cumple | Diabetes | limite_temporal_ignorado |
| NOTA-020 | contraste | EXC-EMBARAZO | no_cumple | cumple | embarazo | negacion_no_manejada |
| NOTA-020 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-020 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-021 | desarrollo | EXC-EMBARAZO | no_cumple | cumple | embarazo | negacion_no_manejada |
| NOTA-021 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-021 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-022 | desarrollo | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-022 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-022 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-022 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-024 | contraste | resultado | revisar | no_candidato | — | efecto_cascada_resultado |
| NOTA-024 | contraste | INC-DX | sin_info | cumple | Diabetes | ausencia_de_fecha_dx |
| NOTA-024 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-024 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-024 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-025 | desarrollo | resultado | revisar | no_candidato | — | efecto_cascada_resultado |
| NOTA-025 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-025 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-025 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-026 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-026 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-027 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-027 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-028 | desarrollo | EXC-EMBARAZO | no_cumple | cumple | embarazo | negacion_no_manejada |
| NOTA-028 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-032 | desarrollo | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-032 | desarrollo | EXC-EMBARAZO | no_cumple | cumple | embarazo | negacion_no_manejada |
| NOTA-032 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-032 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-035 | desarrollo | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-035 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-035 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-035 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudio | limite_temporal_ignorado |
| NOTA-038 | desarrollo | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-038 | desarrollo | EXC-EMBARAZO | no_cumple | cumple | embarazo | negacion_no_manejada |
| NOTA-038 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-038 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-044 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-044 | desarrollo | EXC-RENAL | cumple | no_cumple | — | umbral_numerico_no_evaluado |
| NOTA-044 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-044 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-045 | contraste | resultado | revisar | no_candidato | — | efecto_cascada_resultado |
| NOTA-045 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-045 | contraste | EXC-RENAL | sin_info | no_cumple | — | ausencia_de_dato_no_detectada |
| NOTA-045 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-045 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-047 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-047 | contraste | EXC-RENAL | cumple | no_cumple | — | umbral_numerico_no_evaluado |
| NOTA-047 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-047 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-049 | desarrollo | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-049 | desarrollo | EXC-EMBARAZO | no_cumple | cumple | embarazo | negacion_no_manejada |
| NOTA-049 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-049 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-051 | desarrollo | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-051 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-051 | desarrollo | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-051 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-052 | contraste | resultado | candidato | no_candidato | — | efecto_cascada_resultado |
| NOTA-052 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-052 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-052 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudio | limite_temporal_ignorado |
| NOTA-055 | desarrollo | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-055 | desarrollo | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-059 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-059 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-059 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |
| NOTA-060 | contraste | INC-DX | no_cumple | cumple | Diabetes | limite_temporal_ignorado |
| NOTA-060 | contraste | EXC-EMBARAZO | no_aplica | no_cumple | — | regla_sexo_edad_embarazo |
| NOTA-060 | contraste | EXC-INSULINA | no_cumple | cumple | insulina | negacion_no_manejada |
| NOTA-060 | contraste | EXC-OTRO-ESTUDIO | no_cumple | cumple | estudios | negacion_no_manejada |

## Resumen por tipo de error

| causa | asistente | baseline |
| --- | ---: | ---: |
| ausencia_de_dato_no_detectada | 0 | 4 |
| ausencia_de_fecha_dx | 0 | 1 |
| efecto_cascada_resultado | 0 | 16 |
| limite_temporal_ignorado | 0 | 4 |
| negacion_no_manejada | 0 | 58 |
| regla_sexo_edad_embarazo | 0 | 22 |
| tipo_de_diabetes | 0 | 1 |
| umbral_numerico_no_evaluado | 0 | 2 |
