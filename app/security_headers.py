"""Cabeceras de seguridad del propio servicio (especificación 6.6).

El servicio envía las cabeceras que recomienda a los demás y debe sacar una A
analizándose a sí mismo (lo comprueba `tests/integration/test_own_headers.py`).
Todos los valores están aquí, en un solo sitio.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Política de la página, la API y los estáticos: todo es del propio origen y no hay
# código ni estilos en línea (ADR 0008).
STRICT_CSP = (
    "default-src 'none'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self'; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)

# Swagger UI y ReDoc, tal como los sirve FastAPI, cargan su código desde jsDelivr,
# con un script en línea y estilos en línea. Esta política más laxa solo se aplica a
# esas rutas y no deja de cerrar `base-uri`, los marcos y los objetos.
DOCS_CSP = (
    "default-src 'none'; "
    "script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
    "style-src 'self' https://cdn.jsdelivr.net https://fonts.googleapis.com "
    "'unsafe-inline'; "
    "img-src 'self' data: https://fastapi.tiangolo.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "connect-src 'self'; "
    "worker-src blob:; "
    "form-action 'self'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)

# Rutas exactas de la documentación interactiva de FastAPI.
DOCS_PATHS = frozenset({"/docs", "/redoc", "/docs/oauth2-redirect"})

# `Strict-Transport-Security` se envía siempre: en HTTP plano (uso local) los
# navegadores lo ignoran. Sin `preload`, que es un compromiso difícil de deshacer.
SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": STRICT_CSP,
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    # Redundante con `frame-ancestors`, pero lo entienden navegadores antiguos.
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": (
        "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def headers_for(path: str) -> dict[str, str]:
    """Cabeceras de seguridad de una respuesta a esa ruta.

    Args:
        path: Ruta de la petición.

    Returns:
        Nombre y valor de cada cabecera, con la CSP que corresponde a la ruta.
    """
    policy = DOCS_CSP if path in DOCS_PATHS else STRICT_CSP
    return {**SECURITY_HEADERS, "Content-Security-Policy": policy}


class SecurityHeadersMiddleware:
    """Pone las cabeceras de seguridad en todas las respuestas HTTP.

    Sustituye el valor que hubiera puesto una ruta: una cabecera más débil no
    debe poder salir del servicio. No toca las demás, como las `Set-Cookie`. Las
    excepciones sin controlar las responde `ServerErrorMiddleware`, por fuera de
    este middleware: su manejador (`app/api/errors.py`) usa `headers_for`.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Envuelve la aplicación ASGI.

        Args:
            app: Aplicación o middleware siguiente.
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Atiende una conexión ASGI añadiendo las cabeceras a la respuesta."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        wanted = headers_for(scope["path"])

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in wanted.items():
                    headers[name] = value
            await send(message)

        await self.app(scope, receive, send_with_headers)
