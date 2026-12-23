"""Tests de los endpoints de análisis con PostgreSQL real y la web simulada."""

import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from ipaddress import ip_network

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_site_fetcher
from app.config import Settings
from app.main import create_app
from app.scanner import errors
from app.scanner.fetcher import SiteResponse
from app.scanner.url_guard import ValidatedURL
from tests.fakes import SECURE_HEADERS, FakeSite
from tests.integration.database import RELAXED_LIMITS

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

    async def analyze(
        self,
        url: str,
        headers: dict[str, str] | list[tuple[str, str]] | None = None,
    ) -> httpx.Response:
        """Pide un análisis y apunta su identificador para borrarlo después."""
        response = await self.client.post(
            "/api/v1/analisis", json={"url": url}, headers=headers
        )
        if response.status_code == 201:
            self.ids.append(response.json()["id"])
        return response


@asynccontextmanager
async def open_api(settings: Settings) -> AsyncIterator[Api]:
    """La aplicación real con esa configuración y limpieza de lo que se guarda."""
    application = create_app(settings)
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


@pytest_asyncio.fixture
async def api(app_config: Settings) -> AsyncIterator[Api]:
    """La aplicación sin límites ni caché que molesten."""
    async with open_api(app_config.model_copy(update=RELAXED_LIMITS)) as value:
        yield value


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
    exported = schema["paths"]["/api/v1/analisis/{analysis_id}/exportar"]["get"]

    assert set(post["responses"]) == {
        "200",
        "201",
        "403",
        "422",
        "429",
        "500",
        "502",
        "504",
    }
    assert set(get["responses"]) == {"200", "404", "422", "500"}
    assert set(exported["responses"]) == {"200", "404", "422", "500"}
    assert set(exported["responses"]["200"]["content"]) == {
        "application/json",
        "text/html",
    }
    assert exported["summary"] == "Exportar un análisis"
    assert exported["description"]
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


# --- Límites y caché (F4-06) ----------------------------------------------------


def limited(settings: Settings, **overrides: object) -> Settings:
    """Configuración sin límites salvo lo que pide el test."""
    return settings.model_copy(update={**RELAXED_LIMITS, **overrides})


async def count_stored(api: Api, url: str) -> int:
    async with api.app.state.session_factory() as session:
        result = await session.execute(
            text("SELECT count(*) FROM analyses WHERE url = :url"), {"url": url}
        )
        return int(result.scalar_one())


async def test_the_client_over_the_ip_limit_gets_a_429_and_nothing_is_saved(
    app_config: Settings,
) -> None:
    async with open_api(limited(app_config, ip_limit_per_minute=3)) as api:
        for _ in range(3):
            assert (await api.analyze(new_url())).status_code == 201
        blocked = new_url("/cuarta")

        response = await api.analyze(blocked)

        assert response.status_code == 429
        assert response.headers["content-type"] == "application/problem+json"
        retry_after = int(response.headers["retry-after"])
        assert 1 <= retry_after <= 60
        assert response.json()["detail"] == (
            "Demasiados análisis desde tu conexión. "
            f"Inténtalo de nuevo en {retry_after} segundos."
        )
        assert await count_stored(api, blocked) == 0
        assert len(api.site.requested) == 3


async def test_invalid_and_cached_requests_also_use_the_ip_allowance(
    app_config: Settings,
) -> None:
    async with open_api(limited(app_config, ip_limit_per_minute=2)) as api:
        invalid = await api.client.post("/api/v1/analisis", json={"url": "ftp://x"})
        missing = await api.client.post("/api/v1/analisis", json={})
        blocked = await api.analyze(new_url())

        assert (invalid.status_code, missing.status_code) == (422, 422)
        assert blocked.status_code == 429


async def test_a_forged_forwarded_header_does_not_skip_the_ip_limit(
    app_config: Settings,
) -> None:
    async with open_api(limited(app_config, ip_limit_per_minute=1)) as api:
        first = await api.analyze(new_url(), {"X-Forwarded-For": "198.51.100.1"})
        second = await api.analyze(new_url(), {"X-Forwarded-For": "198.51.100.2"})

        assert (first.status_code, second.status_code) == (201, 429)


async def test_behind_a_trusted_proxy_each_forwarded_client_has_its_own_limit(
    app_config: Settings,
) -> None:
    settings = limited(
        app_config,
        ip_limit_per_minute=1,
        trusted_proxies=(ip_network("127.0.0.1/32"),),
    )
    async with open_api(settings) as api:
        one = await api.analyze(new_url(), {"X-Forwarded-For": "198.51.100.1"})
        other = await api.analyze(new_url(), {"X-Forwarded-For": "198.51.100.2"})
        again = await api.analyze(new_url(), {"X-Forwarded-For": "198.51.100.1"})

        assert (one.status_code, other.status_code, again.status_code) == (
            201,
            201,
            429,
        )


