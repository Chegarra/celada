"""Tests de la traducción de los errores del escáner a Problem Details."""

import httpx
import pytest
import structlog.testing
from fastapi import FastAPI

from app.api.errors import register_error_handlers
from app.scanner import errors

pytestmark = pytest.mark.asyncio

CASES = [
    (errors.InvalidURLError("Solo se permiten URLs http y https."), 422),
    (errors.DestinationNotAllowedError(), 403),
    (errors.DNSResolutionError(), 502),
    (errors.ConnectionFailedError(), 502),
    (errors.TooManyRedirectsError(), 502),
    (errors.FetchTimeoutError(), 504),
    (errors.AnalysisNotFoundError(), 404),
]


def make_client(error: Exception) -> httpx.AsyncClient:
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/error")
    async def fail() -> None:
        raise error

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.parametrize(("error", "status"), CASES)
async def test_each_scanner_error_has_its_status_and_its_own_message(
    error: errors.ScannerError, status: int
) -> None:
    async with make_client(error) as client:
        response = await client.get("/error")

    body = response.json()
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert set(body) == {"type", "title", "status", "detail"}
    assert body["status"] == status
    assert body["detail"] == str(error)
    assert body["title"] not in {"Forbidden", "Bad Gateway", "Gateway Timeout"}


async def test_a_blocked_destination_says_nothing_else() -> None:
    async with make_client(errors.DestinationNotAllowedError()) as client:
        response = await client.get("/error")

    assert response.json()["detail"] == "Destino no permitido."


async def test_an_unmapped_scanner_error_is_an_internal_error() -> None:
    with structlog.testing.capture_logs() as logs:
        async with make_client(errors.ScannerError("detalle interno")) as client:
            response = await client.get("/error")

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["detail"] == "Se ha producido un error inesperado."
    assert "detalle interno" not in response.text
    assert [(log["event"], log["log_level"]) for log in logs] == [
        ("error del escáner sin código HTTP", "error")
    ]


async def test_a_rejected_analysis_is_logged_without_the_url() -> None:
    with structlog.testing.capture_logs() as logs:
        async with make_client(errors.FetchTimeoutError()) as client:
            await client.get("/error")

    assert logs == [
        {
            "event": "análisis rechazado",
            "log_level": "warning",
            "status": 504,
            "error": "FetchTimeoutError",
        }
    ]
