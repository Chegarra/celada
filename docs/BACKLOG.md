# Backlog · Celada

> Generado por `scripts/crear_backlog.py`. No se edita a mano: se cambia el script y se regenera.

Estimación: tiempo de Chema (explicar la tarea al agente, revisar el PR y probar). S ≈ 30 min · M ≈ 1 h · L ≈ 2 h.

## Resumen

| Milestone | Issues | P0 | P1 | P2 | Horas estimadas |
| --- | --- | --- | --- | --- | --- |
| Fase 1 · Base | 8 | 8 | 0 | 0 | 6.5 |
| Fase 2 · Seguridad de red | 6 | 5 | 1 | 0 | 8 |
| Fase 3 · Análisis | 7 | 6 | 1 | 0 | 7.5 |
| Fase 4 · API y datos | 7 | 3 | 4 | 0 | 7.5 |
| Fase 5 · Web | 4 | 3 | 1 | 0 | 3.5 |
| Fase 6 · Publicación | 5 | 3 | 2 | 0 | 4.5 |
| v1.1 | 8 | 0 | 0 | 8 | 9 |

- **Total P0:** 27.5 horas estimadas.

- **Total P1:** 10 horas estimadas.

- **Total P2:** 9 horas estimadas.

## Fase 1 · Base

*Punto de control: CI en verde y `docker compose up` funcionando.*

| Código | Issue | Área | Prioridad | Est. | Bloqueada por |
| --- | --- | --- | --- | --- | --- |
| F1-01 | Crear el proyecto Python con uv y la estructura de carpetas | infra | P0 | S | — |
| F1-02 | Configurar ruff, mypy, pytest y pre-commit | calidad | P0 | M | F1-01 |
| F1-03 | Configuración con pydantic-settings y logs con structlog | infra | P0 | S | F1-01 |
| F1-04 | App FastAPI mínima con /salud y errores Problem Details | api | P0 | M | F1-02, F1-03 |
| F1-05 | Docker Compose con la app y PostgreSQL | infra | P0 | M | F1-04 |
| F1-06 | SQLAlchemy asíncrono, Alembic y usuarios de PostgreSQL | datos | P0 | M | F1-05 |
| F1-07 | CI en GitHub Actions, Dependabot y plantilla de PR | infra | P0 | M | F1-02, F1-06 |
| F1-08 | Decidir el ADR 0006 (privilegios de Docker) y revisar los ADRs | docs | P0 | S | F1-01 |

### F1-01 · Crear el proyecto Python con uv y la estructura de carpetas

Primer commit del repositorio. Incluye la comprobación de compatibilidad con Python 3.15.

#### Criterios de aceptación

- [ ] `pyproject.toml` y `uv.lock` con Python 3.15 y todas las dependencias de la especificación (sección 3).
- [ ] Todas las dependencias se instalan con Python 3.15; si alguna falla, se usa 3.14 y se documenta en un ADR.
- [ ] Estructura de carpetas de la sección 7 (vacía donde aún no hay código).
- [ ] Se incorporan los documentos de diseño ya existentes: `README.md`, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `docs/` (especificación, decisiones, ADRs, backlog y marca).
- [ ] `LICENSE` (MIT) y `.gitignore` con `.env`.

#### Datos

- **Prioridad:** P0 · **Área:** infra
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 3, 7

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F1-02 · Configurar ruff, mypy, pytest y pre-commit

Herramientas de calidad según `CONTRIBUTING.md`.

#### Criterios de aceptación

- [ ] ruff con las reglas de `CONTRIBUTING.md` (incluidas `D` con estilo Google, `S` y `ASYNC`).
- [ ] mypy en modo estricto.
- [ ] pytest con pytest-asyncio, cobertura de ramas (mínimo 85 %) y pytest-socket bloqueando la red.
- [ ] pre-commit con ruff, mypy y gitleaks; `uv run pre-commit run --all-files` pasa.

#### Datos

- **Prioridad:** P0 · **Área:** calidad
- **Estimación:** M (1 h)
- **Especificación:** sección 3
- **Bloqueada por:** F1-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F1-03 · Configuración con pydantic-settings y logs con structlog

Configuración validada al arrancar y logs en JSON.

#### Criterios de aceptación

