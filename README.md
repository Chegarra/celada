<p align="center">
  <img src="docs/marca/celada-logo-oscuro.svg" alt="Celada · cabeceras de seguridad HTTP" width="520">
</p>

<p align="center">
  <strong>Escribe una URL y descubre, con una nota de la A a la F, si esa web protege bien a sus visitantes.</strong>
</p>

<p align="center">
  <a href="https://github.com/Chegarra/celada/actions/workflows/ci.yml"><img src="https://github.com/Chegarra/celada/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.15-blue" alt="Python 3.15">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-green" alt="Licencia MIT"></a>
</p>

<p align="center">
  <img src="docs/capturas/pagina.png" alt="La página de Celada con el resultado de analizar github.com: nota A, 90 de 100 puntos, filtros por estado y el detalle de una comprobación con su corrección para nginx" width="640">
</p>

<p align="center">
  <em>La página con el resultado real de analizar <code>github.com</code> el 23 de diciembre de 2026.</em>
</p>

> **Estado:** la versión 1.0 está casi terminada. Funcionan la API, la página web, la exportación y la protección del propio servicio. Falta por cerrar la publicación de `v1.0.0` (ver [próximos pasos](#próximos-pasos)). Este README solo describe lo que ya existe.

---

## Qué es Celada

Cuando visitas una web, el servidor envía, además de la página, unas instrucciones ocultas llamadas **cabeceras HTTP**. Algunas de ellas son **cabeceras de seguridad**: le dicen al navegador cómo proteger a quien visita la web, por ejemplo, que use siempre una conexión cifrada o que no permita que otra web la meta dentro de un marco para engañar al usuario.

Muchas webs, sobre todo de pequeñas empresas, no las configuran. No se nota a simple vista, así que sus responsables no saben que están expuestas a ataques conocidos.

**Celada** analiza esas cabeceras en segundos y devuelve:

- una **nota de la A a la F** y una puntuación de 0 a 100;
- para cada comprobación, **qué significa**, **cómo corregirla** y qué has dejado de cumplir;
- la **línea de configuración para nginx lista para copiar**;
- la **evolución** respecto al análisis anterior de la misma URL, y el informe **exportable** en HTML y JSON.

Está pensada para dos públicos: alguien no técnico que quiere saber si su web está bien protegida, y el desarrollador que tiene que corregirla.

## Por qué se llama Celada

La **celada** es un casco medieval que protegía la cabeza. Las **cabeceras** (*headers*) son la «cabeza» de cada respuesta de una web, y las de seguridad son su casco. Celada comprueba si esa cabeza va bien protegida.

Más detalles en el [registro de decisiones](docs/DECISIONES.md#por-qué-celada).

## Qué comprueba y cómo puntúa

Se parte de **100 puntos** y cada fallo resta. Las cabeceras se evalúan sobre la respuesta final, tras seguir las redirecciones.

| Comprobación | Correcto | Resta si no |
| --- | --- | --- |
| **HTTPS** | Se sirve por HTTPS y `http://` redirige | −5 si `http://` no redirige · −30 sin HTTPS |
| **Strict-Transport-Security** | `max-age` de 180 días o más e `includeSubDomains` | −5 si es débil · −20 si falta |
| **Content-Security-Policy** | Sin `unsafe-inline` ni `unsafe-eval` efectivos en scripts | −10 si es débil · −25 si falta |
| **Protección contra *clickjacking*** | `X-Frame-Options` o `frame-ancestors` | −15 |
| **X-Content-Type-Options** | `nosniff` | −5 |
| **Referrer-Policy** | Un valor que no filtra la URL completa | −2 a −5 |
| **Permissions-Policy** | Presente | −5 |
| **Cookies** | `Secure`, `HttpOnly` y `SameSite` | −2 a −7 por cookie (máximo −15) |
| **Exposición de información** | Sin versiones visibles | −5 por cabecera (máximo −10) |

**Nota final:** A desde 90, B desde 75, C desde 60, D desde 45, E desde 30 y F por debajo. **Sin HTTPS no se puede sacar más de una D.** Además, el informe reconoce sin sumar puntos algunas buenas prácticas (HSTS con `preload`, cookies con prefijo `__Host-` y `Cross-Origin-Opener-Policy: same-origin`) y avisa de lo que el análisis no puede ver, como una CSP definida en una etiqueta `<meta>`, porque no se descarga el cuerpo de la página.

Los pesos son una propuesta inicial, inspirada en criterios públicos como el OWASP Secure Headers Project y Mozilla HTTP Observatory (no se copia su puntuación). Están en un solo módulo, [`app/scanner/scoring.py`](app/scanner/scoring.py), y la tabla completa con todos los matices está en la [especificación](docs/ESPECIFICACION.md#5-comprobaciones-y-puntuación).

## Cómo se usa

Desde la **página web** (`http://localhost:8000`) o desde la **API**, documentada de forma interactiva en `/docs`:

| Endpoint | Qué hace |
| --- | --- |
| `POST /api/v1/analisis` | Analiza una URL y guarda el informe |
| `GET /api/v1/analisis?url=…` | Historial de análisis de una URL, sin hacer peticiones a esa web |
| `GET /api/v1/analisis/{id}` | Un informe guardado, con su evolución |
| `GET /api/v1/analisis/{id}/exportar?formato=html\|json` | Descarga el informe como archivo |
| `GET /api/v1/salud` | Comprueba que el servicio está en marcha |

Los errores usan el formato Problem Details (RFC 9457).

## Seguridad del propio servicio

Un escáner que visita las URLs que escribe cualquiera podría usarse para atacar redes internas. Por eso Celada se protege a sí misma desde el diseño. Las decisiones están razonadas en los [ADR](docs/adr/) y en el [registro de decisiones](docs/DECISIONES.md); el [modelo de amenazas](docs/MODELO_AMENAZAS.md) recoge cada amenaza con su protección, dónde se comprueba y lo que todavía no protege.

- **Contra SSRF:** valida todas las IPs a las que apunta un dominio y rechaza las internas, también las disfrazadas. Solo acepta `http` y `https` en los puertos 80 y 443, y sin usuario ni contraseña en la URL.
- **Contra el DNS rebinding:** se conecta exactamente a la IP que ha validado, sin volver a preguntar al DNS ([ADR 0002](docs/adr/0002-conexion-a-la-ip-validada.md)).
- **Cada redirección se valida** igual que la URL original. Como máximo hace **12 peticiones GET** por análisis y no descarga el cuerpo de la página.
- **Límites de uso:** 10 análisis por minuto por IP y 10 por hora por dominio, más una caché de 5 minutos ([ADR 0010](docs/adr/0010-limites-por-destino-y-cache.md)). Se llevan en memoria, así que el servicio debe ejecutarse con un solo proceso, como hace el `Dockerfile`.
- **Predica con el ejemplo:** el propio servicio envía una CSP estricta, HSTS y el resto de cabeceras que recomienda, y **saca una A analizándose a sí mismo**. Un test pasa sus cabeceras por las mismas reglas que un análisis y exige esa nota ([`tests/integration/test_own_headers.py`](tests/integration/test_own_headers.py)). La única excepción es `/docs`, que FastAPI sirve con código de un CDN.
- **Contra el XSS a través del informe:** las cabeceras de una web analizada son contenido no fiable. La página las inserta siempre como texto, y la exportación HTML usa escape automático y una CSP en `<meta>` que bloquea cualquier script ([ADR 0008](docs/adr/0008-pagina-interactiva-con-csp-estricta.md)).
- **Base de datos con permisos mínimos:** la aplicación usa un usuario que solo puede leer, insertar y borrar; las migraciones las aplica otro usuario, el propietario del esquema ([ADR 0001](docs/adr/0001-postgresql-en-lugar-de-sqlite.md)).
- **Contenedor endurecido:** usuario sin privilegios, sistema de archivos de solo lectura, sin capacidades, `no-new-privileges`, puerto publicado solo en `127.0.0.1` y PostgreSQL sin puertos publicados ni salida a Internet ([ADR 0004](docs/adr/0004-ejecucion-local-sin-exposicion.md)).
- **Cadena de suministro:** gitleaks en pre-commit y en CI, `pip-audit` en CI y Dependabot.

## Privacidad y uso responsable

- Celada hace solo peticiones GET, como una visita normal. No descarga la página, no rastrea, no escanea puertos ni prueba ataques.
- Se guarda la URL **sin parámetros ni fragmento**, porque pueden llevar datos personales; los valores de las cookies no se guardan; y **no se guarda la IP** de quien la usa (el límite por IP vive solo en memoria).
- Los análisis se conservan **90 días por defecto**, con borrado automático que se puede configurar ([ADR 0009](docs/adr/0009-privacidad-y-retencion.md)).
- Analiza solo webs propias o de las que tengas permiso para revisar.

## Cómo ejecutarlo

Celada está pensada para ejecutarse **en tu propio equipo**, no para exponerla a Internet. Mientras sea así, nadie más puede usarla.

### Con Docker (recomendado)

Necesitas Docker con Compose.

```bash
cp .env.example .env
# Cambia en .env las tres contraseñas de ejemplo (BD_CLAVE, BD_CLAVE_PROPIETARIO y POSTGRES_PASSWORD).
docker compose up --build
```

Después abre `http://localhost:8000`. Compose arranca PostgreSQL, aplica las migraciones y arranca la aplicación, que solo escucha en `127.0.0.1:8000`. Los datos viven en un volumen de Docker y sobreviven a los reinicios.

### Sin Docker, para desarrollar

Necesitas [uv](https://docs.astral.sh/uv/) (instala Python 3.15 en su propia carpeta, sin tocar el del sistema), Docker para la base de datos y Node.js para los tests del JavaScript.

```bash
cp .env.example .env
uv sync
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db
BD_USUARIO=celada_owner BD_CLAVE=<BD_CLAVE_PROPIETARIO de .env> uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --reload
```

La aplicación queda en `http://127.0.0.1:8000`. La guía completa de trabajo está en [CONTRIBUTING.md](CONTRIBUTING.md).

## Ejemplo

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/analisis \
  -H 'Content-Type: application/json' \
  -d '{"url": "https://github.com"}'
```

Respuesta real (`201`), con las comprobaciones correctas abreviadas:

```json
{
  "id": "6d8f86fd-cbc2-4437-a550-a48229f58c42",
  "url": "https://github.com/",
  "url_final": "https://github.com/",
  "redirecciones": [],
  "fecha": "2026-12-23T15:46:16.331456Z",
  "peticiones_realizadas": 2,
  "desde_cache": false,
  "nota": "A",
  "puntuacion": 90,
  "tope_aplicado": null,
  "resumen": { "correctas": 8, "mejorables": 0, "con_fallos": 2 },
  "evolucion": null,
  "resultados": [
    "…",
    {
      "comprobacion": "permissions-policy",
      "estado": "falta",
      "valor": null,
      "puntos": 5,
      "explicacion": "Limita qué funciones del navegador (cámara, micrófono, ubicación…) pueden usar tu web y los contenidos que incrusta.",
      "recomendacion": "Desactiva lo que no uses, por ejemplo: Permissions-Policy: camera=(), microphone=(), geolocation=().",
      "correcciones": {
        "nginx": "add_header Permissions-Policy \"camera=(), microphone=(), geolocation=()\" always;"
      },
      "referencia": "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Permissions-Policy"
    },
    "…"
  ],
  "bonus": ["HSTS con «preload»."],
  "limitaciones": [],
  "cabeceras": ["…"]
}
```

El campo `cabeceras` lista las que envió la web (las cookies, sin valor) y se ha abreviado aquí. Si la URL se había analizado antes, `evolucion` indica la nota anterior y qué comprobaciones han mejorado o empeorado.

## Tests y calidad

```bash
uv run pytest                                   # tests con cobertura
uv run ruff check . && uv run ruff format --check .   # lint y formato
uv run mypy                                     # tipos, en modo estricto
uv run pre-commit run --all-files               # todo lo anterior y gitleaks
uv run pip-audit                                # vulnerabilidades en dependencias
```

- Más de **1 300 tests** de Python: unitarios, de integración con PostgreSQL real y de propiedades con **Hypothesis** sobre la validación de URLs. Ninguno sale a Internet: la red está bloqueada con `pytest-socket` y las respuestas de otras webs se simulan.
- El JavaScript de la página se prueba con `node --test` y un DOM falso, lanzado desde `pytest`, sin dependencias de npm.
- Cobertura de ramas con umbral mínimo del 85 %; hoy está en el 100 %. Los módulos de protección contra SSRF (`url_guard.py` y `fetcher.py`) se mantienen al 100 %.
- Mypy en modo estricto, ruff y gitleaks en cada commit.
- La integración continua ([`ci.yml`](.github/workflows/ci.yml)) ejecuta en trabajos independientes la calidad, los tests, la búsqueda de secretos y la construcción de la imagen Docker, con las acciones fijadas por hash.

## Calibración

La puntuación se ha contrastado con Mozilla HTTP Observatory en 22 webs públicas (23 de diciembre de 2026), con los resultados anonimizados. De las 19 comparables, 10 sacan la misma letra y 17 quedan a una letra o menos; Celada es más exigente en `Referrer-Policy` y `Permissions-Policy`, que Observatory trata como bonus. Tres webs no son comparables porque su sistema antibots devolvió otra respuesta, y hay una diferencia que no sé explicar porque la API de Observatory no da el detalle por prueba. No se ha cambiado ningún peso. El detalle está en [`docs/CALIBRACION.md`](docs/CALIBRACION.md).

## Próximos pasos

**Para cerrar la versión 1.0:** la etiqueta `v1.0.0` y su release en GitHub (el [`CHANGELOG`](CHANGELOG.md) ya está).

**Versión 1.1:** exportación en PDF y enlace permanente a cada informe, insignia SVG con la nota, correcciones para Apache, Caddy, Netlify y helmet, tests de mutación con `mutmut`, Trivy y SBOM en el CI, firewall de salida en local, demo pública en un VPS, y una CLI y una GitHub Action que hagan fallar el CI si la nota baja de un umbral.

El trabajo pendiente está en el [backlog](docs/BACKLOG.md) y en las issues del repositorio.

## Documentación

| Documento | Para quién | Qué contiene |
| --- | --- | --- |
| [Especificación](docs/ESPECIFICACION.md) | Cualquiera con interés técnico | Qué se construye, con todo el detalle |
| [Modelo de amenazas](docs/MODELO_AMENAZAS.md) | Técnicos y revisores de seguridad | Qué amenazas hay, qué las impide y qué falta |
| [Registro de decisiones](docs/DECISIONES.md) | Cualquiera | Qué se ha decidido y por qué, incluidas las propuestas descartadas |
| [ADRs](docs/adr/) | Técnicos | Cada decisión técnica importante, con contexto, opciones y consecuencias |
| [Backlog](docs/BACKLOG.md) | Técnicos | Las tareas del proyecto, por fases y prioridades |
| [Guía de contribución](CONTRIBUTING.md) | Desarrolladores | Convenciones de código, tests y Git |
| [AGENTS.md](AGENTS.md) | Agentes de programación | Instrucciones para trabajar en el repositorio |
| [Marca](docs/marca/) | Cualquiera | Logotipo e icono, y cómo usarlos |

## Autor

**Chema Segarra** · Senior Python Backend Developer

[LinkedIn](https://www.linkedin.com/in/chegarra) · [GitHub](https://github.com/Chegarra)

Celada es el **primer proyecto de Kodix**, mi fábrica de ideas: proyectos pequeños, terminados y con su código abierto.

## Licencia

[MIT](LICENSE).
