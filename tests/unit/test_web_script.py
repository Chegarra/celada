"""Tests del JavaScript de la página (F5-02, especificación 8.1 y 8.2).

La lógica se prueba con `node --test` y un DOM falso (`tests/js/`), sin
dependencias de npm. Los tests estáticos de abajo vigilan lo que el DOM falso no
puede ver: cómo se carga el script y qué APIs peligrosas no debe usar.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.webparse import STATIC, Document, read

JS_TESTS = Path(__file__).parent.parent / "js"
FORBIDDEN = (
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "eval(",
    "new Function",
    'setTimeout("',
    'setInterval("',
    "srcdoc",
    "localStorage",
    "sessionStorage",
    "document.cookie",
    "XMLHttpRequest",
)


@pytest.fixture(scope="module")
def script() -> str:
    return read("js/analisis.js")


@pytest.fixture(scope="module")
def page() -> Document:
    return Document(read("index.html"))


def test_the_script_logic_passes_its_node_tests() -> None:
    node = shutil.which("node")
    if node is None and not os.environ.get("CI"):
        pytest.skip("Node.js no está instalado")
    assert node, "En CI hace falta Node.js para probar el JavaScript"

    result = subprocess.run(  # noqa: S603 - ruta de Node y carpeta del propio repositorio
        [
            node,
            "--test",
            "--test-reporter=tap",
            *map(str, sorted(JS_TESTS.glob("*.test.js"))),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert re.search(r"^# pass [1-9]", result.stdout, re.MULTILINE)
    assert re.search(r"^# fail 0$", result.stdout, re.MULTILINE)


def test_the_page_loads_only_its_own_script_without_inline_code(page: Document) -> None:
    scripts = page.find("script")

    assert [s.get("src") for s in scripts] == ["/static/js/analisis.js"]
    assert scripts[0].has("defer")
    assert page.text_in("script") == ""
    assert scripts[0].get("type") in {"", "text/javascript"}


@pytest.mark.parametrize("forbidden", FORBIDDEN)
def test_the_script_never_uses_dangerous_apis(script: str, forbidden: str) -> None:
    assert forbidden not in script


def test_the_script_only_calls_the_own_api(script: str) -> None:
    assert not re.search(r"[\"'`]https?://\w", script)
    assert script.count("fetch(") == 1
    assert '"/api/v1/analisis"' in script


def test_the_script_is_a_classic_script_that_does_not_leak_globals(script: str) -> None:
    assert script.lstrip().startswith(('"use strict"', "(function", "// "))
    assert not re.search(r"^(import|export)\s", script, re.MULTILINE)
    assert script.rstrip().endswith("})();")


def test_the_script_file_is_served_next_to_the_other_static_files() -> None:
    assert (STATIC / "js" / "analisis.js").is_file()
