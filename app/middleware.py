"""Middlewares ASGI de la aplicación."""

from uuid import uuid4

import structlog
from starlette.types import ASGIApp, Receive, Scope, Send


class RequestIdMiddleware:
    """Añade un `request_id` a todos los logs de una misma petición.

    El identificador se genera siempre aquí: uno enviado por el cliente sería
    contenido no fiable y podría mezclar peticiones distintas en los logs.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Envuelve la aplicación ASGI.

        Args:
            app: Aplicación o middleware siguiente.
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Atiende una conexión ASGI con su `request_id` en el contexto."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        with structlog.contextvars.bound_contextvars(request_id=uuid4().hex):
            await self.app(scope, receive, send)
