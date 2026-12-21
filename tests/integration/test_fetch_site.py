"""`fetch_site` con `fetch_headers` y `url_guard` reales: redirecciones internas.

Solo se falsea el DNS: `ejemplo.test` «es público» y apunta al servidor local; el
resto de destinos pasa por la protección de verdad.
"""

import ipaddress
from collections.abc import Sequence

import pytest

from app.scanner.errors import DestinationNotAllowedError
from app.scanner.fetcher import FetchedResponse, fetch_headers, fetch_site
from app.scanner.url_guard import IPAddress, ValidatedURL, resolve_public_ips
from tests.integration.tls import serve

pytestmark = [pytest.mark.asyncio, pytest.mark.allow_hosts(["127.0.0.1"])]

PUBLIC_DOMAIN = "ejemplo.test"


async def private_dns(host: str, port: int) -> Sequence[str]:
    return ["10.0.0.1"]


async def resolve(url: ValidatedURL) -> Sequence[IPAddress]:
    if url.host == PUBLIC_DOMAIN:
        return [ipaddress.ip_address("127.0.0.1")]
    return await resolve_public_ips(url, private_dns)


async def fetch(url: ValidatedURL) -> FetchedResponse:
    return await fetch_headers(url, resolve=resolve)


@pytest.mark.parametrize(
    "location",
    [
        "http://127.0.0.1/",
        "http://10.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://localhost/",
        "http://interna.ejemplo.com/",
    ],
)
async def test_redirect_from_a_public_site_to_a_private_one_is_forbidden(
    location: str,
) -> None:
    reply = f"HTTP/1.1 302 Found\r\nLocation: {location}\r\n\r\n".encode()
    async with serve(reply) as server:
        url = ValidatedURL("http", PUBLIC_DOMAIN, server.port, None, "/", "")

        with pytest.raises(DestinationNotAllowedError):
            await fetch_site(url, fetch=fetch)

    assert len(server.requests) == 1
