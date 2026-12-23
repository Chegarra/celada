# Registro de decisiones

Todas las decisiones tomadas en el diseño de Celada, con su motivo. Las decisiones técnicas importantes tienen su propio **ADR** (*Architecture Decision Record*) en [`docs/adr/`](adr/), con el contexto, las opciones valoradas y las consecuencias.

**Cómo se mantiene:** cada decisión nueva se añade a esta tabla. Si es técnica y relevante, se escribe también un ADR. Un ADR aceptado no se edita: si la decisión cambia, se escribe uno nuevo que lo sustituye, y aquí se indica qué sustituye a qué. Así queda el historial completo, incluidas las propuestas iniciales que se descartaron.

## Producto

| Decisión | Motivo | Detalle |
| --- | --- | --- |
| El proyecto se llama **Celada** | Ver «Por qué Celada» más abajo | — |
| **Kodix es el escaparate**, no el nombre del proyecto | Kodix publica muchos proyectos; cada uno tiene identidad propia | — |
| Proyecto **personal y no comercial**, diseñado como si fuera público | Lo verán reclutadores y responsables técnicos; si tiene futuro, la base debe servir | Especificación, 1 |
| Análisis con **las peticiones GET necesarias** (máximo 12) en lugar de «una sola» | Comprobar que `http://` redirige a `https://` exige una segunda petición | Especificación, 6.3 |
| **Página interactiva** con JavaScript propio *(sustituye a «sin JavaScript»)* | Interactividad sin renunciar a una CSP estricta | [ADR 0008](adr/0008-pagina-interactiva-con-csp-estricta.md) |
| **Exportación** en HTML, JSON y PDF | Que el informe se pueda guardar y compartir | Especificación, 4.2 |
| PDF **generado en el navegador** | El servidor no procesa contenido de terceros con un motor de renderizado | [ADR 0005](adr/0005-pdf-generado-en-el-navegador.md) |
| **Correcciones listas para copiar**, enlace permanente, evolución e insignia | Más útil para pymes y más fácil de compartir | Especificación, 2 |

## Seguridad

