"""Tests de los endpoints de análisis con PostgreSQL real y la web simulada."""

import uuid
from collections.abc import AsyncIterator, Callable

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import text

from app.api.dependencies import get_site_fetcher
from app.config import Settings
from app.main import create_app
from app.scanner import errors
from app.scanner.fetcher import SiteResponse
from app.scanner.url_guard import ValidatedURL
from tests.fakes import SECURE_HEADERS, FakeSite

pytestmark = [
    pytest.mark.allow_hosts(["127.0.0.1"]),
    pytest.mark.usefixtures("migrated_database"),
    pytest.mark.asyncio,
]

REPORT_FIELDS = {
    "id", "url", "url_final", "redirecciones", "fecha", "peticiones_realizadas",
    "desde_cache", "nota", "puntuacion", "tope_aplicado", "resumen", "evolucion",
    "resultados",
    "bonus", "limitaciones", "cabeceras",
}  # fmt: skip


def new_url(path: str = "/") -> str:
    return f"https://{uuid.uuid4().hex}.example.com{path}"


class Api:
    """Aplicación real con una web simulada y limpieza de lo que se guarda."""

    def __init__(self, app: FastAPI, client: httpx.AsyncClient) -> None:
        """Guarda la aplicación y el cliente."""
        self.app = app
        self.client = client
        self.site = FakeSite()
        self.ids: list[str] = []
        app.dependency_overrides[get_site_fetcher] = lambda: self.site

    def serve(self, site: FakeSite | Callable[[ValidatedURL], SiteResponse]) -> None:
        """Cambia la web simulada."""
        self.site = site  # type: ignore[assignment]

    async def analyze(self, url: str) -> httpx.Response:
        """Pide un análisis y apunta su identificador para borrarlo después."""
        response = await self.client.post("/api/v1/analisis", json={"url": url})
        if response.status_code == 201:
            self.ids.append(response.json()["id"])
        return response


@pytest_asyncio.fixture
async def api(app_config: Settings) -> AsyncIterator[Api]:
    application = create_app(app_config)
    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        value = Api(application, client)
        yield value
        async with application.state.session_factory() as session:
            for analysis_id in value.ids:
                await session.execute(
                    text("DELETE FROM analyses WHERE id = :id"),
                    {"id": uuid.UUID(analysis_id)},
                )
            await session.commit()


async def test_a_new_analysis_returns_201_with_the_complete_report(api: Api) -> None:
    response = await api.analyze(new_url())

    body = response.json()
    assert response.status_code == 201
    assert response.headers["content-type"] == "application/json"
    assert response.headers["location"] == f"/api/v1/analisis/{body['id']}"
    assert set(body) == REPORT_FIELDS
    assert (body["nota"], body["puntuacion"], body["tope_aplicado"]) == ("A", 100, None)
    assert body["desde_cache"] is False
    assert body["peticiones_realizadas"] == 2
    assert len(body["resultados"]) == 11


