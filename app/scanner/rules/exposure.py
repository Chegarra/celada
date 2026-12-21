"""Regla de exposición de información (especificación 5.1)."""

import re

from app.scanner import scoring
from app.scanner.rules.base import RuleContext, RuleResult, Status

_NAME = "information-exposure"
_EXPLANATION = (
    "Decir qué programas y versiones usa el servidor ayuda a quien busca fallos "
    "conocidos con los que atacarlo."
)
_REFERENCE = "https://developer.mozilla.org/es/docs/Web/HTTP/Reference/Headers/Server"
# Cabeceras que delatan tecnología. `Server` solo resta si además dice la versión.
_HEADERS = ("Server", "X-Powered-By", "X-AspNet-Version", "X-AspNetMvc-Version")
# `nginx/1.2`, `nginx/1` o `Jetty(9.4)`; no `AmazonS3` ni `ECS (dcb/7F83)`.
_VERSION = re.compile(r"/v?\d+(?![0-9a-z])|\d+\.\d+", re.IGNORECASE)


class ExposureRule:
    """Comprueba que la respuesta no anuncie versiones ni tecnologías."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Resta una vez por cada cabecera que expone algo, con un máximo."""
        sent: list[str] = []
        exposing: list[str] = []
        for name in _HEADERS:
            values = [value for value in context.values(name) if value.strip()]
            sent += [f"{name}: {value}" for value in values]
            if any(name != "Server" or _VERSION.search(value) for value in values):
                exposing.append(name)

        points = min(scoring.EXPOSURE_MAX, len(exposing) * scoring.VERSION_EXPOSED)
        recommendation = "No hay que cambiar nada."
        if exposing:
            recommendation = (
                f"Quita de las respuestas {', '.join(exposing)}, o al menos la "
                "versión. En nginx, por ejemplo: server_tokens off;"
            )
        return RuleResult(
            check=_NAME,
            status=Status.RISK if exposing else Status.CORRECT,
            value="\n".join(sent) or None,
            points=points,
            explanation=_EXPLANATION,
            recommendation=recommendation,
            reference=_REFERENCE,
        )
