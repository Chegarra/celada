"""Puntuación: pesos, umbrales de nota, topes y bonus (especificación 5).

Es el único sitio donde se ajusta cuánto resta cada fallo. Las reglas toman de aquí
sus pesos. Son una propuesta inicial que se revisará al calibrar (5.7).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.scanner.rules.base import Bonus, RuleContext, RuleResult

MAX_SCORE = 100

# Puntos que resta cada fallo (especificación 5.1).
NO_HTTPS = 30
HTTP_NOT_REDIRECTED = 5
HSTS_MISSING = 20
HSTS_WEAK = 5
CSP_MISSING = 25
CSP_WEAK = 10
CLICKJACKING_UNPROTECTED = 15
NOSNIFF_MISSING = 5
REFERRER_MISSING = 5
REFERRER_UNSAFE = 5
REFERRER_WEAK = 2
PERMISSIONS_POLICY_MISSING = 5
COOKIE_WITHOUT_SAMESITE = 2
COOKIE_INSECURE = 5
COOKIES_MAX = 15
VERSION_EXPOSED = 5
EXPOSURE_MAX = 10


class Grade(StrEnum):
    """Nota, de mejor a peor."""

    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"
    F = "F"


# Puntuación mínima de cada nota; por debajo de la última, F.
_THRESHOLDS = (
    (90, Grade.A),
    (75, Grade.B),
    (60, Grade.C),
    (45, Grade.D),
    (30, Grade.E),
)
_BEST_FIRST = tuple(Grade)

BONUS_DESCRIPTIONS = {
    Bonus.HSTS_PRELOAD: "HSTS con «preload».",
    Bonus.HOST_COOKIE_PREFIX: "Cookies con el prefijo «__Host-».",
    Bonus.COOP_SAME_ORIGIN: "Cross-Origin-Opener-Policy: same-origin.",
}


@dataclass(frozen=True)
class GradeCap:
    """Fallo tan grave que limita la nota, aunque el resto esté bien.

    Attributes:
        max_grade: La mejor nota posible si se cumple la condición.
        reason: Texto que se muestra en el informe.
        applies: Condición sobre lo observado en el análisis.
    """

    max_grade: Grade
    reason: str
    applies: Callable[[RuleContext], bool]


CAPS = (
    GradeCap(Grade.D, "Sin HTTPS: nota máxima D", lambda context: not context.https),
)


@dataclass(frozen=True)
class ScoreCard:
    """Puntuación de un análisis.

    Attributes:
        score: De 0 a 100.
        grade: Nota, después de los topes.
        applied_cap: Motivo del tope que ha bajado la nota, o `None`.
        bonuses: Buenas prácticas detectadas, sin repetir.
    """

    score: int
    grade: Grade
    applied_cap: str | None
    bonuses: tuple[Bonus, ...]


def score_results(results: Sequence[RuleResult], context: RuleContext) -> ScoreCard:
    """Calcula la puntuación y la nota a partir de los resultados de las reglas."""
    score = max(0, MAX_SCORE - sum(result.points for result in results))
    grade = next((grade for minimum, grade in _THRESHOLDS if score >= minimum), Grade.F)
    applied_cap = None
    for cap in CAPS:
        lowers = _BEST_FIRST.index(cap.max_grade) > _BEST_FIRST.index(grade)
        if lowers and cap.applies(context):
            grade, applied_cap = cap.max_grade, cap.reason
    bonuses = dict.fromkeys(bonus for result in results for bonus in result.bonuses)
    return ScoreCard(score, grade, applied_cap, tuple(bonuses))