| Decisión | Motivo | Detalle |
| --- | --- | --- |
| **Conectar a la IP ya validada**, con `Host` y SNI correctos | Evita el DNS rebinding | [ADR 0002](adr/0002-conexion-a-la-ip-validada.md) |
| Validar **todas** las IPs del DNS, incluidas NAT64, 6to4, Teredo y formatos numéricos raros | Un atacante puede mezclar IPs públicas y privadas o disfrazarlas | Especificación, 6.1 y 6.2 |
| **IPs solo en su formato habitual**: si el último trozo del host es un número, solo se acepta como IPv4 en ASCII con cuatro números decimales; decimal, octal, hexadecimal, abreviado, con punto final o con caracteres de ancho completo se rechazan | Cada cliente HTTP interpreta esos formatos a su manera (`2130706433`, `0177.0.0.1`, `127.1`…) y servirían para colar una IP interna. Ningún dominio real acaba en un número | `app/scanner/url_guard.py` |
| URL **sin esquema**, con espacios, caracteres invisibles o `\`, con credenciales o con una IPv6 con zona (`%`) → `422`. Una IP, pública o no, **pasa** la validación de formato y la bloquea la comprobación de destino | `urlsplit` ignora tabuladores y saltos de línea, y acepta formas como `[v1.…]`. No se adivina nada en una pieza de seguridad; formato → 422, destino → 403 | `app/scanner/url_guard.py` y [ADR 0003](adr/0003-codigos-422-y-403.md) |
| **Lista explícita de redes bloqueadas** y `is_global` solo como red de seguridad | `ipaddress.is_global` da `True` para multicast, IPv4 compatible (`::127.0.0.1`), site-local (`fec0::`) y SIIT, y su resultado para 6to4, Teredo o la documentación cambia entre versiones de Python | `app/scanner/url_guard.py` |
| **6to4 y Teredo se rechazan siempre**; en IPv4 mapeada y NAT64 `64:ff9b::/96` se extrae y valida la IPv4 incrustada (NAT64 local `64:ff9b:1::/48`, siempre rechazado) | Son técnicas de transición obsoletas que ningún servidor web actual necesita; así el resultado no depende de la versión de Python. La IPv4 mapeada la valida también la biblioteca estándar, pero la comprobación explícita no depende de ello | Especificación, 6.2 |
| **Resolver el DNS con timeout de 5 s**, validar todas las IPs y, ante una dirección ilegible o con zona (`%`), bloquear | Un DNS lento no debe colgar el análisis, y ante la duda se bloquea. El rechazo se registra solo con el dominio, nunca con la URL ni la IP | `app/scanner/url_guard.py` y Especificación, 6.3 |
| Las redirecciones las sigue `fetch_site`, no httpx: **cada salto** pasa por `validate_url` y se resuelve y valida de nuevo. Una `Location` que incumple las reglas da `403`; la sexta redirección, `502` | Una web pública no debe poder llevar la petición a la red interna. La URL del usuario era correcta, así que no es un `422`; y no se puntúa una página a la que no se ha llegado | `app/scanner/fetcher.py` y Especificación, 6.2 |
| La comprobación `http://` va a la **raíz sin query**, se detiene en el primer destino `https://` y **sus fallos no rompen el análisis** (sin conexión o sin tiempo: «no responde») | No enviar sin cifrar lo que lleve la URL, hacer las menos peticiones posibles y no perder un informe ya obtenido | `app/scanner/fetcher.py` y Especificación, 6.3 |
| **10 s en total para todo el análisis**, compartidos por la cadena y la comprobación `http://` | Cinco redirecciones lentas no deben sumar un minuto | `app/scanner/fetcher.py` y Especificación, 6.3 |
| Tests de propiedades de `url_guard` con **su propia lista** de redes prohibidas y 1000 ejemplos por propiedad | Si el test importara la lista del código, un error en ella se copiaría en la comprobación | `tests/property/test_url_guard_properties.py` y Especificación, 6.11 |
| `trust_env=False` en httpx | Las variables de proxy del entorno no deben saltarse la protección | Especificación, 6.2 |
| El `fetcher` **resuelve el destino él mismo** con `url_guard`; no admite una IP desde fuera | Así no hay forma de pedir una IP sin validar. El resolutor solo se sustituye en los tests, sin debilitar `url_guard` | `app/scanner/fetcher.py` |
| **Un cliente por petición**, sin keep-alive ni cookies, y siguiente IP validada **solo si no se llega a conectar** | Reutilizar una conexión TLS serviría la respuesta de otro dominio con la misma IP. El reintento cubre, por ejemplo, un contenedor sin IPv6 | `app/scanner/fetcher.py` |
| **Límite de 1 MiB** contando los bytes que llegan por la conexión; además, `h11` rechaza bloques de cabeceras de más de 100 KiB | httpx no ofrece este límite y las respuestas `100 Continue` encadenadas solo las frenaba el timeout. Usa un atributo interno de httpx, vigilado por un test | `app/scanner/fetcher.py` y Especificación, 6.3 |
| **Límites por IP y por destino**, y caché de 5 minutos | Evitar que el servicio se use contra webs ajenas, aunque no sea comercial | [ADR 0010](adr/0010-limites-por-destino-y-cache.md) |
| URL guardada **sin query**, sin IPs de clientes, **retención de 90 días** con borrado automático opcional | Privacidad | [ADR 0009](adr/0009-privacidad-y-retencion.md) |
| Ejecución **en el PC, solo en `127.0.0.1`**, sin exposición pública; demo opcional en VPS | Un fallo de SSRF daría acceso a la red de casa | [ADR 0004](adr/0004-ejecucion-local-sin-exposicion.md) |
| Docker **normal, con el riesgo del grupo `docker` asumido** (no rootless) | Es un solo usuario en su propio PC sin exposición pública, y el modo rootless sacrificaría el firewall de salida en `DOCKER-USER` | [ADR 0006](adr/0006-privilegios-de-docker.md) |
| **Modelo de amenazas** de una página | Demostrar que la seguridad se ha pensado, no solo programado | Especificación, 6.10 |
| gitleaks, pip-audit, Dependabot y Trivy | Cuidar la cadena de suministro del propio proyecto | Especificación, 6.9 |

