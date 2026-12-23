"""Tests de la caché y del límite por dominio alrededor del análisis (F4-06)."""

import pytest

from app.scanner import errors
from app.scanner.limits import ReportCache, SlidingWindowLimiter, cache_key
from app.scanner.protection import AnalysisGuard
from app.scanner.report import AnalysisReport
from tests.fakes import make_report


class Clock:
    """Reloj controlado por el test."""

    def __init__(self) -> None:
        """Empieza en un instante cualquiera."""
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeService:
    """Servicio que apunta qué URLs analiza y puede fallar."""

    def __init__(self, error: Exception | None = None) -> None:
        """Prepara el fallo, si lo hay."""
        self.requested: list[str] = []
        self.error = error

    async def analyze(self, raw_url: str) -> AnalysisReport:
        self.requested.append(raw_url)
        if self.error:
            raise self.error
        return make_report(raw_url.split("?")[0])


def guard(
    *, limit: int = 2, ttl: float = 300, clock: Clock | None = None
) -> AnalysisGuard:
    clock = clock or Clock()
    return AnalysisGuard(
        ReportCache(ttl, clock), SlidingWindowLimiter(limit, 3600, clock)
    )


@pytest.mark.asyncio
async def test_a_new_url_is_analysed_and_not_cached_until_remembered() -> None:
    service = FakeService()
    protection = guard()

    first = await protection.analyze(service, "https://example.com/")
    second = await protection.analyze(service, "https://example.com/")

    assert not first.from_cache
    assert not second.from_cache
    assert len(service.requested) == 2


@pytest.mark.asyncio
async def test_a_remembered_report_is_returned_without_analysing_again() -> None:
    service = FakeService()
    protection = guard()
    first = await protection.analyze(service, "https://example.com/")
    protection.remember(first)

    second = await protection.analyze(service, "https://example.com/")

    assert second.from_cache
    assert second.report is first.report
    assert len(service.requested) == 1


@pytest.mark.asyncio
async def test_the_cache_key_is_the_normalised_whole_url() -> None:
    service = FakeService()
    protection = guard(limit=10)
    first = await protection.analyze(service, "HTTPS://Example.COM:443/?a=1#x")
    protection.remember(first)

    same = await protection.analyze(service, "https://example.com/?a=1")
    other_query = await protection.analyze(service, "https://example.com/?a=2")
    no_query = await protection.analyze(service, "https://example.com/")

    assert first.key == cache_key("https://example.com/?a=1")
    assert same.from_cache
    assert not other_query.from_cache
    assert not no_query.from_cache


@pytest.mark.asyncio
async def test_a_cache_hit_does_not_use_the_allowance_of_the_domain() -> None:
    service = FakeService()
    protection = guard(limit=1)
    first = await protection.analyze(service, "https://example.com/")
    protection.remember(first)

    for _ in range(5):
        assert (await protection.analyze(service, "https://example.com/")).from_cache


@pytest.mark.asyncio
async def test_real_analyses_of_one_domain_are_limited_across_urls() -> None:
    service = FakeService()
    protection = guard(limit=2)
    await protection.analyze(service, "https://example.com/a")
    await protection.analyze(service, "https://example.com/b")

    with pytest.raises(errors.RateLimitedError) as error:
        await protection.analyze(service, "https://example.com/c")

    assert error.value.scope == "target"
    assert error.value.retry_after == 3600
    assert len(service.requested) == 2
    await protection.analyze(service, "https://otra.example.com/")


@pytest.mark.asyncio
async def test_the_allowance_comes_back_when_the_window_slides() -> None:
    clock = Clock()
    service = FakeService()
    protection = guard(limit=1, clock=clock)
    await protection.analyze(service, "https://example.com/")
    clock.now += 3600

    await protection.analyze(service, "https://example.com/")


@pytest.mark.asyncio
async def test_a_failed_analysis_still_uses_the_allowance() -> None:
    protection = guard(limit=1)
    with pytest.raises(errors.FetchTimeoutError):
        await protection.analyze(
            FakeService(errors.FetchTimeoutError()), "https://example.com/"
        )

    with pytest.raises(errors.RateLimitedError):
        await protection.analyze(FakeService(), "https://example.com/")


@pytest.mark.asyncio
async def test_an_invalid_url_fails_before_using_any_allowance() -> None:
    service = FakeService()
    protection = guard(limit=1)

    with pytest.raises(errors.InvalidURLError):
        await protection.analyze(service, "ftp://example.com/")

    assert service.requested == []
    await protection.analyze(service, "https://example.com/")


@pytest.mark.asyncio
async def test_remembering_a_cached_outcome_does_not_extend_its_life() -> None:
    clock = Clock()
    service = FakeService()
    protection = guard(ttl=100, clock=clock)
    first = await protection.analyze(service, "https://example.com/")
    protection.remember(first)
    clock.now += 60
    cached = await protection.analyze(service, "https://example.com/")
    protection.remember(cached)
    clock.now += 60

    assert not (await protection.analyze(service, "https://example.com/")).from_cache


@pytest.mark.asyncio
async def test_a_zero_ttl_never_serves_from_the_cache() -> None:
    service = FakeService()
    protection = guard(ttl=0)
    first = await protection.analyze(service, "https://example.com/")
    protection.remember(first)

    assert not (await protection.analyze(service, "https://example.com/")).from_cache
