"""Tests de la resolución DNS y la validación de IPs de `url_guard` (spec. 6.2).

Se escribieron antes que el código y no usan red: el DNS se simula con resolutores
falsos. Los datos esperados están escritos a mano, no calculados con las mismas redes
que usa el código, para que un error en la lista no pase desapercibido.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Sequence

import pytest
from structlog.testing import capture_logs

from app.scanner import url_guard
from app.scanner.errors import (
    DestinationNotAllowedError,
    DNSResolutionError,
    FetchTimeoutError,
    ScannerError,
)
from app.scanner.url_guard import (
    Resolver,
    ValidatedURL,
    is_public_ip,
    resolve_public_ips,
    system_resolver,
    validate_url,
)

# Direcciones que no son públicas, agrupadas por la red de la lista que las cubre.
# De cada red: la primera, una intermedia y la última.
BLOCKED_IPV4 = [
    # 0.0.0.0/8 (el ruff S104 se silencia: son IPs de prueba, no un socket que escuche)
    "0.0.0.0", "0.1.2.3", "0.255.255.255",  # noqa: S104
    "10.0.0.0", "10.0.0.1", "10.255.255.255",  # 10.0.0.0/8
    "100.64.0.0", "100.100.100.100", "100.127.255.255",  # CGNAT
    "127.0.0.0", "127.0.0.1", "127.255.255.255",  # loopback
    "169.254.0.0", "169.254.169.254", "169.254.255.255",  # link-local y metadatos
    "172.16.0.0", "172.20.1.1", "172.31.255.255",  # 172.16.0.0/12
    "192.0.0.0", "192.0.0.1", "192.0.0.255",  # 192.0.0.0/24
    "192.0.2.0", "192.0.2.1", "192.0.2.255",  # documentación
    "192.88.99.0", "192.88.99.1", "192.88.99.255",  # relé 6to4 anycast
    "192.168.0.0", "192.168.1.1", "192.168.255.255",  # 192.168.0.0/16
    "198.18.0.0", "198.18.5.5", "198.19.255.255",  # pruebas de rendimiento
    "198.51.100.0", "198.51.100.7", "198.51.100.255",  # documentación
    "203.0.113.0", "203.0.113.7", "203.0.113.255",  # documentación
    "224.0.0.0", "224.0.0.1", "239.255.255.255",  # multicast
    "240.0.0.0", "250.1.2.3", "255.255.255.255",  # reservadas y difusión
]  # fmt: skip

BLOCKED_IPV6 = [
    "::", "::1", "::2", "::7f00:1", "::808:808", "::ffff:ffff",  # ::/96
    "0:0:0:0:ffff:0:0:0", "0:0:0:0:ffff:0:808:808", "0:0:0:0:ffff:0:ffff:ffff",  # SIIT
    # NAT64 de uso local
    "64:ff9b:1::", "64:ff9b:1::a00:1", "64:ff9b:1:ffff:ffff:ffff:ffff:ffff",
    "100::", "100::1", "100::ffff:ffff:ffff:ffff",  # descarte
    "2001::", "2001::1", "2001:0:ffff:ffff:ffff:ffff:ffff:ffff",  # Teredo
    "2001:db8::", "2001:db8::1", "2001:db8:ffff:ffff:ffff:ffff:ffff:ffff",  # doc.
    "2002::", "2002::1", "2002:ffff:ffff:ffff:ffff:ffff:ffff:ffff",  # 6to4
    "3fff::", "3fff::1", "3fff:fff:ffff:ffff:ffff:ffff:ffff:ffff",  # documentación
    "fc00::", "fd12:3456::1", "fdff:ffff:ffff:ffff:ffff:ffff:ffff:ffff",  # ULA
    "fe80::", "fe80::1", "febf:ffff:ffff:ffff:ffff:ffff:ffff:ffff",  # link-local
    "fec0::", "fec0::1", "feff:ffff:ffff:ffff:ffff:ffff:ffff:ffff",  # site-local
    "ff00::", "ff02::1", "ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff",  # multicast
]  # fmt: skip

# IPv6 que llevan una IPv4 dentro: se rechazan si la IPv4 no es pública.
BLOCKED_EMBEDDED = [
    "::ffff:127.0.0.1",  # mapeada
    "::ffff:10.0.0.1",
    "::ffff:169.254.169.254",
    "::ffff:192.168.1.1",
    "::ffff:0.0.0.0",
    "64:ff9b::7f00:1",  # NAT64 (64:ff9b::/96)
    "64:ff9b::a00:1",
    "64:ff9b::a9fe:a9fe",
    "64:ff9b::c0a8:101",
    "2002:a00:1::",  # 6to4 con 10.0.0.1
    "2002:7f00:1::",  # 6to4 con 127.0.0.1
    "2001:0:4136:e378:8000:63bf:f5ff:fffe",  # Teredo con cliente 10.0.0.1
]

# Se rechazan siempre, aunque lleven una IPv4 pública (decisión del plan de F2-03).
BLOCKED_EVEN_WITH_PUBLIC_IPV4 = [
    "2002:808:808::",  # 6to4 con 8.8.8.8
    "2001:0:4136:e378:8000:63bf:f7f7:f7f7",  # Teredo con cliente 8.8.8.8
]

# No están en la lista de redes bloqueadas: las rechaza `is_global`, que actúa como red
# de seguridad por si alguna red reservada se hubiera quedado fuera de la lista.
BLOCKED_ONLY_BY_IS_GLOBAL = [
    "2001:2::1",  # pruebas de rendimiento (2001:2::/48)
    "2001:10::1",  # ORCHID obsoleto (2001:10::/28)
]

PUBLIC = [
    "1.1.1.1", "8.8.8.8", "93.184.216.34",
    "9.255.255.255", "11.0.0.0",  # a los lados de 10.0.0.0/8
    "126.255.255.255", "128.0.0.1",  # a los lados de 127.0.0.0/8
    "100.63.255.255", "100.128.0.0",  # a los lados del CGNAT
    "169.253.255.255", "169.255.0.0",  # a los lados de 169.254.0.0/16
    "172.15.255.255", "172.32.0.0",  # a los lados de 172.16.0.0/12
    "192.0.1.1", "192.167.255.255", "192.169.0.0",
    "198.17.255.255", "198.20.0.0",  # a los lados de 198.18.0.0/15
    "223.255.255.255",
    "2606:4700::1111", "2a00:1450:4001:81b::200e", "2001:4860:4860::8888",
    "::ffff:8.8.8.8",  # mapeada con IPv4 pública
    "64:ff9b::808:808",  # NAT64 con IPv4 pública
]  # fmt: skip


def ip(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    return ipaddress.ip_address(text)


def url(host: str, *, scheme: str = "https") -> ValidatedURL:
    return validate_url(f"{scheme}://{host}/")


def literal(address: str) -> ValidatedURL:
    host = f"[{address}]" if ":" in address else address
    return validate_url(f"https://{host}/")


def answering(*addresses: str) -> Resolver:
    """Resolutor falso que siempre responde con estas direcciones."""

    async def resolve(host: str, port: int) -> Sequence[str]:
        return addresses

    return resolve


async def must_not_be_called(host: str, port: int) -> Sequence[str]:
    raise AssertionError("No debería consultarse el DNS.")


@pytest.mark.parametrize("address", BLOCKED_IPV4 + BLOCKED_IPV6)
def test_is_public_ip_rejects_every_address_in_a_blocked_network(address: str) -> None:
    assert not is_public_ip(ip(address))


@pytest.mark.parametrize("address", BLOCKED_EMBEDDED)
def test_is_public_ip_rejects_ipv6_addresses_that_embed_a_non_public_ipv4(
    address: str,
) -> None:
    assert not is_public_ip(ip(address))


@pytest.mark.parametrize("address", BLOCKED_EVEN_WITH_PUBLIC_IPV4)
def test_is_public_ip_rejects_6to4_and_teredo_even_with_a_public_ipv4(
    address: str,
) -> None:
    assert not is_public_ip(ip(address))


@pytest.mark.parametrize("address", BLOCKED_ONLY_BY_IS_GLOBAL)
def test_is_public_ip_also_rejects_what_the_standard_library_marks_as_not_global(
    address: str,
) -> None:
    assert not is_public_ip(ip(address))


@pytest.mark.parametrize("address", PUBLIC)
def test_is_public_ip_accepts_public_addresses_and_the_edges_of_blocked_networks(
    address: str,
) -> None:
    assert is_public_ip(ip(address))


@pytest.mark.parametrize("address", BLOCKED_IPV4 + BLOCKED_IPV6 + BLOCKED_EMBEDDED)
@pytest.mark.asyncio
async def test_literal_ip_that_is_not_public_is_rejected_without_asking_the_dns(
    address: str,
) -> None:
    with pytest.raises(DestinationNotAllowedError):
        await resolve_public_ips(literal(address), must_not_be_called)


@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700::1111", "::ffff:8.8.8.8"])
@pytest.mark.asyncio
async def test_public_literal_ip_is_returned_without_asking_the_dns(
    address: str,
) -> None:
    result = await resolve_public_ips(literal(address), must_not_be_called)

    assert result == [ip(address)]


@pytest.mark.parametrize(
    "raw",
    [
        "http://127.0.0.1/",
        "http://169.254.169.254/",
        "http://[::1]/",
        "http://10.0.0.1/",
        "http://[::ffff:127.0.0.1]/",
        "http://[64:ff9b::a00:1]/",
        "http://[2002:a00:1::]/",
        "http://[2001:0:4136:e378:8000:63bf:f5ff:fffe]/",
        "http://0.0.0.0/",
    ],
)
@pytest.mark.asyncio
async def test_urls_from_the_security_checklist_are_forbidden_destinations(
    raw: str,
) -> None:
    with pytest.raises(DestinationNotAllowedError):
        await resolve_public_ips(validate_url(raw), must_not_be_called)


@pytest.mark.asyncio
async def test_domain_resolving_only_to_public_addresses_is_accepted() -> None:
    resolver = answering("93.184.216.34", "2606:2800:21f:cb07:6820:80da:af6b:8b2c")

    result = await resolve_public_ips(url("ejemplo.com"), resolver)

    assert result == [
        ip("93.184.216.34"),
        ip("2606:2800:21f:cb07:6820:80da:af6b:8b2c"),
    ]


@pytest.mark.parametrize(
    "answers",
    [
        ("10.0.0.1",),
        ("127.0.0.1", "::1"),
        ("169.254.169.254",),
        ("8.8.8.8", "10.0.0.1"),
        ("10.0.0.1", "8.8.8.8"),
        ("8.8.8.8", "1.1.1.1", "192.168.0.10"),
        ("2606:4700::1111", "fe80::1"),
        ("fe80::1", "2606:4700::1111"),
        ("8.8.8.8", "2606:4700::1111", "169.254.169.254"),
        ("8.8.8.8", "::ffff:127.0.0.1"),
        ("8.8.8.8", "64:ff9b::a00:1"),
        ("8.8.8.8", "224.0.0.1"),
    ],
)
@pytest.mark.asyncio
async def test_domain_resolving_to_any_non_public_address_is_rejected(
    answers: tuple[str, ...],
) -> None:
    with pytest.raises(DestinationNotAllowedError):
        await resolve_public_ips(url("ejemplo.com"), answering(*answers))


@pytest.mark.asyncio
async def test_localhost_is_rejected_because_it_resolves_to_loopback() -> None:
    with pytest.raises(DestinationNotAllowedError):
        await resolve_public_ips(url("localhost"), answering("127.0.0.1", "::1"))


@pytest.mark.parametrize(
    "answer",
    [
        "no-es-una-ip",
        "",
        "8.8.8",
        "999.1.1.1",
        "0x7f.0.0.1",
        "2130706433",
        "fe80::1%eth0",
        "2606:4700::1111%eth0",
    ],
)
@pytest.mark.asyncio
async def test_address_that_cannot_be_parsed_is_rejected_instead_of_trusted(
    answer: str,
) -> None:
    with pytest.raises(DestinationNotAllowedError):
        await resolve_public_ips(url("ejemplo.com"), answering("8.8.8.8", answer))


@pytest.mark.asyncio
async def test_resolver_error_is_reported_as_a_dns_failure() -> None:
    async def failing(host: str, port: int) -> Sequence[str]:
        raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")

    with pytest.raises(DNSResolutionError):
        await resolve_public_ips(url("no-existe.example"), failing)


@pytest.mark.asyncio
async def test_empty_resolver_answer_is_reported_as_a_dns_failure() -> None:
    with pytest.raises(DNSResolutionError):
        await resolve_public_ips(url("ejemplo.com"), answering())


@pytest.mark.asyncio
async def test_resolver_that_never_answers_times_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def never_answers(host: str, port: int) -> Sequence[str]:
        await asyncio.sleep(3600)
        return []

    monkeypatch.setattr(url_guard, "DNS_TIMEOUT_SECONDS", 0.01)

    with pytest.raises(FetchTimeoutError):
        await resolve_public_ips(url("ejemplo.com"), never_answers)


def test_dns_timeout_matches_the_connection_timeout_of_the_specification() -> None:
    assert url_guard.DNS_TIMEOUT_SECONDS == 5.0


@pytest.mark.asyncio
async def test_duplicate_addresses_are_returned_once_and_in_dns_order() -> None:
    resolver = answering("2606:4700::1111", "8.8.8.8", "2606:4700::1111", "8.8.8.8")

    result = await resolve_public_ips(url("ejemplo.com"), resolver)

    assert result == [ip("2606:4700::1111"), ip("8.8.8.8")]


@pytest.mark.parametrize(
    ("raw", "port"), [("http://ejemplo.com/", 80), ("https://ejemplo.com/", 443)]
)
@pytest.mark.asyncio
async def test_resolver_is_asked_once_for_the_normalized_host_and_effective_port(
    raw: str, port: int
) -> None:
    calls: list[tuple[str, int]] = []

    async def recording(host: str, port: int) -> Sequence[str]:
        calls.append((host, port))
        return ["8.8.8.8"]

    await resolve_public_ips(validate_url(raw), recording)

    assert calls == [("ejemplo.com", port)]


@pytest.mark.asyncio
async def test_resolver_receives_the_idna_host_of_an_international_domain() -> None:
    calls: list[str] = []

    async def recording(host: str, port: int) -> Sequence[str]:
        calls.append(host)
        return ["8.8.8.8"]

    await resolve_public_ips(validate_url("https://münchen.de/"), recording)

    assert calls == ["xn--mnchen-3ya.de"]


@pytest.mark.asyncio
async def test_system_resolver_asks_the_event_loop_for_stream_addresses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[object, ...]] = []

    async def fake_getaddrinfo(
        host: str, port: int, **options: object
    ) -> list[tuple[object, ...]]:
        calls.append((host, port, options))
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (
                socket.AF_INET6,
                socket.SOCK_STREAM,
                6,
                "",
                ("2606:2800:21f:cb07:6820:80da:af6b:8b2c", 443, 0, 0),
            ),
        ]

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("No se debe usar socket.getaddrinfo, que bloquea.")

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)

    result = await system_resolver("ejemplo.com", 443)

    assert result == ["93.184.216.34", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"]
    assert calls == [("ejemplo.com", 443, {"type": socket.SOCK_STREAM})]


def test_errors_use_fixed_messages_and_belong_to_the_scanner_family() -> None:
    assert str(DestinationNotAllowedError()) == "Destino no permitido."
    assert str(DNSResolutionError()) == "No se pudo resolver el dominio."
    assert str(FetchTimeoutError()) == "Tiempo agotado."
    for error in (DestinationNotAllowedError, DNSResolutionError, FetchTimeoutError):
        assert issubclass(error, ScannerError)


@pytest.mark.asyncio
async def test_rejection_error_never_reveals_the_address_or_the_domain() -> None:
    with pytest.raises(DestinationNotAllowedError) as error:
        await resolve_public_ips(url("interno.example"), answering("10.1.2.3"))

    assert "10.1.2.3" not in str(error.value)
    assert "interno.example" not in str(error.value)


@pytest.mark.asyncio
async def test_rejection_is_logged_as_a_warning_with_only_the_domain() -> None:
    with capture_logs() as logs, pytest.raises(ScannerError):
        await resolve_public_ips(
            validate_url("https://interno.example/ruta?token=secreto"),
            answering("10.1.2.3"),
        )

    assert [entry["log_level"] for entry in logs] == ["warning"]
    entry = logs[0]
    assert entry["host"] == "interno.example"
    rendered = repr(entry)
    assert "secreto" not in rendered
    assert "10.1.2.3" not in rendered
    assert "https://" not in rendered


@pytest.mark.asyncio
async def test_unparseable_answer_is_logged_without_the_answer() -> None:
    with capture_logs() as logs, pytest.raises(ScannerError):
        await resolve_public_ips(url("ejemplo.com"), answering("texto-raro"))

    assert [entry["log_level"] for entry in logs] == ["warning"]
    assert "texto-raro" not in repr(logs[0])


@pytest.mark.asyncio
async def test_accepted_destination_logs_nothing() -> None:
    with capture_logs() as logs:
        await resolve_public_ips(url("ejemplo.com"), answering("8.8.8.8"))

    assert logs == []
