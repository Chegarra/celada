# Celada · Especificación

*Escáner de cabeceras de seguridad HTTP*

**Proyecto n.º 1 de Kodix** · Autor: Chema Segarra · Versión del documento: 1.2 (16 de diciembre de 2026)

---

## 0. Cambios respecto a la versión 1.0

- **Nombre del proyecto: Celada** (antes, «Escáner de cabeceras de seguridad»). Kodix es el escaparate donde se publica, no el nombre del proyecto. Repositorio `celada`, `User-Agent` `Celada/1.0` y logotipo propio (`docs/marca/`). El porqué está en el README y en `docs/DECISIONES.md`.
- **Registro de decisiones** en `docs/DECISIONES.md`, con ADRs para las decisiones técnicas importantes (`docs/adr/`).
- **Peticiones por análisis:** ya no es «una sola GET», sino las necesarias para cada comprobación, con un máximo documentado (sección 6.3).
- **Página web interactiva con JavaScript** (en archivos propios, sin código en línea) y **exportación** del informe en HTML, JSON y PDF.
- **Errores:** `422` para cualquier entrada no válida y `403` solo para destinos bloqueados, siempre en formato Problem Details.
- **Privacidad:** se guarda la URL sin *query string* ni fragmento; historial de 90 días con borrado automático configurable.
- **Límites:** además del límite por IP del cliente, límite por dominio de destino y caché de 5 minutos, con su justificación.
- **SSRF reforzado:** se validan todas las IPs del DNS, se bloquean NAT64, 6to4, Teredo y formatos numéricos raros de IP, y httpx ignora los proxies del entorno.
- **Puntuación:** topes de nota, matices de CSP (nonce, hash, `strict-dynamic`, `Report-Only`), bonus informativos y calibración frente a Mozilla HTTP Observatory.
- **Nuevas funciones:** correcciones listas para copiar, enlace permanente al informe, evolución respecto al análisis anterior e insignia SVG.
- **Calidad y seguridad del propio proyecto:** tests con Hypothesis, pip-audit, Dependabot, Trivy y SBOM, y un modelo de amenazas de una página.
- **Plan en 7 sesiones y 6 fases** (no por días), con prioridades P0, P1 y P2, puntos de control, estimación de cada issue y diario de trabajo.
- **Base de datos: PostgreSQL en lugar de SQLite** (propuesta inicial), con usuarios separados para migraciones y aplicación y sin puerto publicado. Decisión registrada en `docs/adr/0001-postgresql-en-lugar-de-sqlite.md`.
- **Entorno de trabajo:** Ubuntu Desktop con Docker Engine oficial, Python 3.15 gestionado con uv (sin tocar el Python del sistema) y pre-commit con ruff, mypy y gitleaks.
- **Convenciones de desarrollo** en `CONTRIBUTING.md`; instrucciones para agentes en `AGENTS.md` (estándar abierto), que `CLAUDE.md` importa. Se añaden SQLAlchemy asíncrono, Alembic, structlog y pytest-socket.
- **Ejecución en el PC de Chema** con Docker Compose como forma principal de uso. La demo pública pasa a ser opcional, siempre en un VPS y nunca expuesta desde el PC (sección 9).

---

## 1. Resumen

Una API en **Python + FastAPI** que, a partir de una URL, comprueba qué protecciones de seguridad configura una web en sus **cabeceras HTTP** y devuelve:

- una **nota de la A a la F** y una puntuación de 0 a 100;
- el resultado de cada comprobación, con **qué significa**, **qué riesgo supone** si falla y **cómo corregirlo**, en lenguaje sencillo y con la configuración lista para copiar.

Incluye una página web interactiva para que cualquiera pueda probarla escribiendo una URL, ver el resultado y exportarlo.

### El problema
Muchas webs, sobre todo de pymes, no configuran las cabeceras de seguridad básicas (HSTS, CSP, X-Frame-Options…). Quedan expuestas a ataques conocidos, y sus responsables no lo saben porque no hay nada visible que les avise.

### La solución
Un análisis en segundos, comprensible para alguien no técnico y útil para un desarrollador: nota global, detalle por cabecera, recomendación concreta para cada fallo y la línea de configuración que lo corrige.

### Qué debe demostrar el proyecto (para quien revise el perfil de Chema)
- Diseño de APIs REST limpias con FastAPI y Pydantic, siguiendo los estándares HTTP (códigos de estado, Problem Details).
- Código asíncrono, modular, tipado y con tests (incluidos tests basados en propiedades).
- **Criterio de seguridad**: el servicio se protege a sí mismo (SSRF, límites, timeouts, privacidad), tiene un modelo de amenazas y saca una A en su propio análisis.
- Cuidado de la cadena de suministro: dependencias auditadas e imagen Docker escaneada.
- Empaquetado profesional: Docker, CI, documentación y despliegue.
- **Buena gestión del proyecto:** backlog priorizado, issues pequeñas con criterios de aceptación, PRs revisables, decisiones documentadas en ADRs y estimaciones comparadas con el tiempo real.

### Carácter del proyecto
Es un proyecto **personal y no comercial**. Aun así, se diseña como si fuera a estar abierto al público, porque lo estará: cualquiera podrá escribir una URL en la demo. Si el proyecto tiene futuro, esta base debe servir sin rehacerla.

---

## 2. Alcance

El trabajo se organiza en **7 sesiones** (sección 11), con un mínimo de 2 horas y un objetivo de 4 por sesión, es decir, entre 14 y 28 horas. Por eso cada funcionalidad tiene una **prioridad**: la versión 1.0 es lo que entre, empezando siempre por P0.

### P0 · Imprescindible para la versión 1.0 usable
- Analizar una URL con las peticiones GET necesarias (sección 6.3) y sus redirecciones.
- Protección contra SSRF y timeouts, con todos los tests explícitos de la sección 6.11.
- Comprobar las cabeceras de la sección 5 y calcular la nota, con matices de CSP, topes y bonus.
- `POST /api/v1/analisis` y `GET /api/v1/analisis/{id}`, con errores Problem Details.
- Guardar cada análisis en PostgreSQL (URL sin query ni fragmento).
- Documentación interactiva automática (`/docs`).
- Página web interactiva básica: formulario, nota, puntuación y tarjetas por comprobación.
- Cabeceras propias con nota A (test de la sección 6.6).
- Docker Compose endurecido, CI (lint, tipos, tests, pip-audit, gitleaks) y README.
- ADR 0006 decidido y registro de decisiones al día (`docs/DECISIONES.md` y `docs/adr/`).

### P1 · Importante (si las sesiones dan para más de 2 horas)
- Historial por URL y **evolución** respecto al análisis anterior.
- Retención de 90 días con borrado automático configurable.
- Límites por IP y por destino, y caché de 5 minutos.
- **Exportación** en JSON y HTML.
- **Correcciones listas para copiar** para nginx.
- Tests con Hypothesis sobre `url_guard`.
- Modelo de amenazas de una página.
- Calibración frente a Mozilla HTTP Observatory.
- Página web: filtros por estado y tarjetas desplegables.

