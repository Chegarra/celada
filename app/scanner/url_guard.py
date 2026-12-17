"""Protección contra SSRF: valida la URL y las IPs de destino (especificación 6).

Funciona en dos etapas:

1. `validate_url` comprueba el formato de la URL y la normaliza, antes de cualquier
   consulta de red. `http://127.0.0.1` o `http://localhost` pasan esta etapa.
2. `resolve_public_ips` resuelve el dominio **una sola vez**, valida **todas** las IPs
   que devuelve el DNS y rechaza el destino si alguna no es pública. Quien haga la
   petición debe conectar a una de las IPs devueltas y no volver a resolver el
   dominio (ADR 0002), para que el DNS no pueda cambiar la respuesta entre medias.

Solo `system_resolver` y `resolve_public_ips` tocan la red (el DNS); el resto es puro.
"""

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import NoReturn
from urllib.parse import SplitResult, urlsplit

import structlog

from app.scanner.errors import (
    DestinationNotAllowedError,
    DNSResolutionError,
    FetchTimeoutError,
    InvalidURLError,
)

MAX_URL_LENGTH = 2048
MAX_HOST_LENGTH = 253
# Tiempo máximo para resolver el DNS: el de conexión de la especificación 6.3.
DNS_TIMEOUT_SECONDS = 5.0

_DEFAULT_PORTS = {"http": 80, "https": 443}
_ALLOWED_PORTS = frozenset({80, 443})

# Etiqueta de un nombre de dominio ya normalizado: letras, cifras y guiones, sin
# empezar ni acabar en guion.
_DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
# Una etiqueta que es un número en decimal, octal (también son cifras) o hexadecimal.
_NUMERIC_LABEL = re.compile(r"[0-9]+|0x[0-9a-f]*")

type IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
type Resolver = Callable[[str, int], Awaitable[Sequence[str]]]

# Redes que nunca son un destino válido. `ipaddress.is_global` no basta: da `True` para
# multicast, IPv4 compatible, site-local o SIIT, y su resultado para 6to4, Teredo o la
# documentación cambia de una versión de Python a otra. Esta lista hace que la decisión
# no dependa de la versión; `is_global` queda solo como red de seguridad adicional.
_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in (
        # IPv4
        "0.0.0.0/8",  # «esta red»
        "10.0.0.0/8",  # privada
        "100.64.0.0/10",  # CGNAT
        "127.0.0.0/8",  # loopback
        "169.254.0.0/16",  # link-local, incluye el servicio de metadatos
        "172.16.0.0/12",  # privada
        "192.0.0.0/24",  # protocolos IETF
        "192.0.2.0/24",  # documentación
        "192.88.99.0/24",  # relé 6to4 anycast (obsoleto)
        "192.168.0.0/16",  # privada
        "198.18.0.0/15",  # pruebas de rendimiento
        "198.51.100.0/24",  # documentación
        "203.0.113.0/24",  # documentación
        "224.0.0.0/4",  # multicast
        "240.0.0.0/4",  # reservada, incluye la difusión 255.255.255.255
        # IPv6
        "::/96",  # no especificada, loopback e IPv4 compatible (obsoleta)
        "::ffff:0:0:0/96",  # IPv4 traducida (SIIT)
        "64:ff9b:1::/48",  # NAT64 de uso local
        "100::/64",  # descarte
        "2001::/32",  # Teredo: se rechaza siempre
        "2001:db8::/32",  # documentación
        "2002::/16",  # 6to4: se rechaza siempre
        "3fff::/20",  # documentación
        "fc00::/7",  # únicas locales
        "fe80::/10",  # link-local
        "fec0::/10",  # site-local (obsoleta)
        "ff00::/8",  # multicast
    )
)
# NAT64 público: la IPv4 va en los últimos 32 bits y se valida aparte.
_NAT64_NETWORK = ipaddress.IPv6Network("64:ff9b::/96")


