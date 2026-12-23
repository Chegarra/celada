"""Tests de la exportación HTML (F4-07, especificación 6.7).

Los valores de las cabeceras analizadas son contenido no fiable: la exportación
tiene que mostrarlos como texto, nunca como marcado.
"""

import base64
import copy
import hashlib
import re
from html.parser import HTMLParser
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.export.html import render_html
from app.schemas import AnalysisResponse

BASE: dict[str, Any] = AnalysisResponse.model_json_schema()["examples"][0]
PAYLOADS = [
    "<script>alert(1)</script>",
    '"><img src=x onerror=alert(1)>',
    "</style><script>alert(1)</script>",
    "</pre></td></tr></table><script>alert(1)</script>",
    "<svg onload=alert(1)>",
    "javascript:alert(1)",
    "<iframe src=//evil.example></iframe>",
    "'; alert(1); //",
    "{{ 7 * 7 }}",
    "{% for x in range(3) %}x{% endfor %}",
    "${7*7} #{7*7} <%= 7*7 %>",
    "<!-- comentario --><base href=//evil.example>",
    "&lt;script&gt;alert(1)&lt;/script&gt; &amp; &#60;b&#62;",
    "<a href=javascript:alert(1)>pulsa</a>",
]


class Page(HTMLParser):
    """Lo que hay en una página: etiquetas, atributos, enlaces y texto."""

    def __init__(self, html: str) -> None:
        """Analiza el HTML completo."""
        super().__init__()
        self.tags: set[str] = set()
        self.attributes: set[tuple[str, str]] = set()
        self.hrefs: list[str] = []
        self.meta: list[dict[str, str | None]] = []
        self.text: list[str] = []
        self.style: list[str] = []
        self._in_style = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag)
        self._in_style = tag == "style"
        self.attributes.update((tag, name) for name, _ in attrs)
        self.hrefs.extend(value or "" for name, value in attrs if name == "href")
        if tag == "meta":
            self.meta.append(dict(attrs))

    def handle_endtag(self, tag: str) -> None:
        self._in_style = False

    def handle_data(self, data: str) -> None:
        (self.style if self._in_style else self.text).append(data)

    @property
    def content(self) -> str:
        return "".join(self.text)


def report(**changes: Any) -> AnalysisResponse:
    return AnalysisResponse.model_validate({**copy.deepcopy(BASE), **changes})


def malicious(payload: str) -> dict[str, Any]:
    """El informe de ejemplo con `payload` en todos los textos que vienen de fuera."""
    data = copy.deepcopy(BASE)
    data["url"] = data["url_final"] = f"https://ejemplo.com/{payload}"
    data["redirecciones"] = [payload]
    data["tope_aplicado"] = payload
    data["bonus"] = [payload]
    data["limitaciones"] = [payload]
    data["cabeceras"] = [{"nombre": payload, "valor": payload}]
    data["resultados"][0]["valor"] = payload
    data["resultados"][0]["correcciones"] = {payload: payload}
    data["resultados"][0]["referencia"] = payload
    data["resultados"][0]["comprobacion"] = payload
    data["resultados"][0]["explicacion"] = payload
    data["resultados"][0]["recomendacion"] = payload
    data["evolucion"]["cambios"][0]["comprobacion"] = payload
    return data


# Una página con todas las secciones posibles: fija qué etiquetas y atributos existen.
RICH = Page(
    render_html(
        report(redirecciones=["https://ejemplo.com/a"], limitaciones=["Un aviso."])
    )
)


def test_the_page_is_a_spanish_html5_document() -> None:
    html = render_html(report())

    assert html.startswith("<!DOCTYPE html>")
    assert '<html lang="es">' in html
    assert {"charset": "utf-8"} in RICH.meta
    assert "<title>Informe de Celada · https://ejemplo.com/</title>" in html


def test_the_report_shows_what_the_analysis_found() -> None:
    page = Page(render_html(report()))

    text = page.content
    for expected in (
        "https://ejemplo.com/",
        "80",
        "B",
        "permissions-policy",
        "falta",
        "Limita qué funciones del navegador puede usar tu web.",
        "Permissions-Policy: camera=(), microphone=().",
        'add_header Permissions-Policy "camera=(), microphone=()" always;',
        "HSTS con «preload».",
        "nginx",
        "2026-12-21 10:30 UTC",
    ):
        assert expected in text, expected
    assert "Evolución" in text
    assert "Antes: C (65)" in text
    assert "strict-transport-security" in text


def test_the_summary_counts_are_shown() -> None:
    text = Page(render_html(report())).content

    assert "7 correctas" in text
    assert "1 mejorables" in text
    assert "1 con fallos" in text


def test_without_a_previous_analysis_there_is_no_evolution_section() -> None:
    text = Page(render_html(report(evolucion=None))).content

    assert "Evolución" not in text
    assert "Antes:" not in text


