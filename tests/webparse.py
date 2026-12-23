"""Ayudas para comprobar los archivos de la página web (HTML, CSS y contraste)."""

import re
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).parent.parent / "app" / "web" / "static"


class Element:
    """Una etiqueta de la página, con sus atributos."""

    def __init__(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Guarda la etiqueta y sus atributos."""
        self.tag = tag
        self.attrs = dict(attrs)
        self.names = [name for name, _ in attrs]

    def get(self, name: str) -> str:
        """Valor de un atributo, o vacío si no está."""
        return self.attrs.get(name) or ""

    def has(self, name: str) -> bool:
        """Si el atributo está, tenga o no valor."""
        return name in self.attrs


class Document(HTMLParser):
    """El HTML de la página: etiquetas en orden, texto y qué hay dentro de cada una."""

    def __init__(self, html: str) -> None:
        """Analiza el HTML completo."""
        super().__init__()
        self.elements: list[Element] = []
        self.text = ""
        self.texts_by_tag: dict[str, list[str]] = {}
        self._open: list[str] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.append(Element(tag, attrs))
        if tag not in {"meta", "link", "img", "input", "br", "hr"}:
            self._open.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self._open:
            while self._open.pop() != tag:
                pass

    def handle_data(self, data: str) -> None:
        self.text += data
        for tag in set(self._open):
            self.texts_by_tag.setdefault(tag, []).append(data)

    def find(self, tag: str) -> list[Element]:
        """Todas las etiquetas de ese nombre, en orden."""
        return [element for element in self.elements if element.tag == tag]

    def by_id(self, identifier: str) -> Element:
        """La etiqueta con ese `id`."""
        (found,) = [e for e in self.elements if e.get("id") == identifier]
        return found

    def text_in(self, tag: str) -> str:
        """Todo el texto que hay dentro de las etiquetas con ese nombre."""
        return " ".join(" ".join(self.texts_by_tag.get(tag, [])).split())

    def local_resources(self) -> list[str]:
        """Rutas de lo que carga la página: estilos, iconos, tipografías e imágenes."""
        urls = [e.get("href") for e in self.find("link") if e.has("href")]
        urls += [e.get("src") for e in self.elements if e.has("src")]
        return urls


def read(relative: str) -> str:
    """Contenido de un archivo de `app/web/static`."""
    return (STATIC / relative).read_text(encoding="utf-8")


_BLOCK = re.compile(r"([^{}]+)\{([^{}]*)\}")
_VARIABLE = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")


def css_variables(css: str) -> tuple[dict[str, str], dict[str, str]]:
    """Variables del tema claro y del oscuro (esta última, ya mezclada con la clara)."""
    light: dict[str, str] = {}
    dark_only: dict[str, str] = {}
    dark_start = css.index("prefers-color-scheme: dark")
    for selector, body in _BLOCK.findall(css[:dark_start]):
        if selector.strip() == ":root":
            light.update(_VARIABLE.findall(body))
    dark_css = css[dark_start:]
    for selector, body in _BLOCK.findall(dark_css[dark_css.index("{") + 1 :]):
        if selector.strip() == ":root":
            dark_only.update(_VARIABLE.findall(body))
    return light, {**light, **dark_only}


def _luminance(color: str) -> float:
    channels = [int(color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    """Relación de contraste WCAG entre dos colores `#RRGGBB`."""
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)
