"""Propiedades de `url_guard` con miles de entradas generadas (especificación 6.11).

Tres garantías, pase lo que pase con la entrada:

1. Ninguna IP no pública se acepta, se escriba como se escriba.
2. Ningún esquema, puerto o credencial no permitidos se aceptan.
3. La validación nunca lanza una excepción que no sea suya.

Las redes prohibidas se escriben aquí a partir de la especificación, sin importar la
lista del código: así un error en esa lista no se copia en el test. No hay red: el
DNS es un resolutor falso.
"""

import asyncio
import ipaddress
from collections.abc import Sequence
from random import Random

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from app.scanner.errors import (
    DestinationNotAllowedError,
    InvalidURLError,
    ScannerError,
)
from app.scanner.url_guard import (
    IPAddress,
    ValidatedURL,
    is_public_ip,
    resolve_public_ips,
    validate_url,
)

SAFE = "abcdefghijklmnopqrstuvwxyz0123456789"

# Sin plazo por ejemplo: en una máquina cargada daría fallos falsos.
THOROUGH = settings(max_examples=1000, deadline=None)

FORBIDDEN_IPV4 = (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
    "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24",
    "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24",
    "224.0.0.0/4", "240.0.0.0/4",
)  # fmt: skip
FORBIDDEN_IPV6 = (
    "::/96", "::ffff:0:0:0/96", "64:ff9b:1::/48", "100::/64", "2001::/32",
    "2001:db8::/32", "2002::/16", "3fff::/20", "fc00::/7", "fe80::/10", "fec0::/10",
    "ff00::/8",
)  # fmt: skip


def inside(networks: Sequence[str]) -> st.SearchStrategy[IPAddress]:
    return st.one_of(
        *(st.ip_addresses(network=ipaddress.ip_network(n)) for n in networks)
    )


private_ipv4 = st.one_of(
    inside(FORBIDDEN_IPV4),
    st.ip_addresses(v=4).filter(lambda ip: not ip.is_global),
).map(lambda ip: ipaddress.IPv4Address(int(ip)))


def mapped(ip: ipaddress.IPv4Address) -> ipaddress.IPv6Address:
    return ipaddress.IPv6Address(f"::ffff:{ip}")


def nat64(ip: ipaddress.IPv4Address) -> ipaddress.IPv6Address:
    prefix = int(ipaddress.IPv6Address("64:ff9b::"))
    return ipaddress.IPv6Address(prefix | int(ip))


def six_to_four(ip: ipaddress.IPv4Address) -> ipaddress.IPv6Address:
    return ipaddress.IPv6Address((0x2002 << 112) | (int(ip) << 80) | 1)


def teredo(ip: ipaddress.IPv4Address) -> ipaddress.IPv6Address:
    # La IPv4 del cliente va en los últimos 32 bits, con los bits invertidos.
    return ipaddress.IPv6Address((0x20010000 << 96) | (int(ip) ^ 0xFFFFFFFF))


forbidden_ips: st.SearchStrategy[IPAddress] = st.one_of(
    private_ipv4,
    inside(FORBIDDEN_IPV6),
    st.ip_addresses(v=6).filter(lambda ip: not ip.is_global),
    private_ipv4.map(mapped),
    private_ipv4.map(nat64),
    private_ipv4.map(six_to_four),
    private_ipv4.map(teredo),
)
public_ips = st.sampled_from(
    [ipaddress.ip_address(x) for x in ("8.8.8.8", "1.1.1.1", "2606:4700::1111")]
)


def written_in_a_url(ip: IPAddress) -> st.SearchStrategy[str]:
    """Las formas de escribir una IP como host de una URL."""
    if isinstance(ip, ipaddress.IPv6Address):
        forms = [ip.compressed, ip.exploded, ip.compressed.upper()]
        return st.sampled_from([f"[{form}]" for form in forms])
    n = int(ip)
    a, b, c, d = ip.packed
    return st.sampled_from(
        [
            str(ip),
            f"{ip}.",
            str(n),  # decimal
            f"0x{n:x}",  # hexadecimal
            f"0{n:o}",  # octal
            f"0{a:o}.0{b:o}.0{c:o}.0{d:o}",
            f"0x{a:x}.0x{b:x}.0x{c:x}.0x{d:x}",
            f"{a}.{b}.{c * 256 + d}",  # abreviadas
            f"{a}.{b * 65536 + c * 256 + d}",
            str(ip).replace(".", "%2e"),
            str(ip).replace(".", "\u3002"),
        ]
    )


def check_destination(url: ValidatedURL, answers: Sequence[str] = ()) -> None:
    async def resolver(host: str, port: int) -> Sequence[str]:
        return answers

    asyncio.run(resolve_public_ips(url, resolver))


# --- 1. Ninguna IP no pública -------------------------------------------------


@THOROUGH
@given(forbidden_ips)
def test_forbidden_ip_is_never_public(ip: IPAddress) -> None:
    assert not is_public_ip(ip)


@THOROUGH
@given(st.ip_addresses())
def test_address_accepted_as_public_is_always_global_and_unicast(
    ip: IPAddress,
) -> None:
    if is_public_ip(ip):
        assert ip.is_global
        assert not ip.is_multicast


@THOROUGH
@given(st.data(), forbidden_ips)
def test_url_with_a_forbidden_ip_never_passes_in_any_format(
    data: st.DataObject, ip: IPAddress
) -> None:
    host = data.draw(written_in_a_url(ip))

    # Formato (422) o destino (403). Un fallo de DNS significaría que la IP se ha
    # tomado por un dominio y el resolutor de verdad podría haberla aceptado.
    with pytest.raises((InvalidURLError, DestinationNotAllowedError)):
        check_destination(validate_url(f"http://{host}/"))


