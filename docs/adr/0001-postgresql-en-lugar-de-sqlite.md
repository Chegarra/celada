# ADR 0001 · PostgreSQL en lugar de SQLite

- **Estado:** Aceptada
- **Fecha:** 16 de diciembre de 2026
- **Decisores:** Chema Segarra
- **Sustituye a:** la propuesta inicial de la especificación (versiones 1.0 y 1.1 del documento), que usaba SQLite

## Contexto

La especificación inicial proponía **SQLite con SQLAlchemy** para guardar los análisis, con este motivo: «Sencillo para v1; migrable a PostgreSQL».

Al madurar el proyecto se revisó la elección. Los datos relevantes son:

- El volumen es pequeño: un análisis por petición, con pocos usuarios y retención de 90 días. **Técnicamente, SQLite es suficiente.**
- El proyecto ya se ejecuta con **Docker Compose**, así que añadir un servicio de base de datos no cambia la forma de arrancarlo (`docker compose up`).
- El objetivo del proyecto es servir de **escaparate profesional para un puesto de backend senior**. En ese contexto se espera dominar PostgreSQL, y la promesa de que algo «sería migrable» demuestra menos que hacerlo.
- SQLite bloquea toda la base en cada escritura. Con el uso previsto no es un problema, pero limita el crecimiento si el proyecto llega a abrirse al público.
- La seguridad del propio servicio es una prioridad del proyecto, y una base de datos en un servicio aparte permite aplicar mínimo privilegio y aislamiento de red.

## Opciones consideradas

1. **SQLite** (propuesta inicial). Sin servicios extra, tests muy sencillos (base en memoria) y cero configuración. Menos representativo del trabajo de backend profesional; sin usuarios ni permisos.
2. **PostgreSQL**. Estándar en backend profesional, concurrencia real, usuarios y permisos. Exige un servicio más, gestión de credenciales y una base real en los tests de integración.

## Decisión

Se usa **PostgreSQL** (versión estable actual) con **SQLAlchemy 2 en modo asíncrono (asyncpg)** y migraciones con **Alembic**, con estas medidas:

- **Sin puerto publicado:** solo accesible desde una red interna de Docker, sin salida a Internet.
- **Dos usuarios:** uno propietario del esquema, usado solo por las migraciones, y otro para la aplicación, que solo puede leer, insertar y borrar en sus tablas.
- **Credenciales en `.env`**, nunca en el repositorio (gitleaks lo vigila); solo `.env.example` con valores de ejemplo.
- **Volumen persistente** y `healthcheck`; la app espera a que la base de datos esté lista.
- **Tests:** las reglas y `url_guard` no usan base de datos. Los tests de integración usan un PostgreSQL real (servicio de GitHub Actions en el CI y el contenedor de Docker Compose en local). `pytest-socket` permite solo esa conexión.

## Consecuencias

**Positivas**
- El proyecto muestra un uso profesional de PostgreSQL: migraciones, mínimo privilegio y aislamiento de red.
- No hay migración pendiente si el proyecto crece o se abre al público.
- Se añade una línea al modelo de amenazas con su protección: un atacante que comprometa la app no puede borrar tablas ni gestionar usuarios.

**Negativas**
- Entre 1 y 2 horas más en la fase 1 (Base).
- Un servicio más que mantener y credenciales que gestionar.
- Los tests de integración son algo más lentos y necesitan PostgreSQL en marcha.

## Revisión

Si el proyecto se quedara siempre en uso personal y el mantenimiento de PostgreSQL resultara un estorbo, volver a SQLite sería sencillo gracias al patrón repositorio (`AnalysisRepository`) y a SQLAlchemy. Cualquier cambio así se registra en un ADR nuevo que sustituya a este.
