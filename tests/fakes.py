"""Dobles de prueba compartidos."""

import uuid
from datetime import UTC, datetime

from app.scanner.fetcher import FetchedResponse, HttpCheck, SiteResponse
from app.scanner.report import AnalysisReport, Summary
from app.scanner.scoring import Grade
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


def make_report(url: str = "https://example.com/") -> AnalysisReport:
    """Un informe mínimo, para probar lo que solo lo guarda o lo compara."""
    return AnalysisReport(
        id=uuid.uuid4(),
        url=url,
        final_url=url,
        redirects=(),
        date=NOW,
        requests_made=2,
        score=100,
        grade=Grade.A,
        applied_cap=None,
        summary=Summary(0, 0, 0),
        results=(),
        bonuses=(),
        limitations=(),
        headers=(),
    )
