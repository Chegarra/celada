# ADR 0006 · Privilegios de Docker en el PC

- **Estado:** Aceptada
- **Fecha:** 17 de diciembre de 2026
- **Decisores:** Chema Segarra

## Contexto

En Linux, pertenecer al grupo `docker` equivale a tener acceso de root: cualquier usuario del grupo puede montar el sistema de archivos del equipo dentro de un contenedor. Celada se ejecuta en el PC personal de Chema (Ubuntu Desktop), con Docker Engine instalado desde el repositorio oficial de Docker y el usuario de Chema en el grupo `docker`.

El servicio hace peticiones a URLs que escribe cualquiera, así que se ha comprobado qué riesgo añade este permiso y si compensa cambiarlo.

## Opciones

1. **Docker en modo rootless:** el demonio de Docker se ejecuta sin privilegios, de modo que un contenedor comprometido no llega a root en el equipo. Pero obliga a reinstalar y reconfigurar Docker, y la red cambia: el demonio no gestiona las reglas de `iptables` del sistema, por lo que el firewall de salida de la cadena `DOCKER-USER` (especificación 9.1, issue V11-06) deja de ser aplicable tal cual y habría que replantearlo.
2. **Docker normal, con el riesgo asumido:** configuración estándar. El usuario de Chema sigue en el grupo `docker` sabiendo lo que implica, y se compensa con las medidas de abajo.

## Decisión

Se usa **Docker normal (no rootless) y se asume el riesgo de forma consciente** en el PC personal. Motivos:

- Es un único usuario, en su propio equipo, sin exposición pública (ADR 0004): nadie más puede llegar al servicio ni al grupo `docker`.
- El riesgo del grupo `docker` existe aunque se ejecute Celada o no: es el estado normal de cualquier equipo de desarrollo con Docker, y no lo crea este proyecto.
- El firewall de salida en `DOCKER-USER` es la defensa en profundidad prevista si fallara `url_guard`, y solo funciona con el demonio normal. El modo rootless la sacrificaría para reducir un riesgo que aquí ya está acotado.
- Todo lo verificado hasta ahora (red interna de PostgreSQL, publicación solo en `127.0.0.1`, contenedores endurecidos) se probó con el demonio normal.

### Medidas que compensan el riesgo

- Los contenedores de Celada se ejecutan sin privilegios: usuario sin privilegios (UID 10001), sistema de archivos de solo lectura, `cap_drop: ALL` y `no-new-privileges`. Un test (`tests/unit/test_compose.py`) lo vigila.
- Ningún contenedor monta el socket de Docker (`docker.sock`), no se usa `privileged` y la app no recibe las credenciales de PostgreSQL.
- La app se publica solo en `127.0.0.1` y PostgreSQL no publica ningún puerto en el uso normal (ADR 0004).
- No se añade al grupo `docker` a ningún otro usuario del equipo ni se ejecutan imágenes de origen desconocido con este usuario.
- Cualquier demo pública se hace en un VPS, nunca desde el PC (ADR 0004).

## Consecuencias

**Positivas**
- Se mantiene compatible el firewall de salida (V11-06) y la configuración estándar de Docker, la más habitual y mejor documentada.
- La decisión queda por escrito: el riesgo se asume de forma consciente y no por descuido.

**Negativas**
- Quien consiga ejecutar un contenedor con este usuario puede llegar a root en el PC. Las medidas reducen que eso ocurra a través de Celada, pero no lo eliminan.

## Revisión

Se revisa en un ADR nuevo si cambia alguna de estas condiciones: el servicio se ejecuta en un equipo compartido o con otros usuarios, se decide no aplicar el firewall de salida (V11-06), o el modo rootless pasa a ser compatible con una defensa equivalente.
