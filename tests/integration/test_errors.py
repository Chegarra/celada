"""Tests de los errores en formato Problem Details."""

import httpx
import pytest
from fastapi import FastAPI
from starlette.exceptions import HTTPException

pytestmark = pytest.mark.asyncio

JSON = {"Content-Type": "application/json"}


def assert_problem(response: httpx.Response, status: int) -> str:
    """Comprueba el formato común y devuelve el `detail`."""
    body = response.json()
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert set(body) == {"type", "title", "status", "detail"}
    assert body["status"] == status
    return str(body["detail"])


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"{}", "Datos no válidos en: url."),
        (b'{"url": ["secreto"]}', "Datos no válidos en: url."),
        (b'["secreto"]', "Datos no válidos en: cuerpo."),
        (b"", "Datos no válidos en: cuerpo."),
        (b'{"url": "secreto', "El cuerpo no es un JSON válido."),
        (b"\xff\xfe\xff", "No se ha podido leer el cuerpo de la petición."),
    ],
)
async def test_invalid_body_returns_422_without_repeating_it(
    client: httpx.AsyncClient, content: bytes, expected: str
) -> None:
    response = await client.post("/prueba", content=content, headers=JSON)

    assert assert_problem(response, 422) == expected
    assert "secreto" not in response.text


async def test_unknown_route_returns_404_problem(client: httpx.AsyncClient) -> None:
    response = await client.get("/no-existe")

    assert assert_problem(response, 404) == "El recurso solicitado no existe."


async def test_wrong_method_returns_405_problem_with_allow_header(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post("/api/v1/salud")

    assert_problem(response, 405)
    assert response.headers["allow"] == "GET"


async def test_http_error_with_own_detail_keeps_it(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    @app.get("/limite")
    async def limited() -> None:
        raise HTTPException(429, "Espera un minuto.", {"Retry-After": "60"})

    response = await client.get("/limite")

    assert assert_problem(response, 429) == "Espera un minuto."
    assert response.headers["retry-after"] == "60"


async def test_unhandled_exception_returns_500_without_internal_detail(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/fallo")

    assert_problem(response, 500)
    assert "secreto" not in response.text