### P2 · Si da tiempo (están en el milestone v1.1; se adelantan a la 1.0 solo si sobra tiempo)
- Exportación en PDF y **enlace permanente** (`/informe/{id}`).
- Insignia SVG con la nota.
- Correcciones listas para copiar en Apache, Caddy, `_headers` (Netlify y Cloudflare Pages) y helmet (Express).
- Tests de mutación con mutmut.
- Trivy y SBOM de la imagen Docker.
- Firewall de salida en local (`scripts/firewall_salida.sh`).
- Demo pública en un VPS (sección 9.2).

Mientras el servicio solo se ejecute en el PC (publicado en `127.0.0.1`), nadie más puede usarlo, y por eso los límites y la caché son P1. **Antes de cualquier exposición pública pasan a ser obligatorios.**

### Versión 1.1
- Todo lo P1 y P2 que no haya entrado en la 1.0.
- CLI y GitHub Action que hacen fallar el CI si la nota baja de un umbral (por ejemplo, B).

### Fuera de alcance (ideas para versiones siguientes)
- Análisis del certificado TLS (caducidad, versión de protocolo).
- Comparar varias webs a la vez.
- Informe redactado por IA en lenguaje natural.
- Autenticación con claves de API.
- Rastrear varias páginas de una misma web (solo se analiza la URL indicada).
- Comprobación de `security.txt` (RFC 9116).

---

## 3. Stack técnico

| Pieza | Elección | Motivo |
| --- | --- | --- |
| Lenguaje | Python 3.15 (instalado con uv; si alguna dependencia no lo soporta, 3.14) | Lenguaje principal de Chema; última versión estable |
| Framework | FastAPI + Pydantic | APIs tipadas y documentación automática |
| Cliente HTTP | httpx (asíncrono) | Control fino de redirecciones, timeouts y transporte |
| Persistencia | PostgreSQL (versión estable actual) con SQLAlchemy 2 en modo asíncrono (asyncpg) | Base de datos habitual en backend profesional, con concurrencia real; sin bloquear el bucle de eventos. Sustituye a SQLite (ver ADR 0001) |
| Migraciones | Alembic | Esquema versionado y reproducible |
| Logs | structlog, en JSON y con identificador por petición | Logs útiles sin datos personales |
| Plantillas | Jinja2 con escape automático | Exportación HTML del informe |
| Gestión de Python y dependencias | uv, con `pyproject.toml` y `uv.lock` | Una sola herramienta para la versión de Python, el entorno virtual y las dependencias; el mismo lock en el PC, el CI y la imagen Docker |
| Ganchos de Git | pre-commit con ruff, mypy y gitleaks | Errores de estilo, de tipos y secretos detectados antes de cada commit |
| Tests | pytest, pytest-asyncio, respx (simula httpx), pytest-socket (bloquea la red), Hypothesis, cobertura de ramas; mutmut opcional | Tests rápidos que no pueden salir a Internet, más tests basados en propiedades |
| Calidad | ruff (lint y formato), mypy en modo estricto | Código consistente y tipado |
| Seguridad de dependencias | pip-audit en CI, Dependabot | Vulnerabilidades conocidas detectadas a tiempo |
| Contenedor | Docker multietapa, usuario sin privilegios, `docker-compose.yml` | Despliegue reproducible |
| Escaneo de la imagen | Trivy en CI (y SBOM si da tiempo) | La imagen publicada no lleva vulnerabilidades críticas conocidas |
| CI | GitHub Actions: lint, tipos, tests, pip-audit, build y Trivy | Visible en el repositorio |
| Límite de peticiones | slowapi o implementación propia | Protección frente a abusos |
| Front-end | HTML, CSS y JavaScript sin frameworks, en archivos propios | CSP estricta y sin dependencias externas |

---

## 4. Diseño de la API

Prefijo: `/api/v1`. Formato JSON.

### 4.1 Errores

Todos los errores siguen el formato **Problem Details (RFC 9457)**, con `Content-Type: application/problem+json` y los campos `type`, `title`, `status` y `detail`. Esto incluye los errores de validación que FastAPI genera por su cuenta, que se reescriben con un manejador propio.

| Código | Cuándo |
| --- | --- |
| `422` | Cualquier entrada no válida: JSON mal formado, falta `url`, tipo incorrecto, esquema distinto de `http`/`https`, puerto distinto de 80/443, credenciales en la URL, más de 2048 caracteres, IP escrita en formato numérico no estándar. |
| `403` | La URL es válida, pero el destino no está permitido (IP no pública). Mensaje: «Destino no permitido», sin más detalles. |
| `404` | Análisis no encontrado. |
| `429` | Límite de peticiones superado (por IP o por destino). Incluye la cabecera `Retry-After`. |
| `502` | No se pudo conectar con la web, su certificado TLS no es válido o redirige demasiadas veces. |
| `504` | Tiempo agotado. |

Criterio: `422` significa «me has enviado algo incorrecto» y `403` significa «lo que pides está prohibido».

### 4.2 Endpoints

| Método y ruta | Qué hace | Respuestas |
| --- | --- | --- |
| `POST /api/v1/analisis` | Analiza una URL. Cuerpo: `{ "url": "https://ejemplo.com" }` | `201` con el informe nuevo · `200` con el informe en caché (`"desde_cache": true`) · `422` · `403` · `429` · `502` · `504` |
| `GET /api/v1/analisis/{id}` | Devuelve un análisis guardado | `200` · `404` |
| `GET /api/v1/analisis?url=…&limite=10` | Historial de análisis de una URL, del más reciente al más antiguo. Cada elemento es un resumen (`id`, `fecha`, `nota`, `puntuacion`, `url_final`); el detalle se pide por `id`. La URL se normaliza como al analizar (sin *query* ni fragmento) y no se hace ninguna petición a esa web. `limite` va de 1 a 50 | `200` (lista vacía si no hay análisis) · `422` |
| `GET /api/v1/analisis/{id}/exportar?formato=html\|json` | Descarga el informe como archivo (`Content-Disposition: attachment; filename="celada-{id}.{formato}"`). `formato` es obligatorio. `json` es el mismo informe que devuelve la consulta, con su evolución | `200` · `404` · `422` |
| `GET /api/v1/insignia?url=…` *(si da tiempo)* | SVG con la nota del **último análisis guardado**. Nunca lanza un análisis nuevo | `200` (si no hay análisis, muestra «sin analizar») |
| `GET /api/v1/salud` | Estado del servicio | `200` `{ "estado": "ok" }` |
| `GET /docs` y `GET /redoc` | Documentación interactiva (automática) | — |
| `GET /` | Página web para probar el escáner | — |
| `GET /informe/{id}` | Enlace permanente: la página web muestra ese informe | — |

