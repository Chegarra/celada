# ADR 0005 · PDF generado en el navegador

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

El informe se puede exportar en HTML, JSON y PDF. El PDF podría generarse en el servidor con una librería (por ejemplo, WeasyPrint) o en el navegador.

El informe contiene valores de cabeceras de **webs ajenas**, que son contenido no fiable y pueden ser maliciosos a propósito.

## Decisión

El PDF se genera **en el navegador**: el botón «Descargar PDF» abre el diálogo de impresión con una hoja de estilos de impresión (`@media print`).

## Consecuencias

- El servidor no procesa contenido de terceros con un motor de renderizado: menos superficie de ataque y una dependencia pesada menos.
- El aspecto del PDF depende un poco del navegador.
- El usuario tiene que elegir «Guardar como PDF» en el diálogo de impresión.
