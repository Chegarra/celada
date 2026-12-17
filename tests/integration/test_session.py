"""Tests de la sesión de base de datos inyectada y del cierre del motor."""

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.dependencies import SessionDep
from app.config import Settings
from app.main import create_app


@pytest.mark.asyncio
@pytest.mark.allow_hosts(["127.0.0.1"])
async def test_injected_session_runs_queries_as_the_app_user(
    app_config: Settings, migrated_database: None
) -> None:
    application = create_app(app_config)

    @application.get("/sesion")
    async def current_user(session: SessionDep) -> dict[str, str]:
        result = await session.execute(text("SELECT current_user"))
        return {"usuario": result.scalar_one()}

    transport = httpx.ASGITransport(app=application)
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        response = await client.get("/sesion")

    assert response.json() == {"usuario": "celada_app"}


@pytest.mark.asyncio
async def test_application_shutdown_disposes_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    disposed: list[bool] = []

    async def record_dispose(self: AsyncEngine, close: bool = True) -> None:
        disposed.append(close)

    monkeypatch.setattr(AsyncEngine, "dispose", record_dispose)
    application = create_app(Settings(_env_file=None, BD_CLAVE="no-se-usa"))

    async with application.router.lifespan_context(application):
        assert not disposed

    assert disposed == [True]
