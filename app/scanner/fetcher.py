"""Cliente HTTP seguro: peticiones GET a IPs validadas, solo para leer cabeceras.

Es la segunda mitad de la protección contra SSRF (especificación 6.2 y 6.3, ADR
0002). El destino lo decide `url_guard`, y aquí se conecta **a la IP que él ha
validado**, con el `Host` y el SNI del dominio, sin volver a resolverlo.

Además:

- El entorno no puede desviar la petición (`trust_env=False`).
- httpx no sigue redirecciones: las sigue `fetch_site`, validando cada salto.
- No se lee el cuerpo.
- Hay límite de tiempo (conexión y total), de bytes recibidos y de redirecciones.

`fetch_headers` hace una petición; `fetch_site` hace todas las de un análisis.
"""

import asyncio
import contextlib
import ssl
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx
import structlog

from app.scanner.errors import (
    ConnectionFailedError,
    DestinationNotAllowedError,
    DNSResolutionError,
    FetchTimeoutError,
    InvalidURLError,
    TooManyRedirectsError,
)
from app.scanner.url_guard import (
    IPAddress,
    ValidatedURL,
    resolve_public_ips,
    validate_url,
)

CONNECT_TIMEOUT_SECONDS = 5.0
TOTAL_TIMEOUT_SECONDS = 10.0
MAX_RESPONSE_BYTES = 1024 * 1024
# Por cadena: la principal y la de `http://` suman como mucho 12 peticiones.
MAX_REDIRECTS = 5
USER_AGENT = "Celada/1.0 (+https://github.com/Chegarra/celada)"

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})

type Resolve = Callable[[ValidatedURL], Awaitable[Sequence[IPAddress]]]
type Fetch = Callable[[ValidatedURL], Awaitable[FetchedResponse]]


@dataclass(frozen=True)
class FetchedResponse:
    """Lo único que se conserva de una respuesta: el estado y las cabeceras.

    Attributes:
        status_code: Código de estado HTTP.
        headers: Pares (nombre en minúsculas, valor) en el orden recibido, con las
            repetidas (por ejemplo, varias `Set-Cookie`).
    """

    status_code: int
    headers: tuple[tuple[str, str], ...]


async def fetch_headers(
    url: ValidatedURL,
    *,
    resolve: Resolve = resolve_public_ips,
    verify: ssl.SSLContext | bool = True,
) -> FetchedResponse:
    """Pide una URL validada a una de sus IPs públicas y devuelve sus cabeceras.

    La función resuelve el destino ella misma: no hay forma de pasarle una IP sin
    validar. Si no se puede conectar con una dirección, prueba la siguiente.

    Args:
        url: URL que ha superado `validate_url`.
        resolve: Resolución y validación del destino. Solo se sustituye en tests.
        verify: Verificación TLS. Solo se sustituye en tests, con una CA propia.

    Returns:
        El estado y las cabeceras de la respuesta, sin seguir redirecciones.

    Raises:
        DestinationNotAllowedError: Si alguna IP del destino no es pública.
        DNSResolutionError: Si el dominio no se puede resolver.
        ConnectionFailedError: Si no se puede conectar, falla TLS o la respuesta
            no es válida o es demasiado grande.
        FetchTimeoutError: Si se supera el tiempo de conexión o el total.
    """
    try:
        async with asyncio.timeout(TOTAL_TIMEOUT_SECONDS):
            *others, last = await resolve(url)
            for address in others:
                # Solo se reintenta si no se ha llegado a enviar la petición.
                with contextlib.suppress(httpx.ConnectError, httpx.ConnectTimeout):
                    return await _request(url, address, verify)
            return await _request(url, last, verify)
    except TimeoutError, httpx.TimeoutException:
        raise FetchTimeoutError from None
    except httpx.HTTPError:
        raise ConnectionFailedError from None