@dataclass(frozen=True)
class ValidatedURL:
    """URL que ha superado la validación de formato, con sus partes normalizadas.

    Attributes:
        scheme: `http` o `https`, en minúsculas.
        host: Dominio en minúsculas y ASCII (IDNA), o IP en su forma canónica.
        port: Puerto efectivo (80 o 443); si la URL no lo indicaba, el del esquema.
        ip: La IP, si el host es un literal IP; `None` si es un dominio.
        path: Ruta, siempre con al menos `/`.
        query: Query sin el `?` inicial; vacía si no hay. El fragmento se descarta.
    """

    scheme: str
    host: str
    port: int
    ip: IPAddress | None
    path: str
    query: str

    @property
    def url(self) -> str:
        """URL normalizada, sin fragmento y sin el puerto por defecto del esquema."""
        host = (
            f"[{self.host}]"
            if isinstance(self.ip, ipaddress.IPv6Address)
            else self.host
        )
        port = "" if self.port == _DEFAULT_PORTS[self.scheme] else f":{self.port}"
        query = f"?{self.query}" if self.query else ""
        return f"{self.scheme}://{host}{port}{self.path}{query}"


def validate_url(raw: str) -> ValidatedURL:
    """Valida y normaliza una URL escrita por un usuario.

    Solo acepta los esquemas `http` y `https`, los puertos 80 y 443, y URLs de hasta
    2048 caracteres y sin credenciales. Normaliza el dominio (minúsculas, IDNA) y
    rechaza las IP escritas en formatos que cada cliente HTTP interpreta a su manera
    (decimal, octal, hexadecimal o abreviado).

    Args:
        raw: La URL tal y como la envió el usuario.

    Returns:
        La URL validada, con sus partes normalizadas.

    Raises:
        InvalidURLError: Si la URL incumple alguna regla. El mensaje explica cuál,
            sin repetir la URL.
    """
    if len(raw) > MAX_URL_LENGTH:
        raise InvalidURLError("La URL es demasiado larga.")
    text = raw.strip()
    # `urlsplit` ignora en silencio tabuladores y saltos de línea y trata `\` como un
    # separador: son vías clásicas para colar una URL distinta de la que se valida.
    if any(char.isspace() or not char.isprintable() or char == "\\" for char in text):
        raise InvalidURLError(
            "La URL contiene espacios, caracteres invisibles o barras invertidas."
        )
    try:
        parts = urlsplit(text)
    except ValueError:
        raise InvalidURLError("La URL no tiene un formato válido.") from None

    if parts.scheme not in _DEFAULT_PORTS:
        raise InvalidURLError("Solo se permiten URLs http y https.")
    if "@" in parts.netloc:
        raise InvalidURLError("La URL no puede incluir usuario ni contraseña.")
    port = _effective_port(parts)

    hostname = parts.hostname
    if not hostname:
        raise InvalidURLError("La URL no incluye un dominio o una IP.")
    ip: IPAddress | None
    if "[" in parts.netloc:
        host, ip = _parse_ipv6(hostname)
    else:
        host, ip = _parse_domain_or_ipv4(hostname)

    return ValidatedURL(
        scheme=parts.scheme,
        host=host,
        port=port,
        ip=ip,
        path=parts.path or "/",
        query=parts.query,
    )


def _effective_port(parts: SplitResult) -> int:
    """Devuelve el puerto de la URL (o el del esquema) si está permitido."""
    try:
        port = parts.port  # Lanza ValueError si no es un número entre 0 y 65535.
    except ValueError:
        raise InvalidURLError("El puerto no es válido.") from None
    if port is None:
        return _DEFAULT_PORTS[parts.scheme]
    if port not in _ALLOWED_PORTS:
        raise InvalidURLError("Solo se permiten los puertos 80 y 443.")
    return port


def _parse_ipv6(hostname: str) -> tuple[str, ipaddress.IPv6Address]:
    """Valida el contenido de los corchetes de una URL como IPv6, sin zona (`%`)."""
    if "%" in hostname:
        raise InvalidURLError("La IP de la URL no es válida.")
    try:
        ip = ipaddress.IPv6Address(hostname)
    except ValueError:
        raise InvalidURLError("La IP de la URL no es válida.") from None
    return ip.compressed, ip


def _parse_domain_or_ipv4(hostname: str) -> tuple[str, ipaddress.IPv4Address | None]:
    """Normaliza un dominio o valida una IPv4 escrita en el formato habitual."""
    try:
        ascii_host = hostname.encode("idna").decode("ascii")
    except UnicodeError:
        raise InvalidURLError("El dominio de la URL no es válido.") from None

    name = ascii_host.removesuffix(".")
    labels = name.split(".")
    if len(name) > MAX_HOST_LENGTH or not all(
        _DOMAIN_LABEL.fullmatch(x) for x in labels
    ):
        raise InvalidURLError("El dominio de la URL no es válido.")
    if not _NUMERIC_LABEL.fullmatch(labels[-1]):
        return name, None

    # Ningún dominio real acaba en un número, así que esto es una IP. Solo se acepta
    # escrita en ASCII y con cuatro números decimales: ni punto final ni formas
    # equivalentes (`0x7f.1`, `127.1`, `2130706433`, `127。0。0。1`…).
    if ascii_host != hostname:
        raise InvalidURLError("Las IP deben escribirse en el formato habitual.")
    try:
        ip = ipaddress.IPv4Address(ascii_host)
    except ValueError:
        raise InvalidURLError(
            "Las IP deben escribirse en el formato habitual."
        ) from None
    return str(ip), ip


