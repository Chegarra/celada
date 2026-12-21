"""Correcciones listas para copiar, por servidor."""

from app.scanner.fixes.nginx import nginx_fix
from app.scanner.rules.base import RuleResult


def fixes_for(result: RuleResult, *, https: bool) -> dict[str, str]:
    """Correcciones de un resultado, por servidor. Vacío si no resta puntos.

    Args:
        result: Resultado de una regla.
        https: Si la web se sirve por HTTPS.
    """
    if not result.points:
        return {}
    fix = nginx_fix(result, https=https)
    return {"nginx": fix} if fix else {}
