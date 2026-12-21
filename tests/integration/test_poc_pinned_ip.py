"""Prueba de concepto (F2-01): HTTPS a una IP ya validada, con SNI y `Host` del dominio.

Es la base de la protección contra el DNS rebinding (ADR 0002): se resuelve el
dominio una sola vez, se valida la IP y se conecta a esa IP, pero la petición
sigue siendo para el dominio. Para comprobarlo sin Internet se usa un servidor
HTTPS local en `127.0.0.1` con un certificado emitido solo para un dominio de
prueba, que ni siquiera existe en el DNS.
"""

import socket
import ssl
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio

from tests.integration.tls import CertificateAuthority, LocalServer, serve_tls

pytestmark = [pytest.mark.asyncio, pytest.mark.allow_hosts(["127.0.0.1"])]

DOMAIN = "ejemplo.test"
PINNED_IP = "127.0.0.1"
CERTIFICATE_ERROR = "CERTIFICATE_VERIFY_FAILED"


@pytest.fixture(scope="session")
def authority(tmp_path_factory: pytest.TempPathFactory) -> CertificateAuthority:
    return CertificateAuthority.create(tmp_path_factory.mktemp("ca"))


@pytest_asyncio.fixture
async def server(authority: CertificateAuthority) -> AsyncIterator[LocalServer]:
    certificate, key = authority.issue(DOMAIN)
    async with serve_tls(certificate, key) as state:
        yield state


def trusting(authority: CertificateAuthority) -> httpx.AsyncClient:
    """Cliente que solo confía en la CA de prueba y, como Celada, ignora el entorno."""
    context = ssl.create_default_context(cafile=str(authority.certificate))
    return httpx.AsyncClient(verify=context, trust_env=False)


async def get_pinned(client: httpx.AsyncClient, port: int) -> httpx.Response:
    """Pide `DOMAIN` conectando directamente a la IP, sin resolver el dominio."""
    return await client.get(
        f"https://{PINNED_IP}:{port}/",
        headers={"Host": DOMAIN},
        extensions={"sni_hostname": DOMAIN},
    )


async def test_pinned_ip_request_sends_the_domain_as_sni_and_host(
    authority: CertificateAuthority, server: LocalServer
) -> None:
    async with trusting(authority) as client:
        response = await get_pinned(client, server.port)

    assert response.status_code == 204
    assert server.seen_sni == [DOMAIN]
    assert server.seen_hosts == [DOMAIN]


async def test_pinned_ip_request_never_resolves_the_domain(
    authority: CertificateAuthority,
    server: LocalServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolved: list[Any] = []
    real_getaddrinfo = socket.getaddrinfo

    def spy(host: Any, *args: Any, **kwargs: Any) -> Any:
        resolved.append(host)
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", spy)

    async with trusting(authority) as client:
        await get_pinned(client, server.port)

    assert DOMAIN not in resolved


async def test_certificate_is_checked_against_the_domain_and_not_the_ip(
    authority: CertificateAuthority,
) -> None:
    certificate, key = authority.issue("otro.test")

    async with serve_tls(certificate, key) as server, trusting(authority) as client:
        with pytest.raises(httpx.ConnectError, match=CERTIFICATE_ERROR):
            await get_pinned(client, server.port)

    assert server.seen_hosts == []


async def test_certificate_from_an_untrusted_authority_is_rejected(
    authority: CertificateAuthority, tmp_path: Path
) -> None:
    other = CertificateAuthority.create(tmp_path)
    certificate, key = other.issue(DOMAIN)

    async with serve_tls(certificate, key) as server, trusting(authority) as client:
        with pytest.raises(httpx.ConnectError, match=CERTIFICATE_ERROR):
            await get_pinned(client, server.port)

    assert server.seen_hosts == []


async def test_request_to_the_ip_without_the_sni_extension_fails_validation(
    authority: CertificateAuthority, server: LocalServer
) -> None:
    async with trusting(authority) as client:
        with pytest.raises(httpx.ConnectError, match=CERTIFICATE_ERROR):
            await client.get(
                f"https://{PINNED_IP}:{server.port}/", headers={"Host": DOMAIN}
            )

    assert server.seen_hosts == []
