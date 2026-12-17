# ADR 0013 · Tests de integración con PostgreSQL local

- **Estado:** Aceptada
- **Fecha:** 17 de diciembre de 2026

## Contexto

Los tests de integración usan un PostgreSQL real (ADR 0001). Pero en `docker-compose.yml` la base de datos no publica ningún puerto y solo está en una red interna, de modo que `uv run pytest` en el PC no puede conectarse a ella (especificación 9.1).

Además, Docker **no publica puertos de contenedores que solo están en una red `internal: true`**, así que no basta con añadir `ports`.

## Opciones

1. **Archivo Compose solo para desarrollo** que publica `127.0.0.1:5432` y que hay que pedir expresamente.
2. **Ejecutar los tests dentro de Docker**, en la red interna. No publica nada nunca, pero la imagen necesitaría las herramientas de desarrollo y cada ejecución sería más lenta.

## Decisión

Se usa `docker-compose.dev.yml`, que solo añade a la base de datos:

- el puerto `127.0.0.1:5432:5432`, accesible únicamente desde el propio PC;
- una red normal con el enmascaramiento NAT desactivado, necesaria para poder publicar el puerto y que, aun así, evita que la base de datos tenga salida a Internet.

No se llama `docker-compose.override.yml` para que Compose **nunca lo cargue por su cuenta**. Se usa con `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db`.

El CI usará el servicio PostgreSQL de GitHub Actions, también local al ejecutor.

## Consecuencias

- El uso normal (`docker compose up`) mantiene la base de datos sin puerto y sin salida.
- En desarrollo, cualquier proceso del PC puede intentar conectarse a `127.0.0.1:5432`, pero necesita las contraseñas de `.env`. Un test (`tests/unit/test_compose.py`) vigila que el archivo solo publique en `127.0.0.1`.
- Los tests con base de datos abren conexiones solo a `127.0.0.1` (`pytest-socket`) y fallan con un mensaje claro si la base de datos no está en marcha.
