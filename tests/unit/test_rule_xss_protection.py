"""Tests de la regla de X-XSS-Protection (especificación 5.1)."""

import pytest

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.xss_protection import XssProtectionRule

NAME = "x-xss-protection"


def evaluate(*values: str) -> RuleResult:
    headers = tuple((NAME, value) for value in values)
    context = RuleContext(headers, True, HttpCheck.REDIRECTS)
    return XssProtectionRule().evaluate(context)


@pytest.mark.parametrize("values", [(), ("0",), (" 0 ",)])
def test_absent_or_zero_is_correct(values: tuple[str, ...]) -> None:
    result = evaluate(*values)

    assert (result.check, result.status, result.points) == (NAME, Status.CORRECT, 0)


@pytest.mark.parametrize("value", ["1", "1; mode=block", "otro"])
def test_enabled_filter_is_only_informative(value: str) -> None:
    result = evaluate(value)

    assert (result.status, result.points, result.value) == (
        Status.INFORMATIVE,
        0,
        value,
    )
    assert "obsoleta" in result.explanation
