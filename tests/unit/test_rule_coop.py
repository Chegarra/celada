"""Tests de la regla de Cross-Origin-Opener-Policy (especificación 5.4)."""

import pytest

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import Bonus, RuleContext, RuleResult, Status
from app.scanner.rules.coop import CoopRule

NAME = "cross-origin-opener-policy"


def evaluate(*values: str) -> RuleResult:
    headers = tuple((NAME, value) for value in values)
    return CoopRule().evaluate(RuleContext(headers, True, HttpCheck.REDIRECTS))


@pytest.mark.parametrize(
    "value", ["same-origin", " Same-Origin ", 'same-origin; report-to="x"']
)
def test_same_origin_is_a_bonus_and_never_subtracts(value: str) -> None:
    result = evaluate(value)

    assert (result.check, result.status, result.points) == (
        NAME,
        Status.INFORMATIVE,
        0,
    )
    assert result.value == value
    assert result.bonuses == (Bonus.COOP_SAME_ORIGIN,)


@pytest.mark.parametrize(
    "values",
    [
        (),
        ("unsafe-none",),
        ("same-origin-allow-popups",),
        ("same-origin", "same-origin"),
    ],
)
def test_anything_else_has_no_bonus_and_does_not_subtract(
    values: tuple[str, ...],
) -> None:
    result = evaluate(*values)

    assert (result.status, result.points, result.bonuses) == (
        Status.INFORMATIVE,
        0,
        (),
    )
