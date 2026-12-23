"""Caché y límite por dominio alrededor del análisis (especificación 6.3).

Orden: validar la URL, mirar la caché, gastar el cupo del dominio y analizar. Un
acierto de caché no hace peticiones, así que no gasta cupo.
"""

from dataclasses import dataclass
from typing import Protocol

from app.scanner.errors import RateLimitedError
from app.scanner.limits import ReportCache, SlidingWindowLimiter, cache_key
from app.scanner.report import AnalysisReport
from app.scanner.url_guard import validate_url


class Analyzer(Protocol):
    """Quien hace un análisis completo: `AnalysisService`."""

    async def analyze(self, raw_url: str) -> AnalysisReport:
        """Analiza una URL y devuelve su informe, sin guardar."""
        ...


@dataclass(frozen=True)
class Outcome:
    """Resultado de pedir un análisis.

    Attributes:
        report: El informe, nuevo o de la caché.
        from_cache: Si salió de la caché (no se hicieron peticiones).
        key: Clave de caché de la URL completa.
    """

    report: AnalysisReport
    from_cache: bool
    key: str


class AnalysisGuard:
    """Aplica la caché y el límite por dominio a los análisis."""

    def __init__(
        self, cache: ReportCache, target_limiter: SlidingWindowLimiter
    ) -> None:
        """Crea el guardián.

        Args:
            cache: Informes recientes.
            target_limiter: Análisis reales por dominio de destino.
        """
        self._cache = cache
        self._targets = target_limiter

    async def analyze(self, service: Analyzer, raw_url: str) -> Outcome:
        """Devuelve el informe de la caché o hace un análisis nuevo.

        El informe nuevo no entra en la caché hasta que se llame a `remember`, una
        vez guardado: la caché nunca debe apuntar a un informe que no existe.

        Args:
            service: Quien hace el análisis.
            raw_url: URL tal como la escribió el usuario.

        Raises:
            InvalidURLError: Si la URL no es válida.
            RateLimitedError: Si el dominio ya ha recibido demasiados análisis.
            ScannerError: Cualquier error del propio análisis.
        """
        url = validate_url(raw_url)
        key = cache_key(url.url)
        cached = self._cache.get(key)
        if cached is not None:
            return Outcome(cached, True, key)
        retry_after = self._targets.hit(url.host)
        if retry_after is not None:
            raise RateLimitedError("target", retry_after)
        return Outcome(await service.analyze(raw_url), False, key)

    def remember(self, outcome: Outcome) -> None:
        """Guarda en la caché un informe nuevo ya guardado en la base de datos."""
        if not outcome.from_cache:
            self._cache.put(outcome.key, outcome.report)
