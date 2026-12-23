"""Creación de la aplicación.

Se arranca como factoría, `uvicorn app.main:create_app --factory`, para que
importar el módulo no cree nada.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from functools import partial

from fastapi import FastAPI

from app.api.errors import register_error_handlers
from app.api.routes import router
from app.config import Settings
from app.db.session import create_engine, create_session_factory
from app.logs import configure_logging
from app.middleware import RequestIdMiddleware
from app.retention import purge_expired, run_purge_loop
from app.scanner.limits import ReportCache, SlidingWindowLimiter
from app.scanner.protection import AnalysisGuard
from app.security_headers import SecurityHeadersMiddleware
from app.web import register_web

CLIENT_WINDOW_SECONDS = 60
TARGET_WINDOW_SECONDS = 3600


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construye la aplicación con su configuración, logs, errores y rutas.

    Args:
        settings: Configuración ya validada; si falta, se lee del entorno.

    Returns:
        La aplicación lista para servir.

    Raises:
        ValidationError: Si alguna variable de entorno no es válida o falta
            la contraseña de la base de datos.
    """
    settings = settings or Settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        purge = (
            asyncio.create_task(
                run_purge_loop(
                    partial(purge_expired, session_factory, settings.retention_days)
                )
            )
            if settings.auto_delete
            else None
        )
        try:
            yield
        finally:
            if purge:
                purge.cancel()
                with suppress(asyncio.CancelledError):
                    await purge
            await engine.dispose()

    app = FastAPI(
        title="Celada",
        description="Escáner de cabeceras de seguridad HTTP.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.session_factory = session_factory
    app.state.trusted_proxies = settings.trusted_proxies
    app.state.client_limiter = SlidingWindowLimiter(
        settings.ip_limit_per_minute, CLIENT_WINDOW_SECONDS
    )
    app.state.guard = AnalysisGuard(
        ReportCache(settings.cache_seconds),
        SlidingWindowLimiter(settings.target_limit_per_hour, TARGET_WINDOW_SECONDS),
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    register_error_handlers(app)
    app.include_router(router)
    register_web(app)
    return app
