"""Tests de la regla de Strict-Transport-Security (especificación 5.1 y 5.4)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import Bonus, RuleContext, RuleResult, Status
from app.scanner.rules.hsts import MIN_MAX_AGE, HstsRule

NAME = "strict-transport-security"
GOOD = "max-age=31536000; includeSubDomains"


def evaluate(*values: str, https: bool = True) -> RuleResult:
    headers = tuple((NAME, value) for value in values)
    return HstsRule().evaluate(RuleContext(headers, https, HttpCheck.REDIRECTS))


def test_minimum_max_age_is_180_days() -> None:
    assert MIN_MAX_AGE == 180 * 24 * 60 * 60 == 15_552_000


@pytest.mark.parametrize(
    "value",
    [
        GOOD,
        "max-age=15552000; includeSubDomains",
        "includesubdomains;MAX-AGE=15552000;",
        ' max-age="31536000" ;  IncludeSubDomains ',
        "max-age = 31536000; includeSubDomains; otra=1",
        "max-age=" + "9" * 5000 + "; includeSubDomains",
        "max-age=" + "0" * 30 + "31536000; includeSubDomains",
    ],
)
def test_long_max_age_with_subdomains_is_correct(value: str) -> None:
    result = evaluate(value)

    assert (result.check, result.status, result.points) == (NAME, Status.CORRECT, 0)
    assert result.value == value


@pytest.mark.parametrize(
    "value",
    [
        "max-age=15551999; includeSubDomains",
        "max-age=1; includeSubDomains",
        "max-age=31536000",
        "max-age=300",
    ],
)
def test_short_max_age_or_no_subdomains_is_improvable(value: str) -> None:
    result = evaluate(value)

    assert (result.status, result.points) == (Status.IMPROVABLE, 5)


def test_absent_header_is_missing() -> None:
    result = evaluate()

    assert (result.status, result.points, result.value) == (Status.MISSING, 20, None)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "includeSubDomains",
        "max-age",
        "max-age=",
        "max-age=un año; includeSubDomains",
        "max-age=-1; includeSubDomains",
        "max-age=1.5; includeSubDomains",
        "max-age=١٢٣; includeSubDomains",
        "max-age=31536000, max-age=31536000; includeSubDomains",
        "max-age=31536000; max-age=31536000; includeSubDomains",
        "max-age=31536000; includeSubDomains; includeSubDomains",
    ],
)
def test_header_that_browsers_ignore_counts_as_missing(value: str) -> None:
    result = evaluate(value)

    assert (result.status, result.points, result.value) == (Status.MISSING, 20, value)
    assert result.bonuses == ()


def test_max_age_zero_disables_the_protection() -> None:
    result = evaluate("max-age=0; includeSubDomains; preload")

    assert (result.status, result.points, result.bonuses) == (Status.MISSING, 20, ())


def test_only_the_first_header_counts_as_in_browsers() -> None:
    assert evaluate("max-age=1", GOOD).status is Status.IMPROVABLE
    assert evaluate(GOOD, "max-age=1").status is Status.CORRECT


@pytest.mark.parametrize("values", [(), (GOOD,)])
def test_without_https_the_rule_does_not_apply(values: tuple[str, ...]) -> None:
    result = evaluate(*values, https=False)

    assert (result.status, result.points) == (Status.INFORMATIVE, 0)
    assert result.value == (values[0] if values else None)
    assert result.bonuses == ()


def test_preload_on_a_correct_header_is_a_bonus() -> None:
    assert evaluate(f"{GOOD}; PreLoad").bonuses == (Bonus.HSTS_PRELOAD,)


@pytest.mark.parametrize("value", [GOOD, "max-age=300; preload"])
def test_no_preload_bonus_without_preload_or_with_a_weak_header(value: str) -> None:
    assert evaluate(value).bonuses == ()


@given(st.text())
def test_any_header_value_gives_a_result(value: str) -> None:
    assert evaluate(value).points in {0, 5, 20}