## Técnicas

| Decisión | Motivo | Detalle |
| --- | --- | --- |
| **PostgreSQL** *(sustituye a SQLite)* | Estándar profesional, mínimo privilegio y aislamiento de red | [ADR 0001](adr/0001-postgresql-en-lugar-de-sqlite.md) |
| **Python 3.15 con uv**, sin tocar el Python del sistema | Versión estable actual; mismas versiones en PC, CI e imagen | [ADR 0007](adr/0007-python-3-15-con-uv.md) |
| Para conectar a la IP validada **basta** pedir `https://<IP>/` con la cabecera `Host` y la extensión `sni_hostname`; el certificado se valida contra el dominio. El transporte se envuelve **solo para limitar los bytes leídos** | Lo demostró la prueba de concepto F2-01 (`tests/integration/test_poc_pinned_ip.py`) con un servidor TLS local | [ADR 0002](adr/0002-conexion-a-la-ip-validada.md) |
| **`422`** para entradas no válidas y **`403`** para destinos bloqueados *(sustituye a `400`)* | Coherencia con HTTP y con FastAPI | [ADR 0003](adr/0003-codigos-422-y-403.md) |
| **Topes de nota**, bonus sin puntos y **calibración** con Mozilla HTTP Observatory | Que la nota refleje el riesgo real | [ADR 0011](adr/0011-puntuacion-topes-y-bonus.md) |
| Cada regla **devuelve siempre un resultado** (informativo si no le aplica) y avisa de sus bonus; los pesos, topes y textos de bonus viven en `scoring.py` | El informe muestra todas las comprobaciones y los pesos se ajustan en un solo sitio | `app/scanner/rules/base.py` y `app/scanner/scoring.py` |
| `tope_aplicado` solo se informa **cuando el tope ha bajado la nota** | Si la puntuación ya daba E o F, decir «nota máxima D» confundiría | `app/scanner/scoring.py` y Especificación, 5.3 |
| HSTS se lee **como un navegador**: solo la primera cabecera; mal formada o con `max-age=0` cuenta como **ausente** (−20); el bonus de `preload` exige una cabecera correcta | La nota debe reflejar la protección real, no que la cabecera exista | `app/scanner/rules/hsts.py` y Especificación, 5.1 |
| Una CSP que **no limita los scripts** (sin `script-src` ni `default-src`) es «mejorable» (−10), no ausente | La cabecera existe y deja pasar los scripts en línea, igual que `'unsafe-inline'` en la tabla 5.1 | Especificación 5.1 |
| Son **comodines** `*`, `https:` y `http:` en las fuentes de scripts; en el resto de directivas no restan | Los tres permiten cargar código de cualquier servidor; una imagen de cualquier origen es un riesgo mucho menor | Especificación 5.1 |
| **`data:`** en las fuentes de scripts es «mejorable» (−10), salvo con `strict-dynamic` | Permite ejecutar código escrito en la propia URL, casi como `'unsafe-inline'`; en imágenes o fuentes es habitual e inofensivo | Especificación 5.2 |
| `frame-ancestors` con `*`, `https:` o `http:` **no protege** (−15), aunque haya `X-Frame-Options` | El navegador ignora `X-Frame-Options` cuando existe la directiva | Especificación 5.2 |
| `Referrer-Policy: origin-when-cross-origin` es «mejorable» (−2) | Filtra algo de más, como `origin`, pero no entrega la ruta a terceros | Especificación 5.2 |
| En las cookies, la falta de `SameSite` (−2) **se suma** a la de `Secure`/`HttpOnly` (−5), hasta −15 | Son fallos distintos y arreglar uno mejora la nota | Especificación 5.2 |
| El informe **nunca contiene valores de cookies**: se muestran el nombre y los atributos conocidos | Pueden ser sesiones; no deben guardarse ni exportarse | Especificación 5.2 y `CONTRIBUTING.md` |
| `url_final` y `redirecciones` también van **sin *query string* ni fragmento** | Se guardan igual que `url` y pueden llevar los mismos tokens | [ADR 0009](adr/0009-privacidad-y-retencion.md) y Especificación 6.8 |
| Las **correcciones** viven en `scanner/fixes/`, las añade el servicio y solo acompañan a lo que resta; la de cookies no pide `Secure` sin HTTPS | Las reglas no saben de servidores, y copiar la corrección no debe romper la web | Especificación 4.3 y 7 |
| Cada análisis se guarda en la tabla `analyses`, con **columnas para consultar y el informe completo en JSONB**; los informes no se modifican | Migración sencilla y lectura directa del informe, con la privacidad ya aplicada antes de guardar | [ADR 0014](adr/0014-informe-en-jsonb-con-columnas-para-consultar.md) |
| `POST /api/v1/analisis` responde **`201` con cabecera `Location`**; `cabeceras` es una **lista** de `{nombre, valor}`; `desde_cache` es `false` hasta que exista la caché (F4-06); `evolucion` ya la rellena el historial (F4-04) | El informe nunca debe afirmar algo que el servicio todavía no hace | Especificación 4.2 y 4.3 |
| Cada error del escáner se traduce a su código en **un único manejador** (`app/api/errors.py`), y el `404` es el error de dominio `AnalysisNotFoundError` | Ningún endpoint construye respuestas de error a mano | `CONTRIBUTING.md`, sección 6 |
| Los tests de extremo a extremo usan **servidores locales con TLS de prueba y un DNS falso**, no `respx` | `respx` sustituye el transporte de httpx, que es justo lo que fija la IP y lo que se quiere probar; así corre el código real salvo el DNS y el puerto | Especificación 6.11 |
| El **historial** devuelve un **resumen** por análisis (`id`, `fecha`, `nota`, `puntuacion`, `url_final`), con `limite` de 1 a 50 (10 por defecto); la URL se normaliza con `validate_url` y sin *query*, y no se hace ninguna petición | Es ligero y el detalle se pide por `id`; normalizar igual que al guardar hace que coincidan, y consultar no debe ser una vía para lanzar peticiones | Especificación 4.2 |
| La **evolución** se calcula al leer, comparando con el análisis anterior de la misma URL (el siguiente en el orden del historial), y no se guarda; `desde_cache` sigue en `false` | Los informes guardados no se modifican, y el anterior puede no existir cuando se guardó el posterior | `app/scanner/evolution.py` |
| Una comprobación **mejora o empeora según los puntos que resta**, no según su estado; una que no existía o ya no existe cuenta como 0 puntos; si resta lo mismo no es un cambio. Se añade `id_anterior` | Pasar de −15 a −5 puede seguir siendo «falta» y es una mejora real; el identificador permite enlazar con el análisis anterior | Especificación 4.3 |
| El **borrado de caducados** es una tarea de fondo dentro de la aplicación (al arrancar y cada hora), activa solo con `BORRADO_AUTOMATICO=true`; borra los análisis con fecha anterior a `RETENCION_DIAS` y un fallo se registra sin detalle y no tumba la app. No hay migración ni índice nuevo por fecha | Sin nada extra que instalar ni programar en el PC; con este volumen un recorrido de la tabla cada hora es despreciable, y el índice `(url, date)` ya cubre el historial | Especificación 6.8 y `app/retention.py` |
| Los límites son **implementación propia** (ventana deslizante en memoria, sin `slowapi`); el de IP cuenta toda petición de análisis (también `422` y aciertos de caché) y el de dominio solo los análisis reales, por *host* exacto y antes de conectar | Sin dependencia nueva y con `Retry-After` exacto. No hay lista de sufijos públicos (sería otra dependencia): los subdominios cuentan aparte | Especificación 6.3 y `app/scanner/limits.py` |
| La **caché** es en memoria (256 informes, 5 minutos) con el **hash de la URL completa** como clave, y un informe entra en ella solo después de guardarse | La URL guardada no lleva *query*, así que la base de datos no distingue dos análisis con distinta *query*; el hash evita guardarla. Así la caché nunca apunta a un informe inexistente | `app/scanner/protection.py` |
| La IP del cliente es la de la conexión; `X-Forwarded-For` solo se lee desde `PROXIES_CONFIANZA`, de derecha a izquierda, y las IPv6 se agrupan por /64 | Falsear la cabecera no debe saltarse el límite, y rotar direcciones de un mismo /64 tampoco | Especificación 6.4 y `app/api/client_ip.py` |
| Con el estado en memoria, el servicio debe ejecutarse con **un solo proceso** de uvicorn (como hace el `Dockerfile`); con varios, cada uno llevaría sus propios límites y caché | Evita una dependencia (Redis) que este tamaño de proyecto no necesita | `Dockerfile` |
| La **exportación HTML** lleva una CSP en `<meta>` con `default-src 'none'` y el **hash** de su único bloque de estilos (en lugar de `'unsafe-inline'`); `formato` es obligatorio y el archivo se llama `celada-{id}.{formato}` | El estilo es fijo, así que su hash es fijo y no hace falta permitir estilos en línea; el nombre con el `id` no puede inyectar nada en la cabecera, a diferencia de uno basado en el dominio | Especificación 6.7 y `app/export/html.py` |
| La exportación **JSON** es el mismo informe que `GET /analisis/{id}` (con su evolución), servido como `attachment` con `application/json` | Un único formato de informe para la API y para el archivo | `app/api/routes.py` |
| La página es **HTML y CSS estáticos propios**, sin plantillas, sin `<script>` ni estilos en línea y sin recursos de otros orígenes; la sirve `register_web` (`/` y `/static`) y no figura en la documentación de la API | Permite la CSP estricta de la F5-03 sin excepciones (ADR 0008) y no hay datos que insertar en el servidor | `app/web/` y Especificación 8.2 |
| El JavaScript es **un único script clásico** (`analisis.js`, sin módulos, frameworks ni npm), cargado con `defer`; el botón «Analizar» ya está activo y la página lleva un `<noscript>` con enlace a `/docs` *(sustituye a «botón desactivado hasta la F5-02»)* | Cumple 8.1 sin añadir herramientas de compilación, y un script clásico se prueba sin depender de la versión de Node | `app/web/static/js/analisis.js` |
| Todo lo que llega de la API se inserta con `textContent` y los valores que acaban en un atributo `class` salen de listas fijas (nota A–F, cinco estados); los errores muestran **un mensaje fijo por código** y no el texto del servidor, salvo `Retry-After` en el 429 | Una web analizada controla el texto de las cabeceras: nunca debe llegar a ser HTML ni a escribir clases o atributos | Especificación 8.2 |
| El JavaScript se prueba con **`node --test` y un DOM falso mínimo** (`tests/js/`), lanzado desde pytest; sin jsdom ni dependencias de npm. El DOM falso lanza error ante `innerHTML` y similares. Sin Node, el test se salta en local y **falla en CI** | Probar la lógica real (códigos de error, tarjetas, seguridad) sin una cadena de dependencias nueva; el ejecutor de GitHub trae Node | `tests/js/` y `tests/unit/test_web_script.py` |
| `#resultado` **no es una región viva**: al terminar, el foco va a su título y `#estado` anuncia «Análisis completado: nota X, N de 100 puntos» | Evita que un lector de pantalla lea el informe entero dos veces | `app/web/static/js/analisis.js` |
| El **filtro por estado** son botones con `aria-pressed` («Todas», «Con fallos» = falta + riesgo, «Mejorables», «Correctas», «Informativas»), solo los estados que existen y con su recuento; filtrar oculta tarjetas (`hidden`), anuncia «Mostrando N de M» y cada análisis nuevo vuelve a «Todas» | Teclado y lector de pantalla sin JavaScript extra; el recuento evita filtros vacíos | `app/web/static/js/analisis.js` |
| El detalle técnico de cada tarjeta es un `<details>` nativo («Ver detalle técnico»): valor recibido, corrección y referencia (enlace solo si es `https://`, si no, texto) | Accesible por teclado sin código propio; lo largo no sobrecarga la tarjeta | `app/web/static/js/analisis.js` |
| La corrección se muestra **por servidor sin selector** (solo hay nginx) con un botón «Copiar» (`navigator.clipboard`); si el navegador lo impide se avisa de que se copie a mano. Se añadirá un selector cuando haya más de un servidor *(la especificación 8.1 lo menciona)* | Un selector con una sola opción no aporta nada | `app/web/static/js/analisis.js` |
| La **evolución** se dibuja desde `evolucion` («Antes: C · Ahora: B», puntos, fecha `dd/mm/aaaa` tomada de la fecha UTC sin convertir zona y cada cambio con su tendencia escrita) y la **exportación** son dos enlaces `download` a `/exportar?formato=html\|json`, solo si el `id` es un UUID | La tendencia va escrita y no solo en color; no se compone un enlace con un valor que no se haya validado | `app/web/static/js/analisis.js` |
| El **PDF** y el **enlace permanente** `/informe/{id}` quedan fuera de la F5-04: son P2 (especificación 3) y la issue no los pide | Se hacen con la versión 1.1 si sobra tiempo | Especificación 8.1 |
| Las tipografías **Space Grotesk e Inter** son los `woff2` variables del subconjunto latino (español incluido) de Google Fonts, guardados en el repositorio con sus licencias SIL OFL 1.1; en ejecución no se contacta con ningún tercero | La identidad de Kodix pide esas tipografías y la privacidad pide no usar CDN | `app/web/static/fonts/` |
| El tema claro u oscuro sigue la **preferencia del sistema** (sin conmutador), y el texto de enlaces usa `#086D86` en claro porque el acento `#0A7F9C` no llega a 4,5:1 sobre el papel `#F4F8FA`; el contraste lo comprueba un test | Un conmutador necesitaría JavaScript; el acento se mantiene en botones y bordes, y el enlace cumple WCAG AA | `app/web/static/css/estilos.css` |
| El pie no enlaza a la web de Kodix | No hay una URL de Kodix en el repositorio y no se inventa; se añadirá cuando exista la ficha | Especificación 8.3 |
| El servicio envía en **todas** sus respuestas (también errores, estáticos y exportaciones) una CSP estricta (`default-src 'none'`, `script-src 'self'`, `style-src 'self'`, `frame-ancestors 'none'`…), HSTS (`max-age=63072000; includeSubDomains`, sin `preload`), `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy` y `Cross-Origin-Resource-Policy: same-origin`; el middleware **sustituye** el valor que ponga una ruta | El servicio debe sacar una A analizándose (6.6) y una cabecera más débil no debe poder salir por error; HSTS se envía siempre porque en HTTP plano (uso local) los navegadores lo ignoran, y `preload` es un compromiso difícil de deshacer | `app/security_headers.py` |
| `/docs`, `/redoc` y `/docs/oauth2-redirect` llevan una **CSP propia y más laxa** (jsDelivr, script y estilos en línea de Swagger/ReDoc), que solo se aplica a esas tres rutas exactas | FastAPI sirve esas páginas con código de un CDN y un script en línea: con la estricta no funcionan. Es la única excepción, y la documentación interactiva sigue usando un CDN solo ahí | `app/security_headers.py` |
| Las excepciones sin controlar las responde `ServerErrorMiddleware`, fuera de los middlewares: su manejador del 500 añade las mismas cabeceras con `headers_for` | Sin esto, el 500 saldría sin cabeceras; un test lo comprueba | `app/api/errors.py` |
| SQLAlchemy asíncrono, Alembic, structlog y pytest-socket | Nada bloqueante, esquema versionado, logs útiles y tests sin Internet | `CONTRIBUTING.md` |
| Excepciones de ruff **por archivo**: tests sin docstring en funciones (su nombre dice qué prueban) y con `assert`; script del backlog con textos largos | Exigirlo no aportaba claridad | `pyproject.toml` y `CONTRIBUTING.md` |
| Logs: un **filtro único** para los propios y los de librerías; sin log de accesos de uvicorn ni detalle de `httpcore` y `httpx` | Ambos registrarían IPs de clientes, queries o cookies dentro del mensaje | `app/logs.py` |
| La aplicación se crea con una **factoría** (`create_app`), sin instancia global | Importar un módulo no debe crear nada ni leer la configuración | `app/main.py` |
| Errores con `type: about:blank` y título y detalle en español | Basta con el código HTTP mientras no haya errores propios que distinguir | `app/api/errors.py` |
| Docker: contenedores en solo lectura, sin capacidades y sin privilegios nuevos; la app no recibe las credenciales de PostgreSQL; un test vigila `docker-compose.yml` | Un fallo de `url_guard` no debe dar acceso a la red de casa ni a la base de datos (ADR 0004) | `docker-compose.yml` y `tests/unit/test_compose.py` |
| **Tres usuarios de PostgreSQL**: `postgres` solo inicializa, `celada_owner` solo migra y `celada_app` solo lee, inserta y borra; la app no recibe la contraseña del propietario | Mínimo privilegio: un atacante que comprometa la app no puede modificar el esquema | `docker/postgres/init-roles.sh`, migración 0001 y [ADR 0001](adr/0001-postgresql-en-lugar-de-sqlite.md) |
| Tests de integración contra PostgreSQL en `127.0.0.1`, con un archivo Compose solo para desarrollo | La base de datos de uso normal sigue sin puerto publicado | [ADR 0013](adr/0013-tests-con-postgresql-local.md) |
| CI con cuatro trabajos independientes (calidad, tests con PostgreSQL, secretos con gitleaks sobre todo el historial e imagen Docker con el stack levantado); acciones **fijadas por hash de commit** y Dependabot semanal para `uv`, acciones, Docker y Compose | Que ninguna comprobación dependa de recordarla, y que una etiqueta movida no cambie el código que se ejecuta. La acción de gitleaks es gratuita en cuentas personales; en una organización necesitaría licencia | `.github/` |
| Código en **inglés**; comentarios, documentación y textos en **español** | Convención profesional y público hispanohablante | `AGENTS.md` |