El **PDF** se genera en el navegador a partir de la página del informe, con una hoja de estilos de impresión (`@media print`) y el botón «Descargar PDF». Así el servidor no necesita una librería de generación de PDF que procese contenido de terceros (las cabeceras analizadas), y la superficie de ataque es menor.

### 4.3 Informe (respuesta de un análisis)

Campos principales (los nombres del JSON van en español porque los ve el usuario):

- `id` (UUID), `url` (la pedida, sin *query string* ni fragmento), `url_final` (tras redirecciones), `redirecciones` (lista), `fecha` (ISO 8601, UTC)
- `peticiones_realizadas`: número de peticiones hechas en el análisis
- `desde_cache`: `true` si el informe viene de la caché
- `nota` (`A`–`F`), `puntuacion` (0–100)
- `tope_aplicado`: `null`, o el motivo por el que la nota está limitada (por ejemplo, «Sin HTTPS: nota máxima D»)
- `resumen`: `correctas`, `mejorables` y `con_fallos` (número de comprobaciones de cada clase; las informativas no cuentan)
- `evolucion`: `null` si es el primer análisis de esa URL; si no, `id_anterior`, `nota_anterior`, `puntuacion_anterior`, `fecha_anterior` y `cambios`. Cada cambio es una comprobación que resta distinto número de puntos que antes: `comprobacion`, `tendencia` (`mejora` si resta menos, `empeora` si resta más), `estado_anterior`, `estado`, `puntos_anteriores` y `puntos` (una comprobación que no existía o que ya no existe se compara como 0 puntos y su estado es `null`). Se calcula al leer; el informe guardado no cambia
- `resultados`: una entrada por comprobación, con:
  - `comprobacion` (por ejemplo, `strict-transport-security`)
  - `estado`: `correcto` · `mejorable` · `falta` · `riesgo` · `informativo`
  - `valor`: lo que envió el servidor (o `null`)
  - `puntos`: puntos restados (0 si está bien)
  - `explicacion`: qué hace esta protección, en una o dos frases
  - `recomendacion`: cómo corregirlo, con un ejemplo de valor recomendado
  - `correcciones`: configuración lista para copiar, por servidor (`{ "nginx": "add_header …;" }`)
  - `referencia`: enlace a MDN u OWASP
- `bonus`: lista de buenas prácticas adicionales detectadas (informativas, no suman puntos)
- `limitaciones`: avisos sobre lo que el análisis no puede ver (por ejemplo, una CSP definida en `<meta>` dentro del HTML)
- `cabeceras`: todas las cabeceras recibidas, como lista de `{ "nombre", "valor" }` porque pueden repetirse; las cookies van sin valor (para quien quiera revisarlas)

---

## 5. Comprobaciones y puntuación

Se parte de **100 puntos** y cada fallo resta. Los pesos son una **propuesta inicial**, inspirada en criterios públicos como el **OWASP Secure Headers Project** y **Mozilla HTTP Observatory** (no se copia su puntuación). Pesos, topes y umbrales de nota están en un único módulo de configuración para poder ajustarlos.

### 5.1 Comprobaciones

Las cabeceras se evalúan sobre la **respuesta final** tras las redirecciones.

| Comprobación | Correcto | Mejorable (resta) | Falta o riesgo (resta) |
| --- | --- | --- | --- |
| **HTTPS** | La web se sirve por HTTPS, y la versión `http://` redirige a `https://` (o no responde en el puerto 80) | Se sirve por HTTPS pero `http://` no redirige a `https://`: −5 | Sin HTTPS: −30 (HSTS no aplica) y **tope de nota D** |
| **Strict-Transport-Security** | `max-age` ≥ 15552000 (180 días) e `includeSubDomains` | `max-age` menor, o sin `includeSubDomains`: −5 | Ausente: −20 |
| **Content-Security-Policy** | Presente, sin `unsafe-inline` ni `unsafe-eval` efectivos en scripts, con `default-src` u `object-src` restringidos | Presente pero con `unsafe-inline` o `unsafe-eval` efectivos, o comodines (`*`): −10 | Ausente: −25 |
| **Protección contra clickjacking** | `X-Frame-Options: DENY` o `SAMEORIGIN`, o CSP con `frame-ancestors` | — | Ausente, o solo `ALLOW-FROM` (obsoleto): −15 |
| **X-Content-Type-Options** | `nosniff` | — | Ausente o con otro valor: −5 |
| **Referrer-Policy** | `no-referrer`, `same-origin`, `strict-origin` o `strict-origin-when-cross-origin` | `no-referrer-when-downgrade` u `origin`: −2 | `unsafe-url`: −5 · Ausente: −5 |
| **Permissions-Policy** | Presente | — | Ausente: −5 |
| **Cookies** (cada `Set-Cookie`) | Con `Secure`, `HttpOnly` y `SameSite` | Falta `SameSite`: −2 por cookie | Falta `Secure` (en HTTPS) o `HttpOnly`: −5 por cookie (máximo −15 en total) |
| **Exposición de información** | Sin versiones visibles (`Server` sin versión no resta) | — | `Server` con versión, `X-Powered-By`, `X-AspNet-Version`…: −5 (máximo −10) |
| **X-XSS-Protection** | Ausente o `0` | — | `1; mode=block`: informativo (cabecera obsoleta), no resta |

### 5.2 Matices de la CSP

- **`unsafe-inline` neutralizado:** si `script-src` incluye un *nonce*, un *hash* o `strict-dynamic`, los navegadores modernos ignoran `unsafe-inline`. En ese caso no resta, y el resultado lo explica.
- **`Content-Security-Policy-Report-Only`:** solo informa, no protege. Si es la única CSP, cuenta como **ausente**, con un mensaje propio: «Tienes una CSP en modo prueba; actívala cuando hayas revisado los informes».
- **Varias cabeceras CSP:** el navegador aplica todas a la vez, así que se evalúan en conjunto.
- **Sin límite de scripts:** una CSP sin `script-src` ni `default-src` es «mejorable», no ausente.
- **Comodines:** restan `*`, `https:` y `http:` en las fuentes de scripts, porque permiten cargar código de cualquier servidor. En el resto de directivas no restan.
- **`data:` en scripts:** resta como «mejorable», porque permite inyectar código dentro de la propia URL. No resta con `strict-dynamic` ni en otras directivas, como `img-src`.
- **CSP en `<meta>`:** no se detecta, porque no se descarga el cuerpo de la página. Se indica en `limitaciones` cuando falta la cabecera.

Matices del resto de cabeceras:

- **`frame-ancestors`:** si existe, el navegador ignora `X-Frame-Options`. Con `*`, `https:` o `http:` no protege y resta como ausente.
- **`Referrer-Policy`:** de una lista manda el último valor reconocido. `origin-when-cross-origin` es «mejorable» (−2), y un valor desconocido cuenta como ausente.

