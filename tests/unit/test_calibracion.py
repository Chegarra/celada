"""Tests de `scripts/calibracion.py` (F6-03, especificación 5.7).

El script se ejecuta a mano y llama a webs reales; aquí solo se prueba su lógica,
sin red: la lista de webs, la respuesta de Mozilla Observatory, la comparación y el
informe anonimizado.
"""

import json
import re
from pathlib import Path

import httpx
import pytest

from app.scanner.errors import ScannerError
from app.scanner.fetcher import fetch_site
from scripts import calibracion
from scripts.calibracion import (
    CalibrationError,
    Observatory,
    Row,
    Site,
    letter,
    letter_distance,
    parse_observatory,
    read_sites,
    render_markdown,
    summarize,
)

ROOT = Path(__file__).parent.parent.parent
PAYLOAD = {
    "id": 1,
    "details_url": "https://developer.mozilla.org/en-US/observatory/analyze?host=x",
    "algorithm_version": 4,
    "scanned_at": "2026-12-23T10:00:00.000Z",
    "error": None,
    "grade": "B+",
    "score": 82,
    "status_code": 200,
    "tests_failed": 2,
    "tests_passed": 8,
    "tests_quantity": 10,
}


def make_row(
    label: str = "web-01",
    celada: str = "B",
    score: int = 80,
    observatory: Observatory | None = None,
    error: str | None = None,
) -> Row:
    return Row(
        label=label,
        category="blog",
        celada_grade=celada,
        celada_score=score,
        failed_checks=("permissions-policy",),
        observatory=observatory,
        error=error,
    )


def obs(grade: str = "B+", score: int = 82) -> Observatory:
    return Observatory(grade=grade, score=score, passed=8, failed=2)


# --- La lista de webs ------------------------------------------------------------


def test_the_list_has_one_site_per_line_with_its_category() -> None:
    text = """
    # Comentario
    https://uno.example | administración

    https://dos.example/ruta | blog técnico
    """

    assert read_sites(text) == [
        Site("https://uno.example", "administración"),
        Site("https://dos.example/ruta", "blog técnico"),
    ]


def test_a_site_without_category_is_uncategorised() -> None:
    assert read_sites("https://uno.example") == [
        Site("https://uno.example", "sin categoría")
    ]


@pytest.mark.parametrize(
    "line", ["no es una url | x", "ftp://uno.example | x", "|", "https:// | x"]
)
def test_a_line_that_is_not_a_url_is_reported_with_its_number(line: str) -> None:
    with pytest.raises(CalibrationError, match="línea 2"):
        read_sites(f"https://uno.example | a\n{line}")


def test_both_http_and_https_sites_are_accepted() -> None:
    sites = read_sites("http://uno.example | a\nhttps://dos.example | b")

    assert [site.url for site in sites] == ["http://uno.example", "https://dos.example"]


def test_an_empty_list_is_an_error() -> None:
    with pytest.raises(CalibrationError, match="vacía"):
        read_sites("# nada\n\n")


# --- La respuesta de Observatory ---------------------------------------------------


def test_the_observatory_answer_is_read() -> None:
    result = parse_observatory(200, PAYLOAD)

    assert result == Observatory(grade="B+", score=82, passed=8, failed=2)


@pytest.mark.parametrize(
    ("grade", "expected"),
    [
        ("A+", "A"),
        ("A", "A"),
        ("A-", "A"),
        ("B+", "B"),
        ("B-", "B"),
        ("C", "C"),
        ("D-", "D"),
        ("F", "F"),
    ],
)
def test_an_observatory_grade_becomes_a_letter(grade: str, expected: str) -> None:
    assert letter(grade) == expected


@pytest.mark.parametrize("grade", ["", "E", "Z", "a", "A++"])
def test_an_unknown_observatory_grade_is_rejected(grade: str) -> None:
    with pytest.raises(CalibrationError):
        letter(grade)


@pytest.mark.parametrize(
    ("status", "payload", "message"),
    [
        (
            422,
            {"error": "invalid-hostname-lookup", "message": "x"},
            "invalid-hostname-lookup",
        ),
        (422, {}, "422"),
        (500, {"error": "boom"}, "boom"),
        (500, {}, "500"),
        (200, ["no", "es", "un", "objeto"], "inesperada"),
        (200, {"grade": "B"}, "inesperada"),
        (200, {**PAYLOAD, "score": "82"}, "inesperada"),
        (200, {**PAYLOAD, "grade": 5}, "inesperada"),
        (200, {**PAYLOAD, "grade": "E"}, "desconocida"),
        (200, {**PAYLOAD, "error": "algo"}, "algo"),
    ],
)
def test_an_error_or_a_strange_answer_is_reported(
    status: int, payload: object, message: str
) -> None:
    with pytest.raises(CalibrationError, match=message):
        parse_observatory(status, payload)


