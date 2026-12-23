# Changelog

Los cambios de Celada, con el formato de [Keep a Changelog](https://keepachangelog.com/es-ES/) y [versionado semántico](https://semver.org/lang/es/).

## [Sin publicar]

Nada todavía. La versión 1.1 prevé la exportación en PDF y el enlace permanente a cada informe, la insignia SVG, correcciones para más servidores, tests de mutación, Trivy y SBOM en el CI, un firewall de salida y una CLI con GitHub Action (ver [`docs/BACKLOG.md`](docs/BACKLOG.md)).

## [1.0.0] - 2026-12-23

Primera versión publicada: una API y una página web que analizan las cabeceras HTTP de seguridad de una URL y le ponen nota de la A a la F.

### Añadido

- **Análisis** (`POST /api/v1/analisis`): hasta 12 peticiones GET sin descargar el cuerpo, siguiendo las redirecciones, con una nota de la A a la F y una puntuación de 0 a 100.
- **Nueve comprobaciones:** HTTPS, `Strict-Transport-Security`, `Content-Security-Policy` (con los matices de nonce, hash, `strict-dynamic` y `Report-Only`), protección contra *clickjacking*, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, cookies y exposición de información. Cada una explica qué significa, cómo corregirla y da la configuración para nginx lista para copiar.
- **Topes de nota** (sin HTTPS, como máximo una D) y bonus informativos que no suman puntos (HSTS con `preload`, cookies `__Host-` y COOP `same-origin`).
- **Historial y evolución** respecto al análisis anterior de la misma URL (`GET /api/v1/analisis?url=…` y `GET /api/v1/analisis/{id}`).
- **Exportación** del informe en HTML y JSON (`GET /api/v1/analisis/{id}/exportar`).
- **Página web** (`GET /`) con análisis interactivo, filtros, detalle de cada comprobación, botón de copiar, evolución y exportación; sin dependencias externas.
- `GET /api/v1/salud` para comprobar que el servicio está en marcha y errores en formato Problem Details (RFC 9457).
- **PostgreSQL** con un usuario de permisos mínimos para la app (leer, insertar y borrar) y otro propietario para las migraciones con Alembic; `docker compose up` arranca todo.
- **Límites de uso:** 10 análisis por minuto por IP y 10 por hora por dominio, y una caché de 5 minutos.
- **Retención:** borrado automático de los análisis a los 90 días, configurable.
- **Calibración** con Mozilla HTTP Observatory en 22 webs públicas, con resultados anonimizados ([`docs/CALIBRACION.md`](docs/CALIBRACION.md)) y el script manual `scripts/calibracion.py`.
- Documentación: README, [especificación](docs/ESPECIFICACION.md), [modelo de amenazas](docs/MODELO_AMENAZAS.md), [registro de decisiones](docs/DECISIONES.md) y 14 ADR.

### Seguridad

- **Protección contra SSRF:** se validan todas las IPs de un dominio, se rechazan las internas y las escritas en formatos no estándar, solo se aceptan `http` y `https` en los puertos 80 y 443 y sin credenciales en la URL, y cada redirección se valida igual que la original.
- **Contra el DNS rebinding:** la conexión se hace a la IP ya validada, con `Host` y SNI originales.
- **El propio servicio saca una A** analizándose a sí mismo: envía CSP estricta, HSTS, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP y CORP en todas sus respuestas, y un test lo comprueba. `/docs` y `/redoc` llevan una CSP más laxa porque cargan Swagger UI y ReDoc desde un CDN.
- **Privacidad:** la URL se guarda sin parámetros ni fragmento, no se guardan los valores de las cookies ni la IP del usuario, y los logs no incluyen URLs completas.
- **Cadena de suministro:** gitleaks en pre-commit y en el CI, `pip-audit` y Dependabot, y acciones de GitHub fijadas por hash.
- **Contenedor endurecido:** usuario sin privilegios, sistema de archivos de solo lectura, sin capacidades y puerto publicado solo en `127.0.0.1`; PostgreSQL sin puertos publicados ni salida a Internet.

### Limitaciones conocidas

- Está pensada para ejecutarse **en el propio equipo**, no para exponerla a Internet: no tiene autenticación y los límites de uso se llevan en memoria, por lo que debe ejecutarse con un solo proceso.
- La exportación en **PDF** y el enlace permanente a cada informe no están todavía.
- Las correcciones listas para copiar son solo para nginx.
- No se descarga el cuerpo de la página, así que una CSP definida en una etiqueta `<meta>` no se detecta.
- Una web con sistema antibots puede devolver una página de protección y recibir una nota que no es la suya ([calibración](docs/CALIBRACION.md)).

[Sin publicar]: https://github.com/Chegarra/celada/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Chegarra/celada/releases/tag/v1.0.0
