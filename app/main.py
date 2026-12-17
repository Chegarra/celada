"""Creación de la aplicación.

Se arranca como factoría, `uvicorn app.main:create_app --factory`, para que
importar el módulo no cree nada.
"""

from fastapi import FastAPI

from app.api.errors import register_error_handlers
from app.api.routes import router
from app.config import Settings
from app.logs import configure_logging
from app.middleware import RequestIdMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construye la aplicación con su configuración, logs, errores y rutas.

    Args:
        settings: Configuración ya validada; si falta, se lee del entorno.

    Returns:
        La aplicación lista para servir.

    Raises:
        ValidationError: Si alguna variable de entorno no es válida.
    """
    settings = settings or Settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Celada",
        description="Escáner de cabeceras de seguridad HTTP.",
        version="0.1.0",
    )
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    app.include_router(router)
    return app