async def test_a_domain_over_its_limit_gets_a_429_whoever_asks(
    app_config: Settings,
) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    async with open_api(limited(app_config, target_limit_per_hour=2)) as api:
        for path in ("/a", "/b"):
            api.site = FakeSite(final=f"https://{host}{path}")
            assert (await api.analyze(f"https://{host}{path}")).status_code == 201

        response = await api.analyze(
            f"https://{host}/c", {"X-Forwarded-For": "203.0.113.9"}
        )

        assert response.status_code == 429
        retry_after = int(response.headers["retry-after"])
        assert 3590 <= retry_after <= 3600
        assert response.json()["detail"].startswith(
            "Se han hecho demasiados análisis de esta web."
        )
        assert len(api.site.requested) == 1  # solo el de /b: el tercero no conectó
        assert await count_stored(api, f"https://{host}/c") == 0
        assert (await api.analyze(new_url())).status_code == 201


async def test_the_same_url_within_the_cache_time_is_served_from_the_cache(
    app_config: Settings,
) -> None:
    url = new_url()
    async with open_api(limited(app_config, cache_seconds=300)) as api:
        first = await api.analyze(url)
        requested = len(api.site.requested)

        second = await api.analyze(url)

        assert (first.status_code, second.status_code) == (201, 200)
        assert "location" not in second.headers
        assert first.json()["desde_cache"] is False
        assert second.json() == {**first.json(), "desde_cache": True}
        assert len(api.site.requested) == requested
        assert await count_stored(api, url) == 1


async def test_a_cached_report_can_be_read_by_its_id(app_config: Settings) -> None:
    async with open_api(limited(app_config, cache_seconds=300)) as api:
        url = new_url()
        await api.analyze(url)

        cached = (await api.analyze(url)).json()
        stored = await api.client.get(f"/api/v1/analisis/{cached['id']}")

        assert stored.status_code == 200
        assert stored.json() == {**cached, "desde_cache": False}


async def test_a_different_query_is_not_served_from_the_cache(
    app_config: Settings,
) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    async with open_api(limited(app_config, cache_seconds=300)) as api:
        api.site = FakeSite(final=f"https://{host}/")
        one = await api.analyze(f"https://{host}/?a=1")
        two = await api.analyze(f"https://{host}/?a=2")
        again = await api.analyze(f"https://{host}/?a=1")

        assert (one.status_code, two.status_code, again.status_code) == (201, 201, 200)
        assert again.json()["id"] == one.json()["id"] != two.json()["id"]
        assert await count_stored(api, f"https://{host}/") == 2


async def test_with_the_cache_off_every_request_is_analysed(
    app_config: Settings,
) -> None:
    async with open_api(limited(app_config, cache_seconds=0)) as api:
        url = new_url()

        statuses = [(await api.analyze(url)).status_code for _ in range(2)]

        assert statuses == [201, 201]
        assert await count_stored(api, url) == 2


async def test_a_cache_hit_does_not_spend_the_allowance_of_the_domain(
    app_config: Settings,
) -> None:
    async with open_api(
        limited(app_config, cache_seconds=300, target_limit_per_hour=1)
    ) as api:
        url = new_url()

        statuses = [(await api.analyze(url)).status_code for _ in range(3)]

        assert statuses == [201, 200, 200]


async def test_a_failed_analysis_is_not_cached(app_config: Settings) -> None:
    async with open_api(limited(app_config, cache_seconds=300)) as api:
        url = new_url()

        async def failing(target: ValidatedURL) -> SiteResponse:
            raise errors.FetchTimeoutError

        api.serve(failing)  # type: ignore[arg-type]
        assert (await api.analyze(url)).status_code == 504
        api.serve(FakeSite(final=url))

        assert (await api.analyze(url)).status_code == 201


async def test_the_second_analysis_of_a_cached_url_keeps_its_evolution(
    app_config: Settings,
) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    url = f"https://{host}/"
    async with open_api(limited(app_config, cache_seconds=300)) as api:
        api.site = FakeSite((), final=url)
        first = (await api.analyze(url)).json()
        api.site = FakeSite(final=url)
        other = (await api.analyze(f"{url}?nuevo=1")).json()

        cached = (await api.analyze(f"{url}?nuevo=1")).json()

        assert first["evolucion"] is None
        assert other["evolucion"]["id_anterior"] == first["id"]
        assert cached["evolucion"] == other["evolucion"]


async def test_several_forwarded_headers_are_read_as_one_list(
    app_config: Settings,
) -> None:
    settings = limited(
        app_config,
        ip_limit_per_minute=1,
        trusted_proxies=(ip_network("127.0.0.1/32"),),
    )
    async with open_api(settings) as api:
        forged = ("X-Forwarded-For", "203.0.113.50")
        one = await api.analyze(
            new_url(), [forged, ("X-Forwarded-For", "198.51.100.1")]
        )
        other = await api.analyze(
            new_url(), [forged, ("X-Forwarded-For", "198.51.100.2")]
        )
        again = await api.analyze(
            new_url(), [forged, ("X-Forwarded-For", "198.51.100.1")]
        )

        assert (one.status_code, other.status_code, again.status_code) == (
            201,
            201,
            429,
        )