- **Cookies:** las dos restas se suman (una cookie sin `Secure` ni `SameSite` resta 7). El valor de cada cookie se sustituye por `[oculto]`.
- **Exposición:** restan `Server` con versión, `X-Powered-By`, `X-AspNet-Version` y `X-AspNetMvc-Version`.

### 5.3 Topes de nota

Algunos fallos son tan graves que la nota no puede ser alta, aunque el resto esté bien (criterio similar al de SSL Labs).

| Condición | Nota máxima |
| --- | --- |
| Sin HTTPS | D |

La lista de topes está en el módulo de configuración. El informe indica el tope aplicado en `tope_aplicado`.

### 5.4 Bonus informativos

No suman puntos, para que la escala siga siendo de 0 a 100 y la nota signifique siempre lo mismo. Se muestran en el informe como reconocimiento de buenas prácticas:

- HSTS con `preload`.
- Cookies con prefijo `__Host-`.
- `Cross-Origin-Opener-Policy: same-origin`.

### 5.5 Nota final

A ≥ 90 · B ≥ 75 · C ≥ 60 · D ≥ 45 · E ≥ 30 · F < 30. La puntuación nunca baja de 0. Después se aplican los topes.

### 5.6 Diseño de las reglas

Cada comprobación será una **regla independiente** (una clase o función por cabecera, con una interfaz común), para que añadir o cambiar reglas no toque el resto. Cada regla tendrá sus propios tests con casos correctos, mejorables y ausentes, y sus textos de corrección por servidor.

### 5.7 Calibración

Para comprobar que la puntuación tiene sentido:

1. Elegir unas 20 webs públicas variadas (grandes, pymes, administraciones, blogs).
2. Analizarlas con el escáner y con Mozilla HTTP Observatory.
3. Documentar en `docs/CALIBRACION.md` las diferencias de nota y su motivo, y ajustar pesos si alguna diferencia no está justificada.

Los resultados se publican **agregados o anonimizados**, sin señalar a ninguna empresa concreta.

---

## 6. Seguridad del propio servicio (prioritario)

El servicio hace peticiones a URLs que escribe cualquier persona. Sin protección, alguien podría usarlo para llegar a redes internas o a servicios de metadatos de la nube (**SSRF**), o para saturar webs ajenas.

### 6.1 Validación de la URL
- Solo esquemas `http` y `https`; solo puertos 80 y 443; longitud máxima de 2048 caracteres.
- Sin credenciales en la URL (`usuario:clave@`).
- Normalizar el dominio (minúsculas, IDNA).
- Rechazar IPs escritas en formatos numéricos no estándar: decimal (`http://2130706433`), octal (`http://0177.0.0.1`), hexadecimal (`http://0x7f.0.0.1`) o abreviado (`http://127.1`).
- Cualquier fallo de validación devuelve `422`.

### 6.2 Protección contra SSRF
- **Resolver el DNS antes de conectar** y validar **todas** las IPs que devuelva (A y AAAA). Si alguna no es pública, se rechaza la petición. Se rechazan:
  - privadas (10/8, 172.16/12, 192.168/16), loopback (127/8, ::1), link-local (169.254/16, incluida la de metadatos 169.254.169.254, y fe80::/10), CGNAT (100.64/10), redes únicas locales IPv6 (fc00::/7), multicast, reservadas y `0.0.0.0`;
  - IPv6 con IPv4 incrustada: IPv4 mapeada (`::ffff:0:0/96`), NAT64 (`64:ff9b::/96` y `64:ff9b:1::/48`), 6to4 (`2002::/16`) y Teredo (`2001::/32`). Se extrae la IPv4 incrustada cuando existe y también se valida.
  - Se usa el módulo `ipaddress` (`is_global` y comprobaciones explícitas).
- **Conectar a la IP ya validada** (no volver a resolver) para evitar el *DNS rebinding*, manteniendo el `Host` y el SNI correctos. Con httpx se hace con un transporte propio y la extensión `sni_hostname`.
- httpx se crea con **`trust_env=False`**, para que las variables de proxy del entorno (`HTTP_PROXY`, `HTTPS_PROXY`…) no puedan saltarse la protección.
- **Validar de nuevo cada redirección** con las mismas reglas. Máximo 5 redirecciones.
- Si el destino no está permitido: `403` con el mensaje «Destino no permitido», sin dar más detalles internos.

### 6.3 Peticiones y límites

**Peticiones por análisis** (siempre GET, sin descargar el cuerpo):
1. Una petición a la URL indicada, más sus redirecciones (máximo 5).
2. Si la URL final es `https://` y la cadena no pasó por `http://`, una petición adicional a la raíz (`/`, sin *query string*) de `http://` en el mismo dominio para comprobar si redirige a HTTPS (también con un máximo de 5 redirecciones).

En el peor caso son **12 peticiones**. Este máximo aparece en la página web y en el README.

**Límites:**
- Timeout de conexión de 5 s y total de 10 s por análisis.
- **No descargar el cuerpo**: leer solo las cabeceras y cerrar la conexión (petición en *streaming*). Límite máximo de lectura de 1 MB por seguridad.
- **Por IP del cliente:** 10 análisis por minuto (configurable). Cuenta toda petición de análisis, también las que acaban en error o se sirven de la caché. Se aplica una ventana deslizante en memoria.
- **Por dominio de destino:** máximo 10 análisis reales por hora para un mismo dominio, sumando todos los clientes (configurable). «Dominio» es el nombre de host exacto: `www.ejemplo.com` y `ejemplo.com` cuentan por separado. Se anota antes de conectar, también si el análisis falla; un acierto de caché no gasta cupo.
- **Caché:** si la misma URL se analizó hace menos de 5 minutos, se devuelve ese informe (`200`, `"desde_cache": true`) sin volver a conectar. La clave es la URL normalizada **completa** (la *query* distingue un análisis de otro), pero solo su hash vive en memoria, hasta 256 informes. Un informe entra en la caché una vez guardado.
- Los límites y la caché viven en la memoria de un solo proceso y se reinician con él.
- `User-Agent` identificable y honesto: `Celada/1.0 (+https://github.com/Chegarra/celada)`.

**Por qué estos límites aunque el proyecto no sea comercial:** el servicio lanza peticiones en nombre de personas anónimas. Sin un límite por destino, varias personas (o una sola con muchas IPs) podrían usarlo para saturar una web ajena o para ocultar el origen de su tráfico. Lo que está en juego es real aunque no haya clientes: la IP del servidor puede acabar en listas de bloqueo, el proveedor de hosting puede suspender la cuenta por abuso y el nombre de Kodix aparece en el `User-Agent` de cada petición. Además, la caché reduce el consumo, lo que importa en un plan de hosting gratuito o barato.

