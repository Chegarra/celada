"""Regla de Strict-Transport-Security (HSTS).

El valor se interpreta como lo hace un navegador (RFC 6797): solo cuenta la primera
cabecera, y si está mal formada se ignora entera, que es lo mismo que no tenerla.
"""

from app.scanner import scoring
from app.scanner.rules.base import Bonus, RuleContext, RuleResult, Status

# Mínimo recomendado de `max-age`: 180 días en segundos (especificación 5.1).
MIN_MAX_AGE = 15_552_000

_NAME = "strict-transport-security"
_EXPLANATION = (
    "HSTS obliga al navegador a usar siempre HTTPS con tu web, incluso si alguien "
    "escribe o enlaza la versión http://."
)
_RECOMMENDATION = (
    "Envía: Strict-Transport-Security: max-age=31536000; includeSubDomains. "
    "Antes de añadir includeSubDomains, comprueba que todos los subdominios usan HTTPS."
)
_REFERENCE = (
    "https://developer.mozilla.org/es/docs/Web/HTTP/Reference/Headers/"
    "Strict-Transport-Security"
)


class HstsRule:
    """Comprueba HSTS (especificación 5.1) y el bonus de `preload` (5.4)."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa la primera cabecera HSTS de la respuesta final."""
        values = context.values(_NAME)
        value = values[0] if values else None
        if not context.https:
            return _result(
                Status.INFORMATIVE,
                value,
                0,
                "Primero sirve la web por HTTPS: sin él, el navegador ignora HSTS.",
            )
        if value is None:
            return _result(Status.MISSING, value, scoring.HSTS_MISSING)

        directives = _parse(value)
        max_age = _max_age(directives) if directives is not None else None
        if directives is None or max_age is None or max_age == 0:
            return _result(
                Status.MISSING,
                value,
                scoring.HSTS_MISSING,
                "El valor enviado no activa la protección (está mal formado o tiene "
                f"max-age=0). {_RECOMMENDATION}",
            )
        if max_age < MIN_MAX_AGE or "includesubdomains" not in directives:
            return _result(Status.IMPROVABLE, value, scoring.HSTS_WEAK)
        bonuses = (Bonus.HSTS_PRELOAD,) if "preload" in directives else ()
        return _result(
            Status.CORRECT, value, 0, "No hay que cambiar nada.", bonuses=bonuses
        )


def _parse(value: str) -> dict[str, str] | None:
    """Directivas en minúsculas con su valor, o `None` si hay alguna repetida."""
    directives: dict[str, str] = {}
    for part in value.split(";"):
        name, _, argument = part.partition("=")
        name = name.strip().lower()
        if not name:
            continue
        if name in directives:
            return None
        directives[name] = argument.strip().strip('"')
    return directives


def _max_age(directives: dict[str, str]) -> int | None:
    """Segundos de `max-age`, o `None` si falta o no es un número."""
    seconds = directives.get("max-age", "")
    if not (seconds.isascii() and seconds.isdigit()):
        return None
    # `int` rechaza miles de cifras; para la regla, 18 ya son «más que suficiente».
    return int(seconds.lstrip("0")[:18] or "0")


def _result(
    status: Status,
    value: str | None,
    points: int,
    recommendation: str = _RECOMMENDATION,
    *,
    bonuses: tuple[Bonus, ...] = (),
) -> RuleResult:
    return RuleResult(
        check=_NAME,
        status=status,
        value=value,
        points=points,
        explanation=_EXPLANATION,
        recommendation=recommendation,
        reference=_REFERENCE,
        bonuses=bonuses,
    )
