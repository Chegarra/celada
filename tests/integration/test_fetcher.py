"""Tests del `fetcher`: IP fijada, solo cabeceras, límites y errores.

Todo ocurre contra servidores locales. El resolutor se sustituye por uno falso que
devuelve direcciones locales, así no hace falta debilitar `url_guard`.
"""

import asyncio
import contextlib
import ipaddress
import socket
import ssl
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from app.scanner import fetcher
from app.scanner.errors import (
    ConnectionFailedError,
    DestinationNotAllowedError,
    FetchTimeoutError,
)
from app.scanner.fetcher import FetchedResponse, fetch_headers
from app.scanner.url_guard import IPAddress, ValidatedURL
from tests.integration.tls import CertificateAuthority, serve

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.allow_hosts(["127.0.0.1", "127.0.0.2", "::1"]),
]

DOMAIN = "ejemplo.test"
OK = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"


@pytest.fixture(scope="module")
def authority(tmp_path_factory: pytest.TempPathFactory) -> CertificateAuthority:
    return CertificateAuthority.create(tmp_path_factory.mktemp("ca"))


@pytest.fixture(scope="module")
def certificate(authority: CertificateAuthority) -> tuple[Path, Path]:
    return authority.issue(DOMAIN)


@pytest.fixture(scope="module")
def trusted(authority: CertificateAuthority) -> ssl.SSLContext:
    """Contexto TLS que solo confía en la CA de prueba."""
    return ssl.create_default_context(cafile=str(authority.certificate))


def target(
    port: int,
    *,
    scheme: str = "http",
    host: str = DOMAIN,
    ip: str | None = None,
    path: str = "/",
    query: str = "",
) -> ValidatedURL:
    """URL ya validada, con el puerto aleatorio del servidor local."""
    address = None if ip is None else ipaddress.ip_address(ip)
    return ValidatedURL(scheme, host, port, address, path, query)


class Resolving:
    """Resolutor falso: devuelve las direcciones indicadas y cuenta las llamadas."""

    def __init__(self, *addresses: str) -> None:
        """Prepara las direcciones que devolverá; sin ninguna, `127.0.0.1`."""
        self.addresses = [ipaddress.ip_address(a) for a in addresses or ["127.0.0.1"]]
        self.calls = 0

    async def __call__(self, url: ValidatedURL) -> Sequence[IPAddress]:
        self.calls += 1
        return self.addresses


async def fetch(
    url: ValidatedURL, *addresses: str, verify: ssl.SSLContext | bool = True
) -> FetchedResponse:
    return await fetch_headers(url, resolve=Resolving(*addresses), verify=verify)


# --- IP fijada, SNI, Host y certificado ---------------------------------------


async def test_https_request_sends_the_domain_as_sni_and_host(
    certificate: tuple[Path, Path], trusted: ssl.SSLContext
) -> None:
    cert, key = certificate
    async with serve(certificate=cert, key=key) as server:
        url = target(server.port, scheme="https")
        response = await fetch(url, verify=trusted)

    assert response.status_code == 204
    assert server.seen_sni == [DOMAIN]
    assert server.seen_hosts == [f"{DOMAIN}:{server.port}"]


async def test_request_resolves_once_and_never_resolves_the_domain_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    looked_up: list[Any] = []
    real_getaddrinfo = socket.getaddrinfo

    def spy(host: Any, *args: Any, **kwargs: Any) -> Any:
        looked_up.append(host)
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", spy)
    resolve = Resolving()

    async with serve(OK) as server:
        await fetch_headers(target(server.port), resolve=resolve)

    assert resolve.calls == 1
    assert DOMAIN not in looked_up


async def test_certificate_for_another_domain_is_rejected(
    authority: CertificateAuthority, trusted: ssl.SSLContext
) -> None:
    cert, key = authority.issue("otro.test")
    async with serve(certificate=cert, key=key) as server:
        with pytest.raises(ConnectionFailedError):
            await fetch(target(server.port, scheme="https"), verify=trusted)

    assert server.requests == []


async def test_certificate_from_an_untrusted_authority_is_rejected(
    certificate: tuple[Path, Path],
) -> None:
    cert, key = certificate
    async with serve(certificate=cert, key=key) as server:
        with pytest.raises(ConnectionFailedError):
            await fetch(target(server.port, scheme="https"))

    assert server.requests == []


async def test_default_resolver_blocks_a_private_destination_without_connecting() -> (
    None
):
    async with serve(OK) as server:
        url = target(server.port, host="127.0.0.1", ip="127.0.0.1")
        with pytest.raises(DestinationNotAllowedError):
            await fetch_headers(url)

    assert server.requests == []


# --- El entorno no puede desviar la petición ----------------------------------


