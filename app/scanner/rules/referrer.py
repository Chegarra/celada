"""Regla de Referrer-Policy.

Como en el navegador, de una lista de valores manda el último que reconoce; los
desconocidos se ignoran.
"""

from app.scanner import scoring
from app.scanner.rules.base import RuleContext, RuleResult, Status

_NAME = "referrer-policy"
_EXPLANATION = (
    "Controla cuánto de la dirección de tu página se cuenta a las webs a las que "
    "enlazas o de las que cargas recursos."
)
_RECOMMENDATION = "Envía: Referrer-Policy: strict-origin-when-cross-origin."
_REFERENCE = (
    "https://developer.mozilla.org/es/docs/Web/HTTP/Reference/Headers/Referrer-Policy"
)

_CORRECT = (Status.CORRECT, 0)
_WEAK = (Status.IMPROVABLE, scoring.REFERRER_WEAK)
# Todos los valores que reconoce el navegador (especificación 5.1).
_POLICIES = {
    "no-referrer": _CORRECT,
    "same-origin": _CORRECT,
    "strict-origin": _CORRECT,
    "strict-origin-when-cross-origin": _CORRECT,
    "no-referrer-when-downgrade": _WEAK,
    "origin": _WEAK,
    "origin-when-cross-origin": _WEAK,
    "unsafe-url": (Status.RISK, scoring.REFERRER_UNSAFE),
}


class ReferrerPolicyRule:
    """Comprueba `Referrer-Policy` (especificación 5.1)."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa la política que aplicaría el navegador."""
        values = context.values(_NAME)
        value = ", ".join(values) if values else None
        tokens = [token.strip().lower() for token in (value or "").split(",")]
        policy = next((t for t in reversed(tokens) if t in _POLICIES), None)
        status, points = (
            (Status.MISSING, scoring.REFERRER_MISSING)
            if policy is None
            else _POLICIES[policy]
        )
        return RuleResult(
            check=_NAME,
            status=status,
            value=value,
            points=points,
            explanation=_EXPLANATION,
            recommendation=_RECOMMENDATION if points else "No hay que cambiar nada.",
            reference=_REFERENCE,
        )
