"""Tests de la regla de Permissions-Policy (especificación 5.1)."""

import pytest

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.permissions import PermissionsPolicyRule

NAME = "permissions-policy"


def evaluate(*headers: tuple[str, str]) -> RuleResult:
    context = RuleContext(headers, True, HttpCheck.REDIRECTS)
    return PermissionsPolicyRule().evaluate(context)


def test_present_header_is_correct() -> None:
    result = evaluate((NAME, "camera=()"), (NAME, "geolocation=()"))

    assert (result.check, result.status, result.points) == (NAME, Status.CORRECT, 0)
    assert result.value == "camera=(), geolocation=()"


@pytest.mark.parametrize(
    "headers",
    [(), ((NAME, "  "),), (("feature-policy", "camera 'none'"),)],
)
def test_absent_or_empty_header_is_missing(
    headers: tuple[tuple[str, str], ...],
) -> None:
    result = evaluate(*headers)

    assert (result.status, result.points) == (Status.MISSING, 5)
