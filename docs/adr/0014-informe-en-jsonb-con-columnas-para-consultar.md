# ADR 0014 · Informe en JSONB con columnas para consultar

- **Estado:** Aceptada
- **Fecha:** 22 de diciembre de 2026

## Contexto

Hay que guardar cada análisis (especificación 6.8) para recuperarlo por su identificador, listar el historial de una URL y borrar los que superen la retención. El informe tiene una parte fija (URL, fecha, nota, puntuación) y otra anidada y larga (resultados, cabeceras, avisos).

## Opciones

1. **Columnas para lo que se consulta e informe completo en una columna JSONB.**
2. **Tablas normalizadas:** `analyses` y `check_results`, con una fila por comprobación.

## Decisión

Se usa la opción 1: la tabla `analyses` tiene `id`, `url`, `date` (con zona horaria), `score` y `grade` como columnas, y `report` como JSONB con el informe entero. Las columnas repiten datos del documento solo para buscar y ordenar, con un índice por `(url, date)`.

El informe es inmutable: `celada_app` solo puede insertar, leer y borrar (ADR 0001), y el repositorio no tiene operación de modificación.

## Consecuencias

- Una migración sencilla y un informe que se lee tal cual, sin uniones.
- Si cambia la forma del informe, los análisis ya guardados (como mucho 90 días) conservan la forma antigua. Un cambio incompatible exigirá una migración de datos o dejar que caduquen.
- Consultar por comprobación con SQL es posible con operadores JSONB, pero menos cómodo. La evolución (F4-04) se calcula en Python con los dos últimos informes.
- Alembic no compara las restricciones `CHECK`: un test compara las del modelo con las de la migración.
