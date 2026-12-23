"""Comprobaciones del README (F6-01, especificación 10): no promete lo que no hay."""

import re
from pathlib import Path

import pytest

from app.scanner import scoring

ROOT = Path(__file__).parent.parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")


def local_targets() -> list[str]:
    """Rutas relativas a las que enlaza el README, en Markdown y en HTML."""
    found = re.findall(r"\]\(([^)\s]+)\)", README)
    found += re.findall(r'(?:src|href)="([^"]+)"', README)
    return sorted(
        {
            target.split("#")[0]
            for target in found
            if not re.match(r"[a-z]+:", target) and target.split("#")[0]
        }
    )


@pytest.mark.parametrize("target", local_targets())
def test_every_relative_link_points_to_an_existing_file(target: str) -> None:
    assert (ROOT / target).exists(), target


def test_the_readme_links_to_the_documents_it_mentions() -> None:
    targets = local_targets()

    for expected in (
        "docs/ESPECIFICACION.md",
        "docs/DECISIONES.md",
        "docs/MODELO_AMENAZAS.md",
        "docs/BACKLOG.md",
        "CONTRIBUTING.md",
        "LICENSE",
        "docs/capturas/pagina.png",
    ):
        assert expected in targets


def test_the_screenshot_is_a_png_of_a_reasonable_size() -> None:
    image = (ROOT / "docs/capturas/pagina.png").read_bytes()

    assert image.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(image) < 500_000


def test_the_readme_has_the_sections_the_specification_asks_for() -> None:
    headings = set(re.findall(r"^## (.+)$", README, re.MULTILINE))

    for section in (
        "Qué es Celada",
        "Por qué se llama Celada",
        "Qué comprueba y cómo puntúa",
        "Seguridad del propio servicio",
        "Privacidad y uso responsable",
        "Cómo ejecutarlo",
        "Ejemplo",
        "Tests y calidad",
        "Calibración",
        "Próximos pasos",
        "Autor",
        "Licencia",
    ):
        assert section in headings, section


def test_the_readme_does_not_present_the_project_as_unbuilt() -> None:
    lowered = README.lower()

    assert "en diseño" not in lowered
    assert "todavía no existe" not in lowered
    assert "se confirmarán" not in lowered


def test_the_readme_is_honest_about_what_is_still_pending() -> None:
    calibration = README[README.index("## Calibración") :]

    assert "no está calibrada" in calibration
    for pending in ("v1.0.0", "PDF", "mutmut", "Trivy", "demo pública"):
        assert pending in README
    # Lo que aún no existe no puede enlazarse como si existiera.
    assert not (ROOT / "docs/CALIBRACION.md").exists()
    assert "](docs/CALIBRACION.md)" not in README


def test_every_environment_variable_it_mentions_is_in_the_example_file() -> None:
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    mentioned = set(re.findall(r"\b(BD_[A-Z_]+|POSTGRES_[A-Z]+)\b", README))

    assert mentioned
    for name in mentioned:
        assert re.search(rf"^{name}=", example, re.MULTILINE), name


def test_the_commands_it_shows_exist_in_the_project_documentation() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    commands = re.findall(r"^(uv run [^#\n]+?)\s*(?:#|$)", README, re.MULTILINE)

    assert commands
    for command in commands:
        first = command.split("&&")[0].strip()
        assert first in agents, first


def test_the_numbers_it_states_match_the_scoring_module() -> None:
    minus = "\u2212"
    assert f"{minus}{scoring.NO_HTTPS} sin HTTPS" in README
    assert f"{minus}{scoring.HSTS_MISSING} si falta" in README
    assert f"{minus}{scoring.CSP_MISSING} si falta" in README
    assert f"{minus}{scoring.CLICKJACKING_UNPROTECTED}" in README
    assert f"máximo {minus}{scoring.COOKIES_MAX}" in README
    assert f"máximo {minus}{scoring.EXPOSURE_MAX}" in README
    assert "A desde 90, B desde 75, C desde 60, D desde 45, E desde 30" in README
