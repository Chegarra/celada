"""Tests de las cabeceras de seguridad propias (F5-03, especificación 6.6)."""

import re

import httpx
import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route
from starlette.types import Message, Receive, Scope, Send

from app.scanner.rules.csp import parse_policies
from app.security_headers import (
    DOCS_CSP,
    DOCS_PATHS,
    SECURITY_HEADERS,
    STRICT_CSP,
    SecurityHeadersMiddleware,
)

EXPECTED = {
    "content-security-policy": STRICT_CSP,
    "strict-transport-security": "max-age=63072000; includeSubDomains",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "permissions-policy": (
        "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    ),
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
}


async def plain(request: Request) -> Response:
    return PlainTextResponse("hola")


async def weak(request: Request) -> Response:
    return PlainTextResponse(
        "débil",
        headers={
            "Content-Security-Policy": "default-src *",
            "X-Frame-Options": "ALLOWALL",
            "Referrer-Policy": "unsafe-url",
        },
    )


async def cookies(request: Request) -> Response:
    response = PlainTextResponse("galletas")
    response.set_cookie("a", "1")
    response.set_cookie("b", "2")
    return response


async def missing_route(request: Request) -> Response:
    return PlainTextResponse("no", status_code=404)


@pytest.fixture
def client() -> httpx.AsyncClient:
    paths = ["/", *DOCS_PATHS, "/docs/otra", "/documentos"]
    routes = [Route(path, plain) for path in paths]
    routes += [Route("/debil", weak), Route("/galletas", cookies)]
    routes.append(Route("/404", missing_route))
    app = Starlette(routes=routes)
    app.add_middleware(SecurityHeadersMiddleware)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


@pytest.mark.asyncio
async def test_every_security_header_is_sent_with_its_value(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/")

    for name, value in EXPECTED.items():
        assert response.headers.get_list(name) == [value], name
    assert response.text == "hola"
    assert response.status_code == 200


def test_the_table_of_headers_is_the_one_documented() -> None:
    assert {name.lower(): value for name, value in SECURITY_HEADERS.items()} == EXPECTED


@pytest.mark.asyncio
async def test_error_responses_carry_the_headers_too(client: httpx.AsyncClient) -> None:
    response = await client.get("/404")

    assert response.status_code == 404
    assert response.headers["content-security-policy"] == STRICT_CSP


@pytest.mark.asyncio
async def test_a_weaker_value_set_by_a_route_is_replaced(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/debil")

    assert response.headers.get_list("content-security-policy") == [STRICT_CSP]
    assert response.headers.get_list("x-frame-options") == ["DENY"]
    assert response.headers.get_list("referrer-policy") == ["no-referrer"]


@pytest.mark.asyncio
async def test_other_repeated_headers_are_not_touched(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/galletas")

    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 2
    assert cookies[0].startswith("a=")
    assert cookies[1].startswith("b=")


@pytest.mark.parametrize("path", sorted(DOCS_PATHS))
@pytest.mark.asyncio
async def test_the_interactive_docs_get_their_own_policy(
    client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)

    assert response.headers.get_list("content-security-policy") == [DOCS_CSP]
    for name, value in EXPECTED.items():
        if name != "content-security-policy":
            assert response.headers.get_list(name) == [value], name


@pytest.mark.parametrize("path", ["/docs/otra", "/documentos", "/"])
@pytest.mark.asyncio
async def test_only_the_exact_docs_paths_get_the_relaxed_policy(
    client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)

    assert response.headers["content-security-policy"] == STRICT_CSP


def test_the_docs_paths_are_the_ones_fastapi_serves() -> None:
    assert set(DOCS_PATHS) == {"/docs", "/redoc", "/docs/oauth2-redirect"}


@pytest.mark.asyncio
async def test_connections_that_are_not_http_pass_through_untouched() -> None:
    seen: list[Message] = []

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "websocket.accept", "headers": []})

    async def send(message: Message) -> None:
        seen.append(message)

    async def receive() -> Message:
        return {"type": "websocket.connect"}

    await SecurityHeadersMiddleware(inner)({"type": "websocket"}, receive, send)

    assert seen == [{"type": "websocket.accept", "headers": []}]


@pytest.mark.asyncio
async def test_body_chunks_after_the_start_are_not_modified() -> None:
    seen: list[Message] = []

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"a", "more_body": True})
        await send({"type": "http.response.body", "body": b"b"})

    async def send(message: Message) -> None:
        seen.append(message)

    async def receive() -> Message:
        return {"type": "http.request"}

    await SecurityHeadersMiddleware(inner)({"type": "http", "path": "/"}, receive, send)

    assert [m["type"] for m in seen] == ["http.response.start"] + [
        "http.response.body"
    ] * 2
    assert seen[1] == {"type": "http.response.body", "body": b"a", "more_body": True}
    assert seen[2] == {"type": "http.response.body", "body": b"b"}


# --- El contenido de las políticas --------------------------------------------------


def test_the_strict_policy_has_no_loophole() -> None:
    policy = parse_policies([STRICT_CSP])[0]

    assert policy["default-src"] == ("'none'",)
    assert policy["script-src"] == ("'self'",)
    assert policy["style-src"] == ("'self'",)
    assert policy["object-src"] == ("'none'",)
    assert policy["base-uri"] == ("'none'",)
    assert policy["frame-ancestors"] == ("'none'",)
    assert not re.search(r"unsafe-|\*|https?:|data:|blob:", STRICT_CSP)


def test_the_docs_policy_only_opens_what_swagger_and_redoc_need() -> None:
    policy = parse_policies([DOCS_CSP])[0]

    assert policy["default-src"] == ("'none'",)
    assert "https://cdn.jsdelivr.net" in policy["script-src"]
    assert policy["object-src"] == ("'none'",)
    assert policy["base-uri"] == ("'none'",)
    assert policy["frame-ancestors"] == ("'none'",)
    assert "*" not in DOCS_CSP.split()
    for directive, sources in policy.items():
        for source in sources:
            if source.startswith("http"):
                assert source in {
                    "https://cdn.jsdelivr.net",
                    "https://fastapi.tiangolo.com",
                    "https://fonts.googleapis.com",
                    "https://fonts.gstatic.com",
                }, (directive, source)
