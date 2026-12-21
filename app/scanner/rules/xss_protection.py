"""Regla de X-XSS-Protection: cabecera obsoleta, nunca resta (especificación 5.1)."""

from app.scanner.rules.base import RuleContext, RuleResult, Status

_NAME = "x-xss-protection"
_EXPLANATION = (
    "Es una cabecera obsoleta: activaba un filtro de XSS que los navegadores actuales "
    "han retirado y que podía crear fallos nuevos. La protección real es la CSP."
)
_REFERENCE = (
    "https://developer.mozilla.org/es/docs/Web/HTTP/Reference/Headers/X-XSS-Protection"
)


class XssProtectionRule:
    """Informa si la web sigue activando el filtro antiguo."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Está bien si no se envía o si vale `0`."""
        values = context.values(_NAME)
        value = ", ".join(values) if values else None
        disabled = value is None or value.strip() == "0"
        return RuleResult(
            check=_NAME,
            status=Status.CORRECT if disabled else Status.INFORMATIVE,
            value=value,
            points=0,
            explanation=_EXPLANATION,
            recommendation=(
                "No hay que cambiar nada."
                if disabled
                else "Quítala o envía: X-XSS-Protection: 0."
            ),
            reference=_REFERENCE,
        )
