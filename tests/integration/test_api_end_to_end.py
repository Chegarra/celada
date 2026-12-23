"""La API completa, de la petición HTTP a PostgreSQL, sin salir a Internet.

Se ejecuta el código de verdad: rutas, servicio, `url_guard`, `fetch_site` y
`fetch_headers` (IP fijada, SNI, TLS) y el repositorio. Solo se simulan dos cosas:
el DNS, que lleva `ejemplo.test` a `127.0.0.1`, y el puerto, porque `url_guard` solo
admite el 80 y el 443 y los servidores de prueba escuchan en puertos libres.
Cualquier otro destino pasa por la protección real.

No se usa `respx`: sustituiría el transporte de httpx, que es justo lo que fija la
IP y lo que estos tests quieren ejercitar.
"""

import asyncio
import ipaddress
import socket
import ssl
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from pytest_socket import SocketConnectBlockedError
from sqlalchemy import text

from app.api.dependencies import get_site_fetcher
from app.config import Settings
from app.main import create_app
from app.scanner import fetcher
from app.scanner.fetcher import FetchedResponse, fetch_headers, fetch_site
from app.scanner.url_guard import IPAddress, ValidatedURL, resolve_public_ips
from tests.integration.database import RELAXED_LIMITS
from tests.integration.tls import (
    PUBLIC_DOMAIN,
    CertificateAuthority,
    LocalServer,
    Response,
    closed_port,
    serve,
)

pytestmark = [
    pytest.mark.allow_hosts(["127.0.0.1"]),
    pytest.mark.usefixtures("migrated_database"),
    pytest.mark.asyncio,
]

URL = f"https://{PUBLIC_DOMAIN}/"
ENDPOINT = "/api/v1/analisis"
FORBIDDEN = "Destino no permitido."

SECURE_HEADERS = (
    "Strict-Transport-Security: max-age=31536000; includeSubDomains; preload\r\n"
    "Content-Security-Policy: default-src 'self'; frame-ancestors 'none'\r\n"
    "X-Content-Type-Options: nosniff\r\n"
    "Referrer-Policy: no-referrer\r\n"
    "Permissions-Policy: camera=()\r\n"
)


def reply(status: str, headers: str = "") -> bytes:
    return f"HTTP/1.1 {status}\r\n{headers}Content-Length: 0\r\n\r\n".encode()


def redirect(location: str) -> bytes:
    return reply("302 Found", f"Location: {location}\r\n")


OK_SECURE = reply("200 OK", SECURE_HEADERS)
OK_BARE = reply("200 OK")
TO_HTTPS = reply("301 Moved Permanently", f"Location: {URL}\r\n")

# DNS falso de todo lo que no es `ejemplo.test`.
DNS: dict[str, list[str]] = {
    "localhost": ["127.0.0.1", "::1"],
    "interna.ejemplo.com": ["10.0.0.1"],
    "interna6.ejemplo.com": ["fd00::1"],
    "mixta.ejemplo.com": ["93.184.216.34", "10.0.0.1"],
}


async def fake_dns(host: str, port: int) -> Sequence[str]:
    if host not in DNS:
        raise socket.gaierror("sin resolver")
    return DNS[host]


async def local_dns(url: ValidatedURL) -> Sequence[IPAddress]:
    return [ipaddress.ip_address("127.0.0.1")]


class World:
    """Internet de mentira: dos servidores locales y un DNS falso."""

    def __init__(self, trusted: ssl.SSLContext) -> None:
        """Prepara el mundo sin servidores: todo apunta a puertos cerrados."""
        self.trusted = trusted
        self.ports = {"http": closed_port(), "https": closed_port()}

    async def fetch(self, url: ValidatedURL) -> FetchedResponse:
        """Una petición: `ejemplo.test` va al servidor local; el resto, a la guardia."""
        if url.host == PUBLIC_DOMAIN:
            local = replace(url, port=self.ports[url.scheme])
            return await fetch_headers(local, resolve=local_dns, verify=self.trusted)
        return await fetch_headers(
            url, resolve=partial(resolve_public_ips, resolver=fake_dns)
        )


