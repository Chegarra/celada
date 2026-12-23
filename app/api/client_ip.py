"""IP del cliente para el límite de uso (especificación 6.4).

Por defecto es la de la conexión TCP. `X-Forwarded-For` solo se lee cuando la
conexión viene de un proxy de confianza configurado: si no, cualquiera podría
falsearla y saltarse el límite.
"""

from collections.abc import Sequence
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address

type Network = IPv4Network | IPv6Network
type Address = IPv4Address | IPv6Address

UNKNOWN = "desconocida"
_IPV6_PREFIX = 64


def _parse(text: str | None) -> Address | None:
    """Interpreta una IP; una IPv6 con una IPv4 dentro cuenta como esa IPv4."""
    try:
        address = ip_address((text or "").strip())
    except ValueError:
        return None
    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        return address.ipv4_mapped
    return address


def _key(address: Address) -> str:
    """Una IPv6 se identifica por su prefijo /64, que es lo que se asigna a una red."""
    if isinstance(address, IPv4Address):
        return str(address)
    return str(IPv6Network((address, _IPV6_PREFIX), strict=False))


def _trusted(address: Address, proxies: Sequence[Network]) -> bool:
    return any(address in network for network in proxies)


def client_key(
    peer: str | None, forwarded_for: str | None, proxies: Sequence[Network]
) -> str:
    """Identifica al cliente que hace una petición.

    Args:
        peer: IP de la conexión TCP.
        forwarded_for: Valor de `X-Forwarded-For` (varias cabeceras, unidas por comas).
        proxies: Proxies de los que se acepta esa cabecera.

    Returns:
        La clave del cliente para el límite: su IP, o el prefijo /64 si es IPv6.
        Si no hay una IP de conexión utilizable, una clave fija.
    """
    connection = _parse(peer)
    if connection is None:
        return UNKNOWN
    if not _trusted(connection, proxies) or not forwarded_for:
        return _key(connection)
    # Cada proxy añade por la derecha la IP de quien le habló: se recorre de
    # derecha a izquierda hasta el primero que no es de confianza. Lo que haya a
    # su izquierda lo puede haber escrito el cliente.
    for item in reversed(forwarded_for.split(",")):
        address = _parse(item)
        if address is None:
            return _key(connection)
        if not _trusted(address, proxies):
            return _key(address)
    return _key(connection)