- [ ] `app/config.py` con pydantic-settings; `.env.example` con todas las variables y valores de ejemplo.
- [ ] structlog con salida JSON y `request_id` por petición.
- [ ] Los logs nunca incluyen URLs completas, IPs de clientes ni cookies (test que lo comprueba).

#### Datos

- **Prioridad:** P0 · **Área:** infra
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 6.8
- **Bloqueada por:** F1-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F1-04 · App FastAPI mínima con /salud y errores Problem Details

Esqueleto de la API y manejo de errores unificado.

#### Criterios de aceptación

- [ ] `GET /api/v1/salud` devuelve `200` con `{"estado": "ok"}`.
- [ ] Manejador único de errores en `app/api/errors.py` con `application/problem+json`.
- [ ] Los errores de validación de FastAPI se devuelven como `422` en formato Problem Details.
- [ ] Tests de integración de ambos casos.

#### Datos

- **Prioridad:** P0 · **Área:** api
- **Estimación:** M (1 h)
- **Especificación:** sección 4.1, 4.2
- **Bloqueada por:** F1-02, F1-03

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F1-05 · Docker Compose con la app y PostgreSQL

Ejecución en el PC con `docker compose up`, endurecida.

#### Criterios de aceptación

- [ ] Dockerfile multietapa con usuario sin privilegios.
- [ ] App publicada solo en `127.0.0.1:8000`; sistema de archivos de solo lectura, `cap_drop: ALL` y `no-new-privileges`.
- [ ] PostgreSQL sin puerto publicado, en red interna (`internal: true`), con volumen y `healthcheck`.
- [ ] La app espera a que PostgreSQL esté listo; credenciales desde `.env`.

#### Datos

- **Prioridad:** P0 · **Área:** infra
- **Estimación:** M (1 h)
- **Especificación:** sección 9.1
- **Bloqueada por:** F1-04

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F1-06 · SQLAlchemy asíncrono, Alembic y usuarios de PostgreSQL

Acceso a datos con mínimo privilegio.

#### Criterios de aceptación

- [ ] SQLAlchemy 2 en modo asíncrono con asyncpg y sesión inyectada con `Depends`.
- [ ] Alembic configurado; las migraciones se ejecutan con el usuario propietario del esquema.
- [ ] Usuario de la app que solo puede leer, insertar y borrar en sus tablas (test que comprueba que no puede crear ni borrar tablas).
- [ ] Paso de migración al arrancar con Docker Compose.

#### Datos

- **Prioridad:** P0 · **Área:** datos
- **Estimación:** M (1 h)
- **Especificación:** sección 9.1; ADR 0001
- **Bloqueada por:** F1-05

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F1-07 · CI en GitHub Actions, Dependabot y plantilla de PR

Integración continua visible en el repositorio.

#### Criterios de aceptación

- [ ] Workflow con ruff, mypy, pytest (con PostgreSQL como servicio), pip-audit, gitleaks y build de la imagen.
- [ ] El CI falla si la cobertura baja del mínimo.
- [ ] `dependabot.yml` para Python, GitHub Actions y Docker.
- [ ] `.github/pull_request_template.md` con la definición de terminado de `CONTRIBUTING.md`.

#### Datos

- **Prioridad:** P0 · **Área:** infra
- **Estimación:** M (1 h)
- **Especificación:** sección 6.9
- **Bloqueada por:** F1-02, F1-06

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F1-08 · Decidir el ADR 0006 (privilegios de Docker) y revisar los ADRs

Los ADRs 0001 a 0012 se escribieron en la fase de diseño; el 0006 quedó pendiente.

#### Criterios de aceptación

- [ ] ADR 0006 decidido (Docker rootless o riesgo asumido) y con estado «Aceptada».
- [ ] Los ADRs reflejan cómo se ha montado el entorno; si algo cambió, hay un ADR nuevo que lo sustituye.
- [ ] `docs/DECISIONES.md` actualizado.

#### Datos

- **Prioridad:** P0 · **Área:** docs
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 9.1; ADR 0006
- **Bloqueada por:** F1-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

## Fase 2 · Seguridad de red

*Punto de control: no se avanza sin la protección SSRF completa y con sus tests. Se compara lo estimado con lo real y se replanifica.*

