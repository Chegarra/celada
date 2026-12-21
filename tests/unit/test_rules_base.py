"""Tests de la interfaz común de las reglas."""

import dataclasses

import pytest

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import Rule, RuleContext, RuleResult, Status


def context(*headers: tuple[str, str]) -> RuleContext:
    return RuleContext(headers=headers, https=True, http_check=HttpCheck.REDIRECTS)


def result(points: int = 0) -> RuleResult:
    return RuleResult(
        check="x-prueba",
        status=Status.INFORMATIVE,
        value=None,
        points=points,
        explanation="Qué hace.",
        recommendation="Cómo corregirlo.",
        reference="https://developer.mozilla.org/",
    )


def test_header_values_are_found_whatever_the_case_and_keep_their_order() -> None:
    headers = context(("Set-Cookie", "a=1"), ("server", "x"), ("set-cookie", "b=2"))

    assert headers.values("SET-cookie") == ("a=1", "b=2")


def test_missing_header_has_no_values() -> None:
    assert context(("server", "x")).values("strict-transport-security") == ()


def test_status_values_are_the_spanish_ones_of_the_report() -> None:
    assert [status.value for status in Status] == [
        "correcto",
        "mejorable",
        "falta",
        "riesgo",
        "informativo",
    ]


def test_result_cannot_add_points() -> None:
    with pytest.raises(ValueError, match="negativos"):
        result(-1)


def test_result_and_context_are_immutable() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        result().points = 5  # type: ignore[misc]  # se comprueba que falla
    with pytest.raises(dataclasses.FrozenInstanceError):
        context().https = False  # type: ignore[misc]  # se comprueba que falla


def test_any_object_with_an_evaluate_method_is_a_rule() -> None:
    class Always:
        def evaluate(self, context: RuleContext) -> RuleResult:
            return result()

    rule: Rule = Always()  # mypy comprueba que cumple el protocolo

    assert rule.evaluate(context()).check == "x-prueba"
