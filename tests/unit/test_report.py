"""Tests de las garantías del informe (especificación 6.8)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.scanner.report import AnalysisReport
from app.scanner.service import AnalysisService
from tests.fakes import NOW, FakeSite


async def make_report() -> AnalysisReport:
    return await AnalysisService(FakeSite(), clock=lambda: NOW).analyze(
        "https://example.com"
    )


@pytest.mark.asyncio
async def test_a_report_in_utc_without_queries_is_valid() -> None:
    report = await make_report()

    assert report.date.utcoffset() == timedelta(0)
    assert replace(report, date=datetime(2026, 1, 1, tzinfo=UTC)).date.year == 2026


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "date",
    [
        datetime(2026, 12, 21, 10, 30),
        datetime(2026, 12, 21, 10, 30, tzinfo=timezone(timedelta(hours=1))),
    ],
)
async def test_the_date_must_be_utc_with_a_time_zone(date: datetime) -> None:
    with pytest.raises(ValueError, match="UTC"):
        replace(await make_report(), date=date)


WITH_URL: dict[str, Callable[[AnalysisReport, str], AnalysisReport]] = {
    "url": lambda report, url: replace(report, url=url),
    "final_url": lambda report, url: replace(report, final_url=url),
    "redirects": lambda report, url: replace(report, redirects=(url,)),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("separator", ["?token=1", "#fragmento", "?", "#"])
@pytest.mark.parametrize("field", WITH_URL)
async def test_urls_with_query_or_fragment_are_rejected(
    field: str, separator: str
) -> None:
    report = await make_report()

    with pytest.raises(ValueError, match="query"):
        WITH_URL[field](report, f"https://example.com/{separator}")
