"""Tests de la IP del cliente detrás de un proxy (especificación 6.4)."""

from ipaddress import ip_network

import pytest

from app.api.client_ip import UNKNOWN, client_key

PROXY = ip_network("10.0.0.0/8")
TRUSTED = (PROXY, ip_network("2001:db8:ffff::/48"))


def test_without_trusted_proxies_the_connection_ip_is_the_client() -> None:
    assert client_key("203.0.113.7", None, ()) == "203.0.113.7"


def test_without_trusted_proxies_a_forged_header_is_ignored() -> None:
    assert client_key("203.0.113.7", "198.51.100.1", ()) == "203.0.113.7"


def test_a_header_from_an_untrusted_peer_is_ignored() -> None:
    assert client_key("203.0.113.7", "198.51.100.1", TRUSTED) == "203.0.113.7"


def test_behind_a_trusted_proxy_the_forwarded_address_is_the_client() -> None:
    assert client_key("10.0.0.2", "198.51.100.1", TRUSTED) == "198.51.100.1"


def test_a_chain_of_trusted_proxies_is_skipped_from_the_right() -> None:
    forwarded = "198.51.100.1, 10.0.0.9, 10.0.0.5"

    assert client_key("10.0.0.2", forwarded, TRUSTED) == "198.51.100.1"


def test_a_forged_left_part_does_not_replace_what_the_proxy_saw() -> None:
    forwarded = "1.2.3.4, 198.51.100.1, 10.0.0.5"

    assert client_key("10.0.0.2", forwarded, TRUSTED) == "198.51.100.1"


def test_several_forwarded_headers_are_read_as_one_list() -> None:
    assert client_key("10.0.0.2", "1.2.3.4,198.51.100.1", TRUSTED) == "198.51.100.1"


@pytest.mark.parametrize(
    "forwarded",
    [None, "", "   ", "no-es-una-ip", "198.51.100.1, basura", "10.0.0.5, 10.0.0.6"],
)
def test_without_a_usable_header_the_connection_ip_is_used(
    forwarded: str | None,
) -> None:
    assert client_key("10.0.0.2", forwarded, TRUSTED) == "10.0.0.2"


def test_an_ipv6_client_is_identified_by_its_64_prefix() -> None:
    first = client_key("2001:db8:1:2:aaaa::1", None, ())
    second = client_key("2001:db8:1:2:bbbb::9", None, ())
    other = client_key("2001:db8:1:3::1", None, ())

    assert first == second == "2001:db8:1:2::/64"
    assert other != first


def test_an_ipv4_mapped_address_counts_as_the_ipv4_one() -> None:
    assert client_key("::ffff:203.0.113.7", None, ()) == "203.0.113.7"


def test_an_ipv4_mapped_proxy_is_still_a_proxy() -> None:
    assert client_key("::ffff:10.0.0.2", "198.51.100.1", TRUSTED) == "198.51.100.1"


def test_an_ipv6_proxy_can_be_trusted() -> None:
    assert client_key("2001:db8:ffff::1", "198.51.100.1", TRUSTED) == "198.51.100.1"


@pytest.mark.parametrize("peer", [None, "", "no-es-una-ip"])
def test_without_a_usable_connection_ip_there_is_a_fixed_key(peer: str | None) -> None:
    assert client_key(peer, "198.51.100.1", TRUSTED) == UNKNOWN
