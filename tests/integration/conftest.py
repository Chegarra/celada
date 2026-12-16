"""Fixtures de los tests de la API."""

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from pydantic import BaseModel

from app.config import Settings
from app.main import create_app


class Sample(BaseModel):
    """Cuerpo de la ruta de prueba."""

    url: str


@pytest.fixture
def app() -> FastAPI:
    """Aplicación real con dos rutas añadidas para provocar errores."""
    application = create_app(Settings(_env_file=None))

    @application.post("/prueba")
    async def validate(sample: Sample) -> None:
        return None

    @application.get("/fallo")
    async def fail() -> None:
        raise RuntimeError("detalle interno secreto")

    return application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Cliente que llama a la aplicación en memoria, sin abrir sockets."""
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as value:
        yield value