@dataclass
class Api:
    """La aplicación real, un cliente y los identificadores que hay que borrar."""

    application: FastAPI
    client: httpx.AsyncClient
    ids: list[str]

    async def post(self, url: str) -> httpx.Response:
        """Pide un análisis y apunta su identificador para borrarlo después."""
        response = await self.client.post(ENDPOINT, json={"url": url})
        if response.status_code == 201:
            self.ids.append(response.json()["id"])
        return response

    async def count(self, url: str) -> int:
        """Cuántos análisis de esa URL hay guardados."""
        async with self.application.state.session_factory() as session:
            result = await session.execute(
                text("SELECT count(*) FROM analyses WHERE url = :url"), {"url": url}
            )
            return int(result.scalar_one())


@asynccontextmanager
async def running(app_config: Settings, world: World | None) -> AsyncIterator[Api]:
    application = create_app(app_config)
    if world is not None:
        application.dependency_overrides[get_site_fetcher] = lambda: partial(
            fetch_site, fetch=world.fetch
        )
    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        api = Api(application, client, [])
        yield api
        async with application.state.session_factory() as session:
            for analysis_id in api.ids:
                await session.execute(
                    text("DELETE FROM analyses WHERE id = :id"),
                    {"id": uuid.UUID(analysis_id)},
                )
            await session.commit()


@pytest_asyncio.fixture
async def real(app_config: Settings) -> AsyncIterator[Api]:
    """La aplicación con su cableado de producción: solo para lo que no abre red."""
    async with running(app_config.model_copy(update=RELAXED_LIMITS), None) as api:
        yield api


@pytest_asyncio.fixture
async def world(trusted: ssl.SSLContext) -> World:
    return World(trusted)


@pytest_asyncio.fixture
async def api(app_config: Settings, world: World) -> AsyncIterator[Api]:
    """La aplicación real con la web simulada de `world`."""
    async with running(app_config.model_copy(update=RELAXED_LIMITS), world) as value:
        yield value


@dataclass(frozen=True)
class Web:
    """Los dos servidores locales de un test y lo que han visto."""

    http: LocalServer
    https: LocalServer


type StartWeb = Callable[..., Awaitable[Web]]


@pytest_asyncio.fixture
async def start_web(
    world: World, certificate: tuple[Path, Path]
) -> AsyncIterator[StartWeb]:
    """Arranca los servidores de un test; cada uno responde lo que decida el test."""
    stack = AsyncExitStack()

    async def start(
        *,
        https: Response = OK_SECURE,
        http: Response = TO_HTTPS,
        key_pair: tuple[Path, Path] | None = None,
    ) -> Web:
        cert, key = key_pair or certificate
        secure = await stack.enter_async_context(
            serve(https, certificate=cert, key=key)
        )
        plain = await stack.enter_async_context(serve(http))
        world.ports.update(http=plain.port, https=secure.port)
        return Web(plain, secure)

    async with stack:
        yield start


def detail(response: httpx.Response) -> str:
    assert response.headers["content-type"] == "application/problem+json"
    return str(response.json()["detail"])


# --- Casos de éxito -------------------------------------------------------------


async def test_a_well_configured_site_gets_an_a(api: Api, start_web: StartWeb) -> None:
    web = await start_web()

    response = await api.post(URL)

    body = response.json()
    assert response.status_code == 201
    assert (body["nota"], body["puntuacion"], body["tope_aplicado"]) == ("A", 100, None)
    assert body["peticiones_realizadas"] == 2
    assert body["bonus"] == ["HSTS con «preload»."]
    assert len(web.https.requests) == 1
    assert len(web.http.requests) == 1


async def test_the_request_is_pinned_to_the_ip_and_keeps_the_name(
    api: Api, start_web: StartWeb
) -> None:
    web = await start_web()

    await api.post(URL)

    assert web.https.seen_sni == [PUBLIC_DOMAIN]
    assert web.https.seen_hosts[0] is not None
    assert web.https.seen_hosts[0].startswith(PUBLIC_DOMAIN)


async def test_the_saved_analysis_is_returned_identical(
    api: Api, start_web: StartWeb
) -> None:
    await start_web()
    created = (await api.post(URL)).json()

    response = await api.client.get(f"{ENDPOINT}/{created['id']}")

    assert (response.status_code, response.json()) == (200, created)


async def test_a_site_without_headers_gets_every_failure_and_its_fixes(
    api: Api, start_web: StartWeb
) -> None:
    await start_web(https=OK_BARE, http=OK_BARE)

    body = (await api.post(URL)).json()

    results = {result["comprobacion"]: result for result in body["resultados"]}
    assert (results["https"]["estado"], results["https"]["puntos"]) == ("mejorable", 5)
    assert results["strict-transport-security"]["estado"] == "falta"
    assert results["content-security-policy"]["puntos"] == 25
    assert "add_header" in results["clickjacking"]["correcciones"]["nginx"]
    assert body["nota"] == "F"
    assert "<meta>" in body["limitaciones"][0]