| Código | Issue | Área | Prioridad | Est. | Bloqueada por |
| --- | --- | --- | --- | --- | --- |
| F2-01 | Prueba de concepto: httpx con IP fijada, Host y SNI correctos | seguridad | P0 | M | F1-02 |
| F2-02 | url_guard: validación de la URL (tests primero) | seguridad | P0 | M | F1-02 |
| F2-03 | url_guard: resolución DNS asíncrona y validación de todas las IPs (tests primero) | seguridad | P0 | L | F2-02 |
| F2-04 | fetcher: transporte con IP fijada, timeouts y solo cabeceras | seguridad | P0 | L | F2-01, F2-03 |
| F2-05 | fetcher: redirecciones revalidadas y comprobación http → https | seguridad | P0 | M | F2-04 |
| F2-06 | Tests de propiedades con Hypothesis para url_guard | calidad | P1 | M | F2-03 |

### F2-01 · Prueba de concepto: httpx con IP fijada, Host y SNI correctos

Riesgo técnico principal, atacado primero. Tiempo máximo: 2 horas.

#### Criterios de aceptación

- [ ] Demostración (test o script) de una petición HTTPS a una IP ya resuelta, con `Host` y SNI del dominio y certificado validado.
- [ ] Si no se consigue en 2 horas, se para y se documenta el plan B en un ADR antes de seguir.

#### Datos

- **Prioridad:** P0 · **Área:** seguridad
- **Estimación:** M (1 h)
- **Especificación:** sección 6.2
- **Bloqueada por:** F1-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F2-02 · url_guard: validación de la URL (tests primero)

Validación de la URL antes de cualquier resolución DNS.

#### Criterios de aceptación

- [ ] Solo `http`/`https`, puertos 80 y 443, sin credenciales y con un máximo de 2048 caracteres.
- [ ] Dominio normalizado (minúsculas, IDNA).
- [ ] Rechazo de IPs en formatos numéricos no estándar (decimal, octal, hexadecimal, abreviado).
- [ ] Tests escritos antes que el código, con los casos de la sección 6.11 que aplican; cobertura del 100 %.

#### Datos

- **Prioridad:** P0 · **Área:** seguridad
- **Estimación:** M (1 h)
- **Especificación:** sección 6.1, 6.11
- **Bloqueada por:** F1-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F2-03 · url_guard: resolución DNS asíncrona y validación de todas las IPs (tests primero)

Núcleo de la protección contra SSRF.

#### Criterios de aceptación

- [ ] Resolución con `loop.getaddrinfo()`; se validan todas las IPs A y AAAA.
- [ ] Se rechazan las redes de la sección 6.2, incluidas IPv4 mapeada, NAT64, 6to4 y Teredo (validando la IPv4 incrustada).
- [ ] Un dominio que resuelve a una IP pública y a una privada se rechaza.
- [ ] Tests con resolutor DNS simulado; cobertura del 100 % en `url_guard`.

#### Datos

- **Prioridad:** P0 · **Área:** seguridad
- **Estimación:** L (2 h)
- **Especificación:** sección 6.2, 6.11
- **Bloqueada por:** F2-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F2-04 · fetcher: transporte con IP fijada, timeouts y solo cabeceras

Cliente HTTP seguro basado en la prueba de concepto.

#### Criterios de aceptación

- [ ] Conexión a la IP validada con `Host` y SNI correctos; sin volver a resolver el DNS.
- [ ] `trust_env=False` (test que comprueba que se ignoran `HTTP_PROXY` y `HTTPS_PROXY`).
- [ ] Timeouts de 5 s de conexión y 10 s en total; lectura en streaming de solo las cabeceras, con un máximo de 1 MB.
- [ ] `User-Agent` de la sección 6.3.

#### Datos

- **Prioridad:** P0 · **Área:** seguridad
- **Estimación:** L (2 h)
- **Especificación:** sección 6.2, 6.3
- **Bloqueada por:** F2-01, F2-03

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F2-05 · fetcher: redirecciones revalidadas y comprobación http → https

Cada salto se valida igual que la URL original.

#### Criterios de aceptación

- [ ] Máximo 5 redirecciones; cada una pasa por `url_guard`.
- [ ] Test: redirección de una web pública a una IP privada → destino no permitido.
- [ ] Petición adicional a `http://` cuando hace falta; máximo 12 peticiones por análisis.

#### Datos

- **Prioridad:** P0 · **Área:** seguridad
- **Estimación:** M (1 h)
- **Especificación:** sección 6.2, 6.3
- **Bloqueada por:** F2-04

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F2-06 · Tests de propiedades con Hypothesis para url_guard

