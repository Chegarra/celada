"""Regla de las cookies (especificación 5.1 y 5.4).

Los valores de las cookies pueden ser identificadores de sesión, así que **nunca**
salen de aquí: el resultado solo conserva nombres y atributos conocidos.
"""

from dataclasses import dataclass

from app.scanner import scoring
from app.scanner.rules.base import Bonus, RuleContext, RuleResult, Status

_NAME = "cookies"
_HIDDEN = "[oculto]"
_EXPLANATION = (
    "Secure, HttpOnly y SameSite protegen las cookies: que no viajen sin cifrar, que "
    "no las lea JavaScript y que otras webs no puedan usarlas en tu nombre."
)
_REFERENCE = (
    "https://developer.mozilla.org/es/docs/Web/HTTP/Reference/Headers/Set-Cookie"
)
# Lo que se conserva al mostrar una cookie; cualquier otra cosa podría ser un secreto.
_KNOWN_ATTRIBUTES = frozenset(
    {"secure", "httponly", "samesite", "path", "domain", "expires", "max-age",
     "partitioned", "priority"}
)  # fmt: skip
_SAME_SITE_VALUES = frozenset({"strict", "lax", "none"})


@dataclass(frozen=True)
class _Cookie:
    name: str
    attributes: dict[str, str]

    @property
    def has_same_site(self) -> bool:
        return self.attributes.get("samesite", "").lower() in _SAME_SITE_VALUES

    @property
    def has_host_prefix(self) -> bool:
        """Prefijo `__Host-` cumpliendo lo que exige el navegador para aceptarlo."""
        return (
            self.name.lower().startswith("__host-")
            and "secure" in self.attributes
            and self.attributes.get("path") == "/"
            and "domain" not in self.attributes
        )


class CookiesRule:
    """Comprueba cada `Set-Cookie` de la respuesta final."""

    def evaluate(self, context: RuleContext) -> RuleResult:
        """Suma lo que resta cada cookie, con un máximo para toda la regla."""
        headers = context.values("set-cookie")
        if not headers:
            return _result(
                Status.INFORMATIVE, None, 0, "La respuesta no envía cookies."
            )
        cookies = [_parse(header) for header in headers]
        value = "\n".join(redact_cookie(header) for header in headers)

        # Sin HTTPS no se pide `Secure`: la web no podría usar la cookie.
        without_secure = [
            c for c in cookies if context.https and "secure" not in c.attributes
        ]
        without_http_only = [c for c in cookies if "httponly" not in c.attributes]
        without_same_site = [c for c in cookies if not c.has_same_site]
        # Por `Secure` y `HttpOnly` se resta una sola vez por cookie.
        insecure = len({id(c) for c in (*without_secure, *without_http_only)})
        points = min(
            scoring.COOKIES_MAX,
            insecure * scoring.COOKIE_INSECURE
            + len(without_same_site) * scoring.COOKIE_WITHOUT_SAMESITE,
        )

        if insecure:
            status = Status.RISK
        elif without_same_site:
            status = Status.IMPROVABLE
        else:
            status = Status.CORRECT
        advice = [
            f"Añade {attribute} a: {_names(affected)}."
            for attribute, affected in (
                ("Secure", without_secure),
                ("HttpOnly", without_http_only),
                ("SameSite", without_same_site),
            )
            if affected
        ]
        host_prefix = context.https and any(c.has_host_prefix for c in cookies)
        return _result(
            status,
            value,
            points,
            " ".join(advice) or "No hay que cambiar nada.",
            bonuses=(Bonus.HOST_COOKIE_PREFIX,) if host_prefix else (),
        )


def redact_cookie(header: str) -> str:
    """Una cabecera `Set-Cookie` sin su valor, apta para mostrar y guardar.

    Args:
        header: Valor de la cabecera tal como llegó.

    Returns:
        El nombre y los atributos conocidos, con el valor sustituido.
    """
    pair, *attributes = header.split(";")
    name, separator, _ = pair.partition("=")
    # Sin `=`, todo el par es el valor de una cookie sin nombre.
    shown = [f"{name.strip()}={_HIDDEN}" if separator else _HIDDEN]
    shown += [
        attribute.strip()
        for attribute in attributes
        if attribute.partition("=")[0].strip().lower() in _KNOWN_ATTRIBUTES
    ]
    return "; ".join(shown)


def _names(cookies: list[_Cookie]) -> str:
    return ", ".join(cookie.name or "(sin nombre)" for cookie in cookies)


def _parse(header: str) -> _Cookie:
    """Nombre y atributos; de un atributo repetido manda el último."""
    pair, *parts = header.split(";")
    name, separator, _ = pair.partition("=")
    attributes: dict[str, str] = {}
    for part in parts:
        key, _, argument = part.partition("=")
        attributes[key.strip().lower()] = argument.strip()
    return _Cookie(name.strip() if separator else "", attributes)


def _result(
    status: Status,
    value: str | None,
    points: int,
    recommendation: str,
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