async def test_a_user_asking_for_http_follows_the_redirect_to_https(
    api: Api, start_web: StartWeb
) -> None:
    web = await start_web()

    body = (await api.post(f"http://{PUBLIC_DOMAIN}/")).json()

    assert (body["url"], body["url_final"]) == (
        f"http://{PUBLIC_DOMAIN}/",
        URL,
    )
    assert body["redirecciones"] == [URL]
    assert (len(web.http.requests), len(web.https.requests)) == (1, 1)
    assert body["nota"] == "A"


async def test_a_site_without_https_is_capped_at_d(
    api: Api, start_web: StartWeb
) -> None:
    await start_web(http=OK_SECURE)

    body = (await api.post(f"http://{PUBLIC_DOMAIN}/")).json()

    assert body["tope_aplicado"] == "Sin HTTPS: nota máxima D"
    assert body["nota"] == "D"


async def test_the_query_string_is_used_but_never_stored(
    api: Api, start_web: StartWeb
) -> None:
    web = await start_web()

    body = (await api.post(f"{URL}ruta?token=secreto#parte")).json()

    assert body["url"] == f"{URL}ruta"
    assert b"token=secreto" in web.https.requests[0]
    assert "secreto" not in (await api.client.get(f"{ENDPOINT}/{body['id']}")).text


@pytest.mark.parametrize("variable", ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"])
async def test_proxy_variables_cannot_divert_the_analysis(
    api: Api, start_web: StartWeb, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    web = await start_web()
    async with serve(OK_BARE) as trap:
        for name in (variable, variable.lower()):
            monkeypatch.setenv(name, f"http://127.0.0.1:{trap.port}")

        response = await api.post(URL)

    assert response.status_code == 201
    assert trap.requests == []
    assert len(web.https.requests) == 1


# --- 422: entradas no válidas ---------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com",
        "gopher://example.com",
        "https://example.com:8080",
        "http://example.com:81",
        "https://usuario:clave@example.com",
        "http://2130706433",
        "http://0177.0.0.1",
        "http://0x7f.0.0.1",
        "http://127.1",
        "https://example.com/" + "a" * 2048,
        "no es una url",
    ],
)
async def test_invalid_urls_are_a_422_with_no_network_traffic(
    real: Api, url: str
) -> None:
    response = await real.client.post(ENDPOINT, json={"url": url})

    assert response.status_code == 422
    assert url not in response.text


# --- 403: destinos no permitidos ------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1",
        "http://localhost",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]",
        "http://10.0.0.1",
        "http://[::ffff:127.0.0.1]",
        "http://[64:ff9b::a00:1]",
        "http://[2002:a00:1::]",
        "http://[2001:0:4136:e378:8000:63bf:f5ff:fffe]",
    ],
)
async def test_internal_destinations_are_a_403_with_the_production_wiring(
    real: Api, url: str
) -> None:
    response = await real.post(url)

    assert response.status_code == 403
    assert detail(response) == FORBIDDEN
    assert url not in response.text


@pytest.mark.parametrize(
    "host", ["interna.ejemplo.com", "interna6.ejemplo.com", "mixta.ejemplo.com"]
)
async def test_a_domain_resolving_to_a_private_ip_is_a_403(
    api: Api, start_web: StartWeb, host: str
) -> None:
    web = await start_web()

    response = await api.post(f"https://{host}/")

    assert response.status_code == 403
    assert detail(response) == FORBIDDEN
    assert web.https.requests == web.http.requests == []


@pytest.mark.parametrize(
    "location",
    [
        "http://127.0.0.1/",
        "http://10.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://localhost/",
        "http://interna.ejemplo.com/",
        "http://mixta.ejemplo.com/",
        "http://2130706433/",
        "ftp://ejemplo.test/",
        "http://ejemplo.test:8080/",
    ],
)
async def test_a_redirect_from_a_public_site_to_a_private_one_is_a_403(
    api: Api, start_web: StartWeb, location: str
) -> None:
    web = await start_web(https=redirect(location))

    response = await api.post(URL)

    assert response.status_code == 403
    assert detail(response) == FORBIDDEN
    assert location not in response.text
    assert len(web.https.requests) == 1
    assert web.http.requests == []
    assert await api.count(URL) == 0


