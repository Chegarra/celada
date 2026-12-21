"""Servicio de análisis: validar, pedir, evaluar y puntuar.

No sabe cómo se hacen las peticiones: recibe un `SiteFetcher`. Tampoco guarda nada
todavía; el historial y la caché llegan en la fase 4.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from app.scanner import scoring
from app.scanner.fetcher import SiteResponse
from app.scanner.fixes import fixes_for
from app.scanner.rules.base import Rule, RuleContext, RuleResult, Status
from app.scanner.rules.clickjacking import ClickjackingRule
from app.scanner.rules.content_type import ContentTypeOptionsRule
from app.scanner.rules.cookies import CookiesRule, redact_cookie
from app.scanner.rules.coop import CoopRule
from app.scanner.rules.csp import CspRule
from app.scanner.rules.exposure import ExposureRule
from app.scanner.rules.hsts import HstsRule
from app.scanner.rules.https import HttpsRule
from app.scanner.rules.permissions import PermissionsPolicyRule
from app.scanner.rules.referrer import ReferrerPolicyRule
from app.scanner.rules.xss_protection import XssProtectionRule
from app.scanner.url_guard import ValidatedURL, validate_url

# En el orden en que aparecen en el informe (especificación 5.1).
DEFAULT_RULES: tuple[Rule, ...] = (
    HttpsRule(),
    HstsRule(),
    CspRule(),
    ClickjackingRule(),
    ContentTypeOptionsRule(),
    ReferrerPolicyRule(),
    PermissionsPolicyRule(),
    CookiesRule(),
    ExposureRule(),
    XssProtectionRule(),
    CoopRule(),
)


class SiteFetcher(Protocol):
    """Hace las peticiones de un análisis."""

    async def __call__(self, url: ValidatedURL) -> SiteResponse:
        """Pide la URL, siguiendo sus redirecciones."""
        ...


@dataclass(frozen=True)
class Summary:
    """Cuántas comprobaciones hay de cada clase. Las informativas no cuentan."""

    correct: int
    improvable: int
    failed: int


@dataclass(frozen=True)
class AnalysisReport:
    """Informe de un análisis (especificación 4.3).

    No contiene nada que no se pueda guardar: las URLs van sin query ni fragmento y
    las cookies, sin valor.

    Attributes:
        id: Identificador del análisis.
        url: URL pedida.
        final_url: URL que ha dado la respuesta evaluada.
        redirects: URLs visitadas después de la pedida, en orden.
        date: Momento del análisis, en UTC.
        requests_made: Peticiones hechas a la web.
        score: De 0 a 100.
        grade: Nota, después de los topes.
        applied_cap: Motivo del tope aplicado, o `None`.
        summary: Recuento de las comprobaciones.
        results: Una entrada por comprobación.
        bonuses: Buenas prácticas adicionales detectadas.
        limitations: Lo que el análisis no puede ver.
        headers: Cabeceras de la respuesta final.
    """

    id: UUID
    url: str
    final_url: str
    redirects: tuple[str, ...]
    date: datetime
    requests_made: int
    score: int
    grade: scoring.Grade
    applied_cap: str | None
    summary: Summary
    results: tuple[RuleResult, ...]
    bonuses: tuple[str, ...]
    limitations: tuple[str, ...]
    headers: tuple[tuple[str, str], ...]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class AnalysisService:
    """Orquesta un análisis completo."""

    def __init__(
        self,
        fetch: SiteFetcher,
        *,
        rules: Sequence[Rule] = DEFAULT_RULES,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        """Prepara el servicio.

        Args:
            fetch: Hace las peticiones a la web analizada.
            rules: Comprobaciones que se aplican, en el orden del informe.
            clock: Fecha actual en UTC. Solo se sustituye en tests.
        """
        self._fetch = fetch
        self._rules = tuple(rules)
        self._clock = clock

    async def analyze(self, raw_url: str) -> AnalysisReport:
        """Analiza las cabeceras de seguridad de una URL.

        Args:
            raw_url: URL tal como la escribió el usuario.

        Returns:
            El informe, sin guardar.

        Raises:
            InvalidURLError: Si la URL no cumple las reglas de formato.
            DestinationNotAllowedError: Si el destino no se permite.
            DNSResolutionError: Si el dominio no se puede resolver.
            ConnectionFailedError: Si no se obtiene respuesta de la web.
            TooManyRedirectsError: Si redirige demasiadas veces.
            FetchTimeoutError: Si se agota el tiempo.
        """
        url = validate_url(raw_url)
        site = await self._fetch(url)
        context = RuleContext(
            headers=site.response.headers,
            https=site.final_url.scheme == "https",
            http_check=site.http_check,
        )
        evaluated = (rule.evaluate(context) for rule in self._rules)
        results = tuple(
            replace(result, fixes=fixes_for(result, https=context.https))
            for result in evaluated
        )
        card = scoring.score_results(results, context)
        limitations = dict.fromkeys(
            text for result in results for text in result.limitations
        )
        return AnalysisReport(
            id=uuid4(),
            url=_without_query(url.url),
            final_url=_without_query(site.final_url.url),
            redirects=tuple(map(_without_query, site.redirects)),
            date=self._clock(),
            requests_made=site.requests_made,
            score=card.score,
            grade=card.grade,
            applied_cap=card.applied_cap,
            summary=_summarize(results),
            results=results,
            bonuses=tuple(scoring.BONUS_DESCRIPTIONS[b] for b in card.bonuses),
            limitations=tuple(limitations),
            headers=tuple(map(_safe_header, site.response.headers)),
        )


def _summarize(results: Sequence[RuleResult]) -> Summary:
    statuses = [result.status for result in results]
    return Summary(
        correct=statuses.count(Status.CORRECT),
        improvable=statuses.count(Status.IMPROVABLE),
        failed=statuses.count(Status.MISSING) + statuses.count(Status.RISK),
    )


def _without_query(url: str) -> str:
    """La query puede llevar tokens o datos personales (especificación 6.8)."""
    return urlsplit(url)._replace(query="", fragment="").geturl()


def _safe_header(header: tuple[str, str]) -> tuple[str, str]:
    name, value = header
    if name.lower() == "set-cookie":
        return name, redact_cookie(value)
    return header