Miles de entradas generadas automáticamente.

#### Criterios de aceptación

- [ ] Ninguna IP no global se acepta, en ningún formato.
- [ ] Ninguna URL con esquema, puerto o credenciales no permitidos se acepta.
- [ ] La validación nunca lanza una excepción no controlada.

#### Datos

- **Prioridad:** P1 · **Área:** calidad
- **Estimación:** M (1 h)
- **Especificación:** sección 6.11
- **Bloqueada por:** F2-03

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

## Fase 3 · Análisis

*Punto de control: una URL simulada produce un informe completo en los tests.*

| Código | Issue | Área | Prioridad | Est. | Bloqueada por |
| --- | --- | --- | --- | --- | --- |
| F3-01 | Interfaz de reglas y módulo de puntuación | reglas | P0 | M | F1-02 |
| F3-02 | Reglas de HTTPS y HSTS | reglas | P0 | S | F3-01 |
| F3-03 | Regla de CSP con sus matices | reglas | P0 | L | F3-01 |
| F3-04 | Reglas de clickjacking, X-Content-Type-Options, Referrer-Policy y Permissions-Policy | reglas | P0 | M | F3-01 |
| F3-05 | Reglas de cookies, exposición de información, COOP y X-XSS-Protection | reglas | P0 | M | F3-01 |
| F3-06 | Servicio de análisis (sin persistencia) | reglas | P0 | M | F2-05, F3-02, F3-03, F3-04, F3-05 |
| F3-07 | Correcciones listas para copiar para nginx | reglas | P1 | M | F3-02, F3-03, F3-04, F3-05 |

### F3-01 · Interfaz de reglas y módulo de puntuación

Base común para todas las reglas.

#### Criterios de aceptación

- [ ] Interfaz común de regla y modelos de resultado (estado, valor, puntos, explicación, recomendación, referencia).
- [ ] `scoring.py` con pesos, umbrales de nota, topes y bonus en un único módulo.
- [ ] La puntuación nunca baja de 0; el tope «sin HTTPS → máximo D» funciona.
- [ ] Tests de la puntuación y de los topes.

#### Datos

- **Prioridad:** P0 · **Área:** reglas
- **Estimación:** M (1 h)
- **Especificación:** sección 5.3, 5.4, 5.5, 5.6
- **Bloqueada por:** F1-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F3-02 · Reglas de HTTPS y HSTS

Incluye el bonus de `preload`.

#### Criterios de aceptación

- [ ] Casos correcto, mejorable y ausente según la tabla de la sección 5.1.
- [ ] HSTS no aplica sin HTTPS.
- [ ] Bonus informativo con `preload`.

#### Datos

- **Prioridad:** P0 · **Área:** reglas
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 5.1, 5.4
- **Bloqueada por:** F3-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F3-03 · Regla de CSP con sus matices

La regla más compleja.

#### Criterios de aceptación

- [ ] `unsafe-inline` no resta si hay nonce, hash o `strict-dynamic`.
- [ ] `Report-Only` como única CSP cuenta como ausente, con mensaje propio.
- [ ] Varias cabeceras CSP se evalúan en conjunto.
- [ ] Aviso en `limitaciones` sobre CSP en `<meta>` cuando falta la cabecera.

#### Datos

- **Prioridad:** P0 · **Área:** reglas
- **Estimación:** L (2 h)
- **Especificación:** sección 5.1, 5.2
- **Bloqueada por:** F3-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F3-04 · Reglas de clickjacking, X-Content-Type-Options, Referrer-Policy y Permissions-Policy

Reglas sencillas, una por módulo.

#### Criterios de aceptación

- [ ] `ALLOW-FROM` se trata como ausente; `frame-ancestors` en la CSP cuenta como protección.
- [ ] Casos correcto, mejorable y ausente de cada regla según la sección 5.1.

#### Datos

- **Prioridad:** P0 · **Área:** reglas
- **Estimación:** M (1 h)
- **Especificación:** sección 5.1
- **Bloqueada por:** F3-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F3-05 · Reglas de cookies, exposición de información, COOP y X-XSS-Protection

Incluye el bonus de `__Host-` y los máximos por regla.

#### Criterios de aceptación

- [ ] Cookies: −2 por falta de `SameSite` y −5 por falta de `Secure` o `HttpOnly`, con un máximo de −15.
- [ ] Exposición de información: máximo −10; `Server` sin versión no resta.
- [ ] COOP y X-XSS-Protection solo informativos.

