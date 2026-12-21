"""Tests de la regla de HTTPS (especificación 5.1)."""

import pytest

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.https import HttpsRule


def evaluate(https: bool, http_check: HttpCheck) -> RuleResult:
    return HttpsRule().evaluate(RuleContext((), https, http_check))


@pytest.mark.parametrize("check", [HttpCheck.REDIRECTS, HttpCheck.NO_RESPONSE])
def test_https_with_http_redirected_or_closed_is_correct(check: HttpCheck) -> None:
    result = evaluate(True, check)

    assert (result.check, result.status, result.points) == ("https", Status.CORRECT, 0)


def test_closed_port_80_is_explained_as_such() -> None:
    closed = evaluate(True, HttpCheck.NO_RESPONSE)
    redirected = evaluate(True, HttpCheck.REDIRECTS)

    assert "puerto 80" in closed.explanation
    assert closed.explanation != redirected.explanation


def test_https_without_redirect_from_http_is_improvable() -> None:
    result = evaluate(True, HttpCheck.NO_REDIRECT)

    assert (result.status, result.points) == (Status.IMPROVABLE, 5)


def test_site_without_https_is_missing() -> None:
    result = evaluate(False, HttpCheck.NOT_APPLICABLE)

    assert (result.status, result.points) == (Status.MISSING, 30)
