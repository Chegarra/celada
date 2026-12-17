# Changelog

Los cambios de Celada, con el formato de [Keep a Changelog](https://keepachangelog.com/es-ES/).

## [Sin publicar]

### Añadido

- La app se conecta a PostgreSQL con un usuario de permisos mínimos (solo leer, insertar y borrar); el servicio `migrate` aplica las migraciones con el propietario del esquema antes de arrancarla.
- `docker compose up` arranca la app (solo en `127.0.0.1:8000`) y PostgreSQL (sin puertos publicados y sin salida a Internet).
- `GET /api/v1/salud` para comprobar que el servicio está en marcha.
- Errores en formato Problem Details (RFC 9457).