@pytest.mark.asyncio
async def test_the_scan_posts_the_host_with_an_identifiable_user_agent() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=PAYLOAD)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await calibracion.scan_observatory(client, "uno.example")

    assert result.grade == "B+"
    (request,) = seen
    assert request.method == "POST"
    assert str(request.url).startswith(calibracion.OBSERVATORY_URL)
    assert request.url.params["host"] == "uno.example"
    assert "Celada" in request.headers["user-agent"]


@pytest.mark.asyncio
async def test_a_network_failure_becomes_a_calibration_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin red")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CalibrationError, match="Observatory"):
            await calibracion.scan_observatory(client, "uno.example")


@pytest.mark.asyncio
async def test_an_answer_that_is_not_json_becomes_a_calibration_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CalibrationError, match="inesperada"):
            await calibracion.scan_observatory(client, "uno.example")


# --- Comparación --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ours", "theirs", "distance"),
    [("A", "A", 0), ("B", "A", 1), ("A", "C", -2), ("E", "F", -1), ("F", "D", 2)],
)
def test_the_distance_is_how_many_letters_celada_is_below_observatory(
    ours: str, theirs: str, distance: int
) -> None:
    assert letter_distance(ours, theirs) == distance


def test_the_summary_counts_matches_and_direction() -> None:
    rows = [
        make_row("web-01", "A", 95, obs("A+", 110)),  # igual
        make_row("web-02", "B", 80, obs("A", 95)),  # Celada, una letra por debajo
        make_row("web-03", "A", 92, obs("C", 55)),  # Celada, dos por encima
        make_row("web-04", "C", 60, None, error="x"),  # sin comparar
    ]

    summary = summarize(rows)

    assert summary.total == 4
    assert summary.compared == 3
    assert summary.same_letter == 1
    assert summary.within_one == 2
    assert summary.celada_stricter == 1
    assert summary.celada_more_lenient == 1
    # Observatory se limita a 100 para comparar: (95-100) + (80-95) + (92-55) / 3.
    assert summary.mean_score_difference == pytest.approx((-5 - 15 + 37) / 3)


def test_the_summary_of_an_empty_comparison_does_not_divide_by_zero() -> None:
    summary = summarize([make_row(error="x")])

    assert summary.compared == 0
    assert summary.mean_score_difference == 0


# --- Informe anonimizado ------------------------------------------------------------


def test_the_report_names_no_site_only_a_label_and_a_category() -> None:
    rows = [make_row("web-01", "B", 80, obs()), make_row("web-02", error="falló")]

    text = render_markdown(rows, summarize(rows))

    assert "web-01" in text
    assert "blog" in text
    assert "B+" in text
    assert "falló" in text
    assert not re.search(r"https?://|\.example", text)


def test_the_report_has_the_aggregate_figures() -> None:
    rows = [
        make_row("web-01", "A", 95, obs("A+", 110)),
        make_row("web-02", "B", 80, obs("A", 95)),
    ]

    text = render_markdown(rows, summarize(rows))

    assert "2 de 2" in text
    assert "Misma letra" in text


# --- El script no publica nada ------------------------------------------------------


def test_the_list_of_sites_and_the_raw_results_are_never_committed() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")

    assert ".calibracion/" in ignored


def test_the_script_does_not_hardcode_any_site() -> None:
    source = (ROOT / "scripts" / "calibracion.py").read_text(encoding="utf-8")
    urls = set(re.findall(r"https?://[\w./-]+", source))

    assert urls <= {
        "https://observatory-api.mdn.mozilla.net/api/v2/scan",
        "https://github.com/Chegarra/celada",
    }


def test_the_script_documents_how_to_run_it_by_hand() -> None:
    doc = calibracion.__doc__ or ""

    assert "uv run python -m scripts.calibracion" in doc
    assert ".calibracion/webs.txt" in doc


def test_the_detail_file_is_the_only_place_with_hosts(tmp_path: Path) -> None:
    rows = [make_row("web-01", "B", 80, obs())]
    hosts = {"web-01": "uno.example"}

    anonymous = calibracion.results_json(rows)
    detail = calibracion.detail_json(rows, hosts)

    assert "uno.example" not in json.dumps(anonymous)
    assert "uno.example" in json.dumps(detail)


# --- La ejecución -------------------------------------------------------------------


def sites(count: int) -> list[Site]:
    return [Site(f"https://web{n}.example/", f"categoría {n}") for n in range(count)]


@pytest.mark.asyncio
async def test_each_site_is_analysed_and_scanned_in_order_with_a_pause_between() -> (
    None
):
    log: list[str] = []

    async def analyze(url: str) -> calibracion.Celada:
        log.append(f"celada {url}")
        return calibracion.Celada("B", 80, ("permissions-policy",))

    async def scan(host: str) -> Observatory:
        log.append(f"observatory {host}")
        return obs()

    async def sleep(seconds: float) -> None:
        log.append(f"pausa {seconds}")

    rows, hosts = await calibracion.run(
        sites(3), analyze=analyze, scan=scan, pause=2.5, sleep=sleep
    )

    assert [row.label for row in rows] == ["web-01", "web-02", "web-03"]
    assert hosts == {
        "web-01": "web0.example",
        "web-02": "web1.example",
        "web-03": "web2.example",
    }
    assert log == [
        "celada https://web0.example/",
        "observatory web0.example",
        "pausa 2.5",
        "celada https://web1.example/",
        "observatory web1.example",
        "pausa 2.5",
        "celada https://web2.example/",
        "observatory web2.example",
    ]
    assert rows[0].category == "categoría 0"
    assert rows[0].celada_grade == "B"
    assert rows[0].failed_checks == ("permissions-policy",)
    assert rows[0].observatory == obs()


