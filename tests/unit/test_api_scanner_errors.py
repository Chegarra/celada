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


async def test_a_client_over_the_limit_gets_a_429_with_retry_after() -> None:
    async with make_client(errors.RateLimitedError("client", 42)) as client:
        response = await client.get("/error")

    assert response.status_code == 429
    assert response.headers["retry-after"] == "42"
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "about:blank",
        "title": "Demasiadas peticiones",
        "status": 429,
        "detail": "Demasiados análisis desde tu conexión. "
        "Inténtalo de nuevo en 42 segundos.",
    }


async def test_a_domain_over_the_limit_has_its_own_message() -> None:
    async with make_client(errors.RateLimitedError("target", 1)) as client:
        response = await client.get("/error")

    assert response.status_code == 429
    assert response.headers["retry-after"] == "1"
    assert response.json()["detail"] == (
        "Se han hecho demasiados análisis de esta web. Inténtalo de nuevo en 1 segundo."
    )


async def test_other_errors_carry_no_retry_after() -> None:
    async with make_client(errors.FetchTimeoutError()) as client:
        response = await client.get("/error")

    assert "retry-after" not in response.headers


async def test_a_rate_limited_request_is_logged_with_its_scope_only() -> None:
    with structlog.testing.capture_logs() as logs:
        async with make_client(errors.RateLimitedError("target", 5)) as client:
            await client.get("/error")

    assert logs == [
        {
            "event": "análisis rechazado",
            "log_level": "warning",
            "status": 429,
            "error": "RateLimitedError",
            "scope": "target",
        }
    ]