class HttpCheck(StrEnum):
    """Qué hace la versión `http://` de una web servida por HTTPS."""

    REDIRECTS = "redirects"
    NO_REDIRECT = "no_redirect"
    NO_RESPONSE = "no_response"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class SiteResponse:
    """Resultado de todas las peticiones de un análisis.

    Attributes:
        final_url: URL que ha dado la respuesta final.
        response: Respuesta final, la que se evalúa.
        redirects: URLs visitadas después de la pedida, en orden.
        http_check: Resultado de la comprobación `http://`.
        requests_made: Peticiones hechas, como mucho 12.
    """

    final_url: ValidatedURL
    response: FetchedResponse
    redirects: tuple[str, ...]
    http_check: HttpCheck
    requests_made: int


async def fetch_site(
    url: ValidatedURL, *, fetch: Fetch = fetch_headers
) -> SiteResponse:
    """Hace las peticiones de un análisis: la cadena de redirecciones y `http://`.

    Cada salto pasa otra vez por `validate_url` y por `fetch`, que resuelve y valida
    el destino. El tiempo total es único para todas las peticiones.

    Args:
        url: URL que ha superado `validate_url`.
        fetch: Hace una petición. Solo se sustituye en tests.

    Returns:
        La respuesta final y lo observado por el camino.

    Raises:
        DestinationNotAllowedError: Si el destino o una redirección no se permiten.
        DNSResolutionError: Si un dominio de la cadena no se puede resolver.
        ConnectionFailedError: Si falla una petición de la cadena.
        TooManyRedirectsError: Si hay más de `MAX_REDIRECTS` redirecciones.
        FetchTimeoutError: Si se agota el tiempo antes de la respuesta final.
    """
    deadline = asyncio.get_running_loop().time() + TOTAL_TIMEOUT_SECONDS
    requests_made = 0

    async def counted(target: ValidatedURL) -> FetchedResponse:
        nonlocal requests_made
        requests_made += 1
        return await fetch(target)

    try:
        async with asyncio.timeout_at(deadline):
            visited, response = await _follow(url, counted)
    except TimeoutError:
        raise FetchTimeoutError from None

    final_url = visited[-1]
    if final_url.scheme != "https":
        http_check = HttpCheck.NOT_APPLICABLE
    elif any(hop.scheme == "http" for hop in visited):
        http_check = HttpCheck.REDIRECTS
    else:
        http_check = await _check_http(final_url, counted, deadline)

    redirects = tuple(hop.url for hop in visited[1:])
    return SiteResponse(final_url, response, redirects, http_check, requests_made)


async def _follow(
    url: ValidatedURL, fetch: Fetch, *, until_https: bool = False
) -> tuple[list[ValidatedURL], FetchedResponse]:
    """Sigue las redirecciones desde `url`.

    Con `until_https`, para al ver un destino `https://`, sin llegar a pedirlo.

    Returns:
        Las URLs de la cadena (la primera es `url`) y la última respuesta recibida.
    """
    visited = [url]
    for _ in range(MAX_REDIRECTS + 1):
        response = await fetch(visited[-1])
        target = _redirect_target(visited[-1], response)
        if target is None:
            return visited, response
        visited.append(target)
        if until_https and target.scheme == "https":
            return visited, response
    raise TooManyRedirectsError


def _redirect_target(
    current: ValidatedURL, response: FetchedResponse
) -> ValidatedURL | None:
    """Destino validado de una redirección, o `None` si la respuesta es la final."""
    if response.status_code not in _REDIRECT_STATUSES:
        return None
    location = next(
        (value for name, value in response.headers if name == "location"), None
    )
    if location is None:
        return None
    try:
        return validate_url(urljoin(current.url, location))
    except InvalidURLError, ValueError:
        # La URL del usuario era correcta: lo prohibido es adonde le mandan.
        structlog.get_logger().warning(
            "destino no permitido", host=current.host, reason="redireccion_no_valida"
        )
        raise DestinationNotAllowedError from None


