# Guía de contribución

Convenciones del proyecto para cualquier persona o agente que escriba código en este repositorio. Son obligatorias: el CI comprueba automáticamente todo lo que se puede comprobar.

## 1. Puesta en marcha

Requisitos: Ubuntu (o cualquier Linux, macOS o WSL2), [uv](https://docs.astral.sh/uv/), Docker Engine con el plugin de Compose y Git.

```bash
uv sync                       # instala Python 3.15 y las dependencias (no toca el Python del sistema)
uv run pre-commit install     # activa los ganchos de Git
uv run pytest                 # comprueba que todo funciona
```

## 2. Estilo de código

- **PEP 8**, aplicado con `ruff format` (longitud de línea: 88).
- **Reglas de ruff** activadas: `E`, `W`, `F` (básicas), `I` (orden de imports), `N` (nombres), `D` (docstrings), `UP` (sintaxis moderna), `B` (errores típicos), `S` (seguridad), `SIM` (simplificaciones), `C4` (comprensiones), `PT` (pytest), `ASYNC` (llamadas bloqueantes en código asíncrono), `RUF`.
- Las excepciones a una regla se marcan en la línea (`# noqa: S101`) **con un comentario que explique el motivo**. Nunca se desactiva una regla para todo el proyecto sin un ADR.
- **Nombres en inglés**; comentarios y docstrings en **español**.
- Sin `print`, sin código comentado y sin `TODO` sin issue asociada (`# TODO(#23): …`).

### Docstrings

- **PEP 257** con **estilo Google**, en español.
- Obligatorios en módulos, clases y funciones públicas. En funciones privadas, solo si no son evidentes.
- **Excepción en `tests/`:** las funciones no necesitan docstring porque el nombre (`test_<qué>_<condición>_<resultado>`, sección 7) debe bastar para saber qué se prueba. Si no basta, se mejora el nombre o se añade un docstring. Los módulos de tests sí lo llevan.
- Explican **qué hace y por qué**, no repiten el código. Incluyen `Args`, `Returns` y `Raises` cuando aplica.

```python
async def resolve_public_ips(hostname: str) -> list[IPAddress]:
    """Resuelve un dominio y comprueba que todas sus IPs sean públicas.

    Se validan todas las IPs devueltas (A y AAAA), no solo la primera,
    porque un atacante puede mezclar una IP pública con una privada.

    Args:
        hostname: Dominio ya normalizado (minúsculas, IDNA).

    Returns:
        Lista de IPs públicas, en el orden devuelto por el DNS.

    Raises:
        DestinationNotAllowedError: Si alguna IP no es pública.
        DNSResolutionError: Si el dominio no se puede resolver.
    """
```

## 3. Tipado

- **mypy en modo estricto**, sin errores.
- Prohibido `Any` salvo en límites con librerías sin tipos, y siempre con comentario.
- `# type: ignore` solo con el código del error (`# type: ignore[arg-type]`) y un comentario del motivo.
- Todas las entradas y salidas de la API usan **modelos Pydantic**. Los datos internos usan `dataclass(frozen=True)` o modelos Pydantic, no diccionarios sueltos.

## 4. Diseño

- **Capas separadas:** `api` (HTTP) → `scanner/service` (orquestación) → `scanner/*` (dominio) → `db` (persistencia). Una capa solo llama a la siguiente; el dominio no importa nada de FastAPI.
- **Reglas puras:** cada regla de `scanner/rules/` recibe las cabeceras y devuelve un resultado. Sin red, sin base de datos, sin estado global.
- **Interfaces con `typing.Protocol`:** el servicio depende de abstracciones (por ejemplo, `HeaderFetcher`, `AnalysisRepository`), no de httpx ni de SQLAlchemy. En los tests se sustituyen por implementaciones falsas.
- **Inyección de dependencias** con `Depends` de FastAPI para configuración, sesión de base de datos y servicio. Nada de instancias globales creadas al importar un módulo.
- **Configuración** solo con `pydantic-settings` (variables de entorno), validada al arrancar. Ningún valor configurable escrito a mano en el código; pesos y topes de puntuación en `scanner/scoring.py`.
- **Funciones pequeñas** y con una sola responsabilidad. Si una función necesita un comentario para explicar sus partes, probablemente son varias funciones.

## 5. Código asíncrono

- **Nada bloqueante dentro de una función `async`.** ruff (`ASYNC`) detecta parte de los casos; el resto se revisa a mano.
- **DNS:** se resuelve con `loop.getaddrinfo()` (asíncrono), nunca con `socket.getaddrinfo()` directamente.
- **Base de datos:** PostgreSQL con SQLAlchemy 2 en modo asíncrono y `asyncpg` (ver `docs/adr/0001-postgresql-en-lugar-de-sqlite.md`).
- **HTTP:** un único `httpx.AsyncClient` por análisis, cerrado siempre (`async with`), con `trust_env=False`.
- Los timeouts se aplican siempre; ninguna espera puede ser infinita.

## 6. Errores y logs

- **Excepciones propias del dominio** en `app/scanner/errors.py` (`DestinationNotAllowedError`, `InvalidURLError`, `FetchTimeoutError`…), que heredan de una base común.
- Se traducen a **Problem Details** en **un único sitio** (`app/api/errors.py`). Ningún endpoint construye respuestas de error a mano.
- Prohibido `except Exception:` o `except:` sin volver a lanzar. Nunca se devuelven trazas ni mensajes internos al usuario.
- **Logs estructurados en JSON** con `structlog`, con un `request_id` por petición.
- **Nunca se registran** URLs completas (solo esquema, dominio y ruta), IPs de clientes ni valores de cookies.
- Niveles: `info` para eventos normales (análisis realizado), `warning` para rechazos (destino no permitido, límite superado), `error` para fallos inesperados.

## 7. Tests

- **pytest** con `pytest-asyncio`. Estructura: `tests/unit/`, `tests/property/` y `tests/integration/`.
- **Sin Internet:** `pytest-socket` bloquea la red en todos los tests, salvo la conexión al PostgreSQL de pruebas. La red se simula con `respx` y resolutores DNS falsos.
- **Nombres descriptivos:** `test_<qué>_<condición>_<resultado>`, por ejemplo `test_hsts_without_include_subdomains_is_improvable`.
- Estructura **Preparar · Actuar · Comprobar**, con una sola idea por test.
- **Cobertura de ramas** (`--cov-branch`): mínimo 85 % en total y **100 % en `url_guard`**. El CI falla por debajo.
- **Seguridad primero:** en `url_guard` y `fetcher` se escribe el test antes que el código. Los casos obligatorios están en la sección 6.11 de la especificación.
- **Hypothesis** para las propiedades de `url_guard` (sección 6.11 de la especificación).
- **Fixtures con cabeceras reales** (anonimizadas) en `tests/fixtures/`.
- **Tests de mutación** con `mutmut` sobre `url_guard` (opcional, si da tiempo): todos los mutantes deben morir.
- Un fallo corregido lleva siempre un test que lo reproduce.

## 8. Datos y fechas

- **Migraciones con Alembic**, ejecutadas con el usuario propietario del esquema. Nunca se modifica el esquema a mano ni con `create_all`.
- La aplicación se conecta con un **usuario de permisos mínimos** (leer, insertar y borrar en sus tablas). Si una funcionalidad necesita más permisos, se discute antes en la issue.
- Los tests que no necesitan base de datos no la usan. Los de integración usan un PostgreSQL real; nunca SQLite como sustituto, porque se comporta distinto.
- **Fechas en UTC** y con zona horaria (`datetime.now(UTC)`). Nunca `datetime.now()` ni `utcnow()`.
- La URL se guarda sin *query string* ni fragmento (especificación, sección 6.8).

## 9. API

- Cada endpoint declara `response_model`, `status_code`, `summary` y `description` en español, y documenta todas sus respuestas de error.
- Los esquemas incluyen **ejemplos**: `/docs` es parte del escaparate.
- Errores con Problem Details y los códigos de la especificación (sección 4.1).

## 10. Seguridad al programar

- Todo lo que llega de fuera (URLs, cabeceras analizadas) es **contenido no fiable**: se valida al entrar y se escapa al mostrarse.
- Prohibidos `eval`, `exec`, `pickle` con datos externos y `subprocess` con `shell=True`.
- Ningún secreto en el código ni en el repositorio: solo `.env.example`. gitleaks lo comprueba en pre-commit y en CI.
- Toda dependencia nueva se justifica en el PR y pasa `pip-audit`.

## 11. Flujo de Git

- **Una rama por issue:** `tipo/numero-descripcion`, por ejemplo `feat/12-regla-hsts`.
- **Commits** pequeños, en español y con **Conventional Commits**: `tipo: descripción` (`feat`, `fix`, `test`, `docs`, `chore`, `refactor`, `ci`, `build`). Ejemplo: `feat: añade la regla de HSTS con includeSubDomains`.
- **Un PR por issue**, con la plantilla del repositorio y `Closes #12` en la descripción. Se fusiona con *squash* y solo con el CI en verde.
- **Chema revisa cada PR** antes de fusionarlo, aunque el código lo haya escrito un agente: tiene que poder explicar cada línea en una entrevista.
- Nunca se hace `push --force` a `main`.

## 12. Definición de terminado (por issue)

- [ ] Cumple los criterios de aceptación de la issue.
- [ ] Tests nuevos o actualizados, y todos pasan.
- [ ] Cobertura dentro de los mínimos de la sección 7.
- [ ] `ruff`, `mypy` y `pre-commit` sin errores.
- [ ] Docstrings y documentación actualizados (README, especificación o ADR si cambia una decisión).
- [ ] Sin `print`, código comentado ni `TODO` sin issue.
- [ ] Entrada en `CHANGELOG.md` si el cambio lo ve el usuario.

## 13. Versiones y cambios

- **Decisiones técnicas** en `docs/adr/`, numeradas (`0001-…`), con contexto, opciones, decisión y consecuencias. Un ADR aceptado no se edita: si la decisión cambia, se escribe uno nuevo que lo sustituye.
- **Versionado semántico** (`MAJOR.MINOR.PATCH`). La primera versión publicada es `v1.0.0`, con su etiqueta de Git.
- `CHANGELOG.md` con el formato de [Keep a Changelog](https://keepachangelog.com/es-ES/), en español.
