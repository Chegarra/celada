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
from tests.fakes import FakeSite

pytestmark = [
    pytest.mark.allow_hosts(["127.0.0.1"]),
    pytest.mark.usefixtures("migrated_database"),
    pytest.mark.asyncio,
]

REPORT_FIELDS = {
    "id", "url", "url_final", "redirecciones", "fecha", "peticiones_realizadas",
    "desde_cache", "nota", "puntuacion", "tope_aplicado", "resumen", "resultados",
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