#### Datos

- **Prioridad:** P0 · **Área:** reglas
- **Estimación:** M (1 h)
- **Especificación:** sección 5.1, 5.4
- **Bloqueada por:** F3-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F3-06 · Servicio de análisis (sin persistencia)

Orquesta validar → pedir → evaluar → puntuar.

#### Criterios de aceptación

- [ ] El servicio depende de interfaces (`Protocol`), no de httpx.
- [ ] Test: una URL simulada produce un informe completo con todos los campos de la sección 4.3 que aplican.
- [ ] Las excepciones del dominio llegan tipadas al llamador.

#### Datos

- **Prioridad:** P0 · **Área:** reglas
- **Estimación:** M (1 h)
- **Especificación:** sección 4.3, 7
- **Bloqueada por:** F2-05, F3-02, F3-03, F3-04, F3-05

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F3-07 · Correcciones listas para copiar para nginx

Línea de configuración para cada fallo.

#### Criterios de aceptación

- [ ] Cada regla con fallo incluye `correcciones.nginx`.
- [ ] Los valores recomendados coinciden con los de la recomendación.
- [ ] Tests de cada corrección.

#### Datos

- **Prioridad:** P1 · **Área:** reglas
- **Estimación:** M (1 h)
- **Especificación:** sección 4.3
- **Bloqueada por:** F3-02, F3-03, F3-04, F3-05

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

## Fase 4 · API y datos

*Punto de control: el análisis completo funciona por API.*

| Código | Issue | Área | Prioridad | Est. | Bloqueada por |
| --- | --- | --- | --- | --- | --- |
| F4-01 | Modelo y repositorio de análisis en PostgreSQL | datos | P0 | M | F1-06 |
| F4-02 | Endpoints POST /analisis y GET /analisis/{id} | api | P0 | M | F3-06, F4-01 |
| F4-03 | Tests de integración de extremo a extremo | calidad | P0 | M | F4-02 |
| F4-04 | Historial por URL y evolución | api | P1 | M | F4-02 |
| F4-05 | Retención de 90 días con borrado automático configurable | datos | P1 | S | F4-01 |
| F4-06 | Límite por IP, límite por destino y caché | seguridad | P1 | L | F4-02 |
| F4-07 | Exportación JSON y HTML | api | P1 | M | F4-02 |

### F4-01 · Modelo y repositorio de análisis en PostgreSQL

Persistencia detrás de una interfaz.

#### Criterios de aceptación

- [ ] `AnalysisRepository` como `Protocol` e implementación con SQLAlchemy asíncrono.
- [ ] Migración de Alembic para la tabla de análisis.
- [ ] La URL se guarda sin query ni fragmento (test).
- [ ] Fechas en UTC con zona horaria.

#### Datos

- **Prioridad:** P0 · **Área:** datos
- **Estimación:** M (1 h)
- **Especificación:** sección 6.8
- **Bloqueada por:** F1-06

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F4-02 · Endpoints POST /analisis y GET /analisis/{id}

Primer uso real del escáner por API.

#### Criterios de aceptación

- [ ] Respuestas y códigos de error de las secciones 4.1 y 4.2.
- [ ] `response_model`, descripciones en español y ejemplos en `/docs`.
- [ ] `403` con «Destino no permitido» sin detalles internos.

#### Datos

- **Prioridad:** P0 · **Área:** api
- **Estimación:** M (1 h)
- **Especificación:** sección 4.1, 4.2, 4.3
- **Bloqueada por:** F3-06, F4-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F4-03 · Tests de integración de extremo a extremo

La API completa con respx y PostgreSQL real.

#### Criterios de aceptación

- [ ] Casos de éxito, `422`, `403` (incluida la redirección a una IP privada), `502` y `504`.
- [ ] Ningún test sale a Internet.
- [ ] Cobertura total del 85 % o más.

#### Datos

- **Prioridad:** P0 · **Área:** calidad
- **Estimación:** M (1 h)
- **Especificación:** sección 6.11
- **Bloqueada por:** F4-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F4-04 · Historial por URL y evolución

Comparación con el análisis anterior.

#### Criterios de aceptación

- [ ] `GET /api/v1/analisis?url=…&limite=10`, del más reciente al más antiguo.
- [ ] Campo `evolucion` con nota y puntuación anteriores y comprobaciones que mejoran o empeoran.

