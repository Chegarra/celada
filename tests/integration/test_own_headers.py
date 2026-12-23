"""El propio servicio saca una A analizándose (especificación 6.6)."""

import re
from pathlib import Path

import httpx
import pytest

from app.scanner.fetcher import FetchedResponse, HttpCheck, SiteResponse
from app.scanner.report import AnalysisReport
from app.scanner.rules.base import Status
from app.scanner.service import AnalysisService, SiteFetcher
from app.scanner.url_guard import ValidatedURL
from app.security_headers import DOCS_CSP, STRICT_CSP
from tests.webparse import STATIC, Document, read

PATHS = [
    "/",
    "/api/v1/salud",
    "/static/css/estilos.css",
    "/static/js/analisis.js",
    "/static/img/favicon.svg",
    "/no-existe",
    "/static/no-existe",
]


def self_fetch(
    headers: tuple[tuple[str, str], ...],
    http_check: HttpCheck = HttpCheck.REDIRECTS,
) -> SiteFetcher:
    """Devuelve una respuesta falsa con estas cabeceras, como si fuera por HTTPS."""

    async def fetch(url: ValidatedURL) -> SiteResponse:
        return SiteResponse(
            final_url=url,
            response=FetchedResponse(200, headers),
            redirects=(),
            http_check=http_check,
            requests_made=2,
        )

    return fetch


async def analyze_own(client: httpx.AsyncClient, path: str) -> AnalysisReport:
    response = await client.get(path)
    headers = tuple((k.lower(), v) for k, v in response.headers.multi_items())
    service = AnalysisService(self_fetch(headers))
    return await service.analyze("https://celada.example/")


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.asyncio
async def test_the_service_gets_an_a_when_it_analyses_itself(
    client: httpx.AsyncClient, path: str
) -> None:
    report = await analyze_own(client, path)

    assert report.grade.value == "A", path
    assert report.score == 100
    assert [r for r in report.results if r.points] == []
    assert all(
        r.status in {Status.CORRECT, Status.INFORMATIVE} for r in report.results
    ), [(r.check, r.status) for r in report.results]
    assert report.applied_cap is None


@pytest.mark.asyncio
async def test_the_service_gets_the_cross_origin_opener_policy_bonus(
    client: httpx.AsyncClient,
) -> None:
    report = await analyze_own(client, "/")

    assert any("Cross-Origin-Opener-Policy" in bonus for bonus in report.bonuses)


@pytest.mark.asyncio
async def test_the_check_would_notice_a_missing_header(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/")
    headers = tuple(
        (k.lower(), v)
        for k, v in response.headers.multi_items()
        if k.lower() != "content-security-policy"
    )

    report = await AnalysisService(self_fetch(headers)).analyze(
        "https://celada.example/"
    )

    assert report.grade.value != "A"


@pytest.mark.asyncio
async def test_the_headers_are_the_same_on_every_path(
    client: httpx.AsyncClient,
) -> None:
    sent = {
        path: {
            k: v
            for k, v in (await client.get(path)).headers.items()
            if k in {"content-security-policy", "strict-transport-security"}
        }
        for path in PATHS
    }

    assert {tuple(sorted(value.items())) for value in sent.values()} == {
        (
            ("content-security-policy", STRICT_CSP),
            ("strict-transport-security", "max-age=63072000; includeSubDomains"),
        )
    }


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
@pytest.mark.asyncio
async def test_the_interactive_docs_still_load_with_their_own_policy(
    client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)

    assert response.status_code == 200
    assert response.headers["content-security-policy"] == DOCS_CSP
    assert response.headers["content-security-policy"] != STRICT_CSP


@pytest.mark.asyncio
async def test_errors_translated_by_the_api_carry_the_headers(
    client: httpx.AsyncClient,
) -> None:
    unprocessable = await client.post("/prueba", json={})
    not_allowed = await client.post("/")

    for response in (unprocessable, not_allowed):
        assert response.headers["content-security-policy"] == STRICT_CSP
        assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.asyncio
async def test_an_unexpected_error_is_answered_with_the_headers_too(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/fallo")

    assert response.status_code == 500
    assert response.headers["content-security-policy"] == STRICT_CSP


def test_everything_the_page_loads_is_allowed_by_the_strict_policy() -> None:
    """`default-src 'none'` solo deja pasar lo que se pide al propio origen."""
    page = Document(read("index.html"))
    css = read("css/estilos.css")
    urls = page.local_resources()
    urls += re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css)

    assert urls
    for url in urls:
        assert not re.match(r"\w+:|//", url), url
    # Nada en línea: la política no tiene 'unsafe-inline' que lo permita.
    assert "unsafe-inline" not in STRICT_CSP
    assert not page.text_in("script")
    assert not page.find("style")
    assert Path(STATIC / "js" / "analisis.js").is_file()