### 6.4 IP del cliente detrás de un proxy
- Por defecto, la IP del cliente es la de la conexión TCP y **no se confía en `X-Forwarded-For`**.
- Si el servicio se despliega detrás de un proxy o de una plataforma (PaaS, CDN), se configura la lista de proxies de confianza (`PROXIES_CONFIANZA`) y solo entonces se lee la IP real de `X-Forwarded-For`.
- Con la conexión de un proxy de confianza se recorre `X-Forwarded-For` de derecha a izquierda hasta la primera IP que no sea de confianza; lo que haya a su izquierda lo puede escribir el cliente. Una cabecera ausente o mal formada se ignora. Las IPv6 se agrupan por su prefijo /64.
- Motivo: si se confía siempre en esa cabecera, cualquiera puede falsearla y saltarse el límite por IP; si nunca se confía estando detrás de un proxy, todos los clientes parecen la misma IP y el límite bloquea a todos a la vez.

### 6.5 Uso responsable
- Solo se hacen peticiones GET a la URL indicada y, si hace falta, a su versión `http://` (sección 6.3), como una visita normal. Nada de escanear puertos, rastrear ni probar ataques.
- La página web y el README lo dejan claro.

### 6.6 Cabeceras del propio servicio
El servicio envía todas las cabeceras que recomienda y **debe sacar una A analizándose a sí mismo**. Es un detalle que se puede enseñar en el README y en LinkedIn.

Cabeceras que envía en todas sus respuestas (`app/security_headers.py`):
- `Content-Security-Policy` estricta: `default-src 'none'`, `script-src 'self'`, `style-src 'self'`, `img-src`, `font-src` y `connect-src` solo `'self'`, `base-uri 'none'`, `frame-ancestors 'none'`, `object-src 'none'`.
- `Strict-Transport-Security: max-age=63072000; includeSubDomains` (siempre; sin `preload`).
- `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` y `Permissions-Policy` (sin cámara, micrófono, geolocalización, pagos ni USB).
- `Cross-Origin-Opener-Policy: same-origin` (bonus) y `Cross-Origin-Resource-Policy: same-origin`.
- **Excepción:** `/docs`, `/redoc` y `/docs/oauth2-redirect` llevan una CSP más laxa, porque FastAPI los sirve con código de un CDN y un script en línea.

Cómo se comprueba:
- **En local y en CI:** un test de integración pide `/` y `/api/v1/salud` con el cliente de pruebas, pasa las cabeceras recibidas por las mismas reglas y la misma puntuación, como si se sirvieran por HTTPS, y exige una A. No se puede hacer con un análisis normal, porque el propio escáner rechaza `localhost` (protección SSRF), y eso es correcto.
- **En la demo pública (si existe):** un análisis real de su propia URL. Si Caddy o la plataforma añaden una cabecera `Server`, debe ser sin versión.

### 6.7 Exportación segura
- Los valores de las cabeceras analizadas son **contenido no fiable**: pueden contener HTML o JavaScript malicioso.
- La exportación HTML se genera con Jinja2 y escape automático. El archivo exportado es autocontenido (estilos incluidos, sin scripts) y lleva una CSP en `<meta>` que bloquea cualquier script. La CSP es `default-src 'none'` y solo permite el bloque de estilos por su hash (`style-src 'sha256-…'`), sin `unsafe-inline`; `base-uri` y `form-action` también en `'none'`. Una referencia que no sea `https://` se muestra como texto, no como enlace.
- La página web muestra los valores siempre como texto (`textContent`), nunca como HTML (`innerHTML`).
- La insignia SVG escapa todo el texto que incluye.

### 6.8 Privacidad y retención
- Se guarda la URL **sin *query string* ni fragmento**, porque pueden contener tokens o datos personales. El análisis sí se hace con la URL completa. Lo mismo vale para `url_final` y `redirecciones`, y en `cabeceras` las cookies van sin valor.
- No se guarda la IP de los clientes; el límite por IP se lleva solo en memoria.
- Los análisis se conservan **90 días** (`RETENCION_DIAS=90`).
- El **borrado automático** de los análisis caducados es opcional: está activado por defecto y se puede desactivar con `BORRADO_AUTOMATICO=false`. Con él activado, la aplicación borra los caducados al arrancar y después cada hora, así que un análisis caducado puede seguir siendo legible hasta la siguiente pasada. Desactivado, los análisis se conservan hasta que se borren a mano.
- La página web lo explica en una línea junto al pie.

### 6.9 Cadena de suministro
- **gitleaks** en pre-commit y en CI: impide subir secretos al repositorio.
- **pip-audit** en CI: falla si hay dependencias con vulnerabilidades conocidas.
- **Dependabot** para dependencias de Python, GitHub Actions y la imagen base de Docker.
- **Trivy** en CI: falla si la imagen tiene vulnerabilidades críticas o altas con corrección disponible.
- **SBOM** de la imagen *(si da tiempo)*.

### 6.10 Modelo de amenazas
En `docs/MODELO_AMENAZAS.md`, de una página. Borrador:

| Amenaza | Quién y cómo | Protección |
| --- | --- | --- |
| Acceso a redes internas (SSRF) | Alguien pide una URL que apunta, directa o indirectamente, a una IP interna o al servicio de metadatos | Validación de URL, todas las IPs validadas, IP fijada, redirecciones revalidadas (6.1, 6.2) |
| DNS rebinding | El dominio resuelve a una IP pública al validar y a una privada al conectar | Conexión directa a la IP ya validada (6.2) |
| Uso como arma contra terceros | Muchas peticiones contra una misma web, desde una o varias IPs | Límite por IP, límite por destino, caché, solo GET y sin cuerpo (6.3) |
| Saturación del propio servicio | Peticiones masivas o webs que responden muy despacio | Límites, timeouts y lectura máxima de 1 MB (6.3) |
| Saltarse el límite por IP | Falsear `X-Forwarded-For` | Solo se confía en proxies configurados (6.4) |
| XSS a través del informe | Una web devuelve cabeceras con código malicioso | Escape en la página, en la exportación y en la insignia (6.7) |
| Fuga de datos sensibles | URLs con tokens que quedan guardadas o visibles en el historial | Se guarda la URL sin query ni fragmento; retención limitada (6.8) |
| Abuso de la base de datos | Alguien que comprometa la app intenta borrar tablas o leer otras bases | Usuario de la app con permisos mínimos, PostgreSQL sin puerto publicado y en red interna (9.1) |
| Dependencias comprometidas | Vulnerabilidad en una librería o en la imagen base | pip-audit, Dependabot, Trivy (6.9) |
| Secretos en el repositorio | Una clave o un `.env` subidos por error a GitHub | gitleaks en pre-commit y en CI; `.env` en `.gitignore`, solo `.env.example` en el repositorio |
| Acceso a la red de casa | Un fallo en `url_guard` permite llegar al router u otros equipos | Publicación solo en `127.0.0.1` y firewall de salida en `DOCKER-USER` (9.1) |