def test_a_cap_is_only_shown_when_there_is_one() -> None:
    capped = Page(render_html(report(tope_aplicado="Sin HTTPS: nota máxima D")))

    assert "Sin HTTPS: nota máxima D" in capped.content
    assert "Tope aplicado" not in Page(render_html(report())).content


def test_a_check_that_appears_or_disappears_has_no_status_to_show() -> None:
    data = copy.deepcopy(BASE)
    data["evolucion"]["cambios"] = [
        {
            "comprobacion": "nueva",
            "tendencia": "empeora",
            "estado_anterior": None,
            "estado": "falta",
            "puntos_anteriores": 0,
            "puntos": 3,
        }
    ]

    text = Page(render_html(AnalysisResponse.model_validate(data))).content

    assert "nueva" in text
    assert "empeora" in text
    assert "—" in text


@pytest.mark.parametrize("payload", PAYLOADS)
def test_a_malicious_value_is_shown_as_text_and_never_as_markup(payload: str) -> None:
    html = render_html(AnalysisResponse.model_validate(malicious(payload)))

    page = Page(html)
    assert payload in page.content
    assert page.tags <= RICH.tags
    assert page.attributes <= RICH.attributes
    assert all(not name.startswith("on") for _, name in page.attributes)
    assert all(href.startswith("https://") for href in page.hrefs)
    assert "<script" not in html.lower()


def test_a_link_cannot_break_out_of_its_attribute() -> None:
    data = copy.deepcopy(BASE)
    data["resultados"][0]["referencia"] = 'https://x.example/" onmouseover="alert(1)'

    page = Page(render_html(AnalysisResponse.model_validate(data)))

    assert page.attributes <= RICH.attributes
    assert page.hrefs == ['https://x.example/" onmouseover="alert(1)']


def test_a_reference_that_is_not_https_is_text_not_a_link() -> None:
    data = copy.deepcopy(BASE)
    data["resultados"][0]["referencia"] = "javascript:alert(1)"

    page = Page(render_html(AnalysisResponse.model_validate(data)))

    assert page.hrefs == []
    assert "javascript:alert(1)" in page.content


def test_template_syntax_in_a_value_is_not_evaluated() -> None:
    payload = "{{ 31337 * 3 }}"

    html = render_html(AnalysisResponse.model_validate(malicious(payload)))

    assert "94011" not in Page(html).content  # lo que valdría si se evaluara
    assert payload in Page(html).content


TEXT = st.text(
    alphabet=st.one_of(
        st.characters(blacklist_categories=("Cs", "Cc")),
        st.sampled_from(list("<>\"'&/=`{}%;()")),
    ),
    max_size=40,
)


@settings(max_examples=300, deadline=None)
@given(TEXT)
def test_whatever_the_value_the_structure_of_the_page_does_not_change(
    payload: str,
) -> None:
    page = Page(render_html(AnalysisResponse.model_validate(malicious(payload))))

    assert page.tags <= RICH.tags
    assert page.attributes <= RICH.attributes
    assert all(href.startswith("https://") for href in page.hrefs)
    assert payload in page.content


def test_the_page_is_self_contained_and_runs_no_code() -> None:
    html = render_html(report())

    assert RICH.tags.isdisjoint(
        {"script", "link", "img", "iframe", "object", "embed", "svg", "form", "base"}
    )
    assert all(not name.startswith("on") for _, name in RICH.attributes)
    style = "".join(RICH.style)
    assert style
    for forbidden in ("@import", "url(", "expression("):
        assert forbidden not in style
    assert "<script" not in html.lower()


def csp_of(page: Page) -> dict[str, str]:
    (policy,) = [
        meta["content"]
        for meta in page.meta
        if (meta.get("http-equiv") or "").lower() == "content-security-policy"
    ]
    assert policy
    return {
        directive.split()[0]: " ".join(directive.split()[1:])
        for directive in policy.split(";")
        if directive.strip()
    }


def test_the_csp_in_the_page_blocks_every_script_and_every_load() -> None:
    policy = csp_of(RICH)

    assert policy["default-src"] == "'none'"
    assert "script-src" not in policy  # lo cubre default-src 'none'
    assert policy["base-uri"] == "'none'"
    assert policy["form-action"] == "'none'"
    assert "unsafe-inline" not in " ".join(policy.values())
    assert "*" not in " ".join(policy.values())


def test_the_csp_allows_only_the_exact_style_block_of_the_page() -> None:
    style = "".join(RICH.style)
    digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()

    assert csp_of(RICH)["style-src"] == f"'sha256-{digest}'"


def test_the_csp_does_not_depend_on_the_report() -> None:
    other = Page(render_html(AnalysisResponse.model_validate(malicious("<b>"))))

    assert csp_of(other) == csp_of(RICH)
    assert "".join(other.style) == "".join(RICH.style)


def test_rendering_does_not_modify_the_report() -> None:
    response = report()
    before = response.model_dump_json()

    render_html(response)

    assert response.model_dump_json() == before


def test_the_headers_are_listed_by_name_and_value() -> None:
    text = Page(render_html(report())).content

    assert re.search(r"server\s*nginx", text)
