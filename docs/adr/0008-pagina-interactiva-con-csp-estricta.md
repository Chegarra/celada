# ADR 0008 · Página interactiva con JavaScript propio y CSP estricta

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026
- **Sustituye a:** la propuesta inicial, que pedía una página «sin JavaScript»

## Contexto

La propuesta inicial pedía una página sin JavaScript para poder aplicar una CSP estricta. Pero sin JavaScript la página tendría que recargarse en cada análisis y no podría ser interactiva (filtros, copiar correcciones, exportar).

## Decisión

- Página **interactiva con JavaScript**, sin frameworks, en **archivos propios** servidos por el servicio.
- **Nada en línea:** ni scripts ni estilos, para mantener `script-src 'self'` y `style-src 'self'`.
- Los valores de las webs analizadas se insertan siempre como texto (`textContent`), nunca como HTML.
- Tipografías servidas por el propio servicio; nada de CDN.

## Consecuencias

- Se mantiene la CSP estricta y la nota A del propio servicio.
- Sin JavaScript activado, la página muestra un aviso y enlaza a `/docs`.
