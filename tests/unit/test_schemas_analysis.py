"""Tests de los esquemas del informe (especificación 4.3)."""

import json

import pytest

from app.scanner.service import AnalysisService
from app.schemas import AnalysisRequest, AnalysisResponse
from tests.fakes import NOW, SECURE_HEADERS, FakeSite

REPORT_FIELDS = {
    "id", "url", "url_final", "redirecciones", "fecha", "peticiones_realizadas",
    "desde_cache", "nota", "puntuacion", "tope_aplicado", "resumen", "resultados",
    "bonus", "limitaciones", "cabeceras",
}  # fmt: skip
RESULT_FIELDS = {
    "comprobacion", "estado", "valor", "puntos", "explicacion", "recomendacion",
    "correcciones", "referencia",
}  # fmt: skip


async def response_for(headers: tuple[tuple[str, str], ...]) -> AnalysisResponse:
    site = FakeSite(headers, final="http://example.com/")
    service = AnalysisService(site, clock=lambda: NOW)
    return AnalysisResponse.from_report(await service.analyze("http://example.com"))


@pytest.mark.asyncio
async def test_the_json_uses_the_names_of_the_specification() -> None:
    headers = (*SECURE_HEADERS, ("set-cookie", "a=1"))
    response = await response_for(headers)

    body = json.loads(response.model_dump_json(by_alias=True))

    assert set(body) == REPORT_FIELDS
    assert set(body["resumen"]) == {"correctas", "mejorables", "con_fallos"}
    assert all(set(result) == RESULT_FIELDS for result in body["resultados"])
    assert set(body["cabeceras"][0]) == {"nombre", "valor"}
    assert body["fecha"] == "2026-12-21T10:30:00Z"
    assert body["desde_cache"] is False
    assert body["tope_aplicado"] == "Sin HTTPS: nota máxima D"
    assert {r["estado"] for r in body["resultados"]} >= {"falta", "riesgo"}
    assert any("nginx" in r["correcciones"] for r in body["resultados"])


@pytest.mark.asyncio
async def test_the_summary_and_the_headers_keep_their_values() -> None:
    response = await response_for((("x-a", "1"), ("x-a", "2")))

    assert [(h.name, h.value) for h in response.headers] == [("x-a", "1"), ("x-a", "2")]
    assert response.summary.failed == sum(
        r.status in {"falta", "riesgo"} for r in response.results
    )


def test_the_documented_examples_are_valid() -> None:
    for model in (AnalysisRequest, AnalysisResponse):
        for example in model.model_json_schema()["examples"]:
            assert model.model_validate(example)
