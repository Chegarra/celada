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

    assert tags.isdisjoint({"style", "iframe", "object", "embed", "form-data"})
    # Solo se admite un script con `src` propio: nada de código en línea (ver
    # también `tests/unit/test_web_script.py`).
    for script in page.find("script"):
        assert script.get("src").startswith("/static/js/")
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


def test_the_button_is_enabled_and_has_no_pending_note(page: Document) -> None:
    (button,) = [b for b in page.find("button") if b.get("type") == "submit"]

    assert not button.has("disabled")
    assert button.get("id") == "analizar"
    assert "Analizar" in page.text_in("button")
    assert "siguiente versión" not in page.text
    assert not button.has("aria-describedby")


def test_the_regions_for_the_status_and_the_result_are_announced(
    page: Document,
) -> None:
    status = page.by_id("estado")
    result = page.by_id("resultado")

    assert status.get("role") == "status"
    assert status.get("aria-live") == "polite"
    # El resultado no es una región viva: el foco va a su título y el resumen se
    # anuncia en `#estado`; así no se lee dos veces.
    assert not result.has("aria-live")
    assert result.get("aria-label")
    assert result.has("hidden")


def test_without_javascript_the_page_says_so_and_links_to_the_api_docs(
    page: Document,
) -> None:
    noscript = page.text_in("noscript")
    links = [e for e in page.find("a") if e.get("href") == "/docs"]

    assert "JavaScript" in noscript
    assert len(links) == 1
    assert "documentación" in noscript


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


# --- Estilos del resultado (F5-02) ------------------------------------------------


@pytest.mark.parametrize("grade", list(GRADES))
def test_each_grade_class_uses_its_own_colour_variable(css: str, grade: str) -> None:
    assert re.search(
        rf"\.nota--{grade}\s*\{{\s*background:\s*var\(--nota-{grade}\)", css
    )


@pytest.mark.parametrize(
    ("status", "variable"),
    [
        ("correcto", "--nota-a"),
        ("mejorable", "--nota-c"),
        ("falta", "--nota-e"),
        ("riesgo", "--nota-f"),
    ],
)
def test_each_card_status_has_a_border_and_a_readable_label(
    css: str, status: str, variable: str
) -> None:
    assert f".tarjeta--{status} {{ border-left-color: var({variable}); }}" in css
    assert re.search(
        rf"\.tarjeta--{status} \.etiqueta \{{[^}}]*background: var\({variable}\);"
        r"[^}]*color: var\(--sobre-nota\);",
        css,
    )


def test_the_big_grade_text_is_readable_on_every_grade_colour(css: str) -> None:
    block = re.search(r"\.nota-grande\s*\{([^}]*)\}", css)

    assert block
    assert "color: var(--sobre-nota)" in block.group(1)


def test_the_loading_spinner_stops_for_people_who_prefer_less_motion(css: str) -> None:
    reduced = css[css.index("prefers-reduced-motion") :]

    assert "animation: girar" in css
    assert re.search(r"\.cargando\s*\{\s*animation:\s*none;", reduced)


def test_errors_are_marked_with_a_border_and_not_only_with_colour(css: str) -> None:
    assert re.search(r"\.estado--error\s*\{[^}]*border:\s*2px solid", css)


# --- Estilos de los filtros, el detalle, la evolución y la exportación (F5-04) --------


@pytest.mark.parametrize(
    "selector",
    [
        ".filtros",
        ".filtro",
        ".filtros__cuenta",
        ".boton-secundario",
        ".tarjeta__detalle",
        ".correccion",
        ".correccion__codigo",
        ".evolucion",
        ".cambio--mejora",
        ".cambio--empeora",
        ".exportar",
        ".enlace-boton",
    ],
)
def test_the_stylesheet_styles_every_class_the_script_creates(
    css: str, selector: str
) -> None:
    assert re.search(rf"(^|[\s,]){re.escape(selector)}[\s,{{:\[]", css, re.MULTILINE)


def test_the_script_only_uses_classes_the_stylesheet_knows(css: str) -> None:
    script = read("js/analisis.js")
    used = set(re.findall(r'elemento\(\s*"[a-z0-9]+",\s*"([a-z_ -]+)"', script))
    used |= set(re.findall(r'"(?:nota|tarjeta|cambio)(?: |--)?[a-z-]*"', script))
    classes = {c for group in used for c in group.strip('"').split()}
    defined = set(re.findall(r"\.([a-z][a-z0-9_-]+)", css))
    # Las clases que dependen del estado (`tarjeta--falta`…) se comprueban aparte.
    missing = {c for c in classes if c not in defined and "--" not in c}

    assert not missing, missing


def test_the_active_filter_and_the_buttons_keep_a_readable_contrast(css: str) -> None:
    pressed = re.search(r'\.filtro\[aria-pressed="true"\]\s*\{([^}]*)\}', css)

    assert pressed
    assert "background: var(--acento)" in pressed.group(1)
    assert "color: var(--sobre-acento)" in pressed.group(1)
    for theme in css_variables(css):
        assert contrast(theme["--enlace"], theme["--tarjeta"]) >= 4.5


def test_the_details_summary_shows_the_keyboard_focus(css: str) -> None:
    assert re.search(r"summary:focus-visible", css)


def test_a_long_fix_scrolls_instead_of_breaking_the_layout(css: str) -> None:
    block = re.search(r"\.correccion__codigo\s*\{([^}]*)\}", css)

    assert block
    assert "overflow-x: auto" in block.group(1)


def test_a_long_line_inside_a_card_cannot_widen_the_list(css: str) -> None:
    block = re.search(r"\.tarjetas\s*\{([^}]*)\}", css)

    assert block
    assert "grid-template-columns: minmax(0, 1fr)" in block.group(1)
