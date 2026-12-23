"""Tests de los archivos de la página web (F5-01, especificación 8)."""

import re
from pathlib import Path

import pytest

from tests.webparse import STATIC, Document, contrast, css_variables, read

REPO = Path(__file__).parent.parent.parent
CODE_URL = "https://github.com/Chegarra/celada"
GRADES = "abcdef"


@pytest.fixture(scope="module")
def page() -> Document:
    return Document(read("index.html"))


@pytest.fixture(scope="module")
def css() -> str:
    return read("css/estilos.css")


# --- Seguridad de la página (8.2): nada en línea, nada de fuera -------------------


def test_the_page_runs_no_code_and_has_no_inline_styles(page: Document) -> None:
    tags = {element.tag for element in page.elements}

    assert tags.isdisjoint(
        {"script", "style", "iframe", "object", "embed", "form-data"}
    )
    for element in page.elements:
        assert not element.has("style"), element.tag
        assert not any(name.startswith("on") for name in element.names), element.tag
        assert element.tag != "base"


def test_every_resource_of_the_page_is_local(page: Document) -> None:
    resources = page.local_resources()

    assert resources
    for url in resources:
        assert url.startswith("/static/"), url
        assert "//" not in url


def test_the_only_external_links_go_to_the_code_and_are_safe(page: Document) -> None:
    external = [a for a in page.find("a") if re.match(r"\w+:", a.get("href"))]

    assert [a.get("href") for a in external] == [CODE_URL]
    assert external[0].get("rel") == "noopener noreferrer"


def test_the_stylesheet_loads_nothing_from_outside(css: str) -> None:
    assert "@import" not in css
    assert "expression(" not in css
    urls = re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css)
    assert urls
    for url in urls:
        assert not re.match(r"(\w+:)?//|\w+:", url), url
        assert (STATIC / "css" / url).resolve().is_file(), url


# --- Estructura y accesibilidad (8.3) --------------------------------------------


def test_the_page_is_a_spanish_html5_document_ready_for_phones(page: Document) -> None:
    html = page.find("html")[0]
    metas = {e.get("name"): e.get("content") for e in page.find("meta")}

    assert read("index.html").startswith("<!DOCTYPE html>")
    assert html.get("lang") == "es"
    assert any(e.get("charset").lower() == "utf-8" for e in page.find("meta"))
    assert "width=device-width" in metas["viewport"]
    assert metas["color-scheme"] == "light dark"
    assert metas["description"]
    assert page.text_in("title")


def test_the_page_has_one_h1_and_the_three_landmarks(page: Document) -> None:
    assert len(page.find("h1")) == 1
    for landmark in ("header", "main", "footer"):
        assert len(page.find(landmark)) == 1, landmark


def test_the_first_focusable_element_skips_to_the_content(page: Document) -> None:
    focusable = [
        e
        for e in page.elements
        if e.tag in {"a", "button", "input"} and not e.has("disabled")
    ]
    skip = focusable[0]

    assert skip.tag == "a"
    assert skip.get("href") == "#contenido"
    assert page.by_id("contenido").tag == "main"


def test_the_url_field_has_a_label_and_a_hint(page: Document) -> None:
    field = page.by_id("url")
    labels = [e for e in page.find("label") if e.get("for") == "url"]

    assert field.tag == "input"
    assert field.get("type") == "url"
    assert field.has("required")
    assert field.get("autocomplete") == "url"
    assert len(labels) == 1
    for described in field.get("aria-describedby").split():
        assert page.by_id(described)


def test_the_button_is_disabled_and_says_why(page: Document) -> None:
    button = next(b for b in page.find("button") if b.get("type") == "submit")
    note = page.by_id(button.get("aria-describedby"))

    assert button.has("disabled")
    assert "Analizar" in page.text_in("button")
    assert note.tag in {"p", "small"}
    assert "siguiente versión" in page.text_in(note.tag)


def test_the_regions_for_the_status_and_the_result_are_announced(
    page: Document,
) -> None:
    status = page.by_id("estado")
    result = page.by_id("resultado")

    assert status.get("role") == "status"
    assert status.get("aria-live") == "polite"
    assert result.get("aria-live") == "polite"
    assert result.has("hidden")


def test_every_image_has_alternative_text(page: Document) -> None:
    images = page.find("img")

    assert images
    for image in images:
        assert image.has("alt"), image.get("src")
        assert image.has("width"), image.get("src")
        assert image.has("height"), image.get("src")


def test_the_footer_has_the_author_the_code_and_the_responsible_use_notes(
    page: Document,
) -> None:
    footer = page.text_in("footer")

    assert "Un proyecto de Kodix · Chema Segarra" in footer
    assert "12 peticiones" in footer
    assert "90 días por defecto" in footer
    assert "no se guarda tu ip" in footer.lower()
    assert any(a.get("href") == CODE_URL for a in page.find("a"))


