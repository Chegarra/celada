# Modelo de amenazas · Celada

Qué puede salir mal, quién podría provocarlo y qué lo impide **hoy**. Parte del borrador de la [especificación (6.10)](ESPECIFICACION.md#610-modelo-de-amenazas) y solo recoge protecciones que existen en el código; lo que falta está en [su propia sección](#lo-que-todavía-no-protege). Cada protección indica dónde se comprueba, y un test (`tests/unit/test_threat_model.py`) verifica que los archivos citados existen y que las cifras coinciden con el código.

## Alcance y supuestos

- Celada es una API (más una página) que **hace peticiones GET a la URL que le dé cualquiera** y analiza las cabeceras de la respuesta. Ese es su riesgo central: un servicio que visita direcciones ajenas puede usarse como un «proxy» hacia donde no debe.
- Se ejecuta **en el PC de su autor** con Docker Compose, publicado solo en `127.0.0.1` ([ADR 0004](adr/0004-ejecucion-local-sin-exposicion.md)). Mientras sea así, solo quien usa ese equipo puede llegar a ella. No hay demo pública.
- **No tiene autenticación ni cuentas**: es anónima por diseño. Quien pueda alcanzar el puerto puede analizar webs, con los límites de uso de abajo.
- Una **IP de cliente** solo se conoce por la conexión TCP; detrás de un proxy hay que configurarlo ([ADR 0010](adr/0010-limites-por-destino-y-cache.md)).
- Fuera de alcance: la seguridad del sistema operativo del PC, de Docker y de las webs analizadas.

## Qué se protege

| Activo | Por qué importa |
| --- | --- |
| **La red desde la que se ejecuta** (router, equipos de casa, metadatos de la nube) | Si el servicio pudiera visitarla, un tercero la alcanzaría a través de él |
| **Las webs de terceros** | El servicio lanza peticiones en nombre de personas anónimas; su IP y el nombre de Kodix aparecen en el `User-Agent` |
| **La disponibilidad del servicio** | Un servicio saturado o bloqueado no sirve |
| **Los datos guardados** (URLs e informes) | Una URL puede contener un token o datos personales |
| **Quien usa la página** | El informe contiene texto escrito por una web ajena |
| **El repositorio y la imagen** | Un secreto subido o una dependencia vulnerable llegarían a todos |

## Quién puede atacar

- **Un usuario anónimo malintencionado** que escribe URLs hostiles para llegar a la red interna, saturar el servicio o usarlo contra un tercero.
- **El dueño de una web analizada**, que controla lo que responde: cabeceras con código, redirecciones, respuestas lentas o enormes, y un DNS propio.
- **Un atacante que ya ha comprometido la aplicación** (por ejemplo, con un fallo en una librería) e intenta llegar a la base de datos.
- **Un descuido propio**: un secreto subido por error, una dependencia sin actualizar.

## Amenazas y protecciones

| Amenaza | Quién y cómo | Protección | Dónde se comprueba |
| --- | --- | --- | --- |
| **Acceso a redes internas (SSRF)** | Alguien pide una URL que apunta, directa o indirectamente, a una IP interna o al servicio de metadatos: `127.0.0.1`, `localhost`, `169.254.169.254`, IPv6 (`::1`, `::ffff:127.0.0.1`, NAT64, 6to4, Teredo), números enteros, octales o hexadecimales (`2130706433`, `0177.0.0.1`), `127.1`, usuario y contraseña en la URL, o un dominio que resuelve a una IP privada o a una pública **y** una privada | `validate_url` normaliza y rechaza lo que no es una URL `http` o `https` normal, en los puertos 80 y 443 y sin credenciales; `resolve_public_ips` resuelve **una sola vez**, valida **todas** las IPs con una lista de redes bloqueadas que no depende de la versión de Python y rechaza el destino si alguna no es pública; no usa los proxies del entorno (`app/scanner/url_guard.py`, `app/scanner/fetcher.py`) | `tests/unit/test_url_guard.py`, `tests/unit/test_url_guard_dns.py`, `tests/property/test_url_guard_properties.py` (Hypothesis) y `tests/integration/test_fetcher.py`. Los dos módulos tienen una cobertura del 100 % |
| **SSRF por redirección** | Una web pública responde con una redirección a una IP interna | Cada redirección vuelve a pasar por `validate_url` y por la resolución y validación del destino; como máximo 5 redirecciones por cadena (`app/scanner/fetcher.py`) | `tests/unit/test_fetch_site.py` y `tests/integration/test_fetcher.py` |
| **DNS rebinding** | El dominio resuelve a una IP pública al validar y a una privada al conectar | Se conecta directamente a una de las IPs ya validadas y no se vuelve a preguntar al DNS; se mantienen el `Host` y el SNI del dominio y el certificado se valida contra él ([ADR 0002](adr/0002-conexion-a-la-ip-validada.md)) | `tests/integration/test_poc_pinned_ip.py` y `tests/integration/test_fetcher.py` |
| **Uso como arma contra terceros** | Muchas peticiones contra una misma web, desde una o varias IPs | 10 análisis por minuto por IP; 10 por hora por dominio exacto, sumando todos los clientes y contando también los análisis que fallan; caché de 5 minutos con hasta 256 informes que evita repetir peticiones; solo GET, sin descargar el cuerpo y como máximo 12 peticiones por análisis; `User-Agent` identificable (`app/scanner/limits.py`, `app/scanner/protection.py`, [ADR 0010](adr/0010-limites-por-destino-y-cache.md)) | `tests/unit/test_limits.py`, `tests/unit/test_protection.py`, `tests/unit/test_fetch_site.py` y `tests/integration/test_analysis_api.py` |
| **Saturación del propio servicio** | Peticiones masivas o webs que responden muy despacio o con respuestas enormes | 5 s de conexión y 10 s en total por análisis, también para el DNS; lectura máxima de 1 MB por respuesta; los límites anteriores (`app/scanner/fetcher.py`) | `tests/integration/test_fetcher.py` y `tests/unit/test_fetch_site.py` |
| **Saltarse el límite por IP** | Falsear `X-Forwarded-For` | Por defecto no se confía en esa cabecera; solo se lee si la conexión viene de un proxy configurado en `PROXIES_CONFIANZA`, de derecha a izquierda, y las IPv6 se agrupan por /64 (`app/api/client_ip.py`) | `tests/unit/test_client_ip.py` y `tests/integration/test_analysis_api.py` |
| **XSS a través del informe** | Una web devuelve cabeceras con código malicioso que se mostrarían a quien lee el informe | La página inserta todo con `textContent` y las clases salen de listas fijas; la exportación HTML usa Jinja2 con escape automático, solo enlaza referencias `https://` y lleva una CSP en `<meta>` con `default-src 'none'` y el estilo por hash; la página y la API llevan una CSP estricta (`script-src 'self'`) ([ADR 0008](adr/0008-pagina-interactiva-con-csp-estricta.md)) | `tests/js/analisis.test.js`, `tests/unit/test_export_html.py`, `tests/unit/test_web_assets.py`, `tests/unit/test_web_script.py` y `tests/integration/test_own_headers.py` |
| **Fuga de datos sensibles** | URLs con tokens o datos personales que quedan guardadas, visibles en el historial o en los logs | Se guarda la URL sin *query* ni fragmento (también `url_final` y `redirecciones`); las cookies se guardan sin valor; no se guarda la IP del cliente; los logs son JSON y quitan la URL completa, las IPs de clientes y las cookies; retención de 90 días con borrado automático ([ADR 0009](adr/0009-privacidad-y-retencion.md)) | `tests/unit/test_service.py`, `tests/unit/test_logs.py`, `tests/unit/test_retention.py` y `tests/integration/test_retention.py` |
| **Abuso de la base de datos** | Alguien que comprometa la app intenta borrar tablas, cambiar el esquema o leer otras bases | La aplicación usa un usuario que solo puede leer, insertar y borrar en sus tablas; las migraciones las aplica otro usuario, propietario del esquema, y la app nunca recibe su contraseña; PostgreSQL no publica puertos y solo está en una red interna sin salida a Internet; las consultas usan parámetros de SQLAlchemy ([ADR 0001](adr/0001-postgresql-en-lugar-de-sqlite.md)) | `tests/integration/test_db_permissions.py` y `tests/unit/test_compose.py` |
| **Dependencias comprometidas** | Vulnerabilidad en una librería o en la imagen base | `pip-audit` en el CI, Dependabot para Python, GitHub Actions, Docker y Compose, y acciones del CI fijadas por hash (`.github/workflows/ci.yml`, `.github/dependabot.yml`) | `.github/workflows/ci.yml` y `.github/dependabot.yml` |
| **Secretos en el repositorio** | Una clave o un `.env` subidos por error a GitHub | gitleaks en pre-commit y en el CI; `.env` en `.gitignore`, solo `.env.example` con valores de ejemplo | `.pre-commit-config.yaml`, `.github/workflows/ci.yml` y `.gitignore` |
| **Acceso a la red de casa** | Un fallo en `url_guard` permitiría llegar al router u otros equipos | Servicio publicado solo en `127.0.0.1`, de modo que nadie de la red local puede usarlo; contenedor sin privilegios, con sistema de archivos de solo lectura y sin capacidades ([ADR 0004](adr/0004-ejecucion-local-sin-exposicion.md)). Es defensa en profundidad parcial: ver abajo | `docker-compose.yml`, `Dockerfile` y `tests/unit/test_compose.py` |
| **Una respuesta del servicio que debilite su propia protección** | Una ruta o un error sin cabeceras de seguridad; un cambio que las rompa | Un middleware sustituye en todas las respuestas, también en los errores, las cabeceras Content-Security-Policy, Strict-Transport-Security, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, Cross-Origin-Opener-Policy y Cross-Origin-Resource-Policy, y el servicio **saca una A** al analizarse a sí mismo (`app/security_headers.py`) | `tests/integration/test_own_headers.py` y `tests/unit/test_security_headers.py` |

## Lo que todavía no protege

Honestidad sobre lo que **no** está hecho o tiene límites conocidos:

- **Firewall de salida (`DOCKER-USER`):** no existe todavía (issue V11-06). Es la segunda barrera si fallara `url_guard`; hoy la primera barrera es el código, con tests y cobertura del 100 %. Hasta entonces, una vulnerabilidad en `url_guard` podría dar acceso a la red de casa.
- **Trivy y SBOM de la imagen:** no están en el CI (V11-05). Hoy solo se vigilan las dependencias de Python con `pip-audit` y las actualizaciones con Dependabot.
- **Sin autenticación:** el servicio es anónimo. La única barrera para que no lo use cualquiera es publicarlo en `127.0.0.1`. **Antes de exponerlo a Internet** (por ejemplo, con la demo pública, V11-07) harían falta, como mínimo, el firewall de salida, un proxy con HTTPS y revisar este documento.
- **Límites en memoria y de un solo proceso:** se reinician con el servicio y solo valen si se ejecuta un único proceso de uvicorn, como hace el `Dockerfile`. No hay un tope global de **concurrencia**: muchas IPs distintas a la vez podrían saturarlo.
- **Límite por dominio exacto:** `www.ejemplo.com` y `ejemplo.com` cuentan por separado, y también cada uno de los **subdominios** de un mismo dominio, así que un atacante con muchos subdominios de la víctima multiplica el cupo.
- **Cabeceras guardadas tal cual:** salvo las cookies (sin valor), las cabeceras de la respuesta se guardan con su valor durante 90 días; si una web pusiera un dato sensible en otra cabecera, quedaría guardado.
- **`/docs` y `/redoc` cargan código de un CDN** (jsDelivr), con una CSP más laxa solo en esas rutas. El resto del servicio no usa ningún CDN.
- **HSTS sin `preload`** y servicio sin HTTPS propio: en local se sirve por `http://localhost`. El HTTPS llegaría con un proxy delante.
- **DNS del sistema:** la resolución usa el DNS del equipo; un DNS comprometido queda fuera de este modelo.
- **Calibración limitada:** la puntuación se contrastó con Mozilla HTTP Observatory en 22 webs ([`CALIBRACION.md`](CALIBRACION.md)), pero una web con sistema antibots puede devolver a Celada una página de protección y recibir una nota que no es la suya. Afecta a lo útil de la nota, no a la seguridad del servicio.

## Cómo se comprueba

- **Tests que no salen a Internet:** `pytest-socket` bloquea la red; los destinos hostiles y los DNS se simulan.
- **Cobertura:** `url_guard.py` y `fetcher.py` se mantienen al 100 %, y no se modifican sin sus tests.
- **Propiedades:** Hypothesis genera URLs y direcciones para buscar combinaciones que la lista de casos no cubre.
- **Mutación manual:** cada cambio de seguridad se ha probado rompiendo el código a propósito para comprobar que algún test falla.
- **El propio servicio:** un test pasa sus cabeceras por las mismas reglas que un análisis y exige una A.
- **Este documento:** `tests/unit/test_threat_model.py` falla si cita un archivo que no existe, si una cifra deja de coincidir con el código o si algo pendiente pasa a presentarse como hecho.

Si cambia una protección, se actualiza aquí en el mismo cambio, y las decisiones nuevas se registran en [`DECISIONES.md`](DECISIONES.md).
