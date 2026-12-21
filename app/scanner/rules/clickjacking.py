"""Regla de protección contra clickjacking.

Si una CSP define `frame-ancestors`, el navegador ignora `X-Frame-Options`, así que
solo se mira la directiva (especificación 5.1).
"""

from app.scanner import scoring
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.csp import ANY_HOST, parse_policies

_EXPLANATION = (
    "Impide que otra web muestre la tuya dentro de un marco invisible para engañar a "
    "quien la visita y que haga clic donde no quiere (clickjacking)."
)
_RECOMMENDATION = (
    "Envía: Content-Security-Policy: frame-ancestors 'none' (o 'self' si tu web se "
    "enmarca a sí misma) y, para navegadores antiguos, X-Frame-Options: DENY."
)
_OPEN_ANCESTORS = (
    "Tu frame-ancestors permite enmarcar la web desde cualquier sitio y, además, "
    "hace que el navegador ignore X-Frame-Options. Limítalo a 'none' o 'self'."
)
_REFERENCE = (
    "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/"
    "Content-Security-Policy/frame-ancestors"
)


class ClickjackingRule:
    """Comprueba `frame-ancestors` y `X-Frame-Options` (especificación 5.1)."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa la protección que aplicaría el navegador."""
        ancestors = [
            policy["frame-ancestors"]
            for policy in parse_policies(context.values("content-security-policy"))
            if "frame-ancestors" in policy
        ]
        if ancestors:
            value = ", ".join(
                " ".join(("frame-ancestors", *sources)) for sources in ancestors
            )
            # Las políticas se aplican a la vez: basta con que una lo restrinja.
            if any(ANY_HOST.isdisjoint(sources) for sources in ancestors):
                return _result(Status.CORRECT, value)
            return _result(Status.MISSING, value, _OPEN_ANCESTORS)

        headers = context.values("x-frame-options")
        header = ", ".join(headers) if headers else None
        # `ALLOW-FROM` está obsoleto: los navegadores lo ignoran.
        options = {option.strip().lower() for option in (header or "").split(",")}
        if options & {"deny", "sameorigin"}:
            return _result(Status.CORRECT, header)
        return _result(Status.MISSING, header, _RECOMMENDATION)


def _result(
    status: Status, value: str | None, recommendation: str = "No hay que cambiar nada."
) -> RuleResult:
    return RuleResult(
        check="clickjacking",
        status=status,
        value=value,
        points=0 if status is Status.CORRECT else scoring.CLICKJACKING_UNPROTECTED,
        explanation=_EXPLANATION,
        recommendation=recommendation,
        reference=_REFERENCE,
    )
