# ADR 0009 · Privacidad: URL sin query y retención de 90 días

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

Celada guarda un historial de análisis que se puede consultar por URL. Las URLs pueden llevar tokens o datos personales en el *query string*, y el historial es consultable por cualquiera que use el servicio.

## Decisión

- Se guarda la URL **sin *query string* ni fragmento**. El análisis sí se hace con la URL completa.
- **No se guarda la IP de los clientes**; el límite por IP se lleva solo en memoria.
- Los logs nunca incluyen URLs completas, IPs de clientes ni valores de cookies.
- **Retención de 90 días** (`RETENCION_DIAS`), con **borrado automático** activado por defecto y desactivable (`BORRADO_AUTOMATICO`).

## Consecuencias

- Dos URLs que solo se diferencian en la query comparten historial.
- La política de privacidad se explica en una línea en la página y en el README.
