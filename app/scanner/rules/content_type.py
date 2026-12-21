"""Regla de X-Content-Type-Options."""

from app.scanner import scoring
from app.scanner.rules.base import RuleContext, RuleResult, Status

_NAME = "x-content-type-options"
_EXPLANATION = (
    "Evita que el navegador adivine el tipo de un archivo y ejecute como script algo "
    "que no lo es."
)
_RECOMMENDATION = "Envía: X-Content-Type-Options: nosniff."
_REFERENCE = (
    "https://developer.mozilla.org/es/docs/Web/HTTP/Reference/Headers/"
    "X-Content-Type-Options"
)


class ContentTypeOptionsRule:
    """Comprueba `X-Content-Type-Options: nosniff` (especificación 5.1)."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa el primer valor enviado, que es el que mira el navegador."""
        values = context.values(_NAME)
        value = ", ".join(values) if values else None
        correct = (value or "").split(",")[0].strip().lower() == "nosniff"
        return RuleResult(
            check=_NAME,
            status=Status.CORRECT if correct else Status.MISSING,
            value=value,
            points=0 if correct else scoring.NOSNIFF_MISSING,
            explanation=_EXPLANATION,
            recommendation="No hay que cambiar nada." if correct else _RECOMMENDATION,
            reference=_REFERENCE,
        )
