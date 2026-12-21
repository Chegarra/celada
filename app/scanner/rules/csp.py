"""Regla de Content-Security-Policy (CSP).

Una debilidad solo es efectiva si **todas** las políticas enviadas la permiten,
porque el navegador las aplica a la vez (especificación 5.2).
"""

import re
from collections.abc import Sequence

from app.scanner import scoring
from app.scanner.rules.base import RuleContext, RuleResult, Status

_NAME = "content-security-policy"
_REPORT_ONLY = "content-security-policy-report-only"
_EXPLANATION = (
    "La CSP le dice al navegador de dónde puede cargar scripts y otros recursos, y "
    "es la principal defensa contra la inyección de código (XSS)."
)
_NEUTRALIZED = (
    "Tu 'unsafe-inline' no resta: los navegadores modernos lo ignoran porque hay un "
    "nonce, un hash o 'strict-dynamic'."
)
_EXAMPLE = (
    "Envía, ajustando los orígenes a tu web: Content-Security-Policy: "
    "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'."
)
_REPORT_ONLY_MESSAGE = (
    "Tienes una CSP en modo prueba; actívala cuando hayas revisado los informes "
    "(cambia Content-Security-Policy-Report-Only por Content-Security-Policy)."
)
_META_LIMITATION = (
    "No se descarga el cuerpo de la página, así que una CSP definida en una "
    "etiqueta <meta> no se detecta."
)
_REFERENCE = "https://developer.mozilla.org/es/docs/Web/HTTP/Guides/CSP"

# Fuentes que permiten cargar código desde cualquier servidor.
_ANY_HOST = frozenset({"*", "http:", "https:", "http://*", "https://*"})
# Un nonce o un hash válidos; si están mal escritos, el navegador no los tiene en
# cuenta. La política llega aquí en minúsculas.
_NONCE_OR_HASH = re.compile(r"'(nonce|sha256|sha384|sha512)-[a-z0-9+/_-]+={0,2}'")

# Una política: cada directiva con sus fuentes.
Policy = dict[str, tuple[str, ...]]


class CspRule:
    """Comprueba la CSP (especificación 5.1 y 5.2)."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Evalúa en conjunto las políticas de la respuesta final."""
        values = context.values(_NAME)
        value = ", ".join(values) if values else None
        policies = parse_policies(values)
        if not policies:
            report_only = parse_policies(context.values(_REPORT_ONLY))
            return _result(
                Status.MISSING,
                value,
                scoring.CSP_MISSING,
                f"{_REPORT_ONLY_MESSAGE} {_EXAMPLE}" if report_only else _EXAMPLE,
                limitations=(_META_LIMITATION,),
            )

        explanation = _EXPLANATION
        if _neutralizes_inline(policies):
            explanation = f"{explanation} {_NEUTRALIZED}"
        problems = _problems(policies)
        if problems:
            return _result(
                Status.IMPROVABLE,
                value,
                scoring.CSP_WEAK,
                f"{' '.join(problems)} {_EXAMPLE}",
                explanation=explanation,
            )
        return _result(
            Status.CORRECT,
            value,
            0,
            "No hay que cambiar nada.",
            explanation=explanation,
        )


def parse_policies(values: Sequence[str]) -> tuple[Policy, ...]:
    """Políticas de una o varias cabeceras CSP, todo en minúsculas.

    Una coma separa políticas distintas. De una directiva repetida dentro de la
    misma política solo cuenta la primera, como en los navegadores.
    """
    policies: list[Policy] = []
    for text in (text for value in values for text in value.split(",")):
        policy: Policy = {}
        for directive in text.lower().split(";"):
            if parts := directive.split():
                policy.setdefault(parts[0], tuple(parts[1:]))
        if policy:
            policies.append(policy)
    return tuple(policies)


def _sources(policy: Policy, *directives: str) -> tuple[str, ...] | None:
    """Fuentes de la primera directiva presente, o `None` si no hay ninguna."""
    return next((policy[name] for name in directives if name in policy), None)


def _script_elements(policy: Policy) -> tuple[str, ...] | None:
    return _sources(policy, "script-src-elem", "script-src", "default-src")


def _script_attributes(policy: Policy) -> tuple[str, ...] | None:
    return _sources(policy, "script-src-attr", "script-src", "default-src")


def _ignores_inline(sources: tuple[str, ...]) -> bool:
    return "'strict-dynamic'" in sources or any(
        _NONCE_OR_HASH.fullmatch(source) for source in sources
    )


def _allows_inline(sources: tuple[str, ...] | None) -> bool:
    if sources is None:
        return True
    return "'unsafe-inline'" in sources and not _ignores_inline(sources)


def _allows_eval(sources: tuple[str, ...] | None) -> bool:
    return sources is None or "'unsafe-eval'" in sources


def _allows_any_host(sources: tuple[str, ...] | None) -> bool:
    if sources is None:
        return True
    return "'strict-dynamic'" not in sources and not _ANY_HOST.isdisjoint(sources)


def _allows_data(sources: tuple[str, ...] | None) -> bool:
    # Sin ninguna directiva no hace falta avisar: ya se dice que no hay límite.
    if sources is None:
        return True
    return "'strict-dynamic'" not in sources and "data:" in sources


def _neutralizes_inline(policies: tuple[Policy, ...]) -> bool:
    return any(
        "'unsafe-inline'" in sources and _ignores_inline(sources)
        for policy in policies
        for sources in (_script_elements(policy), _script_attributes(policy))
        if sources is not None
    )


def _restricts_objects(policy: Policy) -> bool:
    sources = _sources(policy, "object-src", "default-src")
    return sources is not None and _ANY_HOST.isdisjoint(sources)


def _problems(policies: tuple[Policy, ...]) -> list[str]:
    """Debilidades efectivas, ya redactadas para la recomendación."""
    problems: list[str] = []
    if all(
        _script_elements(policy) is None and _script_attributes(policy) is None
        for policy in policies
    ):
        problems.append("La política no limita los scripts: añade default-src.")
    else:
        if all(_allows_inline(_script_elements(p)) for p in policies) or all(
            _allows_inline(_script_attributes(p)) for p in policies
        ):
            problems.append(
                "Quita 'unsafe-inline' de los scripts o usa nonces o hashes."
            )
        if all(
            _allows_eval(_sources(p, "script-src", "default-src")) for p in policies
        ):
            problems.append("Quita 'unsafe-eval' de los scripts.")
        if all(_allows_any_host(_script_elements(p)) for p in policies):
            problems.append(
                "No permitas scripts de cualquier servidor (*, https: o http:)."
            )
        if all(_allows_data(_script_elements(p)) for p in policies):
            problems.append(
                "Quita data: de los scripts: permite inyectar código dentro de la URL."
            )
    if not any(_restricts_objects(policy) for policy in policies):
        problems.append("Restringe los complementos con object-src 'none'.")
    return problems


def _result(
    status: Status,
    value: str | None,
    points: int,
    recommendation: str,
    *,
    explanation: str = _EXPLANATION,
    limitations: tuple[str, ...] = (),
) -> RuleResult:
    return RuleResult(
        check=_NAME,
        status=status,
        value=value,
        points=points,
        explanation=explanation,
        recommendation=recommendation,
        reference=_REFERENCE,
        limitations=limitations,
    )
