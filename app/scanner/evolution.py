"""Comparación de un análisis con el anterior de la misma URL (especificación 4.3).

La evolución no se guarda: se calcula al leer, a partir de dos informes que no
cambian. Así un informe guardado nunca se modifica.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from app.scanner.report import AnalysisReport
from app.scanner.repository import AnalysisRepository
from app.scanner.rules.base import RuleResult, Status
from app.scanner.scoring import Grade


class Trend(StrEnum):
    """Hacia dónde ha cambiado una comprobación, con el texto que ve el usuario."""

    IMPROVED = "mejora"
    WORSENED = "empeora"


@dataclass(frozen=True)
class Change:
    """Una comprobación que ahora resta más o menos puntos que antes.

    Attributes:
        check: Identificador de la comprobación.
        trend: Si resta menos puntos (mejora) o más (empeora).
        previous_status: Estado anterior, o `None` si la comprobación no existía.
        status: Estado actual, o `None` si la comprobación ya no existe.
        previous_points: Puntos restados antes.
        points: Puntos restados ahora.
    """

    check: str
    trend: Trend
    previous_status: Status | None
    status: Status | None
    previous_points: int
    points: int


@dataclass(frozen=True)
class Evolution:
    """Qué ha cambiado desde el análisis anterior de la misma URL.

    Attributes:
        previous_id: Identificador del análisis anterior.
        previous_grade: Nota anterior.
        previous_score: Puntuación anterior.
        previous_date: Fecha del análisis anterior, en UTC.
        changes: Comprobaciones que han mejorado o empeorado.
    """

    previous_id: UUID
    previous_grade: Grade
    previous_score: int
    previous_date: datetime
    changes: tuple[Change, ...]


def compare(current: AnalysisReport, previous: AnalysisReport) -> Evolution:
    """Compara un informe con el anterior.

    Una comprobación cambia si resta distinto número de puntos. Una que no existía
    (o que ya no existe) se compara como si restara 0. Van primero las del informe
    actual, en su orden, y después las que han desaparecido.

    Args:
        current: El informe más reciente.
        previous: El análisis anterior de la misma URL.

    Returns:
        La evolución entre los dos.
    """
    before = {result.check: result for result in previous.results}
    now = {result.check: result for result in current.results}
    changes = (
        *(_change(now[name], before.get(name)) for name in now),
        *(_removed(result) for name, result in before.items() if name not in now),
    )
    return Evolution(
        previous_id=previous.id,
        previous_grade=previous.grade,
        previous_score=previous.score,
        previous_date=previous.date,
        changes=tuple(change for change in changes if change is not None),
    )


def _change(result: RuleResult, old: RuleResult | None) -> Change | None:
    previous_points = old.points if old else 0
    return _build(
        result.check,
        old.status if old else None,
        result.status,
        previous_points,
        result.points,
    )


def _removed(old: RuleResult) -> Change | None:
    return _build(old.check, old.status, None, old.points, 0)


def _build(
    check: str,
    previous_status: Status | None,
    status: Status | None,
    previous_points: int,
    points: int,
) -> Change | None:
    if points == previous_points:
        return None
    trend = Trend.IMPROVED if points < previous_points else Trend.WORSENED
    return Change(check, trend, previous_status, status, previous_points, points)


async def evolution_of(
    report: AnalysisReport, repository: AnalysisRepository
) -> Evolution | None:
    """Evolución de un informe, o `None` si es el primero de su URL.

    Args:
        report: El informe, guardado o a punto de guardarse.
        repository: De dónde sale el análisis anterior.
    """
    previous = await repository.previous(report)
    return compare(report, previous) if previous else None