#### Datos

- **Prioridad:** P1 · **Área:** api
- **Estimación:** M (1 h)
- **Especificación:** sección 4.2, 4.3
- **Bloqueada por:** F4-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F4-05 · Retención de 90 días con borrado automático configurable

Política de privacidad aplicada.

#### Criterios de aceptación

- [ ] `RETENCION_DIAS=90` y `BORRADO_AUTOMATICO=true` por defecto.
- [ ] Los análisis caducados se borran; desactivable por configuración (tests de ambos casos).

#### Datos

- **Prioridad:** P1 · **Área:** datos
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 6.8
- **Bloqueada por:** F4-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F4-06 · Límite por IP, límite por destino y caché

Obligatorio antes de cualquier exposición pública.

#### Criterios de aceptación

- [ ] 10 análisis por minuto por IP y 10 análisis reales por hora por dominio (configurables).
- [ ] `429` con `Retry-After`.
- [ ] Caché de 5 minutos: `200` con `desde_cache: true`.
- [ ] `X-Forwarded-For` solo se usa con proxies de confianza configurados.

#### Datos

- **Prioridad:** P1 · **Área:** seguridad
- **Estimación:** L (2 h)
- **Especificación:** sección 6.3, 6.4
- **Bloqueada por:** F4-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F4-07 · Exportación JSON y HTML

Informe descargable y seguro.

#### Criterios de aceptación

- [ ] `GET /api/v1/analisis/{id}/exportar?formato=html|json` con `Content-Disposition: attachment`.
- [ ] HTML con Jinja2 y escape automático, autocontenido, sin scripts y con CSP en `<meta>`.
- [ ] Tests de escape con cabeceras maliciosas.

#### Datos

- **Prioridad:** P1 · **Área:** api
- **Estimación:** M (1 h)
- **Especificación:** sección 4.2, 6.7
- **Bloqueada por:** F4-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

## Fase 5 · Web

*Punto de control: la versión es usable de principio a fin.*

| Código | Issue | Área | Prioridad | Est. | Bloqueada por |
| --- | --- | --- | --- | --- | --- |
| F5-01 | Página web: estructura, estilos e identidad de Kodix | web | P0 | M | F1-04 |
| F5-02 | Página web: análisis interactivo con JavaScript | web | P0 | M | F5-01, F4-02 |
| F5-03 | Cabeceras de seguridad propias con nota A | seguridad | P0 | S | F3-06, F5-01 |
| F5-04 | Página web: filtros, detalle, correcciones, evolución y exportación | web | P1 | M | F5-02, F3-07, F4-04, F4-07 |

### F5-01 · Página web: estructura, estilos e identidad de Kodix

Se puede hacer en paralelo, con un JSON de ejemplo.

#### Criterios de aceptación

- [ ] HTML, CSS y tipografías servidos por el propio servicio; nada en línea ni de CDN.
- [ ] Colores de Kodix, tema claro y oscuro, adaptada al móvil.
- [ ] Accesible: etiquetas, contraste, teclado y `aria-live`.
- [ ] Pie con autor, enlace al código, uso responsable y privacidad.

#### Datos

- **Prioridad:** P0 · **Área:** web
- **Estimación:** M (1 h)
- **Especificación:** sección 8
- **Bloqueada por:** F1-04

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F5-02 · Página web: análisis interactivo con JavaScript

La página llama a la API y muestra el resultado.

#### Criterios de aceptación

- [ ] Formulario, estado de carga y mensajes claros para cada código de error.
- [ ] Nota grande con color, puntuación, tope aplicado y una tarjeta por comprobación.
- [ ] Los valores externos se insertan siempre con `textContent`.
- [ ] `<noscript>` con enlace a `/docs`.

#### Datos

- **Prioridad:** P0 · **Área:** web
- **Estimación:** M (1 h)
- **Especificación:** sección 8.1, 8.2
- **Bloqueada por:** F5-01, F4-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F5-03 · Cabeceras de seguridad propias con nota A

El servicio predica con el ejemplo.

#### Criterios de aceptación

- [ ] El servicio envía todas las cabeceras que recomienda, con CSP estricta (`script-src 'self'`).
- [ ] Test que pasa las cabeceras de `/` y `/api/v1/salud` por las reglas y exige una A.

#### Datos

