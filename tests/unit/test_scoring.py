"""Tests de la puntuación: resta de puntos, notas, topes y bonus."""

import pytest

from app.scanner import scoring
from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import Bonus, RuleContext, RuleResult, Status
from app.scanner.scoring import Grade, score_results

HTTPS = RuleContext(headers=(), https=True, http_check=HttpCheck.REDIRECTS)
NO_HTTPS = RuleContext(headers=(), https=False, http_check=HttpCheck.NOT_APPLICABLE)


def result(points: int = 0, bonuses: tuple[Bonus, ...] = ()) -> RuleResult:
    return RuleResult(
        check="prueba",
        status=Status.CORRECT,
        value=None,
        points=points,
        explanation="Qué hace.",
        recommendation="Cómo corregirlo.",
        reference="https://developer.mozilla.org/",
        bonuses=bonuses,
    )


def test_no_penalties_gives_a_hundred_and_an_a() -> None:
    card = score_results([result()], HTTPS)

    assert (card.score, card.grade, card.applied_cap) == (100, Grade.A, None)


def test_penalties_are_added_up() -> None:
    assert score_results([result(20), result(5), result()], HTTPS).score == 75


@pytest.mark.parametrize(
    ("score", "grade"),
    [
        (100, "A"), (90, "A"), (89, "B"), (75, "B"), (74, "C"), (60, "C"),
        (59, "D"), (45, "D"), (44, "E"), (30, "E"), (29, "F"), (0, "F"),
    ],
)  # fmt: skip
def test_grade_thresholds(score: int, grade: str) -> None:
    card = score_results([result(100 - score)], HTTPS)

    assert (card.score, card.grade) == (score, grade)


def test_score_never_goes_below_zero() -> None:
    card = score_results([result(70), result(70)], HTTPS)

    assert (card.score, card.grade) == (0, Grade.F)


@pytest.mark.parametrize("points", [0, 10, 25, 40])
def test_without_https_the_grade_is_at_most_d(points: int) -> None:
    card = score_results([result(points)], NO_HTTPS)

    assert card.score == 100 - points  # el tope limita la nota, no la puntuación
    assert card.grade == Grade.D
    assert card.applied_cap == "Sin HTTPS: nota máxima D"


@pytest.mark.parametrize(("points", "grade"), [(41, "D"), (56, "E"), (71, "F")])
def test_cap_is_not_reported_when_it_does_not_lower_the_grade(
    points: int, grade: str
) -> None:
    card = score_results([result(points)], NO_HTTPS)

    assert (card.grade, card.applied_cap) == (grade, None)


def test_bonuses_are_listed_once_and_give_no_points() -> None:
    results = [
        result(10, (Bonus.HSTS_PRELOAD,)),
        result(0, (Bonus.COOP_SAME_ORIGIN, Bonus.HSTS_PRELOAD)),
    ]

    card = score_results(results, HTTPS)

    assert card.score == 90
    assert card.bonuses == (Bonus.HSTS_PRELOAD, Bonus.COOP_SAME_ORIGIN)


def test_every_bonus_has_a_description() -> None:
    assert set(scoring.BONUS_DESCRIPTIONS) == set(Bonus)


def test_penalties_are_those_of_the_specification() -> None:
    assert (scoring.NO_HTTPS, scoring.HTTP_NOT_REDIRECTED) == (30, 5)
    assert (scoring.HSTS_MISSING, scoring.HSTS_WEAK) == (20, 5)
    assert (scoring.CSP_MISSING, scoring.CSP_WEAK) == (25, 10)
    assert scoring.CLICKJACKING_UNPROTECTED == 15
    assert scoring.NOSNIFF_MISSING == 5
    assert (scoring.REFERRER_MISSING, scoring.REFERRER_UNSAFE) == (5, 5)
    assert scoring.REFERRER_WEAK == 2
    assert scoring.PERMISSIONS_POLICY_MISSING == 5
    assert (scoring.COOKIE_WITHOUT_SAMESITE, scoring.COOKIE_INSECURE) == (2, 5)
    assert scoring.COOKIES_MAX == 15
    assert (scoring.VERSION_EXPOSED, scoring.EXPOSURE_MAX) == (5, 10)
