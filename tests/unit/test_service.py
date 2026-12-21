"""Tests del servicio de análisis, con las peticiones simuladas."""

from datetime import UTC, datetime
from functools import partial
from uuid import UUID

import pytest

from app.scanner import errors
from app.scanner.fetcher import FetchedResponse, HttpCheck, SiteResponse, fetch_site
from app.scanner.rules.base import Status
from app.scanner.service import AnalysisReport, AnalysisService, Summary
from app.scanner.url_guard import ValidatedURL, validate_url

NOW = datetime(2026, 12, 21, 10, 30, tzinfo=UTC)

SECURE_HEADERS = (
    ("strict-transport-security", "max-age=31536000; includeSubDomains; preload"),
    ("content-security-policy", "default-src 'self'; frame-ancestors 'none'"),
    ("x-content-type-options", "nosniff"),
    ("referrer-policy", "no-referrer"),
    ("permissions-policy", "camera=()"),
)


class FakeSite:
    """Devuelve una respuesta preparada y apunta qué URL le han pedido."""

    def __init__(
        self,
        headers: tuple[tuple[str, str], ...] = SECURE_HEADERS,
        *,
        final: str = "https://example.com/",
        redirects: tuple[str, ...] = (),
        http_check: HttpCheck = HttpCheck.REDIRECTS,
    ) -> None:
        """Prepara la respuesta que se devolverá."""
        self.requested: list[ValidatedURL] = []
        self.response = SiteResponse(
            validate_url(final),
            FetchedResponse(200, headers),
            redirects,
            http_check,
            requests_made=2,
        )

    async def __call__(self, url: ValidatedURL) -> SiteResponse:
        self.requested.append(url)
        return self.response


async def analyze(site: FakeSite, url: str = "https://example.com") -> AnalysisReport:
    return await AnalysisService(site, clock=lambda: NOW).analyze(url)


@pytest.mark.asyncio
async def test_a_simulated_url_gives_a_complete_report() -> None:
    report = await analyze(FakeSite())

    assert isinstance(report.id, UUID)
    assert report.url == report.final_url == "https://example.com/"
    assert report.redirects == ()
    assert report.date == NOW
    assert report.requests_made == 2
    assert (report.score, report.grade, report.applied_cap) == (100, "A", None)
    assert report.summary == Summary(correct=9, improvable=0, failed=0)
    assert [result.check for result in report.results] == [
        "https",
        "strict-transport-security",
        "content-security-policy",
        "clickjacking",
        "x-content-type-options",
        "referrer-policy",
        "permissions-policy",
        "cookies",
        "information-exposure",
        "x-xss-protection",
        "cross-origin-opener-policy",
    ]
    assert report.bonuses == ("HSTS con «preload».",)
    assert report.limitations == ()
    assert report.headers == SECURE_HEADERS


@pytest.mark.asyncio
async def test_failures_lower_the_score_and_are_summarised() -> None:
    site = FakeSite(
        (("x-powered-by", "PHP"), ("referrer-policy", "origin")),
        final="http://example.com/",
        http_check=HttpCheck.NOT_APPLICABLE,
    )

    report = await analyze(site, "http://example.com")

    # HTTPS 30, CSP 25, marcos 15, nosniff 5, permisos 5, exposición 5, referente 2.
    assert (report.score, report.grade) == (13, "F")
    assert report.summary == Summary(correct=1, improvable=1, failed=6)
    assert {r.status for r in report.results} >= {Status.MISSING, Status.RISK}
    assert "<meta>" in report.limitations[0]


@pytest.mark.asyncio
async def test_without_https_the_grade_is_capped() -> None:
    site = FakeSite(
        SECURE_HEADERS,
        final="http://example.com/",
        http_check=HttpCheck.NOT_APPLICABLE,
    )

    report = await analyze(site)

    assert (report.score, report.grade) == (70, "D")
    assert report.applied_cap == "Sin HTTPS: nota máxima D"


@pytest.mark.asyncio
async def test_the_whole_url_is_analysed_but_no_query_is_kept() -> None:
    site = FakeSite(
        final="https://example.com/fin?token=secreto2",
        redirects=(
            "https://example.com/paso?token=secreto1",
            "https://example.com/fin?token=secreto2",
        ),
    )

    report = await analyze(site, "https://example.com/a?token=secreto0#secreto")

    assert site.requested[0].query == "token=secreto0"
    assert report.url == "https://example.com/a"
    assert report.final_url == "https://example.com/fin"
    assert report.redirects == (
        "https://example.com/paso",
        "https://example.com/fin",
    )
    assert "secreto" not in repr(report)


@pytest.mark.asyncio
async def test_cookie_values_appear_nowhere_in_the_report() -> None:
    site = FakeSite((("set-cookie", "sesion=abc123; Path=/"), ("vary", "Cookie")))

    report = await analyze(site)

    assert report.headers == (
        ("set-cookie", "sesion=[oculto]; Path=/"),
        ("vary", "Cookie"),
    )
    assert "abc123" not in repr(report)


@pytest.mark.asyncio
async def test_each_report_has_its_own_id_and_the_current_utc_date() -> None:
    service = AnalysisService(FakeSite())
    before = datetime.now(UTC)

    first = await service.analyze("https://example.com")
    second = await service.analyze("https://example.com")

    assert first.id != second.id
    assert before <= first.date <= second.date <= datetime.now(UTC)


@pytest.mark.parametrize(
    ("url", "error"),
    [
        ("ftp://example.com", errors.InvalidURLError),
        ("https://example.com:8080", errors.InvalidURLError),
    ],
)
@pytest.mark.asyncio
async def test_an_invalid_url_is_rejected_before_any_request(
    url: str, error: type[errors.ScannerError]
) -> None:
    site = FakeSite()

    with pytest.raises(error):
        await analyze(site, url)

    assert site.requested == []


@pytest.mark.parametrize(
    "error",
    [
        errors.DestinationNotAllowedError,
        errors.DNSResolutionError,
        errors.FetchTimeoutError,
        errors.ConnectionFailedError,
        errors.TooManyRedirectsError,
    ],
)
@pytest.mark.asyncio
async def test_domain_errors_reach_the_caller_with_their_type(
    error: type[errors.ScannerError],
) -> None:
    async def failing(url: ValidatedURL) -> SiteResponse:
        raise error

    with pytest.raises(error):
        await AnalysisService(failing).analyze("https://example.com")


@pytest.mark.asyncio
async def test_it_works_with_the_real_redirect_logic() -> None:
    async def fetch(url: ValidatedURL) -> FetchedResponse:
        if url.scheme == "http":
            return FetchedResponse(301, (("location", "https://example.com/"),))
        return FetchedResponse(200, SECURE_HEADERS)

    service = AnalysisService(partial(fetch_site, fetch=fetch))

    report = await service.analyze("http://example.com")

    assert (report.url, report.final_url, report.grade) == (
        "http://example.com/",
        "https://example.com/",
        "A",
    )
    assert report.redirects == ("https://example.com/",)


@pytest.mark.asyncio
async def test_the_http_check_reaches_the_rules() -> None:
    report = await analyze(FakeSite(http_check=HttpCheck.NO_REDIRECT))

    assert (report.results[0].status, report.score) == (Status.IMPROVABLE, 95)


@pytest.mark.asyncio
async def test_only_the_results_that_subtract_carry_fixes() -> None:
    report = await analyze(FakeSite((("referrer-policy", "no-referrer"),)))

    assert all(("nginx" in r.fixes) == (r.points > 0) for r in report.results)
    assert any(r.fixes for r in report.results)