@pytest.mark.parametrize("scheme", ["http", "https"])
async def test_proxy_environment_variables_are_ignored(
    monkeypatch: pytest.MonkeyPatch,
    certificate: tuple[Path, Path],
    trusted: ssl.SSLContext,
    scheme: str,
) -> None:
    cert, key = certificate if scheme == "https" else (None, None)
    async with serve(OK) as trap, serve(OK, certificate=cert, key=key) as server:
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            monkeypatch.setenv(name, f"http://127.0.0.1:{trap.port}")
            monkeypatch.setenv(name.lower(), f"http://127.0.0.1:{trap.port}")

        await fetch(target(server.port, scheme=scheme), verify=trusted)

    assert trap.requests == []
    assert len(server.requests) == 1


async def test_certificate_file_from_the_environment_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
    authority: CertificateAuthority,
    certificate: tuple[Path, Path],
) -> None:
    monkeypatch.setenv("SSL_CERT_FILE", str(authority.certificate))
    cert, key = certificate

    async with serve(certificate=cert, key=key) as server:
        with pytest.raises(ConnectionFailedError):
            await fetch(target(server.port, scheme="https"))


# --- La petición --------------------------------------------------------------


async def test_request_is_a_get_with_the_path_query_and_honest_user_agent() -> None:
    async with serve(OK) as server:
        await fetch(target(server.port, path="/a/b", query="x=1&y=%20"))

    lines = server.requests[0].split(b"\r\n")
    assert lines[0] == b"GET /a/b?x=1&y=%20 HTTP/1.1"
    assert b"User-Agent: Celada/1.0 (+https://github.com/Chegarra/celada)" in lines
    assert b"Connection: close" in lines


@pytest.mark.parametrize(
    ("scheme", "port", "expected"),
    [("http", 80, "ejemplo.test"), ("https", 443, "ejemplo.test")],
)
async def test_host_header_omits_the_default_port(
    scheme: str, port: int, expected: str
) -> None:
    assert fetcher.host_header(target(port, scheme=scheme)) == expected


async def test_ipv6_literal_is_bracketed_in_the_host_header() -> None:
    async with serve(OK, host="::1") as server:
        await fetch(target(server.port, host="::1", ip="::1"), "::1")

    assert server.seen_hosts == [f"[::1]:{server.port}"]


async def test_ip_literal_is_verified_against_the_ip_without_sni(
    certificate: tuple[Path, Path], trusted: ssl.SSLContext
) -> None:
    cert, key = certificate  # solo vale para el dominio, no para la IP
    async with serve(certificate=cert, key=key) as server:
        url = target(server.port, scheme="https", host="127.0.0.1", ip="127.0.0.1")
        with pytest.raises(ConnectionFailedError):
            await fetch(url, verify=trusted)

    assert server.seen_sni == [None]


# --- Solo cabeceras -----------------------------------------------------------


async def test_body_is_never_read() -> None:
    async def headers_without_body(writer: asyncio.StreamWriter) -> None:
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 100000000000\r\n\r\n")
        await writer.drain()
        # El cuerpo no llega nunca: quien lo espere agotará el tiempo.
        await asyncio.sleep(0.5)

    async with serve(headers_without_body) as server:
        async with asyncio.timeout(0.4):
            response = await fetch(target(server.port))

    assert response.status_code == 200


async def test_repeated_headers_are_all_returned_in_order() -> None:
    reply = (
        b"HTTP/1.1 200 OK\r\nSet-Cookie: a=1\r\nX-Uno: 1\r\nSet-Cookie: b=2\r\n"
        b"Content-Length: 0\r\n\r\n"
    )
    async with serve(reply) as server:
        response = await fetch(target(server.port))

    assert response.headers == (
        ("set-cookie", "a=1"),
        ("x-uno", "1"),
        ("set-cookie", "b=2"),
        ("content-length", "0"),
    )


async def test_redirect_is_returned_and_not_followed() -> None:
    async with serve(OK) as other:
        reply = (
            f"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:{other.port}/\r\n"
            "Content-Length: 0\r\n\r\n"
        ).encode()
        async with serve(reply) as server:
            response = await fetch(target(server.port))

    assert response.status_code == 302
    assert other.requests == []


async def test_cookies_are_not_sent_back_on_the_next_request() -> None:
    reply = b"HTTP/1.1 200 OK\r\nSet-Cookie: s=1\r\nContent-Length: 0\r\n\r\n"
    async with serve(reply) as server:
        await fetch(target(server.port))
        await fetch(target(server.port))

    assert b"cookie:" not in server.requests[1].lower()


# --- Límite de lectura --------------------------------------------------------


async def test_read_limit_is_one_mebibyte() -> None:
    assert fetcher.MAX_RESPONSE_BYTES == 1024 * 1024


@pytest.mark.parametrize(("spare", "accepted"), [(0, True), (-1, False)])
async def test_read_limit_is_exact(
    monkeypatch: pytest.MonkeyPatch, spare: int, accepted: bool
) -> None:
    monkeypatch.setattr(fetcher, "MAX_RESPONSE_BYTES", len(OK) + spare)

    async with serve(OK) as server:
        if accepted:
            assert (await fetch(target(server.port))).status_code == 200
        else:
            with pytest.raises(ConnectionFailedError):
                await fetch(target(server.port))