async def _check_http(url: ValidatedURL, fetch: Fetch, deadline: float) -> HttpCheck:
    """Comprueba si `http://` lleva a HTTPS. Sus fallos no rompen el análisis."""
    # A la raíz y sin query: nada de lo que lleve la URL viaja sin cifrar.
    root = replace(url, scheme="http", port=80, path="/", query="")
    try:
        async with asyncio.timeout_at(deadline):
            visited, _ = await _follow(root, fetch, until_https=True)
    except TimeoutError, FetchTimeoutError, ConnectionFailedError, DNSResolutionError:
        return HttpCheck.NO_RESPONSE
    except DestinationNotAllowedError, TooManyRedirectsError:
        return HttpCheck.NO_REDIRECT
    if visited[-1].scheme == "https":
        return HttpCheck.REDIRECTS
    return HttpCheck.NO_REDIRECT


def host_header(url: ValidatedURL) -> str:
    """Valor de `Host`: el dominio y, si no es el del esquema, el puerto."""
    return urlsplit(url.url).netloc


async def _request(
    url: ValidatedURL, address: IPAddress, verify: ssl.SSLContext | bool
) -> FetchedResponse:
    """Hace el GET contra `address` y cierra la conexión tras leer las cabeceras."""
    # Un cliente por petición: así no se reutiliza la conexión TLS de otro dominio
    # que comparta IP, ni se arrastran cookies.
    async with httpx.AsyncClient(
        transport=_transport(verify),
        trust_env=False,
        follow_redirects=False,
        timeout=httpx.Timeout(TOTAL_TIMEOUT_SECONDS, connect=CONNECT_TIMEOUT_SECONDS),
    ) as client:
        headers = {
            "Host": host_header(url),
            "User-Agent": USER_AGENT,
            "Connection": "close",
        }
        # Es el nombre contra el que se valida el certificado. Si es una IP, Python
        # la comprueba igualmente, pero no la envía como SNI.
        extensions = {"sni_hostname": url.host}
        target = httpx.URL(url.url).copy_with(host=str(address))
        async with client.stream(
            "GET", target, headers=headers, extensions=extensions
        ) as response:
            return FetchedResponse(
                response.status_code, tuple(response.headers.multi_items())
            )


def _transport(verify: ssl.SSLContext | bool) -> httpx.AsyncHTTPTransport:
    """Transporte de httpx que corta las respuestas demasiado grandes."""
    transport = httpx.AsyncHTTPTransport(verify=verify, trust_env=False)
    # httpx no permite elegir el backend de red, así que se envuelve el de su pool.
    # Es un atributo interno: el test del límite falla si una versión lo cambia.
    pool = transport._pool
    pool._network_backend = _LimitedBackend(pool._network_backend)
    return transport


# `timeout` en los métodos de estas dos clases es la firma que impone httpcore
# (de ahí los `noqa: ASYNC109`).


class _LimitedStream(httpcore.AsyncNetworkStream):
    """Conexión que falla al recibir más de `MAX_RESPONSE_BYTES`."""

    def __init__(self, stream: httpcore.AsyncNetworkStream) -> None:
        self._stream = stream
        self._received = 0

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:  # noqa: ASYNC109
        data = await self._stream.read(max_bytes, timeout)
        self._received += len(data)
        if self._received > MAX_RESPONSE_BYTES:
            raise httpcore.ReadError("respuesta demasiado grande")
        return data

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:  # noqa: ASYNC109
        await self._stream.write(buffer, timeout)

    async def aclose(self) -> None:
        await self._stream.aclose()

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,  # noqa: ASYNC109
    ) -> httpcore.AsyncNetworkStream:
        # La conexión TLS es la que entrega los datos: se cuentan en ella.
        stream = await self._stream.start_tls(ssl_context, server_hostname, timeout)
        return _LimitedStream(stream)

    def get_extra_info(self, info: str) -> Any:
        return self._stream.get_extra_info(info)


class _LimitedBackend(httpcore.AsyncNetworkBackend):
    """Backend de red de httpcore cuyas conexiones tienen límite de lectura."""

    def __init__(self, backend: httpcore.AsyncNetworkBackend) -> None:
        self._backend = backend

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        stream = await self._backend.connect_tcp(
            host, port, timeout, local_address, socket_options
        )
        return _LimitedStream(stream)
