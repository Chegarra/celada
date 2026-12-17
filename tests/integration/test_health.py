"""Tests de `GET /api/v1/salud` y del arranque de la aplicación."""

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from app.main import create_app


@pytest.mark.asyncio
async def test_health_returns_200_with_estado_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/salud")

    assert response.status_code == 200
    assert response.json() == {"estado": "ok"}


def test_openapi_documents_health_responses(app: FastAPI) -> None:
    operation = app.openapi()["paths"]["/api/v1/salud"]["get"]

    assert operation["summary"] == "Estado del servicio"
    assert "application/problem+json" in operation["responses"]["500"]["content"]


def test_create_app_with_invalid_environment_raises_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BD_CLAVE", "no-se-usa")
    monkeypatch.setenv("RETENCION_DIAS", "0")

    with pytest.raises(ValidationError):
        create_app()