@pytest.mark.parametrize("scheme", ["http", "https"])
async def test_endless_informational_responses_are_cut_at_the_read_limit(
    certificate: tuple[Path, Path], trusted: ssl.SSLContext, scheme: str
) -> None:
    cert, key = certificate if scheme == "https" else (None, None)
    flood = b"HTTP/1.1 100 Continue\r\n\r\n" * 50_000 + OK  # unos 1,2 MB

    async with serve(flood, certificate=cert, key=key) as server:
        with pytest.raises(ConnectionFailedError):
            await fetch(target(server.port, scheme=scheme), verify=trusted)


@pytest.mark.parametrize(("kib", "accepted"), [(60, True), (200, False)])
async def test_oversized_header_block_is_rejected(kib: int, accepted: bool) -> None:
    padding = b"".join(b"X-%d: %s\r\n" % (i, b"a" * 1000) for i in range(kib))
    reply = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n" + padding + b"\r\n"

    async with serve(reply) as server:
        if accepted:
            assert (await fetch(target(server.port))).status_code == 200
        else:
            with pytest.raises(ConnectionFailedError):
                await fetch(target(server.port))


# --- Timeouts y errores -------------------------------------------------------


async def test_timeouts_are_those_of_the_specification() -> None:
    assert fetcher.CONNECT_TIMEOUT_SECONDS == 5.0
    assert fetcher.TOTAL_TIMEOUT_SECONDS == 10.0


async def test_tls_handshake_that_never_ends_hits_the_connect_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fetcher, "CONNECT_TIMEOUT_SECONDS", 0.2)

    # Un servidor sin TLS no contesta nunca al saludo TLS del cliente.
    async with serve(OK) as server:
        async with asyncio.timeout(2):
            with pytest.raises(FetchTimeoutError):
                await fetch(target(server.port, scheme="https"))


async def test_server_that_trickles_bytes_hits_the_total_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT_SECONDS", 0.3)

    async def trickle(writer: asyncio.StreamWriter) -> None:
        writer.write(b"HTTP/1.1 200 OK\r\nX-Lenta: ")
        for _ in range(60):
            writer.write(b"a")
            await writer.drain()
            await asyncio.sleep(0.05)

    async with serve(trickle) as server:
        async with asyncio.timeout(2):
            with pytest.raises(FetchTimeoutError):
                await fetch(target(server.port))


async def test_total_timeout_includes_the_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT_SECONDS", 0.1)

    async def never(url: ValidatedURL) -> Sequence[IPAddress]:
        await asyncio.Event().wait()
        raise AssertionError

    async with asyncio.timeout(2):
        with pytest.raises(FetchTimeoutError):
            await fetch_headers(target(80), resolve=never)


def closed_port() -> int:
    """Puerto de `127.0.0.1` en el que no escucha nadie."""
    with contextlib.closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


async def test_refused_connection_raises_a_fixed_error() -> None:
    with pytest.raises(ConnectionFailedError) as error:
        await fetch(target(closed_port()))

    assert str(error.value) == (
        "No se pudo conectar con la web, o su certificado TLS no es válido."
    )
    assert error.value.__suppress_context__


async def test_answer_that_is_not_http_raises_connection_failed() -> None:
    async with serve(b"esto no es HTTP\r\n\r\n") as server:
        with pytest.raises(ConnectionFailedError):
            await fetch(target(server.port))


async def test_next_validated_address_is_tried_when_one_does_not_connect() -> None:
    async with serve(OK) as server:
        # La buena está en medio: ni basta la primera ni basta la última.
        addresses = ("127.0.0.2", "127.0.0.1", "127.0.0.2")
        response = await fetch(target(server.port), *addresses)

    assert response.status_code == 200
    assert len(server.requests) == 1


async def test_next_address_is_tried_after_a_connect_timeout(
    monkeypatch: pytest.MonkeyPatch,
    certificate: tuple[Path, Path],
    trusted: ssl.SSLContext,
) -> None:
    monkeypatch.setattr(fetcher, "CONNECT_TIMEOUT_SECONDS", 0.2)
    cert, key = certificate

    # Mismo puerto en dos direcciones: la primera no completa el saludo TLS.
    async with (
        serve(OK) as mute,
        serve(OK, certificate=cert, key=key, host="127.0.0.2", port=mute.port) as good,
    ):
        url = target(mute.port, scheme="https")
        response = await fetch(url, "127.0.0.1", "127.0.0.2", verify=trusted)

    assert response.status_code == 200
    assert len(good.requests) == 1


async def test_a_server_that_answers_badly_is_not_retried_on_another_address() -> None:
    async with serve(b"esto no es HTTP\r\n\r\n") as server:
        with pytest.raises(ConnectionFailedError):
            await fetch(target(server.port), "127.0.0.1", "127.0.0.1")

    assert len(server.requests) == 1