async def test_the_saved_analysis_can_be_read_back_identical(api: Api) -> None:
    created = (await api.analyze(new_url())).json()

    response = await api.client.get(f"/api/v1/analisis/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


async def test_bonuses_limitations_and_redirects_reach_the_response(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    hop = f"https://{host}/paso"
    headers = (
        ("strict-transport-security", "max-age=31536000; includeSubDomains; preload"),
    )
    api.site = FakeSite(headers, final=hop, redirects=(hop,))

    created = (await api.analyze(f"https://{host}/")).json()
    stored = (await api.client.get(f"/api/v1/analisis/{created['id']}")).json()

    assert created == stored
    assert created["redirecciones"] == [hop]
    assert created["bonus"] == ["HSTS con «preload»."]
    assert "<meta>" in created["limitaciones"][0]


async def test_the_failures_come_with_their_fixes(api: Api) -> None:
    api.site = FakeSite(())

    body = (await api.analyze(new_url())).json()

    by_check = {result["comprobacion"]: result for result in body["resultados"]}
    csp = by_check["content-security-policy"]
    assert (csp["estado"], csp["puntos"]) == ("falta", 25)
    assert "add_header Content-Security-Policy" in csp["correcciones"]["nginx"]
    assert by_check["x-xss-protection"]["correcciones"] == {}


async def test_the_whole_url_is_analysed_but_stored_without_query(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    api.site = FakeSite(final=f"https://{host}/")

    body = (await api.analyze(f"https://{host}/ruta?token=secreto#parte")).json()

    assert api.site.requested[0].query == "token=secreto"
    assert body["url"] == f"https://{host}/ruta"
    stored = await api.client.get(f"/api/v1/analisis/{body['id']}")
    assert "secreto" not in stored.text
    assert "parte" not in stored.text


async def test_an_unknown_analysis_is_a_404(api: Api) -> None:
    response = await api.client.get(f"/api/v1/analisis/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["detail"] == "Análisis no encontrado."


async def test_an_id_that_is_not_a_uuid_is_a_422(api: Api) -> None:
    response = await api.client.get("/api/v1/analisis/no-es-un-uuid")

    assert response.status_code == 422
    assert response.json()["detail"] == "Datos no válidos en: analysis_id."


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({}, "Datos no válidos en: url."),
        ({"url": 3}, "Datos no válidos en: url."),
        ({"url": "ftp://example.com"}, "Solo se permiten URLs http y https."),
        ({"url": "https://example.com:8080"}, "Solo se permiten los puertos 80 y 443."),
        (
            {"url": "https://u:p@example.com"},
            "La URL no puede incluir usuario ni contraseña.",
        ),
        ({"url": "https://example.com/" + "a" * 2048}, "La URL es demasiado larga."),
        (
            {"url": "http://2130706433"},
            "Las IP deben escribirse en el formato habitual.",
        ),
    ],
)
async def test_invalid_input_is_a_422_before_any_request(
    api: Api, body: dict[str, object], detail: str
) -> None:
    response = await api.client.post("/api/v1/analisis", json=body)

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert api.site.requested == []


@pytest.mark.parametrize(
    ("error", "status", "detail"),
    [
        (errors.DestinationNotAllowedError, 403, "Destino no permitido."),
        (errors.DNSResolutionError, 502, "No se pudo resolver el dominio."),
        (errors.ConnectionFailedError, 502, errors.ConnectionFailedError().args[0]),
        (errors.TooManyRedirectsError, 502, "Demasiadas redirecciones."),
        (errors.FetchTimeoutError, 504, "Tiempo agotado."),
    ],
)
async def test_a_failed_request_gives_its_error_and_saves_nothing(
    api: Api, error: type[errors.ScannerError], status: int, detail: str
) -> None:
    url = new_url("/secreto")

    async def failing(target: ValidatedURL) -> SiteResponse:
        raise error

    api.serve(failing)  # type: ignore[arg-type]
    response = await api.analyze(url)

    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["detail"] == detail
    assert "secreto" not in response.text
    assert "example.com" not in response.text
    async with api.app.state.session_factory() as session:
        count = await session.execute(
            text("SELECT count(*) FROM analyses WHERE url = :url"),
            {"url": url},
        )
        assert count.scalar_one() == 0


async def test_the_documentation_describes_both_endpoints(api: Api) -> None:
    schema = (await api.client.get("/openapi.json")).json()
    post = schema["paths"]["/api/v1/analisis"]["post"]
    get = schema["paths"]["/api/v1/analisis/{analysis_id}"]["get"]

    assert set(post["responses"]) == {"201", "403", "422", "500", "502", "504"}
    assert set(get["responses"]) == {"200", "404", "422", "500"}
    assert post["summary"] == "Analizar una URL"
    assert get["summary"] == "Consultar un análisis guardado"
    for operation in (post, get):
        assert operation["description"]
        assert "application/problem+json" in operation["responses"]["422"]["content"]
    problem = post["responses"]["403"]["content"]["application/problem+json"]
    assert problem["schema"]["examples"]
    components = schema["components"]["schemas"]
    assert components["AnalysisRequest"]["examples"]
    assert components["AnalysisResponse"]["examples"]


async def analyze_site(
    api: Api, host: str, headers: tuple[tuple[str, str], ...]
) -> dict[str, object]:
    api.site = FakeSite(headers, final=f"https://{host}/")
    response = await api.analyze(f"https://{host}/")
    assert response.status_code == 201
    body: dict[str, object] = response.json()
    return body


async def test_the_first_analysis_of_a_url_has_no_evolution(api: Api) -> None:
    body = await analyze_site(api, f"{uuid.uuid4().hex}.example.com", SECURE_HEADERS)

    assert body["evolucion"] is None


async def test_the_second_analysis_says_what_changed_since_the_first(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    first = await analyze_site(api, host, ())
    second = await analyze_site(api, host, SECURE_HEADERS)

    evolution = second["evolucion"]
    assert isinstance(evolution, dict)
    assert set(evolution) == {
        "id_anterior", "nota_anterior", "puntuacion_anterior", "fecha_anterior",
        "cambios",
    }  # fmt: skip
    assert evolution["id_anterior"] == first["id"]
    assert evolution["nota_anterior"] == first["nota"] == "F"
    assert evolution["puntuacion_anterior"] == first["puntuacion"]
    assert evolution["fecha_anterior"] == first["fecha"]
    changes = {change["comprobacion"]: change for change in evolution["cambios"]}
    assert changes["content-security-policy"] == {
        "comprobacion": "content-security-policy",
        "tendencia": "mejora",
        "estado_anterior": "falta",
        "estado": "correcto",
        "puntos_anteriores": 25,
        "puntos": 0,
    }
    assert {change["tendencia"] for change in changes.values()} == {"mejora"}


async def test_a_worse_analysis_reports_the_regressions(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    await analyze_site(api, host, SECURE_HEADERS)
    second = await analyze_site(api, host, ())

    changes = second["evolucion"]["cambios"]  # type: ignore[index]
    assert second["nota"] == "F"
    assert {change["tendencia"] for change in changes} == {"empeora"}


async def test_reading_an_analysis_keeps_the_evolution_it_had(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    first = await analyze_site(api, host, ())
    second = await analyze_site(api, host, SECURE_HEADERS)
    await analyze_site(api, host, ())

    read_first = (await api.client.get(f"/api/v1/analisis/{first['id']}")).json()
    read_second = (await api.client.get(f"/api/v1/analisis/{second['id']}")).json()

    assert read_first == first
    assert read_first["evolucion"] is None
    assert read_second == second
    assert read_second["evolucion"]["id_anterior"] == first["id"]


async def test_the_evolution_does_not_mix_different_urls(api: Api) -> None:
    await analyze_site(api, f"{uuid.uuid4().hex}.example.com", ())

    body = await analyze_site(api, f"{uuid.uuid4().hex}.example.com", SECURE_HEADERS)

    assert body["evolucion"] is None


async def history(api: Api, url: str, **params: int) -> httpx.Response:
    return await api.client.get("/api/v1/analisis", params={"url": url, **params})


async def test_the_history_lists_the_analyses_newest_first(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    reports = [await analyze_site(api, host, h) for h in ((), SECURE_HEADERS, ())]
    await analyze_site(api, f"{uuid.uuid4().hex}.example.com", ())

    response = await history(api, f"https://{host}/")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    items = response.json()
    assert [item["id"] for item in items] == [r["id"] for r in reversed(reports)]
    assert set(items[0]) == {"id", "fecha", "nota", "puntuacion", "url_final"}
    assert items[1]["nota"] == "A"
    assert items[0]["url_final"] == f"https://{host}/"


async def test_the_history_has_ten_analyses_by_default_and_obeys_the_limit(
    api: Api,
) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    for _ in range(11):
        await analyze_site(api, host, SECURE_HEADERS)

    default = await history(api, f"https://{host}/")
    limited = await history(api, f"https://{host}/", limite=2)
    wide = await history(api, f"https://{host}/", limite=50)

    assert [len(r.json()) for r in (default, limited, wide)] == [10, 2, 11]
    assert limited.json() == default.json()[:2]


async def test_the_history_normalises_the_url_like_an_analysis(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    report = await analyze_site(api, host, SECURE_HEADERS)

    for variant in (
        f"https://{host.upper()}/?token=secreto#parte",
        f"https://{host}:443/",
        f" https://{host}/ ",
    ):
        response = await history(api, variant)
        assert [item["id"] for item in response.json()] == [report["id"]], variant


async def test_the_history_of_an_unknown_url_is_an_empty_list(api: Api) -> None:
    response = await history(api, f"https://{uuid.uuid4().hex}.example.com/")

    assert response.status_code == 200
    assert response.json() == []


async def test_the_history_never_requests_the_web(api: Api) -> None:
    await history(api, "https://example.com/")
    await history(api, "http://127.0.0.1/")

    assert api.site.requested == []


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        ({}, "Datos no válidos en: url."),
        ({"url": "ftp://example.com"}, "Solo se permiten URLs http y https."),
        ({"url": "https://example.com:8080"}, "Solo se permiten los puertos 80 y 443."),
        ({"url": "https://example.com", "limite": 0}, "Datos no válidos en: limite."),
        ({"url": "https://example.com", "limite": 51}, "Datos no válidos en: limite."),
        ({"url": "https://example.com", "limite": "x"}, "Datos no válidos en: limite."),
    ],
)
async def test_a_bad_history_request_is_a_422(
    api: Api, params: dict[str, str | int], detail: str
) -> None:
    response = await api.client.get("/api/v1/analisis", params=params)

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert api.site.requested == []
