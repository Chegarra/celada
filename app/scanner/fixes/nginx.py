"""Configuración de nginx que corrige cada comprobación fallida.

Los valores de las cabeceras son los mismos que propone la recomendación de cada
regla. Llevan `always` para que se envíen también en las páginas de error.
"""

from app.scanner.rules.base import RuleResult, Status

_REDIRECT = """server {
    listen 80;
    server_name tu-dominio.com;
    return 301 https://$host$request_uri;
}"""

_ENABLE_HTTPS = f"""# Necesitas un certificado; con Let's Encrypt y certbot es gratis.
server {{
    listen 443 ssl;
    server_name tu-dominio.com;
    ssl_certificate /ruta/a/fullchain.pem;
    ssl_certificate_key /ruta/a/privkey.pem;
}}
{_REDIRECT}"""

_TECHNOLOGY_HEADERS = ("X-Powered-By", "X-AspNet-Version", "X-AspNetMvc-Version")


def _add_header(name: str, value: str) -> str:
    return f'add_header {name} "{value}" always;'


_HEADERS = {
    "strict-transport-security": _add_header(
        "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
    ),
    "content-security-policy": "# Ajusta los orígenes a tu web antes de aplicarlo.\n"
    + _add_header(
        "Content-Security-Policy",
        "default-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'",
    ),
    "clickjacking": "\n".join(
        (
            _add_header("Content-Security-Policy", "frame-ancestors 'none'"),
            _add_header("X-Frame-Options", "DENY"),
        )
    ),
    "x-content-type-options": _add_header("X-Content-Type-Options", "nosniff"),
    "referrer-policy": _add_header(
        "Referrer-Policy", "strict-origin-when-cross-origin"
    ),
    "permissions-policy": _add_header(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    ),
    "information-exposure": "\n".join(
        (
            "server_tokens off;",
            *(
                f"{module}_hide_header {name};"
                for module in ("proxy", "fastcgi")
                for name in _TECHNOLOGY_HEADERS
            ),
        )
    ),
}


def nginx_fix(result: RuleResult, *, https: bool) -> str | None:
    """Configuración que corrige un resultado.

    Args:
        result: Resultado de una regla que ha restado puntos.
        https: Si la web se sirve por HTTPS.

    Returns:
        El fragmento listo para copiar, o `None` si no hay ninguno.
    """
    if result.check == "https":
        return _ENABLE_HTTPS if result.status is Status.MISSING else _REDIRECT
    if result.check == "cookies":
        # Con `Secure`, una web sin HTTPS se quedaría sin sus cookies.
        flags = "secure httponly" if https else "httponly"
        return (
            "# Si nginx hace de proxy (1.19.3 o posterior); si no, en tu aplicación.\n"
            f"proxy_cookie_flags ~ {flags} samesite=lax;"
        )
    return _HEADERS.get(result.check)
