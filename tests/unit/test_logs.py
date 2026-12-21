"""Tests de los logs: formato JSON, privacidad y `request_id`."""

import io
import json
import logging
from typing import Any

import httpx
import pytest
import structlog
from starlette.types import Receive, Scope, Send

from app.logs import configure_logging, sanitize_url
from app.middleware import RequestIdMiddleware


@pytest.fixture
def output() -> io.StringIO:
    """Configura los logs contra un búfer."""
    stream = io.StringIO()
    configure_logging("debug", stream)
    return stream


def events(stream: io.StringIO) -> list[dict[str, Any]]:
    """Convierte la salida en una lista de eventos (`Any`: es JSON arbitrario)."""
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_log_event_is_written_as_json_with_utc_timestamp(
    output: io.StringIO,
) -> None:
    structlog.get_logger("celada").info("análisis realizado", grade="A", score=95)

    [event] = events(output)

    assert event["event"] == "análisis realizado"
    assert event["grade"] == "A"
    assert event["score"] == 95
    assert event["level"] == "info"
    assert event["timestamp"].endswith("Z")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://ejemplo.com/a?token=s#frag", "https://ejemplo.com/a"),
        ("https://ana:s@ejemplo.com:443/", "https://ejemplo.com:443/"),
        ("https://ana:pa'ss@ejemplo.com/", "https://ejemplo.com/"),
        ("https://[::1]/x?a=1", "https://[::1]/x"),
        ("ejemplo.com/a?token=s", "ejemplo.com/a"),
        ("https://[roto/?token=s", "[oculto]"),
    ],
)
def test_sanitize_url_keeps_only_scheme_host_and_path(url: str, expected: str) -> None:
    assert sanitize_url(url) == expected


@pytest.mark.parametrize(
    "value",
    [
        "fallo al pedir https://ana:secreto@ejemplo.com/a?token=secreto",
        httpx.URL("https://ejemplo.com/a?token=secreto"),
        ["https://ejemplo.com/a?token=secreto"],
        {"destino": "https://ejemplo.com/a#secreto"},
    ],
)
def test_log_value_containing_url_loses_query_and_credentials(
    output: io.StringIO, value: object
) -> None:
    structlog.get_logger().warning("rechazo", detail=value)

    assert "secreto" not in output.getvalue()
    assert "ejemplo.com/a" in output.getvalue()


def test_log_url_field_with_spaces_in_query_loses_the_whole_query(
    output: io.StringIO,
) -> None:
    structlog.get_logger().info("petición", url="https://ejemplo.com/?q=un secreto")

    [event] = events(output)

    assert event["url"] == "https://ejemplo.com/"


@pytest.mark.parametrize(
    "fields",
    [
        {"client_ip": "203.0.113.7"},
        {"client": ("203.0.113.7", 50000)},
        {"cookie": "sesion=203.0.113.7"},
        {"headers": {"Set-Cookie": "sesion=203.0.113.7"}},
        {"headers": [(b"x-forwarded-for", b"203.0.113.7")]},
    ],
)
def test_log_client_ip_or_cookie_field_is_redacted(
    output: io.StringIO, fields: dict[str, object]
) -> None:
    structlog.get_logger().info("petición", **fields)

    assert "203.0.113.7" not in output.getvalue()
    assert "[oculto]" in output.getvalue()


def test_library_log_with_url_is_filtered_and_written_as_json(
    output: io.StringIO,
) -> None:
    logging.getLogger("libreria").info(
        "HTTP Request: GET %s", "https://ejemplo.com/?token=secreto"
    )

    [event] = events(output)

    assert event["event"] == "HTTP Request: GET https://ejemplo.com/"
    assert event["logger"] == "libreria"


def test_log_exception_traceback_loses_url_query(output: io.StringIO) -> None:
    try:
        raise ValueError("no responde https://ejemplo.com/?token=secreto")
    except ValueError:
        structlog.get_logger().exception("fallo inesperado")

    [event] = events(output)

    assert "ValueError" in event["exception"]
    assert "token=secreto" not in event["exception"]


@pytest.mark.parametrize("name", ["uvicorn.access", "httpcore.http11", "httpx"])
def test_library_log_that_would_leak_client_data_is_not_written(
    output: io.StringIO, name: str
) -> None:
    logging.getLogger(name).debug("203.0.113.7 sesion=secreto")
    logging.getLogger(name).info("203.0.113.7 sesion=secreto")

    assert output.getvalue() == ""


async def logging_app(scope: Scope, receive: Receive, send: Send) -> None:
    """Aplicación ASGI mínima que registra un evento por petición."""
    structlog.get_logger().info("atendida")
    await send({"type": "http.response.start", "status": 204, "headers": []})
    await send({"type": "http.response.body", "body": b""})


@pytest.mark.asyncio
async def test_request_id_is_different_for_each_request(
    output: io.StringIO,
) -> None:
    transport = httpx.ASGITransport(app=RequestIdMiddleware(logging_app))

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get("/")
        await client.get("/", headers={"X-Request-ID": "del-cliente"})
    structlog.get_logger().info("fuera de una petición")

    first, second = [e for e in events(output) if e["event"] == "atendida"]
    assert first["request_id"] != second["request_id"]
    assert "del-cliente" not in output.getvalue()
    assert "request_id" not in events(output)[-1]


@pytest.mark.asyncio
async def test_request_id_middleware_passes_through_non_http_scopes() -> None:
    received: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        received.append(scope["type"])

    async def receive() -> dict[str, str]:
        return {"type": "lifespan.startup"}

    async def send(message: object) -> None:
        return None

    await RequestIdMiddleware(app)({"type": "lifespan"}, receive, send)

    assert received == ["lifespan"]


@pytest.mark.asyncio
async def test_request_id_is_kept_when_the_request_raises(
    output: io.StringIO,
) -> None:
    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        raise RuntimeError("fallo")

    transport = httpx.ASGITransport(app=RequestIdMiddleware(app))

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        with pytest.raises(RuntimeError):
            await client.get("/")
    structlog.get_logger().error("registrado por el servidor")

    assert "request_id" in events(output)[-1]
