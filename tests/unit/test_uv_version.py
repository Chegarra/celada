"""La imagen Docker y el CI usan la misma versión de uv (ADR 0007)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
CI = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

VERSION = r"\d+\.\d+\.\d+"


def docker_version() -> str:
    found = re.findall(
        rf"^FROM ghcr\.io/astral-sh/uv:({VERSION}) AS uv$", DOCKERFILE, re.M
    )
    assert len(found) == 1, "el Dockerfile debe copiar uv de una sola imagen fijada"
    return str(found[0])


def ci_version() -> str:
    found = re.findall(rf'^\s+UV_VERSION: "({VERSION})"$', CI, re.M)
    assert len(found) == 1, "el CI debe definir UV_VERSION una sola vez"
    return str(found[0])


def test_the_docker_image_and_the_ci_use_the_same_uv_version() -> None:
    assert docker_version() == ci_version()


def test_every_ci_job_takes_the_version_from_the_single_variable() -> None:
    versions = re.findall(r"^\s+version: (.+)$", CI, re.M)

    assert versions
    assert set(versions) == {"${{ env.UV_VERSION }}"}