- **Prioridad:** P0 · **Área:** seguridad
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 6.6
- **Bloqueada por:** F3-06, F5-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F5-04 · Página web: filtros, detalle, correcciones, evolución y exportación

Funciones P1 en la página.

#### Criterios de aceptación

- [ ] Filtro por estado y tarjetas desplegables.
- [ ] Botón «Copiar» de la corrección para nginx.
- [ ] Evolución «Antes · Ahora» y botones de exportación HTML y JSON.

#### Datos

- **Prioridad:** P1 · **Área:** web
- **Estimación:** M (1 h)
- **Especificación:** sección 8.1
- **Bloqueada por:** F5-02, F3-07, F4-04, F4-07

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

## Fase 6 · Publicación

*Punto de control: versión v1.0.0 publicada en GitHub.*

| Código | Issue | Área | Prioridad | Est. | Bloqueada por |
| --- | --- | --- | --- | --- | --- |
| F6-01 | README completo | docs | P0 | M | F5-02 |
| F6-02 | Modelo de amenazas completo | docs | P1 | S | — |
| F6-03 | Calibración frente a Mozilla HTTP Observatory | calidad | P1 | L | F3-06 |
| F6-04 | CHANGELOG, etiqueta v1.0.0 y release | infra | P0 | S | F6-01 |
| F6-05 | Ficha de Kodix y publicación en LinkedIn | docs | P0 | S | F6-04 |

### F6-01 · README completo

Lo primero que verá un reclutador.

#### Criterios de aceptación

- [ ] Todos los puntos de la sección 10 que apliquen a lo construido.
- [ ] Captura o GIF de la página.
- [ ] Solo describe funciones que existen de verdad.

#### Datos

- **Prioridad:** P0 · **Área:** docs
- **Estimación:** M (1 h)
- **Especificación:** sección 10
- **Bloqueada por:** F5-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F6-02 · Modelo de amenazas completo

Versión completa de `docs/MODELO_AMENAZAS.md`.

#### Criterios de aceptación

- [ ] Parte del borrador de la sección 6.10 y refleja solo las protecciones implementadas.
- [ ] Enlazado desde el README.

#### Datos

- **Prioridad:** P1 · **Área:** docs
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 6.10

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F6-03 · Calibración frente a Mozilla HTTP Observatory

Comprobar que la puntuación tiene sentido.

#### Criterios de aceptación

- [ ] `scripts/calibracion.py` con unas 20 webs variadas (se ejecuta a mano, no en los tests).
- [ ] `docs/CALIBRACION.md` con diferencias y su motivo, publicadas de forma agregada o anonimizada.
- [ ] Pesos ajustados si alguna diferencia no está justificada.

#### Datos

- **Prioridad:** P1 · **Área:** calidad
- **Estimación:** L (2 h)
- **Especificación:** sección 5.7
- **Bloqueada por:** F3-06

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F6-04 · CHANGELOG, etiqueta v1.0.0 y release

Cierre de la versión 1.0.

#### Criterios de aceptación

- [ ] Todas las issues P0 cerradas y la definición de terminado (sección 12) revisada.
- [ ] `CHANGELOG.md` con formato Keep a Changelog.
- [ ] Etiqueta `v1.0.0` y release en GitHub.
- [ ] Comparación de estimaciones y tiempo real anotada en `docs/DIARIO.md`.

#### Datos

- **Prioridad:** P0 · **Área:** infra
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 12
- **Bloqueada por:** F6-01

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### F6-05 · Ficha de Kodix y publicación en LinkedIn

Escaparate del proyecto.

#### Criterios de aceptación

- [ ] Ficha publicada en la web de Kodix con los textos de la sección 13 y «Lo que aprendí» real (a partir de `DIARIO.md`).
- [ ] Publicación en LinkedIn con la estructura de la sección 14.

#### Datos

- **Prioridad:** P0 · **Área:** docs
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 13, 14
- **Bloqueada por:** F6-04

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

## v1.1

*Lo que no entra en la versión 1.0: hoja de ruta visible.*