async def test_a_redirect_into_the_private_network_after_http_is_also_a_403(
    api: Api, start_web: StartWeb
) -> None:
    web = await start_web(http=redirect("http://10.0.0.1/"))

    response = await api.post(f"http://{PUBLIC_DOMAIN}/")

    assert response.status_code == 403
    assert len(web.http.requests) == 1
    assert web.https.requests == []


# --- 502 y 504: la web falla ----------------------------------------------------


async def test_a_site_that_refuses_the_connection_is_a_502(api: Api) -> None:
    response = await api.post(URL)

    assert response.status_code == 502
    assert "certificado TLS" in detail(response)
    assert await api.count(URL) == 0


async def test_a_domain_that_does_not_resolve_is_a_502(api: Api) -> None:
    response = await api.post("https://no-existe.ejemplo.com/")

    assert response.status_code == 502
    assert detail(response) == "No se pudo resolver el dominio."


async def test_an_untrusted_certificate_is_a_502(
    api: Api, start_web: StartWeb, authority: CertificateAuthority
) -> None:
    other = authority.issue("otro.test")
    await start_web(key_pair=other)

    response = await api.post(URL)

    assert response.status_code == 502
    assert "certificado TLS" in detail(response)
    assert await api.count(URL) == 0


async def test_a_redirect_loop_is_a_502(api: Api, start_web: StartWeb) -> None:
    web = await start_web(https=redirect(URL))

    response = await api.post(URL)

    assert response.status_code == 502
    assert detail(response) == "Demasiadas redirecciones."
    assert len(web.https.requests) == fetcher.MAX_REDIRECTS + 1
    assert await api.count(URL) == 0


async def test_a_site_that_never_answers_is_a_504(
    api: Api, start_web: StartWeb, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT_SECONDS", 0.3)

    async def silent(writer: asyncio.StreamWriter) -> None:
        await asyncio.sleep(1)

    await start_web(https=silent)

    async with asyncio.timeout(3):
        response = await api.post(URL)

    assert response.status_code == 504
    assert detail(response) == "Tiempo agotado."
    assert await api.count(URL) == 0


# --- Ningún test sale a Internet ------------------------------------------------


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
async def test_the_suite_cannot_reach_the_internet() -> None:
    with pytest.raises(SocketConnectBlockedError):
        socket.create_connection(("93.184.216.34", 80), timeout=1)


async def test_the_default_wiring_uses_the_real_fetcher(real: Api) -> None:
    override = real.application.dependency_overrides

    assert get_site_fetcher not in override
    assert get_site_fetcher() is fetch_site


# --- Límites y caché con el cableado real (F4-06) --------------------------------


async def test_a_repeated_analysis_is_served_from_the_cache_without_connecting(
    app_config: Settings, world: World, start_web: StartWeb
) -> None:
    web = await start_web()
    async with running(app_config, world) as api:
        first = await api.post(URL)

        second = await api.post(URL)

    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == {**first.json(), "desde_cache": True}
    assert (len(web.https.requests), len(web.http.requests)) == (1, 1)


async def test_the_domain_limit_stops_the_eleventh_real_analysis_before_connecting(
    app_config: Settings, world: World, start_web: StartWeb
) -> None:
    web = await start_web()
    settings = app_config.model_copy(
        update={**RELAXED_LIMITS, "target_limit_per_hour": 10}
    )
    async with running(settings, world) as api:
        statuses = [(await api.post(f"{URL}ruta{n}")).status_code for n in range(10)]
        before = (len(web.https.requests), len(web.http.requests))

        blocked = await api.post(f"{URL}ruta10")

    assert statuses == [201] * 10
    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["retry-after"]) <= 3600
    assert (len(web.https.requests), len(web.http.requests)) == before == (10, 10)


async def test_the_ip_limit_stops_the_eleventh_request_of_the_minute(
    app_config: Settings, world: World, start_web: StartWeb
) -> None:
    web = await start_web()
    settings = app_config.model_copy(
        update={**RELAXED_LIMITS, "ip_limit_per_minute": 10}
    )
    async with running(settings, world) as api:
        statuses = [(await api.post(f"{URL}ruta{n}")).status_code for n in range(10)]

        blocked = await api.post(f"{URL}ruta10")

    assert statuses == [201] * 10
    assert blocked.status_code == 429
    assert len(web.https.requests) == 10
