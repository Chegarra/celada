"""Tests de la validación de URLs de `url_guard` (especificación 6.1 y 6.11).

Se escribieron antes que el código. Aquí solo se comprueba el *formato* de la URL:
si una IP es pública o no (y el `403`) es de la etapa siguiente, así que `127.0.0.1`
o `localhost` pasan esta validación y los frena la comprobación de destino.
"""

import ipaddress

import pytest

from app.scanner.errors import InvalidURLError, ScannerError
from app.scanner.url_guard import MAX_URL_LENGTH, validate_url

REJECTED_SCHEMES = [
    "file:///etc/passwd",
    "ftp://ejemplo.com/",
    "gopher://ejemplo.com/",
    "javascript:alert(1)",
    "data:text/html,hola",
    "ws://ejemplo.com/",
    "ejemplo.com",
    "ejemplo.com/ruta",
    "//ejemplo.com/",
    "://ejemplo.com/",
    "",
    "   ",
]

REJECTED_PORTS = [
    "http://ejemplo.com:22/",
    "https://ejemplo.com:8080/",
    "http://ejemplo.com:8443/",
    "http://ejemplo.com:0/",
    "http://ejemplo.com:65536/",
    "http://ejemplo.com:80a/",
    "http://ejemplo.com:-80/",
    "http://ejemplo.com:\uff18\uff10/",
    "http://[::1]:22/",
]

REJECTED_CREDENTIALS = [
    "http://usuario@ejemplo.com/",
    "http://usuario:clave@ejemplo.com/",
    "http://:clave@ejemplo.com/",
    "https://ejemplo.com@127.0.0.1/",
    "http://ejemplo.com:80@127.0.0.1/",
    "http://@ejemplo.com/",
    "http://[::1]@ejemplo.com/",
]

REJECTED_CHARACTERS = [
    "http://ejemplo .com/",
    "http://ejemplo.com/a b",
    "http://ejemplo.com/\truta",
    "http://ejem\nplo.com/",
    "http://ejemplo.com/\rruta",
    "http://ejemplo.com\\@127.0.0.1/",
    "http:\\\\ejemplo.com/",
    "http://ejemplo.com/ruta\\otra",
    "http://ejemplo.com/\x00",
    "http://ejemplo.com/\x7f",
    "http://\u200bejemplo.com/",
    "http://ejemplo\u00a0.com/",
    "http://ejemplo\u00ad.com/",
    "http://ejemplo.com/\x85ruta",
]

REJECTED_HOSTS = [
    "http:///ruta",
    "http:ejemplo.com",
    "http:/ejemplo.com",
    "http://:80/",
    "http://",
    "http://.com/",
    "http://ejemplo..com/",
    "http://" + "a" * 64 + ".com/",
    "http://" + ".".join(["abcdefghi"] * 30) + "/",
    "http://-ejemplo.com/",
    "http://ejemplo-.com/",
    "http://ejem%70lo.com/",
    "http://ejemplo_.com/",
    "http://ejemplo!.com/",
    "http://ejemplo.com%2f@127.0.0.1/",
    "http://xn--.com/",
]

# Formatos de IP que los clientes HTTP interpretan por su cuenta (sección 6.1).
REJECTED_NUMERIC_HOSTS = [
    "http://2130706433/",
    "http://0177.0.0.1/",
    "http://0x7f.0.0.1/",
    "http://0x7f000001/",
    "http://127.1/",
    "http://127.0.1/",
    "http://0/",
    "http://0x0/",
    "http://0X7F.0.0.1/",
    "http://127.0.0.1./",
    "http://127.0.0.01/",
    "http://127.0.0.256/",
    "http://127.0.0.1.1/",
    "http://127\u30020\u30020\u30021/",
    "http://\uff11\uff12\uff17.\uff10.\uff10.\uff11/",
    "http://\uff11\uff10.\uff10.\uff10.\uff11/",
    "http://\uff12\uff11\uff13\uff10\uff17\uff10\uff16\uff14\uff13\uff13/",
    "http://0x/",
    "http://999999999999999999999/",
]

