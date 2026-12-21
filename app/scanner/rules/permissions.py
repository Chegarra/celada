"""Regla de Permissions-Policy."""

from app.scanner import scoring
from app.scanner.rules.base import RuleContext, RuleResult, Status

_NAME = "permissions-policy"
_EXPLANATION = (
    "Limita qué funciones del navegador (cámara, micrófono, ubicación…) pueden usar "
    "tu web y los contenidos que incrusta."
)
_RECOMMENDATION = (
    "Desactiva lo que no uses, por ejemplo: "
    "Permissions-Policy: camera=(), microphone=(), geolocation=()."
)
_REFERENCE = (
    "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/"
    "Permissions-Policy"
)


class PermissionsPolicyRule:
    """Comprueba que exista `Permissions-Policy` (especificación 5.1)."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa si la respuesta final envía la cabecera con algún valor."""
        values = context.values(_NAME)
        value = ", ".join(values) if values else None
        present = bool(value and value.strip())
        return RuleResult(
            check=_NAME,
            status=Status.CORRECT if present else Status.MISSING,
            value=value,
            points=0 if present else scoring.PERMISSIONS_POLICY_MISSING,
            explanation=_EXPLANATION,
            recommendation="No hay que cambiar nada." if present else _RECOMMENDATION,
            reference=_REFERENCE,
        )