def is_public_ip(ip: IPAddress) -> bool:
    """Indica si una IP es un destino público al que se puede conectar.

    Una IPv6 que lleva una IPv4 dentro (IPv4 mapeada o NAT64 `64:ff9b::/96`) solo es
    pública si también lo es esa IPv4. 6to4 y Teredo se rechazan siempre: son técnicas
    de transición obsoletas y ningún servidor web actual las necesita.

    Args:
        ip: La dirección que se quiere comprobar.

    Returns:
        `True` solo si no pertenece a ninguna red bloqueada y es global.
    """
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = _embedded_ipv4(ip)
        if embedded is not None and not is_public_ip(embedded):
            return False
    if any(ip in network for network in _BLOCKED_NETWORKS):
        return False
    return ip.is_global


def _embedded_ipv4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """Extrae la IPv4 de una dirección mapeada o NAT64, o `None` si no lleva ninguna."""
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip in _NAT64_NETWORK:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


async def system_resolver(host: str, port: int) -> list[str]:
    """Resuelve un dominio con el DNS del sistema, sin bloquear el bucle de eventos.

    Args:
        host: Dominio ya normalizado (ASCII).
        port: Puerto de destino; solo sirve para pedir direcciones de conexión.

    Returns:
        Las direcciones IPv4 e IPv6 (A y AAAA) como texto, en el orden del DNS.

    Raises:
        OSError: Si el dominio no se puede resolver (`socket.gaierror`).
    """
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


async def resolve_public_ips(
    url: ValidatedURL, resolver: Resolver = system_resolver
) -> list[IPAddress]:
    """Resuelve el destino de una URL y comprueba que todas sus IPs sean públicas.

    Se validan **todas** las IPs devueltas (A y AAAA), no solo la primera, porque un
    atacante puede mezclar una IP pública con una privada. Si el host ya es una IP, se
    valida sin consultar el DNS. Ante cualquier duda (una dirección ilegible, por
    ejemplo) se bloquea.

    Args:
        url: URL que ha superado `validate_url`.
        resolver: Resolutor de DNS; en los tests se sustituye por uno falso.

    Returns:
        Las IPs públicas, sin repetir y en el orden devuelto por el DNS.

    Raises:
        DestinationNotAllowedError: Si alguna IP no es pública.
        DNSResolutionError: Si el dominio no se puede resolver.
        FetchTimeoutError: Si el DNS tarda más de `DNS_TIMEOUT_SECONDS`.
    """
    addresses = [url.ip] if url.ip is not None else await _resolve(url, resolver)
    if not all(is_public_ip(address) for address in addresses):
        _reject(url, "ip_no_publica")
    return addresses


async def _resolve(url: ValidatedURL, resolver: Resolver) -> list[IPAddress]:
    """Pide las direcciones al resolutor y las convierte, sin repetidas."""
    try:
        async with asyncio.timeout(DNS_TIMEOUT_SECONDS):
            answers = await resolver(url.host, url.port)
    except TimeoutError:
        raise FetchTimeoutError from None
    except OSError:
        raise DNSResolutionError from None
    if not answers:
        raise DNSResolutionError

    addresses: list[IPAddress] = []
    for answer in answers:
        try:
            # Una IP pública nunca lleva zona (`%eth0`): si la lleva, no es de fiar.
            if "%" in answer:
                raise ValueError
            address = ipaddress.ip_address(answer)
        except ValueError:
            _reject(url, "direccion_ilegible")
        if address not in addresses:
            addresses.append(address)
    return addresses


def _reject(url: ValidatedURL, reason: str) -> NoReturn:
    """Registra el rechazo (solo el dominio, nunca la URL ni la IP) y lo notifica."""
    structlog.get_logger().warning("destino no permitido", host=url.host, reason=reason)
    raise DestinationNotAllowedError
