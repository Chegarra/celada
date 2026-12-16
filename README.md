<p align="center">
  <img src="docs/marca/celada-logo-oscuro.svg" alt="Celada · cabeceras de seguridad HTTP" width="520">
</p>

<p align="center">
  <strong>Escribe una URL y descubre, con una nota de la A a la F, si esa web protege bien a sus visitantes.</strong>
</p>

<p align="center">
  🚧 <strong>Estado: en diseño.</strong> El código todavía no existe. Este README describe lo que se va a construir; se irá actualizando con lo que funcione de verdad.
</p>

---

## Qué es Celada

Cuando visitas una web, el servidor envía, además de la página, unas instrucciones ocultas llamadas **cabeceras HTTP**. Algunas de ellas son **cabeceras de seguridad**: le dicen al navegador cómo proteger a quien visita la web, por ejemplo, que use siempre una conexión cifrada o que no permita que otra web la meta dentro de un marco para engañar al usuario.

Muchas webs, sobre todo de pequeñas empresas, no las configuran. No se nota a simple vista, así que sus responsables no saben que están expuestas a ataques conocidos.

**Celada** analiza esas cabeceras en segundos y devuelve:

- una **nota de la A a la F** y una puntuación de 0 a 100;
- para cada comprobación, **qué significa**, **qué riesgo supone** si falla y **cómo corregirlo**, en lenguaje sencillo;
- la **línea de configuración lista para copiar** para arreglarlo.

Está pensada para dos públicos: alguien no técnico que quiere saber si su web está bien protegida, y el desarrollador que tiene que corregirla.

## Por qué se llama Celada

La **celada** es un casco medieval que protegía la cabeza. Las **cabeceras** (*headers*) son la «cabeza» de cada respuesta de una web, y las de seguridad son su casco. Celada comprueba si esa cabeza va bien protegida.

Más detalles en el [registro de decisiones](docs/DECISIONES.md#por-qué-celada).

## Qué comprobará

| Comprobación | Para qué sirve |
| --- | --- |
| HTTPS y redirección | Que la conexión vaya siempre cifrada |
| Strict-Transport-Security | Que el navegador no vuelva nunca a una conexión sin cifrar |
| Content-Security-Policy | Limitar qué código puede ejecutarse en la página (protege frente a XSS) |
| Protección contra *clickjacking* | Que otra web no pueda meter la página en un marco para engañar al usuario |
| X-Content-Type-Options | Que el navegador no «adivine» el tipo de un archivo |
| Referrer-Policy | Qué información se envía a otras webs al seguir un enlace |
| Permissions-Policy | Qué funciones del navegador (cámara, micrófono…) puede usar la página |
| Cookies | Que las cookies vayan protegidas (`Secure`, `HttpOnly`, `SameSite`) |
| Exposición de información | Que el servidor no revele versiones de su software |

Algunos fallos limitan la nota máxima: por ejemplo, **sin HTTPS no se puede sacar más de una D**. La tabla completa de pesos está en la [especificación](docs/ESPECIFICACION.md#5-comprobaciones-y-puntuación).

## Seguridad del propio servicio

Un escáner que visita las URLs que escribe cualquiera podría usarse para atacar redes internas. Por eso Celada se protege a sí misma desde el diseño:

- **Contra SSRF:** valida todas las IPs a las que apunta un dominio y rechaza cualquier dirección interna, también las disfrazadas.
- **Contra el DNS rebinding:** se conecta exactamente a la IP que ha validado, sin volver a preguntar al DNS.
- **Cada redirección se valida** igual que la URL original.
- **Uso responsable:** solo peticiones GET, como una visita normal; sin descargar la página, sin rastrear y sin probar ataques.
- **Privacidad:** no guarda la parte de la URL que puede contener datos personales ni las IPs de quien la usa.
- **Predica con el ejemplo:** el propio servicio debe sacar una **A** con sus propias reglas.

Todo esto está razonado en el [modelo de amenazas](docs/ESPECIFICACION.md#610-modelo-de-amenazas) y en las [decisiones técnicas](docs/DECISIONES.md).

## Tecnología

Python 3.15 · FastAPI · Pydantic · httpx · PostgreSQL · SQLAlchemy · Alembic · Docker · GitHub Actions · JavaScript sin frameworks.

## Estado y hoja de ruta

El desarrollo se organiza en **7 sesiones** y **6 fases**, cada una con un punto de control:

1. **Base:** repositorio, herramientas, CI y Docker.
2. **Seguridad de red:** protección contra SSRF y sus tests.
3. **Análisis:** reglas y puntuación.
4. **API y datos:** endpoints y PostgreSQL.
5. **Web:** página interactiva.
6. **Publicación:** documentación y versión `v1.0.0`.

El trabajo pendiente está en el [backlog](docs/BACKLOG.md) y en las issues del repositorio.

## Cómo se ejecutará

Celada está pensada para ejecutarse en tu propio equipo con Docker:

```bash
cp .env.example .env
docker compose up
```

y abrir `http://localhost:8000`. *(Estos pasos se confirmarán cuando exista el código.)*

## Documentación

| Documento | Para quién | Qué contiene |
| --- | --- | --- |
| [Especificación](docs/ESPECIFICACION.md) | Cualquiera con interés técnico | Qué se construye, con todo el detalle |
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
