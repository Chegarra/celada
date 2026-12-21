"""Regla de Cross-Origin-Opener-Policy: informativa, con bonus (especificación 5.4)."""

from app.scanner.rules.base import Bonus, RuleContext, RuleResult, Status

_NAME = "cross-origin-opener-policy"
_EXPLANATION = (
    "COOP aísla tu página de las ventanas de otras webs que la abren o que ella abre."
)
_REFERENCE = (
    "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/"
    "Cross-Origin-Opener-Policy"
)


class CoopRule:
    """Reconoce `Cross-Origin-Opener-Policy: same-origin`, sin restar nunca."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa la cabecera; repetida, el navegador no la entiende."""
        values = context.values(_NAME)
        value = ", ".join(values) if values else None
        isolated = (value or "").split(";")[0].strip().lower() == "same-origin"
        return RuleResult(
            check=_NAME,
            status=Status.INFORMATIVE,
            value=value,
            points=0,
            explanation=_EXPLANATION,
            recommendation=(
                "No hay que cambiar nada."
                if isolated
                else "Opcional: Cross-Origin-Opener-Policy: same-origin."
            ),
            reference=_REFERENCE,
            bonuses=(Bonus.COOP_SAME_ORIGIN,) if isolated else (),
        )
