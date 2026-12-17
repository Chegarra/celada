# Changelog

Los cambios de Celada, con el formato de [Keep a Changelog](https://keepachangelog.com/es-ES/).

## [Sin publicar]

### Añadido

- `docker compose up` arranca la app (solo en `127.0.0.1:8000`) y PostgreSQL (sin puertos publicados y sin salida a Internet).
- `GET /api/v1/salud` para comprobar que el servicio está en marcha.
- Errores en formato Problem Details (RFC 9457).