# --- Identidad y diseño (8.3) ------------------------------------------------------


def test_the_stylesheet_uses_the_colours_of_kodix(css: str) -> None:
    light, dark = css_variables(css)

    assert light["--acento"].upper() == "#0A7F9C"
    assert dark["--acento"].upper() == "#3DD6F5"
    assert light["--texto"].upper() == "#0B0F14"
    assert dark["--fondo"].upper() == "#0B0F14"
    assert light["--fondo"].upper() == "#F4F8FA"
    assert dark["--texto"].upper() == "#F4F8FA"


def test_the_stylesheet_follows_the_system_theme_and_the_screen_size(css: str) -> None:
    assert "color-scheme: light dark" in css
    assert "@media (prefers-color-scheme: dark)" in css
    assert re.search(r"@media \(min-width: \d+(\.\d+)?(rem|em|px)\)", css)
    for element in ("a", "button", "input"):
        rule = rf"{element}:focus-visible[^{{}}]*{{[^}}]*outline:\s*3px solid"
        assert re.search(rule, css), element
    assert "@media (prefers-reduced-motion: reduce)" in css


def test_the_fonts_are_declared_locally_and_swap_in(css: str) -> None:
    faces = re.findall(r"@font-face\s*{([^}]*)}", css)
    families = [
        match.group(1)
        for face in faces
        if (match := re.search(r"font-family:\s*['\"]?([\w ]+)", face))
    ]

    assert sorted(families) == ["Inter", "Space Grotesk"]
    for face in faces:
        assert "font-display: swap" in face
        assert "format('woff2')" in face or 'format("woff2")' in face
    assert "system-ui" in css


def test_a_variable_defines_the_colour_of_each_grade(css: str) -> None:
    light, dark = css_variables(css)

    for grade in GRADES:
        assert f"--nota-{grade}" in light
        assert dark[f"--nota-{grade}"] != light[f"--nota-{grade}"]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_text_has_enough_contrast_in_both_themes(css: str, theme: str) -> None:
    colours = css_variables(css)[0 if theme == "light" else 1]
    pairs = [
        ("--texto", "--fondo"),
        ("--texto", "--tarjeta"),
        ("--texto-suave", "--fondo"),
        ("--texto-suave", "--tarjeta"),
        ("--enlace", "--fondo"),
        ("--enlace", "--tarjeta"),
        ("--sobre-acento", "--acento"),
        *[("--sobre-nota", f"--nota-{grade}") for grade in GRADES],
    ]

    for foreground, background in pairs:
        ratio = contrast(colours[foreground], colours[background])
        assert ratio >= 4.5, (theme, foreground, background, round(ratio, 2))


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_accent_and_the_focus_ring_are_visible_against_the_background(
    css: str, theme: str
) -> None:
    colours = css_variables(css)[0 if theme == "light" else 1]

    assert contrast(colours["--acento"], colours["--fondo"]) >= 3
    assert contrast(colours["--acento"], colours["--tarjeta"]) >= 3


def test_the_contrast_helper_matches_the_known_extremes() -> None:
    assert contrast("#000000", "#FFFFFF") == pytest.approx(21)
    assert contrast("#FFFFFF", "#FFFFFF") == pytest.approx(1)


# --- Archivos ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("font", "licence", "limit"),
    [
        ("inter-latin.woff2", "OFL-Inter.txt", 80_000),
        ("space-grotesk-latin.woff2", "OFL-SpaceGrotesk.txt", 80_000),
    ],
)
def test_each_font_is_a_small_woff2_with_its_licence_beside_it(
    font: str, licence: str, limit: int
) -> None:
    data = (STATIC / "fonts" / font).read_bytes()

    assert data[:4] == b"wOF2"
    assert 5_000 < len(data) < limit
    text = (STATIC / "fonts" / licence).read_text(encoding="utf-8")
    assert "SIL Open Font License, Version 1.1" in text


@pytest.mark.parametrize(
    "icon",
    [
        "celada-icono-transparente.svg",
        "favicon.svg",
        "favicon-32.png",
        "apple-touch-icon.png",
    ],
)
def test_the_icons_are_the_same_as_the_brand_files(icon: str) -> None:
    assert (STATIC / "img" / icon).read_bytes() == (
        REPO / "docs/marca" / icon
    ).read_bytes()


def test_every_font_and_image_file_is_used(css: str, page: Document) -> None:
    used = {Path(url).name for url in page.local_resources()}
    used |= {Path(url).name for url in re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css)}

    for folder in ("fonts", "img"):
        for file in (STATIC / folder).iterdir():
            if file.suffix != ".txt":
                assert file.name in used, file.name
