"""Exportación del informe como un archivo HTML autocontenido (especificación 6.7).

Los valores de las cabeceras analizadas son contenido no fiable. Por eso:

- Jinja2 escapa todo lo que se escribe (`autoescape`), y una variable que falte es
  un error en lugar de un hueco silencioso.
- Lo único que se escribe sin escapar es la hoja de estilos, un archivo propio.
- El archivo no lleva scripts ni carga nada de fuera, y su CSP en `<meta>` lo
  impone: `default-src 'none'` y solo ese bloque de estilos, por su hash.
"""

import base64
import hashlib
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.schemas import AnalysisResponse

_TEMPLATES = Path(__file__).parent / "templates"
_CSS = (_TEMPLATES / "informe.css").read_text(encoding="utf-8")
_STYLE_HASH = base64.b64encode(hashlib.sha256(_CSS.encode()).digest()).decode()
_CSP = (
    "default-src 'none'; "
    f"style-src 'sha256-{_STYLE_HASH}'; "
    "base-uri 'none'; "
    "form-action 'none'"
)
_ENVIRONMENT = Environment(
    loader=FileSystemLoader(_TEMPLATES),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_html(report: AnalysisResponse) -> str:
    """Genera el informe como un documento HTML completo.

    Args:
        report: El informe tal como lo devuelve la API.

    Returns:
        El HTML, listo para descargar.
    """
    return _ENVIRONMENT.get_template("informe.html").render(
        r=report, css=_CSS, csp=_CSP
    )
