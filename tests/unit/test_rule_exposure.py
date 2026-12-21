"""Tests de la regla de exposición de información (especificación 5.1)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.exposure import ExposureRule


def evaluate(*headers: tuple[str, str]) -> RuleResult:
    return ExposureRule().evaluate(RuleContext(headers, True, HttpCheck.REDIRECTS))


@pytest.mark.parametrize(
    "server",
    ["nginx", "cloudflare", "AmazonS3", "ECS (dcb/7F83)", "Apache (Ubuntu)", ""],
)
def test_server_without_version_does_not_subtract(server: str) -> None:
    result = evaluate(("Server", server))

    assert (result.check, result.status, result.points) == (
        "information-exposure",
        Status.CORRECT,
        0,
    )


@pytest.mark.parametrize(
    "server",
    ["nginx/1.25.3", "Apache/2.4.58 (Ubuntu)", "Microsoft-IIS/10.0", "Jetty(9.4)",
     "openresty/1", "lighttpd/v2"],
)  # fmt: skip
def test_server_with_version_subtracts(server: str) -> None:
    result = evaluate(("Server", server))

    assert (result.status, result.points) == (Status.RISK, 5)
    assert result.value == f"Server: {server}"


@pytest.mark.parametrize(
    "name", ["X-Powered-By", "X-AspNet-Version", "x-aspnetmvc-version"]
)
def test_technology_headers_subtract_even_without_version(name: str) -> None:
    assert evaluate((name, "PHP")).points == 5


def test_points_count_each_header_once_up_to_10() -> None:
    assert evaluate(("X-Powered-By", "a"), ("x-powered-by", "b")).points == 5
    assert (
        evaluate(
            ("Server", "nginx/1.2"),
            ("X-Powered-By", "a"),
            ("X-AspNet-Version", "4"),
        ).points
        == 10
    )


def test_value_and_recommendation_list_what_was_sent() -> None:
    result = evaluate(("Server", "nginx"), ("X-Powered-By", "PHP/8.3"))

    assert result.value == "Server: nginx\nX-Powered-By: PHP/8.3"
    assert "X-Powered-By" in result.recommendation
    assert "Server" not in result.recommendation


def test_without_these_headers_there_is_no_value() -> None:
    result = evaluate()

    assert (result.status, result.value) == (Status.CORRECT, None)


@given(st.text(), st.text())
def test_any_header_values_give_a_result(server: str, powered: str) -> None:
    result = evaluate(("Server", server), ("X-Powered-By", powered))

    assert result.points in {0, 5, 10}


def test_empty_technology_header_exposes_nothing() -> None:
    result = evaluate(("X-Powered-By", "  "))

    assert (result.points, result.value) == (0, None)
