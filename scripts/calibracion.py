#!/usr/bin/env python3
"""Compara la nota de Celada con la de Mozilla HTTP Observatory (especificación 5.7).

Se ejecuta **a mano**, nunca en los tests ni en el CI, porque hace peticiones
reales a las webs de la lista y a la API pública de Observatory (cada escaneo
queda en el historial público de ese dominio en Mozilla).

Uso, desde la raíz del repositorio::

    uv run python -m scripts.calibracion

Lee ``.calibracion/webs.txt`` (una web por línea, ``URL | categoría``; las líneas
que empiezan por ``#`` se ignoran) y escribe en ``.calibracion/``:

* ``resultados.json``: los resultados **anonimizados** (``web-01``, categoría);
* ``detalle.json``: lo mismo, con el dominio de cada web, solo para depurar.

Esa carpeta está en ``.gitignore``: la lista de webs y el detalle no se publican.
Por pantalla se imprime la tabla anonimizada, lista para ``docs/CALIBRACION.md``.
Celada analiza cada web con su propio escáner (con la protección SSRF de siempre)
y espera ``--pausa`` segundos entre webs.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.scanner.errors import ScannerError
from app.scanner.fetcher import fetch_site
from app.scanner.service import AnalysisService

OBSERVATORY_URL = "https://observatory-api.mdn.mozilla.net/api/v2/scan"
USER_AGENT = "Celada-calibracion/1.0 (+https://github.com/Chegarra/celada)"
# Observatory no escanea un mismo dominio más de una vez por minuto (devuelve la
# caché), y la API no documenta un límite global: una pausa corta entre webs basta.
DEFAULT_PAUSE_SECONDS = 3.0
REQUEST_TIMEOUT_SECONDS = 60.0
DEFAULT_SITES = Path(".calibracion/webs.txt")
DEFAULT_OUTPUT = Path(".calibracion")
NO_CATEGORY = "sin categoría"

_LETTERS = "ABCDEF"
# Observatory no tiene la nota E.
_OBSERVATORY_LETTERS = frozenset("ABCDF")
_OBSERVATORY_CAP = 100


class CalibrationError(Exception):
    """Un fallo de la calibración que se cuenta en el informe y no la detiene."""


@dataclass(frozen=True)
class Site:
    """Una web de la lista."""

    url: str
    category: str


@dataclass(frozen=True)
class Observatory:
    """Lo que devuelve Observatory de un escaneo."""

    grade: str
    score: int
    passed: int
    failed: int


@dataclass(frozen=True)
class Celada:
    """El análisis de Celada que se compara."""

    grade: str
    score: int
    failed_checks: tuple[str, ...]


@dataclass(frozen=True)
class Row:
    """Una web en el informe, identificada solo por su etiqueta."""

    label: str
    category: str
    celada_grade: str
    celada_score: int
    failed_checks: tuple[str, ...]
    observatory: Observatory | None
    error: str | None = None

    @property
    def comparable(self) -> bool:
        """Si hay nota de las dos herramientas."""
        return self.observatory is not None and self.error is None


@dataclass(frozen=True)
class Summary:
    """Cifras agregadas de la comparación."""

    total: int
    compared: int
    same_letter: int
    within_one: int
    celada_stricter: int
    celada_more_lenient: int
    mean_score_difference: float


type Analyze = Callable[[str], Awaitable[Celada]]
type Scan = Callable[[str], Awaitable[Observatory]]
type Sleep = Callable[[float], Awaitable[None]]


# --- Lista de webs -----------------------------------------------------------------


def read_sites(text: str) -> list[Site]:
    """Lee la lista de webs: ``URL | categoría`` por línea.

    Args:
        text: Contenido del archivo.

    Returns:
        Las webs, en orden.

    Raises:
        CalibrationError: Si una línea no es una URL http(s) o la lista está vacía.
    """
    sites: list[Site] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        url, _, category = (part.strip() for part in line.partition("|"))
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise CalibrationError(f"línea {number}: no es una URL http(s)")
        sites.append(Site(url, category or NO_CATEGORY))
    if not sites:
        raise CalibrationError("la lista de webs está vacía")
    return sites


# --- Observatory -------------------------------------------------------------------


def letter(grade: str) -> str:
    """Convierte una nota de Observatory (``A+``, ``B-``…) en su letra.

    Raises:
        CalibrationError: Si no es una nota de Observatory.
    """
    base = grade[:1]
    rest = grade[1:]
    if base not in _OBSERVATORY_LETTERS or rest not in {"", "+", "-"}:
        raise CalibrationError(f"nota de Observatory desconocida: {grade!r}")
    return base


def parse_observatory(status: int, payload: object) -> Observatory:
    """Interpreta la respuesta de ``POST /api/v2/scan``.

    Args:
        status: Código HTTP de la respuesta.
        payload: El JSON ya decodificado.

    Raises:
        CalibrationError: Si es un error de Observatory o la respuesta no tiene la
            forma esperada.
    """
    if not isinstance(payload, dict):
        raise CalibrationError("respuesta inesperada de Observatory")
    error = payload.get("error")
    if status != 200 or error:
        raise CalibrationError(f"Observatory: {error or status}")
    grade = payload.get("grade")
    score = payload.get("score")
    passed = payload.get("tests_passed")
    failed = payload.get("tests_failed")
    if (
        not isinstance(grade, str)
        or not isinstance(score, int)
        or not isinstance(passed, int)
        or not isinstance(failed, int)
    ):
        raise CalibrationError("respuesta inesperada de Observatory")
    letter(grade)
    return Observatory(grade=grade, score=score, passed=passed, failed=failed)


async def scan_observatory(client: httpx.AsyncClient, host: str) -> Observatory:
    """Pide a Observatory que escanee un dominio y devuelve su resultado.

    Raises:
        CalibrationError: Si no se puede completar el escaneo.
    """
    try:
        response = await client.post(
            OBSERVATORY_URL,
            params={"host": host},
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError:
        raise CalibrationError("Observatory: no se pudo conectar") from None
    try:
        payload = response.json()
    except ValueError:
        raise CalibrationError("respuesta inesperada de Observatory") from None
    return parse_observatory(response.status_code, payload)


# --- Comparación -------------------------------------------------------------------


def letter_distance(ours: str, theirs: str) -> int:
    """Cuántas letras por debajo de Observatory queda Celada (negativo: por encima)."""
    return _LETTERS.index(ours) - _LETTERS.index(theirs)


def summarize(rows: Sequence[Row]) -> Summary:
    """Resume la comparación de las webs que tienen las dos notas."""
    pairs = [
        (row, letter_distance(row.celada_grade, letter(row.observatory.grade)))
        for row in rows
        if row.observatory is not None and row.comparable
    ]
    differences = [
        row.celada_score - min(row.observatory.score, _OBSERVATORY_CAP)
        for row, _ in pairs
        if row.observatory is not None
    ]
    return Summary(
        total=len(rows),
        compared=len(pairs),
        same_letter=sum(1 for _, d in pairs if d == 0),
        within_one=sum(1 for _, d in pairs if abs(d) <= 1),
        celada_stricter=sum(1 for _, d in pairs if d > 0),
        celada_more_lenient=sum(1 for _, d in pairs if d < 0),
        mean_score_difference=sum(differences) / len(differences) if differences else 0,
    )


# --- Informe y archivos -----------------------------------------------------------


def _percentage(count: int, total: int) -> str:
    return f"{count} de {total}" if total else "0 de 0"


def render_markdown(rows: Sequence[Row], summary: Summary) -> str:
    """Tabla y cifras anonimizadas, listas para ``docs/CALIBRACION.md``."""
    columns = (
        "Web",
        "Categoría",
        "Celada",
        "Puntos",
        "Observatory",
        "Puntos",
        "Letras de diferencia",
        "Comprobaciones que resta Celada",
    )
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        if row.observatory is not None and row.comparable:
            theirs = f"{row.observatory.grade} | {row.observatory.score}"
            difference = (
                f"{letter_distance(row.celada_grade, letter(row.observatory.grade)):+d}"
            )
        else:
            theirs = f"{row.error or 'sin resultado'} | -"
            difference = "-"
        failed = ", ".join(row.failed_checks) or "ninguna"
        lines.append(
            f"| {row.label} | {row.category} | {row.celada_grade} | "
            f"{row.celada_score} | {theirs} | {difference} | {failed} |"
        )
    lines += [
        "",
        f"- Webs comparadas: {_percentage(summary.compared, summary.total)}.",
        f"- Misma letra: {_percentage(summary.same_letter, summary.compared)}.",
        f"- A una letra o menos: {_percentage(summary.within_one, summary.compared)}.",
        "- Celada más estricta: "
        f"{_percentage(summary.celada_stricter, summary.compared)}.",
        "- Celada más permisiva: "
        f"{_percentage(summary.celada_more_lenient, summary.compared)}.",
        "- Diferencia media de puntos (Celada menos Observatory, con Observatory "
        f"limitado a 100): {summary.mean_score_difference:+.1f}.",
    ]
    return "\n".join(lines) + "\n"


def _row_json(row: Row) -> dict[str, Any]:
    return {
        "web": row.label,
        "categoria": row.category,
        "celada": {
            "nota": row.celada_grade,
            "puntos": row.celada_score,
            "comprobaciones_que_restan": list(row.failed_checks),
        },
        "observatory": None
        if row.observatory is None
        else {
            "nota": row.observatory.grade,
            "puntos": row.observatory.score,
            "pruebas_superadas": row.observatory.passed,
            "pruebas_falladas": row.observatory.failed,
        },
        "error": row.error,
    }


def results_json(rows: Sequence[Row]) -> list[dict[str, Any]]:
    """Resultados sin ningún dominio."""
    return [_row_json(row) for row in rows]


def detail_json(rows: Sequence[Row], hosts: dict[str, str]) -> list[dict[str, Any]]:
    """Los mismos resultados con el dominio de cada web (solo para uso local)."""
    return [{**_row_json(row), "dominio": hosts[row.label]} for row in rows]


# --- Ejecución ---------------------------------------------------------------------


async def analyze_celada(url: str) -> Celada:
    """Analiza una web con el escáner de Celada, sin base de datos ni límites."""
    report = await AnalysisService(fetch_site).analyze(url)
    failed = tuple(result.check for result in report.results if result.points)
    return Celada(report.grade.value, report.score, failed)


async def run(
    sites: Sequence[Site],
    *,
    analyze: Analyze,
    scan: Scan,
    pause: float,
    sleep: Sleep = asyncio.sleep,
) -> tuple[list[Row], dict[str, str]]:
    """Analiza y escanea cada web, una tras otra, con una pausa entre ellas.

    Un fallo en una web se anota en su fila y no detiene a las demás.

    Returns:
        Las filas, y el dominio de cada etiqueta (solo para el detalle local).
    """
    rows: list[Row] = []
    hosts: dict[str, str] = {}
    for number, site in enumerate(sites, start=1):
        if number > 1:
            await sleep(pause)
        label = f"web-{number:02d}"
        host = urlsplit(site.url).hostname or ""
        hosts[label] = host
        try:
            ours = await analyze(site.url)
        except ScannerError as error:
            rows.append(
                Row(label, site.category, "-", 0, (), None, type(error).__name__)
            )
            continue
        try:
            theirs: Observatory | None = await scan(host)
            error_text = None
        except CalibrationError as error:
            theirs, error_text = None, str(error)
        rows.append(
            Row(
                label,
                site.category,
                ours.grade,
                ours.score,
                ours.failed_checks,
                theirs,
                error_text,
            )
        )
    return rows, hosts


async def _collect(
    sites: Sequence[Site], pause: float
) -> tuple[list[Row], dict[str, str]]:
    async with httpx.AsyncClient() as client:
        return await run(
            sites,
            analyze=analyze_celada,
            scan=lambda host: scan_observatory(client, host),
            pause=pause,
        )


def _write(path: Path, data: list[dict[str, Any]]) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada: ``uv run python -m scripts.calibracion``."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--webs", default=str(DEFAULT_SITES), help="lista de webs")
    parser.add_argument(
        "--salida", default=str(DEFAULT_OUTPUT), help="carpeta de salida"
    )
    parser.add_argument(
        "--pausa", type=float, default=DEFAULT_PAUSE_SECONDS, help="segundos entre webs"
    )
    args = parser.parse_args(argv)
    try:
        sites = read_sites(Path(args.webs).read_text(encoding="utf-8"))
    except (OSError, CalibrationError) as error:
        print(f"No se puede leer la lista de webs: {error}", file=sys.stderr)
        return 2
    rows, hosts = asyncio.run(_collect(sites, args.pausa))
    output = Path(args.salida)
    output.mkdir(parents=True, exist_ok=True)
    _write(output / "resultados.json", results_json(rows))
    _write(output / "detalle.json", detail_json(rows, hosts))
    print(render_markdown(rows, summarize(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
