#!/usr/bin/env python3
"""Crea el backlog del proyecto en GitHub y genera docs/BACKLOG.md.

Fuente única del backlog: las etiquetas, los milestones y las issues se
definen aquí. El script puede:

* generar ``docs/BACKLOG.md`` (``--markdown``);
* mostrar lo que haría sin tocar GitHub (``--dry-run``);
* crear en el repositorio actual las etiquetas, los milestones, las issues
  y el tablero de GitHub Project con el campo «Estimación».

Requisitos: ``gh`` autenticado con permiso de proyectos
(``gh auth refresh -s project``) y ejecutarlo dentro del repositorio.
Solo usa la biblioteca estándar de Python.

Es idempotente: si una issue ya existe (mismo código en el título), no la
vuelve a crear y reutiliza su número para las dependencias.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_TITLE = "Celada · v1.0"

ESTIMATES = {"S": "unos 30 min", "M": "1 h", "L": "2 h"}
ESTIMATE_HOURS = {"S": 0.5, "M": 1.0, "L": 2.0}

LABELS: dict[str, tuple[str, str]] = {
    # nombre: (color, descripción)
    "seguridad": (
        "b60205",
        "Protección del propio servicio (SSRF, límites, cabeceras propias)",
    ),
    "reglas": ("5319e7", "Comprobaciones de cabeceras y puntuación"),
    "api": ("1d76db", "Endpoints, errores y exportación"),
    "datos": ("0e8a16", "PostgreSQL, migraciones y retención"),
    "web": ("fbca04", "Página web interactiva"),
    "infra": ("5a6b7c", "Repositorio, Docker, CI y publicación"),
    "calidad": ("c5def5", "Tests, herramientas de calidad y calibración"),
    "docs": ("0075ca", "Documentación, ADRs y escaparate"),
    "P0": ("d93f0b", "Imprescindible para la versión 1.0 usable"),
    "P1": ("fb8c00", "Importante, si las sesiones dan para más"),
    "P2": ("c2e0c6", "Si da tiempo; si no, versión 1.1"),
}

MILESTONES: dict[str, str] = {
    "Fase 1 · Base": "Punto de control: CI en verde y `docker compose up` funcionando.",
    "Fase 2 · Seguridad de red": (
        "Punto de control: no se avanza sin la protección SSRF completa y con sus "
        "tests. Se compara lo estimado con lo real y se replanifica."
    ),
    "Fase 3 · Análisis": "Punto de control: una URL simulada produce un informe completo en los tests.",
    "Fase 4 · API y datos": "Punto de control: el análisis completo funciona por API.",
    "Fase 5 · Web": "Punto de control: la versión es usable de principio a fin.",
    "Fase 6 · Publicación": "Punto de control: versión v1.0.0 publicada en GitHub.",
    "v1.1": "Lo que no entra en la versión 1.0: hoja de ruta visible.",
}


@dataclass(frozen=True)
class Issue:
    """Una issue del backlog."""

    code: str
    title: str
    milestone: str
    area: str
    priority: str
    estimate: str
    description: str
    criteria: list[str]
    spec: str = ""
    blocked_by: list[str] = field(default_factory=list)

    @property
    def full_title(self) -> str:
        return f"[{self.code}] {self.title}"


F1, F2, F3, F4, F5, F6, V11 = (
    "Fase 1 · Base",
    "Fase 2 · Seguridad de red",
    "Fase 3 · Análisis",
    "Fase 4 · API y datos",
    "Fase 5 · Web",
    "Fase 6 · Publicación",
    "v1.1",
)

# Las dependencias siempre apuntan a issues anteriores de la lista.
ISSUES: list[Issue] = [
    # ------------------------------------------------------------------ Fase 1
    Issue(
        "F1-01",
        "Crear el proyecto Python con uv y la estructura de carpetas",
        F1,
        "infra",
        "P0",
        "S",
        "Primer commit del repositorio. Incluye la comprobación de compatibilidad con Python 3.15.",
        [
            "`pyproject.toml` y `uv.lock` con Python 3.15 y todas las dependencias de la especificación (sección 3).",
            "Todas las dependencias se instalan con Python 3.15; si alguna falla, se usa 3.14 y se documenta en un ADR.",
            "Estructura de carpetas de la sección 7 (vacía donde aún no hay código).",
            "Se incorporan los documentos de diseño ya existentes: `README.md`, `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `docs/` (especificación, decisiones, ADRs, backlog y marca).",
            "`LICENSE` (MIT) y `.gitignore` con `.env`.",
        ],
        "3, 7",
    ),
    Issue(
        "F1-02",
        "Configurar ruff, mypy, pytest y pre-commit",
        F1,
        "calidad",
        "P0",
        "M",
        "Herramientas de calidad según `CONTRIBUTING.md`.",
        [
            "ruff con las reglas de `CONTRIBUTING.md` (incluidas `D` con estilo Google, `S` y `ASYNC`).",
            "mypy en modo estricto.",
            "pytest con pytest-asyncio, cobertura de ramas (mínimo 85 %) y pytest-socket bloqueando la red.",
            "pre-commit con ruff, mypy y gitleaks; `uv run pre-commit run --all-files` pasa.",
        ],
        "3",
        ["F1-01"],
    ),
    Issue(
        "F1-03",
        "Configuración con pydantic-settings y logs con structlog",
        F1,
        "infra",
        "P0",
        "S",
        "Configuración validada al arrancar y logs en JSON.",
        [
            "`app/config.py` con pydantic-settings; `.env.example` con todas las variables y valores de ejemplo.",
            "structlog con salida JSON y `request_id` por petición.",
            "Los logs nunca incluyen URLs completas, IPs de clientes ni cookies (test que lo comprueba).",
        ],
        "6.8",
        ["F1-01"],
    ),
    Issue(
        "F1-04",
        "App FastAPI mínima con /salud y errores Problem Details",
        F1,
        "api",
        "P0",
        "M",
        "Esqueleto de la API y manejo de errores unificado.",
        [
            '`GET /api/v1/salud` devuelve `200` con `{"estado": "ok"}`.',
            "Manejador único de errores en `app/api/errors.py` con `application/problem+json`.",
            "Los errores de validación de FastAPI se devuelven como `422` en formato Problem Details.",
            "Tests de integración de ambos casos.",
        ],
        "4.1, 4.2",
        ["F1-02", "F1-03"],
    ),
    Issue(
        "F1-05",
        "Docker Compose con la app y PostgreSQL",
        F1,
        "infra",
        "P0",
        "M",
        "Ejecución en el PC con `docker compose up`, endurecida.",
        [
            "Dockerfile multietapa con usuario sin privilegios.",
            "App publicada solo en `127.0.0.1:8000`; sistema de archivos de solo lectura, `cap_drop: ALL` y `no-new-privileges`.",
            "PostgreSQL sin puerto publicado, en red interna (`internal: true`), con volumen y `healthcheck`.",
            "La app espera a que PostgreSQL esté listo; credenciales desde `.env`.",
        ],
        "9.1",
        ["F1-04"],
    ),
    Issue(
        "F1-06",
        "SQLAlchemy asíncrono, Alembic y usuarios de PostgreSQL",
        F1,
        "datos",
        "P0",
        "M",
        "Acceso a datos con mínimo privilegio.",
        [
            "SQLAlchemy 2 en modo asíncrono con asyncpg y sesión inyectada con `Depends`.",
            "Alembic configurado; las migraciones se ejecutan con el usuario propietario del esquema.",
            "Usuario de la app que solo puede leer, insertar y borrar en sus tablas (test que comprueba que no puede crear ni borrar tablas).",
            "Paso de migración al arrancar con Docker Compose.",
        ],
        "9.1; ADR 0001",
        ["F1-05"],
    ),
    Issue(
        "F1-07",
        "CI en GitHub Actions, Dependabot y plantilla de PR",
        F1,
        "infra",
        "P0",
        "M",
        "Integración continua visible en el repositorio.",
        [
            "Workflow con ruff, mypy, pytest (con PostgreSQL como servicio), pip-audit, gitleaks y build de la imagen.",
            "El CI falla si la cobertura baja del mínimo.",
            "`dependabot.yml` para Python, GitHub Actions y Docker.",
            "`.github/pull_request_template.md` con la definición de terminado de `CONTRIBUTING.md`.",
        ],
        "6.9",
        ["F1-02", "F1-06"],
    ),
    Issue(
        "F1-08",
        "Decidir el ADR 0006 (privilegios de Docker) y revisar los ADRs",
        F1,
        "docs",
        "P0",
        "S",
        "Los ADRs 0001 a 0012 se escribieron en la fase de diseño; el 0006 quedó pendiente.",
        [
            "ADR 0006 decidido (Docker rootless o riesgo asumido) y con estado «Aceptada».",
            "Los ADRs reflejan cómo se ha montado el entorno; si algo cambió, hay un ADR nuevo que lo sustituye.",
            "`docs/DECISIONES.md` actualizado.",
        ],
        "9.1; ADR 0006",
        ["F1-01"],
    ),
    # ------------------------------------------------------------------ Fase 2
    Issue(
        "F2-01",
        "Prueba de concepto: httpx con IP fijada, Host y SNI correctos",
        F2,
        "seguridad",
        "P0",
        "M",
        "Riesgo técnico principal, atacado primero. Tiempo máximo: 2 horas.",
        [
            "Demostración (test o script) de una petición HTTPS a una IP ya resuelta, con `Host` y SNI del dominio y certificado validado.",
            "Si no se consigue en 2 horas, se para y se documenta el plan B en un ADR antes de seguir.",
        ],
        "6.2",
        ["F1-02"],
    ),
    Issue(
        "F2-02",
        "url_guard: validación de la URL (tests primero)",
        F2,
        "seguridad",
        "P0",
        "M",
        "Validación de la URL antes de cualquier resolución DNS.",
        [
            "Solo `http`/`https`, puertos 80 y 443, sin credenciales y con un máximo de 2048 caracteres.",
            "Dominio normalizado (minúsculas, IDNA).",
            "Rechazo de IPs en formatos numéricos no estándar (decimal, octal, hexadecimal, abreviado).",
            "Tests escritos antes que el código, con los casos de la sección 6.11 que aplican; cobertura del 100 %.",
        ],
        "6.1, 6.11",
        ["F1-02"],
    ),
    Issue(
        "F2-03",
        "url_guard: resolución DNS asíncrona y validación de todas las IPs (tests primero)",
        F2,
        "seguridad",
        "P0",
        "L",
        "Núcleo de la protección contra SSRF.",
        [
            "Resolución con `loop.getaddrinfo()`; se validan todas las IPs A y AAAA.",
            "Se rechazan las redes de la sección 6.2, incluidas IPv4 mapeada, NAT64, 6to4 y Teredo (validando la IPv4 incrustada).",
            "Un dominio que resuelve a una IP pública y a una privada se rechaza.",
            "Tests con resolutor DNS simulado; cobertura del 100 % en `url_guard`.",
        ],
        "6.2, 6.11",
        ["F2-02"],
    ),
    Issue(
        "F2-04",
        "fetcher: transporte con IP fijada, timeouts y solo cabeceras",
        F2,
        "seguridad",
        "P0",
        "L",
        "Cliente HTTP seguro basado en la prueba de concepto.",
        [
            "Conexión a la IP validada con `Host` y SNI correctos; sin volver a resolver el DNS.",
            "`trust_env=False` (test que comprueba que se ignoran `HTTP_PROXY` y `HTTPS_PROXY`).",
            "Timeouts de 5 s de conexión y 10 s en total; lectura en streaming de solo las cabeceras, con un máximo de 1 MB.",
            "`User-Agent` de la sección 6.3.",
        ],
        "6.2, 6.3",
        ["F2-01", "F2-03"],
    ),
    Issue(
        "F2-05",
        "fetcher: redirecciones revalidadas y comprobación http → https",
        F2,
        "seguridad",
        "P0",
        "M",
        "Cada salto se valida igual que la URL original.",
        [
            "Máximo 5 redirecciones; cada una pasa por `url_guard`.",
            "Test: redirección de una web pública a una IP privada → destino no permitido.",
            "Petición adicional a `http://` cuando hace falta; máximo 12 peticiones por análisis.",
        ],
        "6.2, 6.3",
        ["F2-04"],
    ),
    Issue(
        "F2-06",
        "Tests de propiedades con Hypothesis para url_guard",
        F2,
        "calidad",
        "P1",
        "M",
        "Miles de entradas generadas automáticamente.",
        [
            "Ninguna IP no global se acepta, en ningún formato.",
            "Ninguna URL con esquema, puerto o credenciales no permitidos se acepta.",
            "La validación nunca lanza una excepción no controlada.",
        ],
        "6.11",
        ["F2-03"],
    ),
    # ------------------------------------------------------------------ Fase 3
    Issue(
        "F3-01",
        "Interfaz de reglas y módulo de puntuación",
        F3,
        "reglas",
        "P0",
        "M",
        "Base común para todas las reglas.",
        [
            "Interfaz común de regla y modelos de resultado (estado, valor, puntos, explicación, recomendación, referencia).",
            "`scoring.py` con pesos, umbrales de nota, topes y bonus en un único módulo.",
            "La puntuación nunca baja de 0; el tope «sin HTTPS → máximo D» funciona.",
            "Tests de la puntuación y de los topes.",
        ],
        "5.3, 5.4, 5.5, 5.6",
        ["F1-02"],
    ),
    Issue(
        "F3-02",
        "Reglas de HTTPS y HSTS",
        F3,
        "reglas",
        "P0",
        "S",
        "Incluye el bonus de `preload`.",
        [
            "Casos correcto, mejorable y ausente según la tabla de la sección 5.1.",
            "HSTS no aplica sin HTTPS.",
            "Bonus informativo con `preload`.",
        ],
        "5.1, 5.4",
        ["F3-01"],
    ),
    Issue(
        "F3-03",
        "Regla de CSP con sus matices",
        F3,
        "reglas",
        "P0",
        "L",
        "La regla más compleja.",
        [
            "`unsafe-inline` no resta si hay nonce, hash o `strict-dynamic`.",
            "`Report-Only` como única CSP cuenta como ausente, con mensaje propio.",
            "Varias cabeceras CSP se evalúan en conjunto.",
            "Aviso en `limitaciones` sobre CSP en `<meta>` cuando falta la cabecera.",
        ],
        "5.1, 5.2",
        ["F3-01"],
    ),
    Issue(
        "F3-04",
        "Reglas de clickjacking, X-Content-Type-Options, Referrer-Policy y Permissions-Policy",
        F3,
        "reglas",
        "P0",
        "M",
        "Reglas sencillas, una por módulo.",
        [
            "`ALLOW-FROM` se trata como ausente; `frame-ancestors` en la CSP cuenta como protección.",
            "Casos correcto, mejorable y ausente de cada regla según la sección 5.1.",
        ],
        "5.1",
        ["F3-01"],
    ),
    Issue(
        "F3-05",
        "Reglas de cookies, exposición de información, COOP y X-XSS-Protection",
        F3,
        "reglas",
        "P0",
        "M",
        "Incluye el bonus de `__Host-` y los máximos por regla.",
        [
            "Cookies: −2 por falta de `SameSite` y −5 por falta de `Secure` o `HttpOnly`, con un máximo de −15.",
            "Exposición de información: máximo −10; `Server` sin versión no resta.",
            "COOP y X-XSS-Protection solo informativos.",
        ],
        "5.1, 5.4",
        ["F3-01"],
    ),
    Issue(
        "F3-06",
        "Servicio de análisis (sin persistencia)",
        F3,
        "reglas",
        "P0",
        "M",
        "Orquesta validar → pedir → evaluar → puntuar.",
        [
            "El servicio depende de interfaces (`Protocol`), no de httpx.",
            "Test: una URL simulada produce un informe completo con todos los campos de la sección 4.3 que aplican.",
            "Las excepciones del dominio llegan tipadas al llamador.",
        ],
        "4.3, 7",
        ["F2-05", "F3-02", "F3-03", "F3-04", "F3-05"],
    ),
    Issue(
        "F3-07",
        "Correcciones listas para copiar para nginx",
        F3,
        "reglas",
        "P1",
        "M",
        "Línea de configuración para cada fallo.",
        [
            "Cada regla con fallo incluye `correcciones.nginx`.",
            "Los valores recomendados coinciden con los de la recomendación.",
            "Tests de cada corrección.",
        ],
        "4.3",
        ["F3-02", "F3-03", "F3-04", "F3-05"],
    ),
    # ------------------------------------------------------------------ Fase 4
    Issue(
        "F4-01",
        "Modelo y repositorio de análisis en PostgreSQL",
        F4,
        "datos",
        "P0",
        "M",
        "Persistencia detrás de una interfaz.",
        [
            "`AnalysisRepository` como `Protocol` e implementación con SQLAlchemy asíncrono.",
            "Migración de Alembic para la tabla de análisis.",
            "La URL se guarda sin query ni fragmento (test).",
            "Fechas en UTC con zona horaria.",
        ],
        "6.8",
        ["F1-06"],
    ),
    Issue(
        "F4-02",
        "Endpoints POST /analisis y GET /analisis/{id}",
        F4,
        "api",
        "P0",
        "M",
        "Primer uso real del escáner por API.",
        [
            "Respuestas y códigos de error de las secciones 4.1 y 4.2.",
            "`response_model`, descripciones en español y ejemplos en `/docs`.",
            "`403` con «Destino no permitido» sin detalles internos.",
        ],
        "4.1, 4.2, 4.3",
        ["F3-06", "F4-01"],
    ),
    Issue(
        "F4-03",
        "Tests de integración de extremo a extremo",
        F4,
        "calidad",
        "P0",
        "M",
        "La API completa con respx y PostgreSQL real.",
        [
            "Casos de éxito, `422`, `403` (incluida la redirección a una IP privada), `502` y `504`.",
            "Ningún test sale a Internet.",
            "Cobertura total del 85 % o más.",
        ],
        "6.11",
        ["F4-02"],
    ),
    Issue(
        "F4-04",
        "Historial por URL y evolución",
        F4,
        "api",
        "P1",
        "M",
        "Comparación con el análisis anterior.",
        [
            "`GET /api/v1/analisis?url=…&limite=10`, del más reciente al más antiguo.",
            "Campo `evolucion` con nota y puntuación anteriores y comprobaciones que mejoran o empeoran.",
        ],
        "4.2, 4.3",
        ["F4-02"],
    ),
    Issue(
        "F4-05",
        "Retención de 90 días con borrado automático configurable",
        F4,
        "datos",
        "P1",
        "S",
        "Política de privacidad aplicada.",
        [
            "`RETENCION_DIAS=90` y `BORRADO_AUTOMATICO=true` por defecto.",
            "Los análisis caducados se borran; desactivable por configuración (tests de ambos casos).",
        ],
        "6.8",
        ["F4-01"],
    ),
    Issue(
        "F4-06",
        "Límite por IP, límite por destino y caché",
        F4,
        "seguridad",
        "P1",
        "L",
        "Obligatorio antes de cualquier exposición pública.",
        [
            "10 análisis por minuto por IP y 10 análisis reales por hora por dominio (configurables).",
            "`429` con `Retry-After`.",
            "Caché de 5 minutos: `200` con `desde_cache: true`.",
            "`X-Forwarded-For` solo se usa con proxies de confianza configurados.",
        ],
        "6.3, 6.4",
        ["F4-02"],
    ),
    Issue(
        "F4-07",
        "Exportación JSON y HTML",
        F4,
        "api",
        "P1",
        "M",
        "Informe descargable y seguro.",
        [
            "`GET /api/v1/analisis/{id}/exportar?formato=html|json` con `Content-Disposition: attachment`.",
            "HTML con Jinja2 y escape automático, autocontenido, sin scripts y con CSP en `<meta>`.",
            "Tests de escape con cabeceras maliciosas.",
        ],
        "4.2, 6.7",
        ["F4-02"],
    ),
    # ------------------------------------------------------------------ Fase 5
    Issue(
        "F5-01",
        "Página web: estructura, estilos e identidad de Kodix",
        F5,
        "web",
        "P0",
        "M",
        "Se puede hacer en paralelo, con un JSON de ejemplo.",
        [
            "HTML, CSS y tipografías servidos por el propio servicio; nada en línea ni de CDN.",
            "Colores de Kodix, tema claro y oscuro, adaptada al móvil.",
            "Accesible: etiquetas, contraste, teclado y `aria-live`.",
            "Pie con autor, enlace al código, uso responsable y privacidad.",
        ],
        "8",
        ["F1-04"],
    ),
    Issue(
        "F5-02",
        "Página web: análisis interactivo con JavaScript",
        F5,
        "web",
        "P0",
        "M",
        "La página llama a la API y muestra el resultado.",
        [
            "Formulario, estado de carga y mensajes claros para cada código de error.",
            "Nota grande con color, puntuación, tope aplicado y una tarjeta por comprobación.",
            "Los valores externos se insertan siempre con `textContent`.",
            "`<noscript>` con enlace a `/docs`.",
        ],
        "8.1, 8.2",
        ["F5-01", "F4-02"],
    ),
    Issue(
        "F5-03",
        "Cabeceras de seguridad propias con nota A",
        F5,
        "seguridad",
        "P0",
        "S",
        "El servicio predica con el ejemplo.",
        [
            "El servicio envía todas las cabeceras que recomienda, con CSP estricta (`script-src 'self'`).",
            "Test que pasa las cabeceras de `/` y `/api/v1/salud` por las reglas y exige una A.",
        ],
        "6.6",
        ["F3-06", "F5-01"],
    ),
    Issue(
        "F5-04",
        "Página web: filtros, detalle, correcciones, evolución y exportación",
        F5,
        "web",
        "P1",
        "M",
        "Funciones P1 en la página.",
        [
            "Filtro por estado y tarjetas desplegables.",
            "Botón «Copiar» de la corrección para nginx.",
            "Evolución «Antes · Ahora» y botones de exportación HTML y JSON.",
        ],
        "8.1",
        ["F5-02", "F3-07", "F4-04", "F4-07"],
    ),
    # ------------------------------------------------------------------ Fase 6
    Issue(
        "F6-01",
        "README completo",
        F6,
        "docs",
        "P0",
        "M",
        "Lo primero que verá un reclutador.",
        [
            "Todos los puntos de la sección 10 que apliquen a lo construido.",
            "Captura o GIF de la página.",
            "Solo describe funciones que existen de verdad.",
        ],
        "10",
        ["F5-02"],
    ),
    Issue(
        "F6-02",
        "Modelo de amenazas completo",
        F6,
        "docs",
        "P1",
        "S",
        "Versión completa de `docs/MODELO_AMENAZAS.md`.",
        [
            "Parte del borrador de la sección 6.10 y refleja solo las protecciones implementadas.",
            "Enlazado desde el README.",
        ],
        "6.10",
    ),
    Issue(
        "F6-03",
        "Calibración frente a Mozilla HTTP Observatory",
        F6,
        "calidad",
        "P1",
        "L",
        "Comprobar que la puntuación tiene sentido.",
        [
            "`scripts/calibracion.py` con unas 20 webs variadas (se ejecuta a mano, no en los tests).",
            "`docs/CALIBRACION.md` con diferencias y su motivo, publicadas de forma agregada o anonimizada.",
            "Pesos ajustados si alguna diferencia no está justificada.",
        ],
        "5.7",
        ["F3-06"],
    ),
    Issue(
        "F6-04",
        "CHANGELOG, etiqueta v1.0.0 y release",
        F6,
        "infra",
        "P0",
        "S",
        "Cierre de la versión 1.0.",
        [
            "Todas las issues P0 cerradas y la definición de terminado (sección 12) revisada.",
            "`CHANGELOG.md` con formato Keep a Changelog.",
            "Etiqueta `v1.0.0` y release en GitHub.",
            "Comparación de estimaciones y tiempo real anotada en `docs/DIARIO.md`.",
        ],
        "12",
        ["F6-01"],
    ),
    Issue(
        "F6-05",
        "Ficha de Kodix y publicación en LinkedIn",
        F6,
        "docs",
        "P0",
        "S",
        "Escaparate del proyecto.",
        [
            "Ficha publicada en la web de Kodix con los textos de la sección 13 y «Lo que aprendí» real (a partir de `DIARIO.md`).",
            "Publicación en LinkedIn con la estructura de la sección 14.",
        ],
        "13, 14",
        ["F6-04"],
    ),
    # -------------------------------------------------------------------- v1.1
    Issue(
        "V11-01",
        "Exportación en PDF y enlace permanente al informe",
        V11,
        "web",
        "P2",
        "M",
        "PDF con estilos de impresión del navegador y `/informe/{id}`.",
        [
            "Botón «Descargar PDF» con `@media print`.",
            "`/informe/{id}` muestra ese informe y se puede copiar el enlace.",
        ],
        "4.2, 8.1",
        ["F5-02"],
    ),
    Issue(
        "V11-02",
        "Insignia SVG con la nota",
        V11,
        "api",
        "P2",
        "S",
        "Solo muestra el último análisis guardado; nunca lanza uno nuevo.",
        [
            "`GET /api/v1/insignia?url=…` con «sin analizar» si no hay análisis.",
            "Todo el texto del SVG escapado (test).",
        ],
        "4.2, 6.7",
        ["F4-02"],
    ),
    Issue(
        "V11-03",
        "Correcciones para Apache, Caddy, _headers y helmet",
        V11,
        "reglas",
        "P2",
        "M",
        "Más servidores en el selector de la página.",
        ["Corrección por servidor en cada regla, con tests."],
        "4.3",
        ["F3-07"],
    ),
    Issue(
        "V11-04",
        "Tests de mutación con mutmut sobre url_guard",
        V11,
        "calidad",
        "P2",
        "M",
        "Comprobar que los tests detectan de verdad los fallos.",
        [
            "Todos los mutantes de `url_guard` mueren, o los supervivientes están justificados."
        ],
        "",
        ["F2-03"],
    ),
    Issue(
        "V11-05",
        "Trivy y SBOM en el CI",
        V11,
        "infra",
        "P2",
        "S",
        "Escaneo de la imagen Docker.",
        [
            "El CI falla con vulnerabilidades críticas o altas con corrección disponible.",
            "SBOM de la imagen como artefacto del CI.",
        ],
        "6.9",
        ["F1-07"],
    ),
    Issue(
        "V11-06",
        "Firewall de salida en local",
        V11,
        "seguridad",
        "P2",
        "M",
        "Defensa en profundidad por si fallara `url_guard`.",
        [
            "`scripts/firewall_salida.sh` aplica y quita reglas en `DOCKER-USER` contra redes privadas, link-local y metadatos, dejando pasar el DNS.",
            "Documentado en el README.",
        ],
        "9.1",
        ["F1-05"],
    ),
    Issue(
        "V11-07",
        "Demo pública en un VPS",
        V11,
        "infra",
        "P2",
        "L",
        "Solo con límites y caché activos (F4-06).",
        [
            "`docker-compose.prod.yml` con Caddy y HTTPS automático.",
            "VPS endurecido según la sección 9.2.",
            "La demo saca una A analizándose a sí misma.",
        ],
        "9.2",
        ["F4-06", "F6-04"],
    ),
    Issue(
        "V11-08",
        "CLI y GitHub Action",
        V11,
        "infra",
        "P2",
        "L",
        "Hacer fallar un CI si la nota baja de un umbral.",
        [
            "CLI que analiza una URL y devuelve un código de salida según la nota mínima.",
            "GitHub Action que usa la CLI.",
        ],
        "2",
        ["F4-02"],
    ),
]


# --------------------------------------------------------------------- Markdown


def issue_body(issue: Issue, numbers: dict[str, int] | None = None) -> str:
    """Construye el cuerpo de la issue en Markdown."""
    lines = [issue.description, "", "## Criterios de aceptación", ""]
    lines += [f"- [ ] {c}" for c in issue.criteria]
    lines += ["", "## Datos", ""]
    lines.append(f"- **Prioridad:** {issue.priority} · **Área:** {issue.area}")
    lines.append(f"- **Estimación:** {issue.estimate} ({ESTIMATES[issue.estimate]})")
    if issue.spec:
        lines.append(f"- **Especificación:** sección {issue.spec}")
    if issue.blocked_by:
        refs = [
            f"#{numbers[code]}" if numbers and code in numbers else code
            for code in issue.blocked_by
        ]
        lines.append(f"- **Bloqueada por:** {', '.join(refs)}")
    lines += ["", "La definición de terminado está en `CONTRIBUTING.md`, sección 12."]
    return "\n".join(lines)


def render_markdown() -> str:
    """Genera docs/BACKLOG.md a partir de los datos del script."""
    out = [
        "# Backlog · Celada",
        "",
        "> Generado por `scripts/crear_backlog.py`. No se edita a mano: se cambia el script y se regenera.",
        "",
        "Estimación: tiempo de Chema (explicar la tarea al agente, revisar el PR y probar). "
        "S ≈ 30 min · M ≈ 1 h · L ≈ 2 h.",
        "",
        "## Resumen",
        "",
        "| Milestone | Issues | P0 | P1 | P2 | Horas estimadas |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for milestone in MILESTONES:
        items = [i for i in ISSUES if i.milestone == milestone]
        hours = sum(ESTIMATE_HOURS[i.estimate] for i in items)
        counts = [sum(1 for i in items if i.priority == p) for p in ("P0", "P1", "P2")]
        out.append(
            f"| {milestone} | {len(items)} | {counts[0]} | {counts[1]} | {counts[2]} | {hours:g} |"
        )
    for prio in ("P0", "P1", "P2"):
        hours = sum(ESTIMATE_HOURS[i.estimate] for i in ISSUES if i.priority == prio)
        out.append(f"\n- **Total {prio}:** {hours:g} horas estimadas.")
    for milestone, checkpoint in MILESTONES.items():
        out += ["", f"## {milestone}", "", f"*{checkpoint}*", ""]
        out += [
            "| Código | Issue | Área | Prioridad | Est. | Bloqueada por |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        items = [i for i in ISSUES if i.milestone == milestone]
        for i in items:
            deps = ", ".join(i.blocked_by) or "—"
            out.append(
                f"| {i.code} | {i.title} | {i.area} | {i.priority} | {i.estimate} | {deps} |"
            )
        for i in items:
            out += [
                "",
                f"### {i.code} · {i.title}",
                "",
                issue_body(i).replace("## ", "#### "),
            ]
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------- GitHub


class GitHub:
    """Envoltorio mínimo sobre la CLI `gh`."""

    def __init__(self, dry_run: bool) -> None:
        self.dry_run = dry_run

    def run(self, *args: str, read: bool = False) -> str:
        """Ejecuta `gh` sin shell. En modo prueba solo muestra las órdenes que cambian algo."""
        if self.dry_run and not read:
            print("gh", " ".join(args))
            return ""
        # S603 y S607: la orden es fija (gh, tomada del PATH), va sin shell y los
        # argumentos salen de este mismo script.
        result = subprocess.run(  # noqa: S603
            ["gh", *args],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            sys.exit(f"Error en «gh {' '.join(args[:3])}…»:\n{result.stderr.strip()}")
        return result.stdout.strip()


def create_labels(gh: GitHub) -> None:
    for name, (color, description) in LABELS.items():
        gh.run(
            "label",
            "create",
            name,
            "--color",
            color,
            "--description",
            description,
            "--force",
        )


def create_milestones(gh: GitHub, repo: str) -> None:
    existing = set()
    if not gh.dry_run:
        data = json.loads(
            gh.run("api", f"repos/{repo}/milestones?state=all&per_page=100", read=True)
            or "[]"
        )
        existing = {m["title"] for m in data}
    for title, description in MILESTONES.items():
        if title not in existing:
            gh.run(
                "api",
                f"repos/{repo}/milestones",
                "-f",
                f"title={title}",
                "-f",
                f"description={description}",
            )


def find_issue(gh: GitHub, code: str) -> int | None:
    if gh.dry_run:
        return None
    out = gh.run(
        "issue",
        "list",
        "--state",
        "all",
        "--search",
        f'"[{code}]" in:title',
        "--json",
        "number,title",
        read=True,
    )
    for item in json.loads(out or "[]"):
        if item["title"].startswith(f"[{code}]"):
            return int(item["number"])
    return None


def create_issues(gh: GitHub) -> dict[str, int]:
    numbers: dict[str, int] = {}
    for fake, issue in enumerate(ISSUES, start=1):
        existing = find_issue(gh, issue.code)
        if existing is not None:
            numbers[issue.code] = existing
            print(f"Ya existe: #{existing} {issue.full_title}")
            continue
        url = gh.run(
            "issue",
            "create",
            "--title",
            issue.full_title,
            "--body",
            issue_body(issue, numbers),
            "--label",
            f"{issue.area},{issue.priority}",
            "--milestone",
            issue.milestone,
        )
        numbers[issue.code] = int(url.rstrip("/").rsplit("/", 1)[-1]) if url else fake
        print(f"Creada: #{numbers[issue.code]} {issue.full_title}")
    return numbers


def create_project(gh: GitHub, owner: str, numbers: dict[str, int], repo: str) -> None:
    """Crea el tablero, el campo Estimación, el campo Tiempo real y añade las issues."""
    if gh.dry_run:
        print(
            f"gh project create --owner {owner} --title '{PROJECT_TITLE}' (+ campos y {len(numbers)} issues)"
        )
        return
    project = json.loads(
        gh.run(
            "project",
            "create",
            "--owner",
            owner,
            "--title",
            PROJECT_TITLE,
            "--format",
            "json",
        )
    )
    number, project_id = str(project["number"]), project["id"]
    gh.run(
        "project",
        "field-create",
        number,
        "--owner",
        owner,
        "--name",
        "Estimación",
        "--data-type",
        "SINGLE_SELECT",
        "--single-select-options",
        "S,M,L",
    )
    gh.run(
        "project",
        "field-create",
        number,
        "--owner",
        owner,
        "--name",
        "Tiempo real (h)",
        "--data-type",
        "NUMBER",
    )
    fields = json.loads(
        gh.run(
            "project",
            "field-list",
            number,
            "--owner",
            owner,
            "--format",
            "json",
            read=True,
        )
    )
    estimate = next(f for f in fields["fields"] if f["name"] == "Estimación")
    options = {o["name"]: o["id"] for o in estimate["options"]}
    for issue in ISSUES:
        url = f"https://github.com/{repo}/issues/{numbers[issue.code]}"
        item = json.loads(
            gh.run(
                "project",
                "item-add",
                number,
                "--owner",
                owner,
                "--url",
                url,
                "--format",
                "json",
            )
        )
        gh.run(
            "project",
            "item-edit",
            "--id",
            item["id"],
            "--project-id",
            project_id,
            "--field-id",
            estimate["id"],
            "--single-select-option-id",
            options[issue.estimate],
        )
    print(f"Tablero creado: {PROJECT_TITLE} (n.º {number}).")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--markdown",
        type=Path,
        help="Genera el backlog en Markdown en esta ruta y termina.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Muestra lo que haría sin cambiar nada en GitHub.",
    )
    parser.add_argument(
        "--sin-tablero", action="store_true", help="No crea el GitHub Project."
    )
    parser.add_argument(
        "--owner",
        default="@me",
        help="Propietario del tablero (por defecto, tu usuario).",
    )
    args = parser.parse_args()

    if args.markdown:
        args.markdown.write_text(render_markdown(), encoding="utf-8")
        print(f"Backlog generado en {args.markdown}")
        return

    gh = GitHub(dry_run=args.dry_run)
    repo = (
        "OWNER/REPO"
        if args.dry_run
        else gh.run(
            "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner", read=True
        )
    )
    print(f"Repositorio: {repo}")
    create_labels(gh)
    create_milestones(gh, repo)
    numbers = create_issues(gh)
    if not args.sin_tablero:
        create_project(gh, args.owner, numbers, repo)
    print(
        "\nPasos manuales en el tablero: renombrar las columnas de «Status» a "
        "Pendiente, Lista, En curso, En revisión y Hecha, y vincular el tablero al repositorio."
    )


if __name__ == "__main__":
    main()
