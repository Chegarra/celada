"""Tests de la comparación con el análisis anterior (F4-04)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.scanner.evolution import Change, Trend, compare, evolution_of
from app.scanner.report import AnalysisReport, Summary
from app.scanner.rules.base import RuleResult, Status
from app.scanner.scoring import Grade
from tests.fakes import NOW

URL = "https://example.com/"


def check(name: str, status: Status, points: int) -> RuleResult:
    return RuleResult(name, status, None, points, "Explica.", "Recomienda.", URL)


def report(
    *results: RuleResult,
    score: int = 80,
    grade: Grade = Grade.B,
    date: datetime = NOW,
) -> AnalysisReport:
    return AnalysisReport(
        id=uuid.uuid4(),
        url=URL,
        final_url=URL,
        redirects=(),
        date=date,
        requests_made=2,
        score=score,
        grade=grade,
        applied_cap=None,
        summary=Summary(0, 0, 0),
        results=results,
        bonuses=(),
        limitations=(),
        headers=(),
    )


class FakeRepository:
    """Repositorio que solo sabe cuál es el anterior."""

    async def add(self, report: AnalysisReport) -> None:
        raise NotImplementedError

    async def get(self, analysis_id: uuid.UUID) -> AnalysisReport | None:
        raise NotImplementedError

    async def history(self, url: str, limit: int) -> tuple[AnalysisReport, ...]:
        raise NotImplementedError

    async def delete_older_than(self, cutoff: datetime) -> int:
        raise NotImplementedError

    def __init__(self, previous: AnalysisReport | None) -> None:
        """Prepara el análisis anterior que se devolverá."""
        self.previous_report = previous
        self.asked: list[AnalysisReport] = []

    async def previous(self, current: AnalysisReport) -> AnalysisReport | None:
        self.asked.append(current)
        return self.previous_report


def test_the_evolution_keeps_what_the_previous_analysis_scored() -> None:
    before = report(score=55, grade=Grade.D, date=NOW - timedelta(days=3))
    now = report(score=90, grade=Grade.A)

    evolution = compare(now, before)

    assert evolution.previous_id == before.id
    assert evolution.previous_grade is Grade.D
    assert evolution.previous_score == 55
    assert evolution.previous_date == NOW - timedelta(days=3)
    assert evolution.previous_date.tzinfo is UTC
    assert evolution.changes == ()


def test_fewer_points_lost_is_an_improvement() -> None:
    before = report(check("hsts", Status.MISSING, 15))
    now = report(check("hsts", Status.IMPROVABLE, 5))

    assert compare(now, before).changes == (
        Change("hsts", Trend.IMPROVED, Status.MISSING, Status.IMPROVABLE, 15, 5),
    )


def test_more_points_lost_is_a_regression() -> None:
    before = report(check("csp", Status.CORRECT, 0))
    now = report(check("csp", Status.RISK, 10))

    assert compare(now, before).changes == (
        Change("csp", Trend.WORSENED, Status.CORRECT, Status.RISK, 0, 10),
    )


def test_the_same_points_is_not_a_change_even_if_the_status_differs() -> None:
    before = report(check("a", Status.CORRECT, 0), check("b", Status.MISSING, 5))
    now = report(check("a", Status.INFORMATIVE, 0), check("b", Status.RISK, 5))

    assert compare(now, before).changes == ()


def test_a_new_check_that_loses_points_is_a_regression() -> None:
    now = report(check("nuevo", Status.MISSING, 3))

    assert compare(now, report()).changes == (
        Change("nuevo", Trend.WORSENED, None, Status.MISSING, 0, 3),
    )


def test_a_new_check_without_points_is_not_a_change() -> None:
    assert compare(report(check("nuevo", Status.CORRECT, 0)), report()).changes == ()


def test_a_check_that_disappears_after_losing_points_is_an_improvement() -> None:
    before = report(check("viejo", Status.RISK, 4))

    assert compare(report(), before).changes == (
        Change("viejo", Trend.IMPROVED, Status.RISK, None, 4, 0),
    )


def test_a_check_that_disappears_without_points_is_not_a_change() -> None:
    before = report(check("viejo", Status.CORRECT, 0))

    assert compare(report(), before).changes == ()


def test_the_changes_follow_the_order_of_the_report_and_then_the_removed_ones() -> None:
    before = report(
        check("c", Status.MISSING, 5),
        check("viejo", Status.MISSING, 2),
        check("a", Status.CORRECT, 0),
    )
    now = report(
        check("a", Status.RISK, 7),
        check("c", Status.CORRECT, 0),
        check("nuevo", Status.MISSING, 1),
    )

    changes = compare(now, before).changes

    assert [change.check for change in changes] == ["a", "c", "nuevo", "viejo"]
    assert [change.trend for change in changes] == [
        Trend.WORSENED,
        Trend.IMPROVED,
        Trend.WORSENED,
        Trend.IMPROVED,
    ]


def test_the_trend_uses_the_words_of_the_api() -> None:
    assert (Trend.IMPROVED.value, Trend.WORSENED.value) == ("mejora", "empeora")


@pytest.mark.asyncio
async def test_without_a_previous_analysis_there_is_no_evolution() -> None:
    repository = FakeRepository(None)
    current = report()

    assert await evolution_of(current, repository) is None
    assert repository.asked == [current]


@pytest.mark.asyncio
async def test_with_a_previous_analysis_it_is_compared() -> None:
    before = report(check("a", Status.MISSING, 5))
    now = report(check("a", Status.CORRECT, 0))
    repository = FakeRepository(before)

    evolution = await evolution_of(now, repository)

    assert evolution == compare(now, before)
    assert evolution is not None
    assert evolution.previous_id == before.id
