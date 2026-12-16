# ADR 0004 · Ejecución en el PC sin exponer el servicio

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026

## Contexto

Celada es un proyecto personal y no comercial. Se valoraron tres formas de ejecutarlo: en el PC de Chema, en un VPS o en una plataforma gestionada (PaaS). Chema necesita poder ejecutarlo en su PC (Ubuntu Desktop).

Un escáner que hace peticiones a URLs arbitrarias es peligroso si se expone desde una red doméstica: si fallara la protección contra SSRF, daría acceso al router, al NAS o a otros equipos de casa.

## Decisión

- **Forma principal: el PC de Chema con Docker Compose**, con la app publicada **solo en `127.0.0.1`** y PostgreSQL sin puerto publicado.
- **Nunca se expone el servicio desde el PC**, ni abriendo puertos en el router ni con túneles.
- Una demo pública es **opcional** (P2) y, si se hace, va en un **VPS** endurecido con Caddy y firewall de salida (especificación, sección 9.2), con los límites y la caché activos.
- Como Docker se salta UFW en Linux, publicar en `127.0.0.1` es obligatorio, no opcional.

## Consecuencias

- La «nota A» del propio servicio se comprueba con un test (el escáner rechaza `localhost`, como debe), no con un análisis real.
- Sin demo en vivo, el README y la ficha de Kodix usan una captura o un GIF.
- Mientras solo se use en local, los límites por IP y por destino pueden ser P1 en lugar de P0.