@pytest.mark.asyncio
async def test_a_failure_is_noted_in_its_row_and_does_not_stop_the_rest() -> None:
    async def analyze(url: str) -> calibracion.Celada:
        if "web0" in url:
            raise ScannerError
        return calibracion.Celada("A", 95, ())

    async def scan(host: str) -> Observatory:
        if "web1" in host:
            raise CalibrationError("Observatory: invalid-hostname-lookup")
        return obs("A", 95)

    async def sleep(seconds: float) -> None:
        return None

    rows, _ = await calibracion.run(
        sites(3), analyze=analyze, scan=scan, pause=0, sleep=sleep
    )

    assert rows[0].error == "ScannerError"
    assert rows[0].observatory is None
    assert not rows[0].comparable
    assert rows[1].error == "Observatory: invalid-hostname-lookup"
    assert rows[1].celada_grade == "A"
    assert not rows[1].comparable
    assert rows[2].comparable


@pytest.mark.asyncio
async def test_the_celada_analysis_uses_the_real_scanner_and_lists_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Result:
        def __init__(self, check: str, points: int) -> None:
            self.check, self.points = check, points

    class Report:
        grade = type("G", (), {"value": "C"})()
        score = 62
        results = (Result("hsts", 20), Result("csp", 0), Result("referrer", 5))

    class FakeService:
        def __init__(self, fetch: object) -> None:
            assert fetch is fetch_site

        async def analyze(self, url: str) -> Report:
            assert url == "https://web.example/"
            return Report()

    monkeypatch.setattr("scripts.calibracion.AnalysisService", FakeService)
    result = await calibracion.analyze_celada("https://web.example/")

    assert result == calibracion.Celada("C", 62, ("hsts", "referrer"))


# --- Punto de entrada ------------------------------------------------------


def test_main_fails_cleanly_when_the_list_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = calibracion.main(["--webs", str(tmp_path / "no-existe.txt")])

    assert code == 2
    assert "No se puede leer la lista de webs" in capsys.readouterr().err


def test_main_fails_cleanly_when_the_list_is_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    webs = tmp_path / "webs.txt"
    webs.write_text("esto no es una url", encoding="utf-8")

    assert calibracion.main(["--webs", str(webs)]) == 2
    assert "línea 1" in capsys.readouterr().err


def test_main_writes_anonymous_results_and_a_separate_detail(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    webs = tmp_path / "webs.txt"
    webs.write_text("https://uno.example | blog\n", encoding="utf-8")
    row = make_row("web-01", "B", 80, obs())

    async def fake_collect(
        sites: list[Site], pause: float
    ) -> tuple[list[Row], dict[str, str]]:
        assert sites == [Site("https://uno.example", "blog")]
        assert pause == 0.5
        return [row], {"web-01": "uno.example"}

    monkeypatch.setattr(calibracion, "_collect", fake_collect)

    code = calibracion.main(
        ["--webs", str(webs), "--salida", str(tmp_path / "out"), "--pausa", "0.5"]
    )

    assert code == 0
    output = capsys.readouterr().out
    assert "web-01" in output
    assert "uno.example" not in output
    results = (tmp_path / "out" / "resultados.json").read_text(encoding="utf-8")
    detail = (tmp_path / "out" / "detalle.json").read_text(encoding="utf-8")
    assert "uno.example" not in results
    assert json.loads(results)[0]["web"] == "web-01"
    assert json.loads(results)[0]["celada"]["nota"] == "B"
    assert json.loads(detail)[0]["dominio"] == "uno.example"


@pytest.mark.asyncio
async def test_collect_scans_through_one_shared_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def fake_analyze(url: str) -> calibracion.Celada:
        return calibracion.Celada("A", 95, ())

    async def fake_scan(client: httpx.AsyncClient, host: str) -> Observatory:
        assert isinstance(client, httpx.AsyncClient)
        calls.append(host)
        return obs("A", 95)

    monkeypatch.setattr(calibracion, "analyze_celada", fake_analyze)
    monkeypatch.setattr(calibracion, "scan_observatory", fake_scan)

    rows, hosts = await calibracion._collect(sites(1), 0)

    assert calls == ["web0.example"]
    assert rows[0].comparable
    assert hosts == {"web-01": "web0.example"}


def test_the_default_pause_between_sites_is_polite() -> None:
    assert calibracion.DEFAULT_PAUSE_SECONDS >= 2
