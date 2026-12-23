"""Tests de los esquemas del informe (especificación 4.3)."""

import json
from datetime import timedelta

import pytest

from app.scanner.evolution import compare
from app.scanner.service import AnalysisService
from app.schemas import AnalysisRequest, AnalysisResponse, HistoryItemResponse
from tests.fakes import NOW, SECURE_HEADERS, FakeSite

REPORT_FIELDS = {
    "id", "url", "url_final", "redirecciones", "fecha", "peticiones_realizadas",
    "desde_cache", "nota", "puntuacion", "tope_aplicado", "resumen", "evolucion",
    "resultados",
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


@pytest.mark.asyncio
async def test_without_a_previous_analysis_the_evolution_is_null() -> None:
    response = await response_for(SECURE_HEADERS)

    assert json.loads(response.model_dump_json(by_alias=True))["evolucion"] is None


@pytest.mark.asyncio
async def test_the_evolution_uses_the_names_of_the_specification() -> None:
    old_date = NOW - timedelta(days=7)
    before = await AnalysisService(
        FakeSite((), final="http://example.com/"), clock=lambda: old_date
    ).analyze("http://example.com")
    now = await AnalysisService(
        FakeSite(SECURE_HEADERS, final="http://example.com/"), clock=lambda: NOW
    ).analyze("http://example.com")

    response = AnalysisResponse.from_report(now, compare(now, before))

    body = json.loads(response.model_dump_json(by_alias=True))["evolucion"]
    assert set(body) == {
        "id_anterior", "nota_anterior", "puntuacion_anterior", "fecha_anterior",
        "cambios",
    }  # fmt: skip
    assert body["id_anterior"] == str(before.id)
    assert body["nota_anterior"] == before.grade.value
    assert body["puntuacion_anterior"] == before.score
    assert body["fecha_anterior"] == "2026-12-14T10:30:00Z"
    assert body["cambios"]
    expected = {
        "comprobacion", "tendencia", "estado_anterior", "estado",
        "puntos_anteriores", "puntos",
    }  # fmt: skip
    assert all(change.keys() == expected for change in body["cambios"])
    assert {change["tendencia"] for change in body["cambios"]} == {"mejora"}


@pytest.mark.asyncio
async def test_a_history_item_summarises_the_report() -> None:
    site = FakeSite(SECURE_HEADERS, final="https://example.com/")
    report = await AnalysisService(site, clock=lambda: NOW).analyze(
        "http://example.com"
    )

    body = json.loads(
        HistoryItemResponse.from_report(report).model_dump_json(by_alias=True)
    )

    assert body == {
        "id": str(report.id),
        "fecha": "2026-12-21T10:30:00Z",
        "nota": report.grade.value,
        "puntuacion": report.score,
        "url_final": "https://example.com/",
    }
