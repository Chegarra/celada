"""Tests de la regla de X-Content-Type-Options (especificación 5.1)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.content_type import ContentTypeOptionsRule

NAME = "x-content-type-options"


def evaluate(*values: str) -> RuleResult:
    headers = tuple((NAME, value) for value in values)
    context = RuleContext(headers, True, HttpCheck.REDIRECTS)
    return ContentTypeOptionsRule().evaluate(context)


@pytest.mark.parametrize(
    "values",
    [("nosniff",), (" NoSniff ",), ("nosniff, nosniff",), ("nosniff", "otro")],
)
def test_nosniff_is_correct(values: tuple[str, ...]) -> None:
    result = evaluate(*values)

    assert (result.check, result.status, result.points) == (NAME, Status.CORRECT, 0)
    assert result.value == ", ".join(values)


@pytest.mark.parametrize(
    "values", [(), ("",), ("sniff",), ("otro, nosniff",), ("otro", "nosniff")]
)
def test_absent_or_other_value_is_missing(values: tuple[str, ...]) -> None:
    result = evaluate(*values)

    assert (result.status, result.points) == (Status.MISSING, 5)
    assert result.value == (", ".join(values) if values else None)


@given(st.text())
def test_any_header_value_gives_a_result(value: str) -> None:
    assert evaluate(value).points in {0, 5}
