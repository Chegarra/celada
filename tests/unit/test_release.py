"""La versión publicada es la misma en el paquete, en la API y en el CHANGELOG."""

import re
import tomllib
from pathlib import Path

from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
CHANGELOG = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_package_and_the_api_report_the_same_version() -> None:
    assert PYPROJECT["project"]["version"] == create_app().version


def test_the_lock_file_has_the_same_version_as_the_package() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    own = next(p for p in lock["package"] if p["name"] == "celada")

    assert own["version"] == PYPROJECT["project"]["version"]


def test_the_changelog_follows_keep_a_changelog() -> None:
    assert "keepachangelog.com" in CHANGELOG
    assert "## [Sin publicar]" in CHANGELOG
    assert re.search(r"^## \[\d+\.\d+\.\d+\] - \d{4}-\d{2}-\d{2}$", CHANGELOG, re.M)


def test_the_latest_changelog_release_is_the_current_version() -> None:
    releases = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", CHANGELOG, re.M)

    assert releases[0] == PYPROJECT["project"]["version"]


def test_the_changelog_links_each_release_to_its_tag() -> None:
    version = PYPROJECT["project"]["version"]

    assert (
        f"[{version}]: https://github.com/Chegarra/celada/releases/tag/v{version}"
        in CHANGELOG
    )
    assert (
        f"[Sin publicar]: https://github.com/Chegarra/celada/compare/v{version}...HEAD"
        in CHANGELOG
    )


def test_the_first_release_says_what_it_does_and_what_it_does_not() -> None:
    first = CHANGELOG[CHANGELOG.index("## [1.0.0]") :]

    for feature in ("SSRF", "Mozilla HTTP Observatory", "saca una A", "PDF"):
        assert feature in first, feature
    assert "### Añadido" in first
    assert "### Seguridad" in first
    assert "### Limitaciones conocidas" in first
