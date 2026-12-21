"""Regla de HTTPS: la web se sirve cifrada y `http://` lleva a `https://`."""

from app.scanner import scoring
from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status

_EXPLANATION = (
    "HTTPS cifra la comunicación y asegura que la web es quien dice ser; sin él, "
    "cualquiera en el camino puede leer o modificar lo que se envía."
)
_REFERENCE = (
    "https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/"
    "Transport_Layer_Security"
)


class HttpsRule:
    """Comprueba HTTPS y la redirección desde `http://` (especificación 5.1)."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa la URL final y lo que hace la versión `http://`."""
        if not context.https:
            return self._result(
                Status.MISSING,
                scoring.NO_HTTPS,
                "Instala un certificado (por ejemplo, de Let's Encrypt), sirve la web "
                "por HTTPS y redirige todo http:// a https://.",
            )
        if context.http_check is HttpCheck.NO_REDIRECT:
            return self._result(
                Status.IMPROVABLE,
                scoring.HTTP_NOT_REDIRECTED,
                "Redirige la versión http:// a https:// con un código 301.",
            )
        explanation = _EXPLANATION
        if context.http_check is HttpCheck.NO_RESPONSE:
            explanation += (
                " La web no responde en el puerto 80, así que no hay versión "
            )
            explanation += "sin cifrar."
        return self._result(
            Status.CORRECT, 0, "No hay que cambiar nada.", explanation=explanation
        )

    def _result(
        self,
        status: Status,
        points: int,
        recommendation: str,
        *,
        explanation: str = _EXPLANATION,
    ) -> RuleResult:
        return RuleResult(
            check="https",
            status=status,
            value=None,
            points=points,
            explanation=explanation,
            recommendation=recommendation,
            reference=_REFERENCE,
        )