### 6.11 Tests de seguridad obligatorios
Tests que demuestren que se rechazan, entre otros:
- `http://127.0.0.1`, `http://localhost`, `http://169.254.169.254`, `http://[::1]`, `http://10.0.0.1`;
- `http://2130706433`, `http://0177.0.0.1`, `http://0x7f.0.0.1`, `http://127.1`;
- `http://[::ffff:127.0.0.1]`, `http://[64:ff9b::a00:1]` y direcciones 6to4 y Teredo que contienen IPs privadas;
- un dominio que resuelve a IP privada (simulado);
- un dominio que resuelve a una IP pública **y** a una privada (simulado);
- una redirección de una web pública a una IP privada;
- `file://`, `ftp://`, `gopher://`;
- puertos distintos de 80 y 443, y URLs con credenciales;
- que httpx ignora las variables de entorno de proxy.

**Tests basados en propiedades (Hypothesis)** sobre `url_guard`:
- ninguna IP generada que no sea global se acepta nunca, en ninguno de sus formatos (IPv4, IPv6, mapeada, incrustada);
- ninguna URL generada con esquema distinto de `http`/`https`, puerto no permitido o credenciales se acepta nunca;
- la validación nunca lanza una excepción no controlada, con cualquier texto de entrada.

**Tests de escape:** cabeceras con `<script>` y otros contenidos maliciosos no se ejecutan en la exportación HTML ni en la insignia.

**Base de datos en los tests:** los tests de reglas y de `url_guard` no usan base de datos. Los de integración usan un PostgreSQL real (servicio de GitHub Actions en el CI, el contenedor de Docker Compose en local). `pytest-socket` permite solo la conexión a ese PostgreSQL y sigue bloqueando cualquier otra salida a la red.

---

## 7. Arquitectura y estructura propuesta

```
celada/
├── app/
│   ├── main.py              # creación de la app, middlewares, cabeceras propias
│   ├── config.py            # configuración con pydantic-settings (variables de entorno)
│   ├── api/
│   │   ├── routes.py        # endpoints
│   │   └── errors.py        # errores Problem Details (incluida la validación de FastAPI)
│   ├── scanner/
│   │   ├── url_guard.py     # validación de URL y protección SSRF
│   │   ├── fetcher.py       # cliente httpx seguro (transporte con IP fijada, redirecciones)
│   │   ├── rules/           # una regla por comprobación (hsts.py, csp.py, cookies.py…)
│   │   ├── fixes/           # correcciones listas para copiar, por servidor (nginx.py…)
│   │   ├── scoring.py       # pesos, topes, puntuación y nota
│   │   ├── cache.py         # caché de análisis recientes y límite por destino
│   │   └── service.py       # orquesta: caché → validar → pedir → evaluar → comparar → guardar
│   ├── export/
│   │   ├── html.py          # exportación HTML autocontenida (Jinja2)
│   │   ├── badge.py         # insignia SVG (si da tiempo)
│   │   └── templates/
│   ├── db/                  # modelos, repositorio asíncrono (PostgreSQL) y borrado de análisis caducados
│   ├── schemas.py           # modelos Pydantic de entrada y salida
│   └── web/static/          # página web (HTML, CSS, JS y tipografías propias)
├── tests/
│   ├── unit/                # reglas, puntuación, url_guard, exportación
│   ├── property/            # tests con Hypothesis
│   ├── integration/         # endpoints con respx (sin salir a Internet)
│   └── fixtures/            # cabeceras reales anonimizadas
├── migrations/              # Alembic
├── scripts/
│   ├── calibracion.py       # comparación con Mozilla HTTP Observatory
│   ├── crear_backlog.py     # crea etiquetas, milestones, issues y tablero en GitHub
│   └── firewall_salida.sh   # reglas DOCKER-USER para bloquear la salida a redes internas
├── docs/
│   ├── ESPECIFICACION.md
│   ├── MODELO_AMENAZAS.md
│   ├── CALIBRACION.md
│   ├── BACKLOG.md           # issues por fases y prioridades (generado por scripts/crear_backlog.py)
│   ├── DIARIO.md            # 3 o 4 líneas al final de cada sesión
│   ├── DECISIONES.md        # registro de todas las decisiones, con enlace a su ADR
│   ├── marca/               # logotipo e icono (SVG y PNG)
│   └── adr/                 # decisiones técnicas (0001-postgresql-en-lugar-de-sqlite.md…)
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
├── .pre-commit-config.yaml
├── .gitignore               # incluye .env
├── alembic.ini
├── .github/
│   ├── workflows/ci.yml
│   ├── dependabot.yml
│   └── pull_request_template.md
├── .env.example
├── README.md
├── CONTRIBUTING.md          # convenciones de desarrollo
├── CHANGELOG.md
├── AGENTS.md                # instrucciones para agentes (estándar abierto)
├── CLAUDE.md                # importa AGENTS.md y añade lo específico de Claude Code
└── LICENSE                  # MIT
```

**Flujo de un análisis:** `routes` → `service` → `cache` (¿hay un análisis reciente? ¿se supera el límite por destino?) → `url_guard` (valida la URL y resuelve el DNS) → `fetcher` (petición a la IP validada, revalidación de redirecciones y comprobación de `http://`) → `rules` (evalúa cada cabecera) → `scoring` (puntuación, topes y nota) → `service` (compara con el análisis anterior) → `db` (guarda) → respuesta.

---

## 8. Página web

### 8.1 Funcionamiento
- Una sola página servida por la propia API en `/`, con JavaScript en archivos propios que llama a la API.
- Título, una línea explicativa, un campo para la URL y un botón «Analizar».
- Estado de carga visible mientras se hace el análisis, y mensajes de error claros para cada código (422, 403, 429…).
- Resultado visual: la **nota grande** (con un color por nota), la puntuación, el tope aplicado si lo hay, y una tarjeta por comprobación (estado, explicación y recomendación).
- Tarjetas **desplegables** con el detalle técnico y **filtro por estado** (ver solo fallos, mejorables…).
- **Corrección lista para copiar** en cada fallo, con botón «Copiar» y selector de servidor (solo nginx en v1).
- **Evolución:** si hay un análisis anterior, se muestra «Antes: C · Ahora: A» y qué ha cambiado.
- **Enlace permanente** (`/informe/{id}`) con botón para copiarlo.
- **Exportar:** botones «HTML», «JSON» y «PDF». El PDF usa el diálogo de impresión del navegador con estilos de impresión.
- Si JavaScript está desactivado, un mensaje `<noscript>` indica que la página lo necesita y enlaza a la documentación de la API.

### 8.2 Seguridad de la página
- Sin JavaScript ni estilos en línea, para aplicar una CSP estricta (`script-src 'self'`, `style-src 'self'`).
- Los valores recibidos de las webs analizadas se insertan siempre como texto, nunca como HTML.