REJECTED_IPV6 = [
    "http://[::1/",
    "http://[::1]x/",
    "http://[hola]/",
    "http://[v1.fe80::a+en1]/",
    "http://[::g]/",
    "http://[fe80::1%25eth0]/",
    "http://[fe80::1%eth0]/",
    "http://[]/",
    "http://[127.0.0.1]/",
    "http://[1:2:3:4:5:6:7:8:9]/",
]

ALL_REJECTED = (
    REJECTED_SCHEMES
    + REJECTED_PORTS
    + REJECTED_CREDENTIALS
    + REJECTED_CHARACTERS
    + REJECTED_HOSTS
    + REJECTED_NUMERIC_HOSTS
    + REJECTED_IPV6
)


@pytest.mark.parametrize("raw", ALL_REJECTED)
def test_validate_url_with_an_invalid_url_raises_invalid_url_error(raw: str) -> None:
    with pytest.raises(InvalidURLError):
        validate_url(raw)


@pytest.mark.parametrize(
    "raw", [item for item in ALL_REJECTED if len(item.strip()) > 4]
)
def test_invalid_url_error_message_never_repeats_the_url(raw: str) -> None:
    with pytest.raises(InvalidURLError) as error:
        validate_url(raw)

    assert raw.strip() not in str(error.value)
    assert str(error.value).strip() != ""


def test_invalid_url_error_belongs_to_the_scanner_error_family() -> None:
    assert issubclass(InvalidURLError, ScannerError)


def test_url_of_exactly_the_maximum_length_is_accepted() -> None:
    prefix = "https://ejemplo.com/"
    raw = prefix + "a" * (MAX_URL_LENGTH - len(prefix))

    assert len(raw) == MAX_URL_LENGTH
    assert validate_url(raw).host == "ejemplo.com"


def test_url_longer_than_the_maximum_is_rejected() -> None:
    raw = "https://ejemplo.com/" + "a" * MAX_URL_LENGTH

    with pytest.raises(InvalidURLError):
        validate_url(raw)


def test_very_long_input_is_rejected_before_being_parsed() -> None:
    with pytest.raises(InvalidURLError):
        validate_url("http://" + "\x00" * 10_000_000)


@pytest.mark.parametrize(
    ("raw", "scheme", "port"),
    [
        ("http://ejemplo.com", "http", 80),
        ("https://ejemplo.com", "https", 443),
        ("http://ejemplo.com:80", "http", 80),
        ("https://ejemplo.com:443", "https", 443),
        ("http://ejemplo.com:443", "http", 443),
        ("https://ejemplo.com:80", "https", 80),
        ("HTTP://ejemplo.com", "http", 80),
        ("HtTpS://ejemplo.com", "https", 443),
        ("http://ejemplo.com:/", "http", 80),
    ],
)
def test_allowed_scheme_and_port_are_accepted_and_the_default_port_is_filled_in(
    raw: str, scheme: str, port: int
) -> None:
    result = validate_url(raw)

    assert (result.scheme, result.port) == (scheme, port)


@pytest.mark.parametrize(
    ("raw", "host"),
    [
        ("http://EJEMPLO.com", "ejemplo.com"),
        ("http://Ejemplo.COM/", "ejemplo.com"),
        ("http://ejemplo.com./", "ejemplo.com"),
        ("http://m\u00fcnchen.de/", "xn--mnchen-3ya.de"),
        ("http://M\u00dcNCHEN.de/", "xn--mnchen-3ya.de"),
        ("http://\uff25\uff2a\uff25\uff2d\uff30\uff2c\uff2f.com/", "ejemplo.com"),
        ("http://xn--mnchen-3ya.de/", "xn--mnchen-3ya.de"),
        ("http://sub.dominio.ejemplo.com/", "sub.dominio.ejemplo.com"),
        ("http://mi-web.ejemplo.com/", "mi-web.ejemplo.com"),
        ("http://web1.ejemplo.com/", "web1.ejemplo.com"),
        ("http://localhost/", "localhost"),
        ("http://" + "a" * 63 + ".com/", "a" * 63 + ".com"),
    ],
)
def test_domain_is_normalized_to_lowercase_ascii_idna(raw: str, host: str) -> None:
    result = validate_url(raw)

    assert result.host == host
    assert result.ip is None


