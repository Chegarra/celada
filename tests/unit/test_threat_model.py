"""Comprobaciones del modelo de amenazas (F6-02, especificación 6.10).

El documento solo puede decir lo que es verdad: cada archivo y cada test que cita
existen, las cifras coinciden con el código y lo pendiente no figura como hecho.
"""

import inspect
import re
from pathlib import Path

import pytest

from app.config import Settings
from app.scanner import fetcher
from app.scanner.limits import ReportCache
from app.security_headers import SECURITY_HEADERS

ROOT = Path(__file__).parent.parent.parent
DOC = (ROOT / "docs" / "MODELO_AMENAZAS.md").read_text(encoding="utf-8")
PATH_LIKE = re.compile(
    r"^(?:app|tests|docs|docker|migrations|\.github|scripts)/[\w./-]+$"
    r"|^(?:Dockerfile|docker-compose(?:\.dev)?\.yml|\.gitignore|\.env\.example"
    r"|\.pre-commit-config\.yaml|pyproject\.toml|alembic\.ini)$"
)
PENDING_HEADING = "## Lo que todavía no protege"


def cited_paths() -> list[str]:
    tokens = re.findall(r"`([^`\n]+)`", DOC)
    return sorted({t for t in tokens if PATH_LIKE.match(t)})


def threat_rows() -> list[list[str]]:
    section = DOC[DOC.index("## Amenazas y protecciones") : DOC.index(PENDING_HEADING)]
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in section.splitlines()
        if line.startswith("| **")
    ]
    return rows


def test_the_document_has_the_expected_sections() -> None:
    headings = set(re.findall(r"^## (.+)$", DOC, re.MULTILINE))

    for section in (
        "Alcance y supuestos",
        "Qué se protege",
        "Quién puede atacar",
        "Amenazas y protecciones",
        "Lo que todavía no protege",
        "Cómo se comprueba",
    ):
        assert section in headings, section


@pytest.mark.parametrize("path", cited_paths())
def test_every_file_it_cites_exists(path: str) -> None:
    assert (ROOT / path).exists(), path


def test_it_cites_files_at_all() -> None:
    assert len(cited_paths()) >= 25


def test_every_relative_link_points_to_an_existing_file() -> None:
    links = re.findall(r"\]\(([^)\s]+)\)", DOC)
    targets = {link.split("#")[0] for link in links if not re.match(r"[a-z]+:", link)}

    assert targets
    for target in targets:
        assert (ROOT / "docs" / target).resolve().exists(), target


def test_every_threat_names_who_how_what_protects_and_where_it_is_tested() -> None:
    rows = threat_rows()

    assert len(rows) >= 12
    for row in rows:
        assert len(row) == 4, row
        assert all(row), row
        evidence = re.findall(r"`([^`]+)`", row[3])
        assert evidence, row[0]
        for path in evidence:
            assert (ROOT / path).exists(), (row[0], path)


def test_the_threats_of_the_specification_draft_are_all_covered() -> None:
    names = " ".join(" ".join(row) for row in threat_rows()).lower()

    for threat in (
        "ssrf",
        "dns rebinding",
        "arma contra terceros",
        "saturación",
        "x-forwarded-for",
        "xss",
        "fuga de datos",
        "base de datos",
        "dependencias",
        "secretos",
        "red de casa",
    ):
        assert threat in names, threat


def test_what_is_not_implemented_is_not_presented_as_a_protection() -> None:
    protections = DOC[: DOC.index(PENDING_HEADING)]
    pending = DOC[DOC.index(PENDING_HEADING) :]

    for not_done in ("Trivy", "SBOM", "DOCKER-USER"):
        assert not_done not in protections, not_done
        assert not_done in pending, not_done
    for limitation in (
        "autenticación",
        "concurrencia",
        "subdominios",
        "CDN",
        "un solo proceso",
    ):
        assert limitation in pending, limitation


def test_the_figures_match_the_code() -> None:
    settings = Settings(_env_file=None, BD_CLAVE="x")
    assert fetcher.MAX_REDIRECTS == 5

    assert f"{fetcher.MAX_REDIRECTS} redirecciones" in DOC
    assert "12 peticiones" in DOC
    assert f"{fetcher.CONNECT_TIMEOUT_SECONDS:.0f} s de conexión" in DOC
    assert f"{fetcher.TOTAL_TIMEOUT_SECONDS:.0f} s en total" in DOC
    assert f"{fetcher.MAX_RESPONSE_BYTES // 1024 // 1024} MB" in DOC
    assert f"{settings.ip_limit_per_minute} análisis por minuto" in DOC
    assert f"{settings.target_limit_per_hour} por hora" in DOC
    assert f"{settings.cache_seconds // 60} minutos" in DOC
    assert f"retención de {settings.retention_days} días" in DOC
    default_entries = inspect.signature(ReportCache).parameters["max_entries"].default
    assert f"{default_entries} informes" in DOC


def test_it_names_the_security_headers_the_service_sends() -> None:
    for name in SECURITY_HEADERS:
        assert name in DOC, name


def test_the_readme_links_to_it() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "](docs/MODELO_AMENAZAS.md)" in readme
    assert "modelo de amenazas completo" not in readme.lower().split("próximos")[-1]
