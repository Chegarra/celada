"""Dobles de prueba compartidos."""

from datetime import UTC, datetime

from app.scanner.fetcher import FetchedResponse, HttpCheck, SiteResponse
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
