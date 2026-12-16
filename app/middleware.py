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
        tokens = structlog.contextvars.bind_contextvars(request_id=uuid4().hex)
        await self.app(scope, receive, send)
        # Sin `finally` a propósito: si la petición lanza una excepción, quien la
        # registra está fuera de este middleware y necesita el identificador. La
        # siguiente petición lo sustituye.
        structlog.contextvars.reset_contextvars(**tokens)
