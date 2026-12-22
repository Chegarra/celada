"""Informe de un análisis (especificación 4.3)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from app.scanner.rules.base import RuleResult
from app.scanner.scoring import Grade


@dataclass(frozen=True)
class Summary:
    """Cuántas comprobaciones hay de cada clase. Las informativas no cuentan."""

    correct: int
    improvable: int
    failed: int


@dataclass(frozen=True)
class AnalysisReport:
    """Informe de un análisis.

    Solo puede contener lo que se puede guardar (especificación 6.8): las URLs van
    sin query ni fragmento, las cookies sin valor y la fecha en UTC.

    Attributes:
        id: Identificador del análisis.
        url: URL pedida.
        final_url: URL que ha dado la respuesta evaluada.
        redirects: URLs visitadas después de la pedida, en orden.
        date: Momento del análisis, en UTC con zona horaria.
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
    grade: Grade
    applied_cap: str | None
    summary: Summary
    results: tuple[RuleResult, ...]
    bonuses: tuple[str, ...]
    limitations: tuple[str, ...]
    headers: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        """Rechaza lo que no se podría guardar: otra zona horaria o una query."""
        if self.date.utcoffset() != timedelta(0):
            raise ValueError("La fecha del informe debe estar en UTC.")
        for url in (self.url, self.final_url, *self.redirects):
            if "?" in url or "#" in url:
                raise ValueError("Las URLs del informe van sin query ni fragmento.")
