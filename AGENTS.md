# AGENTS.md · Celada

Instrucciones para agentes de programación (Claude Code, Copilot, Codex, Cursor…). Responde siempre en **español**.

Antes de escribir código, lee por este orden:
1. Este archivo.
2. `CONTRIBUTING.md`: convenciones de código, tests, Git y definición de terminado. **Son obligatorias.**
3. `docs/ESPECIFICACION.md`: qué hay que construir.
4. La issue de GitHub en la que estés trabajando.

Si algo no está claro o la especificación no lo cubre, **pregunta a Chema antes de inventarlo**.

## Quién y para qué

- **Autor:** Chema Segarra (José María Segarra Orenga), La Vall d'Uixó. GitHub: [Chegarra](https://github.com/Chegarra). LinkedIn: [chegarra](https://www.linkedin.com/in/chegarra).
- **Perfil:** Senior Python Backend Developer. Ingeniero informático (UPV) con más de 8 años desarrollando software y más de 6 en backend con Python (FastAPI, Flask, microservicios con Docker y RabbitMQ, pipelines ETL). Formación reciente en IA y Big Data, y actualmente en Ciberseguridad.
- **Kodix** es su *fábrica de ideas*: cada una o dos semanas publica un proyecto pequeño, terminado y con su código abierto. La web de Kodix (otro repositorio: Node.js + Express + MySQL) tiene una ficha por proyecto.
- **El objetivo real** es conseguir empleo como backend senior. Este es **el primer proyecto de Kodix** y lo revisarán personas de RRHH y responsables técnicos. **La calidad del código y del repositorio es tan importante como la funcionalidad.**
- Proyecto **personal y no comercial**, que se ejecuta en el PC de Chema (Ubuntu Desktop) con Docker Compose.

## Qué es este proyecto

**Celada** (el casco que protege la cabeza; aquí, las *headers* de cada respuesta HTTP) es una **API en Python + FastAPI** que recibe una URL, hace las peticiones GET necesarias a esa web (como máximo 12, sin descargar el cuerpo), analiza sus **cabeceras HTTP de seguridad** y devuelve una **nota de la A a la F**, con explicación, recomendación y configuración lista para copiar en cada comprobación. Incluye una página web interactiva con exportación en HTML, JSON y PDF.

## Comandos

> Verifícalos al crear el proyecto y corrige esta sección si algo cambia.

```bash
cp .env.example .env                      # credenciales locales (una vez; .env nunca se sube)
uv sync                                   # instalar Python 3.15 y dependencias
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db   # PostgreSQL para desarrollo y tests (solo en 127.0.0.1)
uv run pre-commit install                 # activar los ganchos de Git (una vez)
uv run uvicorn app.main:create_app --factory --reload   # arrancar en local (http://127.0.0.1:8000)
BD_USUARIO=celada_owner BD_CLAVE=<BD_CLAVE_PROPIETARIO de .env> uv run alembic upgrade head   # migraciones, siempre como propietario
uv run pytest                             # tests con cobertura (los del JavaScript necesitan Node.js)
uv run ruff check . && uv run ruff format --check .   # lint y formato
uv run mypy                               # tipos (modo estricto)
uv run pre-commit run --all-files         # todas las comprobaciones de pre-commit
uv run pip-audit                          # vulnerabilidades en dependencias
docker compose up --build                 # servicio completo en Docker
```

**Antes de cada commit**, deben pasar: `ruff`, `mypy` y `pytest`.

## Reglas de trabajo

1. **Nivel senior:** sigue `CONTRIBUTING.md` al pie de la letra (tipado estricto, docstrings, diseño, tests, asincronía, errores y logs). Nada de código de prueba olvidado ni `print` de depuración.
2. **La seguridad del propio servicio es lo primero.** La protección contra SSRF (especificación, sección 6) se implementa **con los tests antes que el código** y antes que el resto del cliente HTTP. No la simplifiques, no la desactives para que pase un test y no añadas excepciones «temporales».
3. **No modifiques `app/scanner/url_guard.py` ni `app/scanner/fetcher.py`** sin añadir o actualizar sus tests en el mismo cambio. Su cobertura debe seguir en el 100 %.
4. **El propio servicio debe sacar una A** (especificación, sección 6.6). Si un cambio afecta a las cabeceras propias, el test correspondiente debe seguir pasando.
5. **Trabaja issue a issue:** una rama por issue, commits pequeños, y al terminar comprueba la definición de terminado de `CONTRIBUTING.md`. Las issues están organizadas por fases (milestones) y prioridades (especificación, sección 11, y `docs/BACKLOG.md`): dentro de una fase, primero todo lo P0.
6. **Git:** commits en español con formato Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`). **No hagas push, no crees ramas remotas ni abras PRs** sin que Chema lo pida. Los commits los firma Chema: no añadas coautorías ni firmas de herramientas salvo que él lo pida.
7. **Dependencias:** no añadas ninguna que no esté en la especificación sin preguntar antes. Usa las versiones estables actuales y compruébalas en lugar de dar por buenas las de los documentos.
8. **Honestidad:** el README, la ficha de Kodix y los mensajes describen lo que hace el proyecto de verdad. Nada de cifras ni funciones inventadas.
9. **Tests sin Internet:** ningún test sale a la red (está bloqueado con `pytest-socket`). Usa `respx` y resolutores DNS simulados.

## Idioma

- **Código** (módulos, clases, funciones, variables): en **inglés**.
- **Comentarios, docstrings, README, commits y textos que ve el usuario** (mensajes de la API, explicaciones de cada cabecera y página web): en **español**.

## Documentación del repositorio

- `docs/ESPECIFICACION.md`: qué se construye (fuente de verdad).
- `docs/MODELO_AMENAZAS.md`: amenazas y protecciones.
- `docs/adr/`: decisiones técnicas con su motivo. Si tomas una decisión de diseño relevante, propón un ADR. Un ADR aceptado no se edita: se sustituye por otro nuevo.
- `docs/DECISIONES.md`: registro de todas las decisiones, con enlace a su ADR. Añade ahí cualquier decisión nueva.
- `docs/BACKLOG.md`: issues del proyecto, por fases y prioridades.
- `docs/marca/`: logotipo e icono de Celada.
- `docs/DIARIO.md`: diario de sesiones (lo escribe Chema).
- `docs/CALIBRACION.md`: comparación de la puntuación con Mozilla HTTP Observatory.
- `CHANGELOG.md`: cambios por versión.
