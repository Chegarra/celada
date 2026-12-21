"""Tests de la regla de protección contra clickjacking (especificación 5.1)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.clickjacking import ClickjackingRule

XFO = "x-frame-options"
CSP = "content-security-policy"


def evaluate(*headers: tuple[str, str]) -> RuleResult:
    return ClickjackingRule().evaluate(RuleContext(headers, True, HttpCheck.REDIRECTS))


@pytest.mark.parametrize(
    "value",
    ["DENY", "sameorigin", " SameOrigin ", "DENY, DENY", "ALLOW-FROM x, SAMEORIGIN"],
)
def test_x_frame_options_that_blocks_framing_is_correct(value: str) -> None:
    result = evaluate((XFO, value))

    assert (result.check, result.status, result.points) == (
        "clickjacking",
        Status.CORRECT,
        0,
    )
    assert result.value == value


@pytest.mark.parametrize(
    "value", ["ALLOW-FROM https://example.com", "ALLOWALL", "SAME ORIGIN", ""]
)
def test_x_frame_options_that_browsers_ignore_is_missing(value: str) -> None:
    result = evaluate((XFO, value))

    assert (result.status, result.points, result.value) == (Status.MISSING, 15, value)


def test_without_any_protection_it_is_missing() -> None:
    result = evaluate((CSP, "default-src 'self'"))

    assert (result.status, result.points, result.value) == (Status.MISSING, 15, None)


@pytest.mark.parametrize(
    "policy",
    [
        "frame-ancestors 'none'",
        "default-src 'self'; Frame-Ancestors 'SELF' https://example.com",
        "frame-ancestors",
        "frame-ancestors *, frame-ancestors 'self'",
    ],
)
def test_restrictive_frame_ancestors_is_correct(policy: str) -> None:
    result = evaluate((CSP, policy))

    assert (result.status, result.points) == (Status.CORRECT, 0)
    assert result.value is not None
    assert result.value.startswith("frame-ancestors")


@pytest.mark.parametrize(
    "source", ["*", "https:", "http:", "https://*", "http://*", "'self' *"]
)
def test_open_frame_ancestors_does_not_protect_and_overrides_the_header(
    source: str,
) -> None:
    result = evaluate((XFO, "DENY"), (CSP, f"frame-ancestors {source}"))

    assert (result.status, result.points) == (Status.MISSING, 15)
    assert result.value == f"frame-ancestors {source}"
    assert "ignore X-Frame-Options" in result.recommendation


def test_report_only_policy_does_not_protect() -> None:
    result = evaluate(("content-security-policy-report-only", "frame-ancestors 'none'"))

    assert result.status is Status.MISSING


@given(st.text(), st.text())
def test_any_header_values_give_a_result(xfo: str, csp: str) -> None:
    assert evaluate((XFO, xfo), (CSP, csp)).points in {0, 15}
