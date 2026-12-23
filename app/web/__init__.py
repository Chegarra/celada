"""Página web de Celada (especificación 8).

Son archivos estáticos propios: HTML, CSS, tipografías e imágenes, sin plantillas
ni código en línea, para poder aplicar una CSP estricta (ADR 0008).
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"


def register_web(app: FastAPI) -> None:
    """Sirve la página en `/` y sus archivos en `/static`.

    Ninguna de las dos rutas forma parte de la documentación de la API.

    Args:
        app: Aplicación en la que se registran.
    """

    @app.get("/", include_in_schema=False)
    async def home() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "index.html", media_type="text/html; charset=utf-8"
        )

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
