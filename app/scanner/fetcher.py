"""Cliente HTTP seguro: una petición GET a una IP validada, solo para leer cabeceras.

Es la segunda mitad de la protección contra SSRF (especificación 6.2 y 6.3, ADR
0002). El destino lo decide `url_guard`, y aquí se conecta **a la IP que él ha
validado**, con el `Host` y el SNI del dominio, sin volver a resolverlo.

Además:

- El entorno no puede desviar la petición (`trust_env=False`).
- No se siguen redirecciones ni se lee el cuerpo.
- Hay límite de tiempo (conexión y total) y de bytes recibidos.
"""

import asyncio
import contextlib
import ssl
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpcore
import httpx

from app.scanner.errors import ConnectionFailedError, FetchTimeoutError
from app.scanner.url_guard import IPAddress, ValidatedURL, resolve_public_ips

CONNECT_TIMEOUT_SECONDS = 5.0
TOTAL_TIMEOUT_SECONDS = 10.0
MAX_RESPONSE_BYTES = 1024 * 1024
USER_AGENT = "Celada/1.0 (+https://github.com/Chegarra/celada)"

type Resolve = Callable[[ValidatedURL], Awaitable[Sequence[IPAddress]]]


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
