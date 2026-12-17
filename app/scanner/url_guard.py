"""Validación de la URL antes de cualquier resolución DNS (especificación 6.1).

Esta es la primera mitad de la protección contra SSRF: comprueba que la URL tiene
un formato admisible y la normaliza. Decidir si el destino es público, resolver el
DNS y validar las IPs es cosa de la etapa siguiente, así que `http://127.0.0.1` o
`http://localhost` pasan por aquí sin problema.

El módulo es puro: no hace ninguna petición ni consulta el DNS.
"""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import SplitResult, urlsplit

from app.scanner.errors import InvalidURLError

MAX_URL_LENGTH = 2048
MAX_HOST_LENGTH = 253

_DEFAULT_PORTS = {"http": 80, "https": 443}
_ALLOWED_PORTS = frozenset({80, 443})

# Etiqueta de un nombre de dominio ya normalizado: letras, cifras y guiones, sin
# empezar ni acabar en guion.
_DOMAIN_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
# Una etiqueta que es un número en decimal, octal (también son cifras) o hexadecimal.
_NUMERIC_LABEL = re.compile(r"[0-9]+|0x[0-9a-f]*")

type IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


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