| Código | Issue | Área | Prioridad | Est. | Bloqueada por |
| --- | --- | --- | --- | --- | --- |
| V11-01 | Exportación en PDF y enlace permanente al informe | web | P2 | M | F5-02 |
| V11-02 | Insignia SVG con la nota | api | P2 | S | F4-02 |
| V11-03 | Correcciones para Apache, Caddy, _headers y helmet | reglas | P2 | M | F3-07 |
| V11-04 | Tests de mutación con mutmut sobre url_guard | calidad | P2 | M | F2-03 |
| V11-05 | Trivy y SBOM en el CI | infra | P2 | S | F1-07 |
| V11-06 | Firewall de salida en local | seguridad | P2 | M | F1-05 |
| V11-07 | Demo pública en un VPS | infra | P2 | L | F4-06, F6-04 |
| V11-08 | CLI y GitHub Action | infra | P2 | L | F4-02 |

### V11-01 · Exportación en PDF y enlace permanente al informe

PDF con estilos de impresión del navegador y `/informe/{id}`.

#### Criterios de aceptación

- [ ] Botón «Descargar PDF» con `@media print`.
- [ ] `/informe/{id}` muestra ese informe y se puede copiar el enlace.

#### Datos

- **Prioridad:** P2 · **Área:** web
- **Estimación:** M (1 h)
- **Especificación:** sección 4.2, 8.1
- **Bloqueada por:** F5-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### V11-02 · Insignia SVG con la nota

Solo muestra el último análisis guardado; nunca lanza uno nuevo.

#### Criterios de aceptación

- [ ] `GET /api/v1/insignia?url=…` con «sin analizar» si no hay análisis.
- [ ] Todo el texto del SVG escapado (test).

#### Datos

- **Prioridad:** P2 · **Área:** api
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 4.2, 6.7
- **Bloqueada por:** F4-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### V11-03 · Correcciones para Apache, Caddy, _headers y helmet

Más servidores en el selector de la página.

#### Criterios de aceptación

- [ ] Corrección por servidor en cada regla, con tests.

#### Datos

- **Prioridad:** P2 · **Área:** reglas
- **Estimación:** M (1 h)
- **Especificación:** sección 4.3
- **Bloqueada por:** F3-07

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### V11-04 · Tests de mutación con mutmut sobre url_guard

Comprobar que los tests detectan de verdad los fallos.

#### Criterios de aceptación

- [ ] Todos los mutantes de `url_guard` mueren, o los supervivientes están justificados.

#### Datos

- **Prioridad:** P2 · **Área:** calidad
- **Estimación:** M (1 h)
- **Bloqueada por:** F2-03

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### V11-05 · Trivy y SBOM en el CI

Escaneo de la imagen Docker.

#### Criterios de aceptación

- [ ] El CI falla con vulnerabilidades críticas o altas con corrección disponible.
- [ ] SBOM de la imagen como artefacto del CI.

#### Datos

- **Prioridad:** P2 · **Área:** infra
- **Estimación:** S (unos 30 min)
- **Especificación:** sección 6.9
- **Bloqueada por:** F1-07

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### V11-06 · Firewall de salida en local

Defensa en profundidad por si fallara `url_guard`.

#### Criterios de aceptación

- [ ] `scripts/firewall_salida.sh` aplica y quita reglas en `DOCKER-USER` contra redes privadas, link-local y metadatos, dejando pasar el DNS.
- [ ] Documentado en el README.

#### Datos

- **Prioridad:** P2 · **Área:** seguridad
- **Estimación:** M (1 h)
- **Especificación:** sección 9.1
- **Bloqueada por:** F1-05

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### V11-07 · Demo pública en un VPS

Solo con límites y caché activos (F4-06).

#### Criterios de aceptación

- [ ] `docker-compose.prod.yml` con Caddy y HTTPS automático.
- [ ] VPS endurecido según la sección 9.2.
- [ ] La demo saca una A analizándose a sí misma.

#### Datos

- **Prioridad:** P2 · **Área:** infra
- **Estimación:** L (2 h)
- **Especificación:** sección 9.2
- **Bloqueada por:** F4-06, F6-04

La definición de terminado está en `CONTRIBUTING.md`, sección 12.

### V11-08 · CLI y GitHub Action

Hacer fallar un CI si la nota baja de un umbral.

#### Criterios de aceptación

- [ ] CLI que analiza una URL y devuelve un código de salida según la nota mínima.
- [ ] GitHub Action que usa la CLI.

#### Datos

- **Prioridad:** P2 · **Área:** infra
- **Estimación:** L (2 h)
- **Especificación:** sección 2
- **Bloqueada por:** F4-02

La definición de terminado está en `CONTRIBUTING.md`, sección 12.
