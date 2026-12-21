"""Tests de la regla de Referrer-Policy (especificación 5.1)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.referrer import ReferrerPolicyRule

NAME = "referrer-policy"


def evaluate(*values: str) -> RuleResult:
    headers = tuple((NAME, value) for value in values)
    context = RuleContext(headers, True, HttpCheck.REDIRECTS)
    return ReferrerPolicyRule().evaluate(context)


@pytest.mark.parametrize(
    ("value", "status", "points"),
    [
        ("no-referrer", Status.CORRECT, 0),
        ("same-origin", Status.CORRECT, 0),
        ("strict-origin", Status.CORRECT, 0),
        (" Strict-Origin-When-Cross-Origin ", Status.CORRECT, 0),
        ("no-referrer-when-downgrade", Status.IMPROVABLE, 2),
        ("origin", Status.IMPROVABLE, 2),
        ("origin-when-cross-origin", Status.IMPROVABLE, 2),
        ("unsafe-url", Status.RISK, 5),
    ],
)
def test_each_policy(value: str, status: Status, points: int) -> None:
    result = evaluate(value)

    assert (result.check, result.status, result.points) == (NAME, status, points)
    assert result.value == value


@pytest.mark.parametrize(
    ("values", "points"),
    [
        (("unsafe-url, strict-origin",), 0),
        (("strict-origin", "unsafe-url"), 5),
        (("no-referrer, valor-futuro",), 0),
        (("unsafe-url, ",), 5),
    ],
)
def test_the_last_recognised_policy_wins_as_in_browsers(
    values: tuple[str, ...], points: int
) -> None:
    assert evaluate(*values).points == points


@pytest.mark.parametrize("values", [(), ("",), ("always",), (" , ",)])
def test_absent_or_unknown_value_is_missing(values: tuple[str, ...]) -> None:
    result = evaluate(*values)

    assert (result.status, result.points) == (Status.MISSING, 5)


@given(st.text())
def test_any_header_value_gives_a_result(value: str) -> None:
    assert evaluate(value).points in {0, 2, 5}