@THOROUGH
@given(st.lists(public_ips, max_size=3), forbidden_ips, st.randoms())
def test_domain_with_any_forbidden_answer_is_rejected(
    good: list[IPAddress], bad: IPAddress, random: Random
) -> None:
    answers = [str(ip) for ip in [*good, bad]]
    random.shuffle(answers)

    with pytest.raises(DestinationNotAllowedError):
        check_destination(validate_url("http://ejemplo.com/"), answers)


@THOROUGH
@given(st.data(), st.ip_addresses(v=4))
def test_ipv4_in_an_unusual_format_is_rejected_even_if_public(
    data: st.DataObject, ip: IPAddress
) -> None:
    host = data.draw(written_in_a_url(ip).filter(lambda form: form != str(ip)))

    with pytest.raises(InvalidURLError):
        validate_url(f"http://{host}/")


@THOROUGH
@given(st.ip_addresses(v=6), st.text(SAFE, min_size=1, max_size=8))
def test_ipv6_with_a_zone_is_rejected(ip: IPAddress, zone: str) -> None:
    address = str(ip).partition("%")[0]

    with pytest.raises(InvalidURLError):
        validate_url(f"http://[{address}%25{zone}]/")


# --- 2. Ni esquemas, puertos o credenciales prohibidos ------------------------

hosts = st.sampled_from(["ejemplo.com", "8.8.8.8", "[2606:4700::1111]"])
schemes = st.sampled_from(
    ["ftp", "file", "gopher", "ws", "wss", "data", "javascript", "dict", "ldap"]
) | st.from_regex(r"[A-Za-z][A-Za-z0-9+.-]{0,12}", fullmatch=True)


@THOROUGH
@given(schemes, hosts)
def test_other_schemes_are_never_accepted(scheme: str, host: str) -> None:
    assume(scheme.lower() not in {"http", "https"})

    with pytest.raises(InvalidURLError):
        validate_url(f"{scheme}://{host}/")


@THOROUGH
@given(st.sampled_from(["http", "https"]), hosts, st.integers(-5, 100_000))
def test_other_ports_are_never_accepted(scheme: str, host: str, port: int) -> None:
    assume(port not in {80, 443})

    with pytest.raises(InvalidURLError):
        validate_url(f"{scheme}://{host}:{port}/")


@THOROUGH
@given(
    st.sampled_from(["http", "https"]),
    st.text(SAFE, max_size=8),
    st.none() | st.text(SAFE + "@:", max_size=8),
    hosts,
)
def test_credentials_are_never_accepted(
    scheme: str, user: str, password: str | None, host: str
) -> None:
    credentials = user if password is None else f"{user}:{password}"

    with pytest.raises(InvalidURLError):
        validate_url(f"{scheme}://{credentials}@{host}/")


@THOROUGH
@given(
    st.characters().filter(lambda c: c.isspace() or not c.isprintable() or c == "\\"),
    st.integers(1, 24),
)
def test_hidden_characters_are_never_accepted(char: str, position: int) -> None:
    url = "http://ejemplo.com/a/b/c?d=e"
    raw = url[:position] + char + url[position:]

    with pytest.raises(InvalidURLError):
        validate_url(raw)


# --- 3. Nunca una excepción no controlada -------------------------------------

# Texto al azar casi nunca pasa del esquema; juntando trozos se llega al fondo.
url_pieces = st.lists(
    st.sampled_from(
        ["http", "https", "HTTP", "://", ":", "/", "//", "?", "#", "@", "[", "]",
         "%", "%25", "::", ".", "..", "-", "\\", " ", "\t", "\n", "\x00", "\u3002",
         "\uff11", "ß", "é", "\u200b", "\ud800", "xn--", "0x", "0", "1", "127", "255",
         "80", "443", "65536", "a", "ejemplo", "com", "v1", "a" * 64]
    )
    | st.text(max_size=3),
    max_size=14,
).map("".join)  # fmt: skip
# URLs casi siempre correctas, para llegar a lo que hay después de las reglas.
well_formed_urls = st.builds(
    "{}://{}{}{}".format,
    st.sampled_from(["http", "https", "HTTPS"]),
    st.from_regex(r"([a-zA-Z0-9-]{1,12}\.){0,3}[a-z]{2,6}\.?", fullmatch=True)
    | hosts
    | st.ip_addresses(v=4).map(str)
    | st.ip_addresses(v=6).map("[{}]".format),
    st.sampled_from(["", ":80", ":443", ":0443", ":"]),
    st.text(SAFE + "/?#=&%.-_~:@![]áñ€", max_size=20).map("/{}".format),
)
arbitrary_urls = st.one_of(
    well_formed_urls,
    st.text(),
    url_pieces,
    st.tuples(st.sampled_from(["http://", "https://"]), url_pieces).map("".join),
    st.integers(2000, 3000).map(lambda n: "http://ejemplo.com/" + "a" * n),
)


@THOROUGH
@given(arbitrary_urls)
def test_validation_only_returns_or_raises_its_own_error(raw: str) -> None:
    try:
        url = validate_url(raw)
    except InvalidURLError:
        return

    assert url.scheme in {"http", "https"}
    assert url.port in {80, 443}
    assert url.path.startswith("/")
    # Lo aceptado, escrito de nuevo, vuelve a ser exactamente lo mismo.
    assert validate_url(url.url) == url


@THOROUGH
@given(st.lists(st.text() | st.ip_addresses().map(str), max_size=4))
def test_any_dns_answer_only_returns_or_raises_a_scanner_error(
    answers: list[str],
) -> None:
    try:
        check_destination(validate_url("http://ejemplo.com/"), answers)
    except ScannerError:
        return

    assert answers
    assert all(is_public_ip(ipaddress.ip_address(answer)) for answer in answers)