@pytest.mark.parametrize(
    ("raw", "host"),
    [
        ("http://127.0.0.1/", "127.0.0.1"),
        ("http://169.254.169.254/", "169.254.169.254"),
        ("http://10.0.0.1:80/", "10.0.0.1"),
        ("http://8.8.8.8/", "8.8.8.8"),
        # Es una URL de entrada de la prueba, no un socket que escuche.
        ("http://0.0.0.0/", "0.0.0.0"),  # noqa: S104
    ],
)
def test_well_formed_ipv4_literal_is_accepted_and_exposed_as_an_ip(
    raw: str, host: str
) -> None:
    result = validate_url(raw)

    assert result.host == host
    assert result.ip == ipaddress.IPv4Address(host)


@pytest.mark.parametrize(
    ("raw", "host"),
    [
        ("http://[::1]/", "::1"),
        ("https://[::1]:443/", "::1"),
        ("http://[64:ff9b::a00:1]/", "64:ff9b::a00:1"),
        ("http://[2001:0DB8:0000:0000:0000:0000:0000:0001]/", "2001:db8::1"),
        ("http://[2002:7f00:1::]/", "2002:7f00:1::"),
    ],
)
def test_well_formed_ipv6_literal_is_accepted_compressed_and_exposed_as_an_ip(
    raw: str, host: str
) -> None:
    result = validate_url(raw)

    assert result.host == host
    assert result.ip == ipaddress.IPv6Address(host)


def test_ipv4_mapped_ipv6_literal_is_accepted_and_keeps_the_embedded_address() -> None:
    result = validate_url("http://[::ffff:127.0.0.1]/")

    assert result.ip == ipaddress.IPv6Address("::ffff:127.0.0.1")
    assert result.host == result.ip.compressed


def test_surrounding_whitespace_is_trimmed() -> None:
    assert validate_url("  https://ejemplo.com/ruta \n").host == "ejemplo.com"


def test_at_sign_outside_the_authority_is_not_taken_for_credentials() -> None:
    result = validate_url("http://ejemplo.com/ruta@algo?correo=a@b.com")

    assert result.host == "ejemplo.com"
    assert result.path == "/ruta@algo"
    assert result.query == "correo=a@b.com"


def test_path_defaults_to_slash_and_query_is_kept() -> None:
    bare = validate_url("https://ejemplo.com")
    full = validate_url("https://ejemplo.com/a/b?x=1&y=2")

    assert (bare.path, bare.query) == ("/", "")
    assert (full.path, full.query) == ("/a/b", "x=1&y=2")


def test_empty_path_with_query_is_normalized_to_slash() -> None:
    result = validate_url("https://ejemplo.com?x=1")

    assert (result.path, result.query) == ("/", "x=1")


def test_fragment_is_dropped() -> None:
    result = validate_url("https://ejemplo.com/ruta?x=1#secreto")

    assert result.url == "https://ejemplo.com/ruta?x=1"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://EJEMPLO.com", "https://ejemplo.com/"),
        ("http://ejemplo.com:80/a", "http://ejemplo.com/a"),
        ("https://ejemplo.com:443/a?b=c", "https://ejemplo.com/a?b=c"),
        ("http://ejemplo.com:443/", "http://ejemplo.com:443/"),
        ("https://ejemplo.com:80/", "https://ejemplo.com:80/"),
        ("http://[::1]/", "http://[::1]/"),
        ("https://[::1]:80/x", "https://[::1]:80/x"),
        ("http://127.0.0.1:443/", "http://127.0.0.1:443/"),
        ("http://m\u00fcnchen.de/", "http://xn--mnchen-3ya.de/"),
    ],
)
def test_normalized_url_omits_the_default_port_and_brackets_ipv6(
    raw: str, expected: str
) -> None:
    assert validate_url(raw).url == expected


def test_validated_url_is_immutable() -> None:
    result = validate_url("https://ejemplo.com/")

    with pytest.raises(AttributeError):
        result.host = "otro.com"  # type: ignore[misc]