### 8.3 Diseño
- **Logotipo de Celada** (`docs/marca/`): icono en la cabecera de la página y como favicon (SVG servido por el propio servicio).
- Identidad de Kodix: colores `#0A7F9C` (acento en tema claro), `#3DD6F5` (acento en tema oscuro), `#0B0F14` (texto y fondo oscuro), tipografías Space Grotesk e Inter **servidas desde el propio servicio** (nada de Google Fonts ni CDN).
- Accesible: etiquetas, contraste, uso completo con teclado y resultado anunciado a lectores de pantalla (`aria-live`).
- Adaptada al móvil.
- Pie con: «Un proyecto de Kodix · Chema Segarra», enlace al código, aviso de uso responsable (con el máximo de peticiones por análisis) y nota de privacidad (qué se guarda y durante cuánto tiempo).

---

## 9. Ejecución y despliegue

El proyecto no tiene fin comercial. La forma principal de uso es **en el PC de Chema con Docker Compose**; la demo pública es opcional.

### 9.1 Ejecución en el PC (principal)
- Entorno de referencia: **Ubuntu Desktop** con **Docker Engine instalado desde el repositorio oficial de Docker** (no los paquetes `docker.io` de Ubuntu).
- Python para desarrollo: lo instala uv en su propia carpeta. **No se sustituye el Python del sistema** (Ubuntu lo usa para sus propias herramientas).
- **Docker se salta UFW:** los puertos publicados por contenedores no pasan por las reglas de UFW. Por eso es obligatorio publicar solo en `127.0.0.1`.
- **Firewall de salida en local (recomendado):** reglas en la cadena `DOCKER-USER` que impiden al contenedor llegar a redes privadas, link-local y metadatos, dejando pasar el DNS. El repositorio incluye un script (`scripts/firewall_salida.sh`) para aplicarlas y quitarlas, documentado en el README.
- **Privilegios de Docker:** pertenecer al grupo `docker` equivale a tener acceso de root. Decidido en el ADR 0006: se usa Docker normal y se acepta ese riesgo de forma consciente en el PC personal (no *rootless*, para poder aplicar el firewall de salida en `DOCKER-USER`).
- `docker compose up` arranca el servicio sin pasos manuales, en `http://localhost:8000`.
- **PostgreSQL** corre como un segundo servicio en el mismo `docker-compose.yml`:
  - **sin puerto publicado**: solo es accesible desde una red interna de Docker (`internal: true`), ni siquiera desde el PC;
  - datos en un **volumen de Docker** con nombre, así que sobreviven a reinicios y a reconstrucciones de la imagen;
  - `healthcheck`, y la app espera a que la base de datos esté lista antes de arrancar;
  - **dos usuarios**: uno propietario del esquema, usado solo por las migraciones de Alembic, y otro para la aplicación, que solo puede leer, insertar y borrar en sus tablas (sin crear ni borrar tablas, ni gestionar usuarios);
  - credenciales en `.env` (nunca en el repositorio; solo `.env.example` con valores de ejemplo);
  - las migraciones se aplican en un paso propio al arrancar (servicio o comando `migrate`), con el usuario propietario.
- La app está en dos redes: la interna (para hablar con PostgreSQL) y otra con salida a Internet (para analizar webs). PostgreSQL no tiene salida a Internet.
- El puerto se publica **solo en `127.0.0.1`** (`127.0.0.1:8000:8000`), no en todas las interfaces. Así nadie de la misma red local o wifi puede usar el escáner.
- El contenedor se endurece igual que en producción: usuario sin privilegios, sistema de archivos de solo lectura salvo el volumen, `cap_drop: ALL` y `no-new-privileges`.
- Las protecciones SSRF son igual de importantes en local: desde el PC, una «red interna» es la red de casa (router, NAS, impresoras…).
- Sin proxy delante, así que `PROXIES_CONFIANZA` queda vacía y no se confía en `X-Forwarded-For` (sección 6.4).

### 9.2 Demo pública (opcional)
- **No se expone el servicio desde el PC** (ni abriendo puertos en el router ni con túneles). Si alguna vez fallara la protección SSRF, el escáner daría acceso a la red de casa, y en Docker Desktop no es práctico poner un firewall de salida fiable.
- Si se quiere una demo en vivo, se despliega en un **VPS** con el mismo `docker-compose.yml` y un archivo adicional `docker-compose.prod.yml` que añade **Caddy** (HTTPS automático). Solo Caddy publica puertos (80 y 443); la app solo habla con Caddy, que es el único proxy de confianza.
- Endurecimiento mínimo del VPS:
  - SSH solo con clave y sin acceso como root (mejor aún, SSH accesible solo por una VPN como Tailscale);
  - firewall de entrada abierto solo en 80 y 443;
  - actualizaciones de seguridad automáticas (`unattended-upgrades`);
  - **firewall de salida** en la cadena `DOCKER-USER`, que bloquea el tráfico del contenedor hacia redes privadas, link-local y metadatos (dejando pasar el DNS): defensa en profundidad por si fallara `url_guard`;
  - copias de seguridad de PostgreSQL (`pg_dump`) fuera del servidor.
- Alternativa si no se quiere mantener un servidor: una plataforma (PaaS) que acepte Docker con volúmenes persistentes. Se pierde el firewall de salida; la protección de la aplicación es la misma.

---

## 10. README del repositorio (lo que debe contener)

Es lo primero que verá un reclutador. Debe incluir:

1. Logotipo, nombre, una frase de qué hace, **por qué se llama Celada** y **captura o GIF** de la página.
2. Enlace a la ficha en la web de Kodix y, si existe, a la **demo en vivo**.
3. Insignias: CI, cobertura, versión de Python, licencia y (si da tiempo) la nota del propio servicio.
4. Qué comprueba y cómo puntúa (tabla resumida, con los topes).
5. **Decisiones técnicas y de seguridad** (SSRF, IP fijada, límites por IP y por destino, privacidad, cabeceras propias), con enlace al modelo de amenazas: es la parte que demuestra criterio senior.
6. Resumen de la **calibración** frente a Mozilla HTTP Observatory.
7. Cómo ejecutarlo en tu PC: con `docker compose up` (opción principal) y sin Docker para desarrollo.
8. Ejemplo de petición y respuesta.
9. Tests y calidad (cómo lanzarlos, cobertura, Hypothesis, pip-audit y Trivy).
10. Uso responsable y privacidad.
11. Próximos pasos (sección 2).
12. Autor con enlaces a LinkedIn, GitHub y Kodix.

---

## 11. Planificación

### 11.1 Sesiones, no días
- El objetivo es una **versión 1.0 usable en 7 sesiones de trabajo**, que normalmente serán días seguidos. Si un día no hay sesión, el plan no se descoloca: la sesión se hace al siguiente.
- Cada sesión dura **al menos 2 horas**, con un objetivo de 4.
- La fecha de inicio se fija al poner el proyecto en marcha.

### 11.2 Fases (milestones de GitHub)
Cada fase es un milestone. Las fases no tienen un número fijo de sesiones: una fase puede ocupar media sesión o dos.