async def test_a_report_that_could_not_be_saved_is_not_cached(
    app_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = new_url()
    async with open_api(limited(app_config, cache_seconds=300)) as api:
        with monkeypatch.context() as patch:

            async def broken(self: AsyncSession) -> None:
                raise OSError

            patch.setattr(AsyncSession, "commit", broken)
            failed = await api.analyze(url)

        retry = await api.analyze(url)

        assert failed.status_code == 500
        assert retry.status_code == 201
        assert await count_stored(api, url) == 1


# --- Exportación (F4-07) --------------------------------------------------------


async def export(api: Api, analysis_id: str, **params: str) -> httpx.Response:
    return await api.client.get(
        f"/api/v1/analisis/{analysis_id}/exportar", params=params
    )


async def test_the_json_export_is_the_stored_report_as_a_download(api: Api) -> None:
    created = (await api.analyze(new_url())).json()

    response = await export(api, created["id"], formato="json")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.headers["content-disposition"] == (
        f'attachment; filename="celada-{created["id"]}.json"'
    )
    assert response.json() == created


async def test_the_html_export_is_a_complete_document_as_a_download(api: Api) -> None:
    url = new_url("/pagina")
    api.site = FakeSite((), final=url)
    created = (await api.analyze(url)).json()

    response = await export(api, created["id"], formato="html")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.headers["content-disposition"] == (
        f'attachment; filename="celada-{created["id"]}.html"'
    )
    assert response.text.startswith("<!DOCTYPE html>")
    assert url in response.text
    assert 'http-equiv="Content-Security-Policy"' in response.text
    assert "content-security-policy" in response.text
    assert f">{created['nota']}</div>" in response.text


async def test_both_exports_include_the_evolution(api: Api) -> None:
    host = f"{uuid.uuid4().hex}.example.com"
    await analyze_site(api, host, ())
    second = await analyze_site(api, host, SECURE_HEADERS)

    as_json = (await export(api, str(second["id"]), formato="json")).json()
    as_html = (await export(api, str(second["id"]), formato="html")).text

    assert as_json["evolucion"] == second["evolucion"] is not None
    assert "Antes: F" in as_html
    assert "mejora" in as_html


async def test_an_unknown_analysis_cannot_be_exported(api: Api) -> None:
    for format_ in ("json", "html"):
        response = await export(api, str(uuid.uuid4()), formato=format_)

        assert response.status_code == 404
        assert response.headers["content-type"] == "application/problem+json"
        assert "content-disposition" not in response.headers


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        ({}, "Datos no válidos en: formato."),
        ({"formato": "pdf"}, "Datos no válidos en: formato."),
        ({"formato": "HTML"}, "Datos no válidos en: formato."),
        ({"formato": ""}, "Datos no válidos en: formato."),
    ],
)
async def test_a_missing_or_unknown_format_is_a_422(
    api: Api, params: dict[str, str], detail: str
) -> None:
    created = (await api.analyze(new_url())).json()

    response = await export(api, created["id"], **params)

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert "content-disposition" not in response.headers


async def test_an_id_that_is_not_a_uuid_cannot_be_exported(api: Api) -> None:
    response = await export(api, "no-es-un-uuid", formato="json")

    assert response.status_code == 422
    assert response.json()["detail"] == "Datos no válidos en: analysis_id."


MALICIOUS_HEADERS = (
    ("x-evil", "<script>alert(1)</script>"),
    ("server", '"><img src=x onerror=alert(1)>'),
    ("content-security-policy", "</pre><script>alert(2)</script>"),
    ("x-template", "{{ 31337 * 3 }}{% raw %}"),
)


async def test_malicious_headers_stay_text_in_both_exports(api: Api) -> None:
    api.site = FakeSite(MALICIOUS_HEADERS, final=new_url())
    created = (await api.analyze(new_url())).json()

    as_html = await export(api, created["id"], formato="html")
    as_json = await export(api, created["id"], formato="json")

    assert "<script" not in as_html.text.lower()
    assert "<img" not in as_html.text.lower()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in as_html.text
    assert "{{ 31337 * 3 }}" in as_html.text
    assert "94011" not in as_html.text  # lo que valdría si se evaluara
    assert as_json.headers["content-type"] == "application/json"
    assert as_json.json()["cabeceras"][0]["valor"] == "<script>alert(1)</script>"


async def test_exporting_does_not_use_the_analysis_limits(
    app_config: Settings,
) -> None:
    async with open_api(limited(app_config, ip_limit_per_minute=1)) as api:
        created = (await api.analyze(new_url())).json()

        statuses = [
            (await export(api, created["id"], formato="json")).status_code
            for _ in range(3)
        ]

        assert statuses == [200, 200, 200]