## Gestión

| Decisión | Motivo | Detalle |
| --- | --- | --- |
| **7 sesiones** de trabajo en lugar de 7 días | La disponibilidad varía; un día perdido no descoloca el plan | Especificación, 11.1 |
| **6 fases** como milestones, con **puntos de control** | Avanzar solo con lo crítico terminado (sobre todo, la seguridad) | Especificación, 11.2 |
| Prioridades **P0, P1 y P2** y orden de recorte definido | La versión 1.0 es lo que entre, empezando por lo imprescindible | Especificación, 2 y 11.3 |
| **Issues pequeñas** y PRs revisables en unos 15 minutos | Con un agente, el cuello de botella es la revisión | Especificación, 11.4 |
| **Estimación frente a tiempo real** en cada issue | Aprender a estimar y tener datos reales que contar | Especificación, 11.4 |
| **Diario** de sesiones | Base de «Lo que aprendí» y de la publicación en LinkedIn | Especificación, 11.6 |
| `AGENTS.md` + `CLAUDE.md` + `CONTRIBUTING.md` | Una sola fuente de reglas para personas y agentes | [ADR 0012](adr/0012-instrucciones-para-agentes.md) |

## Por qué Celada

La **celada** es un casco que se usó en Europa en los siglos XV y XVI: protegía la cabeza y tenía una ranura horizontal para ver.

El nombre encaja dos veces con el proyecto:

- Las **cabeceras HTTP** (*headers*) son, literalmente, la «cabeza» de cada respuesta de una web.
- Las **cabeceras de seguridad** son su casco: indican al navegador cómo proteger a quien visita la web.

Celada comprueba si esa cabeza va bien protegida y le pone nota.

Además, es corto, se pronuncia bien en español y en inglés, y estaba libre como nombre de paquete en PyPI. Se descartaron otros nombres por estar ya en uso en escáneres de cabeceras (Hedra, HeaderHound), en PyPI (Rúbrica) o como marca conocida (Yelmo).

El logotipo dibuja una celada de perfil: la ranura de la visera y la línea del borde recuerdan a las líneas de una cabecera HTTP.