| Fase | Contenido principal | Punto de control |
| --- | --- | --- |
| **1 · Base** | Repositorio, uv, herramientas, CI, Docker Compose con PostgreSQL, Alembic, `/salud`, Problem Details | CI en verde y `docker compose up` funcionando |
| **2 · Seguridad de red** | `url_guard`, `fetcher`, IP fijada, redirecciones, tests de SSRF | **No se avanza sin la protección SSRF completa y con sus tests.** Si hay retraso, se recorta de P2 y P1, nunca de la seguridad |
| **3 · Análisis** | Reglas, puntuación, topes, bonus y servicio | Una URL simulada produce un informe completo en los tests |
| **4 · API y datos** | Endpoints, repositorio en PostgreSQL, tests de integración | El análisis completo funciona por API |
| **5 · Web** | Página interactiva y cabeceras propias con A | **La versión es usable de principio a fin.** Si no, la siguiente sesión se dedica a terminarla y el README se simplifica |
| **6 · Publicación** | README, ADRs, `CHANGELOG`, etiqueta `v1.0.0`, ficha de Kodix y LinkedIn | Versión `v1.0.0` publicada en GitHub |

Lo que no entre va al milestone **v1.1**, que queda visible en el repositorio como hoja de ruta.

### 11.3 Prioridades y orden de recorte
- Las prioridades **P0, P1 y P2** son las de la sección 2. Dentro de cada fase se hace primero todo lo P0.
- Si hay que recortar, se quita en este orden: insignia → correcciones para otros servidores → mutmut → SBOM y Trivy → demo pública → PDF y enlace permanente → evolución.

### 11.4 Issues y tablero
- **Issues pequeñas**: ninguna pasa de L. Si una issue parece mayor, se divide. Cada PR debe poder revisarse en unos 15 minutos.
- Cada issue tiene **criterios de aceptación**, sus **dependencias** («bloqueada por #5»), una etiqueta de **área** y otra de **prioridad**.
- Etiquetas de área: `seguridad`, `reglas`, `api`, `datos`, `web`, `infra`, `calidad`, `docs`. Etiquetas de prioridad: `P0`, `P1`, `P2`.
- **GitHub Project** con las columnas Pendiente → Lista → En curso → En revisión → Hecha, y dos campos propios:
  - **Estimación:** S (unos 30 minutos), M (1 hora) o L (2 horas). Mide el **tiempo de Chema** (explicar la tarea al agente, revisar el PR y probar), no el tiempo que tarda el agente en escribir el código;
  - **Tiempo real:** horas reales, anotadas al cerrar la issue.
- Al terminar la v1.0 se compara la estimación con el tiempo real y se documenta la desviación (en `DIARIO.md` y en la ficha de Kodix).
- El detalle de las issues está en `docs/BACKLOG.md`.

### 11.5 Replanificación
La suma de las estimaciones P0 ronda las **27 horas**, es decir, 7 sesiones de unas 4 horas. Con sesiones de 2 horas no da tiempo. Por eso, en el **punto de control de la fase 2** se compara lo estimado con lo real y se replanifica: o se aceptan más sesiones para la v1.0, o se pasan issues P0 menos críticas a P1. Esa decisión se anota en `DIARIO.md`.

### 11.6 Rutina de cada sesión
- **Al empezar (10 minutos):** elegir las issues de la sesión y moverlas a «Lista».
- **Durante la sesión:** el agente trabaja issue a issue; Chema revisa cada PR antes de fusionarlo.
- **Al terminar (10 minutos):** actualizar el tablero y escribir 3 o 4 líneas en `docs/DIARIO.md`: qué se hizo, qué costó y qué se decidió. El diario es la base de «Lo que aprendí» y de la publicación en LinkedIn.

---

## 12. Definición de terminado (versión 1.0)

### Obligatorio
- [ ] Todas las issues P0 cerradas.
- [ ] Todos los tests pasan en CI y la cobertura de ramas es de al menos un 85 % (100 % en `url_guard`).
- [ ] Los tests explícitos de SSRF de la sección 6.11 existen y pasan.
- [ ] Todos los errores de la API usan Problem Details con los códigos de la sección 4.1.
- [ ] ruff y mypy (estricto) sin errores; pip-audit y gitleaks sin hallazgos.
- [ ] `docker compose up` arranca el servicio en el PC sin pasos manuales: app publicada solo en `127.0.0.1`, PostgreSQL sin puerto publicado y datos en un volumen.
- [ ] La app usa un usuario de PostgreSQL con permisos mínimos.
- [ ] La URL se guarda sin query ni fragmento.
- [ ] El test de cabeceras propias exige y obtiene una **A** (sección 6.6).
- [ ] Registro de decisiones (`docs/DECISIONES.md`) y ADRs al día, con el 0006 decidido.
- [ ] README completo (sección 10) con captura o GIF, `CHANGELOG.md` y etiqueta `v1.0.0`.
- [ ] Ficha publicada en la web de Kodix y publicación en LinkedIn.

### Si se incluyeron (P1 y P2)
- [ ] La exportación funciona en los formatos incluidos, y los tests de escape pasan.
- [ ] El borrado automático funciona.
- [ ] Tests de Hypothesis sobre `url_guard`.
- [ ] Modelo de amenazas y calibración documentados.
- [ ] Trivy sin vulnerabilidades críticas ni altas con corrección disponible.
- [ ] Si hay demo pública, saca una A analizándose a sí misma.

---

## 13. Textos para la ficha de Kodix (borrador)

- **Título:** Celada · Escáner de cabeceras de seguridad
- **Área:** Ciberseguridad · **Estado:** Publicado (al terminar)
- **Tecnologías:** Python, FastAPI, httpx, Pydantic, PostgreSQL, JavaScript, Docker, GitHub Actions
- **Resumen:** Introduces una URL y obtienes una nota de la A a la F sobre la seguridad de sus cabeceras HTTP, con cómo corregir cada fallo y la configuración lista para copiar.
- **El problema:** Muchas webs pequeñas no configuran las cabeceras de seguridad y sus responsables no saben que están expuestas.
- **La solución:** Una API en FastAPI que analiza las cabeceras de cualquier URL, puntúa el resultado y explica cada fallo en lenguaje sencillo. Se protege contra SSRF, limita el abuso contra terceros, cuida la privacidad y saca una A en su propio análisis.
- **Lo que aprendí:** *(escribirlo al terminar, con detalles reales: qué fue más difícil, qué decisión técnica tomarías distinta, qué enseñó la calibración…)*

## 14. Idea para la publicación en LinkedIn

Estructura sugerida (redactarla al terminar, con datos reales):

1. Gancho: el problema en una frase.
2. Qué he construido y en cuánto tiempo.
3. La decisión técnica más interesante (por ejemplo, cómo evitar que el escáner se use para atacar redes internas o para saturar webs ajenas).
4. Captura de la nota de una web (mejor la del propio servicio que la de una empresa concreta).
5. Un dato de la calibración (agregado, sin señalar a nadie).
6. Enlaces a la demo y al código, y «es el primer proyecto de Kodix, mi fábrica de ideas».
