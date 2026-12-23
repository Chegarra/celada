"""Endpoints de la API."""

from enum import StrEnum
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.api.dependencies import (
    ClientLimitDep,
    GuardDep,
    RepositoryDep,
    ServiceDep,
    SessionDep,
)
from app.api.errors import problem_responses
from app.export.html import render_html
from app.scanner.errors import AnalysisNotFoundError
from app.scanner.evolution import evolution_of
from app.scanner.repository import AnalysisRepository
from app.scanner.service import without_query
from app.scanner.url_guard import validate_url
from app.schemas import (
    AnalysisRequest,
    AnalysisResponse,
    HealthResponse,
    HistoryItemResponse,
)


class ExportFormat(StrEnum):
    """Formatos en los que se descarga un informe."""

    HTML = "html"
    JSON = "json"


MAX_HISTORY = 50
DEFAULT_HISTORY = 10

router = APIRouter(prefix="/api/v1")


@router.get(
    "/salud",
    response_model=HealthResponse,
    status_code=200,
    summary="Estado del servicio",
    description="Indica que el servicio está en marcha y atiende peticiones.",
    responses=problem_responses(500),
)
async def health() -> HealthResponse:
    """Responde que el servicio está en marcha."""
    return HealthResponse()


@router.post(
    "/analisis",
    response_model=AnalysisResponse,
    status_code=201,
    summary="Analizar una URL",
    description=(
        "Hace las peticiones necesarias a la web (como máximo 12, sin descargar el "
        "cuerpo), analiza sus cabeceras de seguridad y devuelve una nota de la A a "
        "la F con la explicación de cada comprobación. El informe se guarda y se "
        "puede consultar después por su identificador. Si la misma URL se analizó "
        "hace pocos minutos, devuelve ese informe con `desde_cache: true`, sin "
        "volver a conectar. Hay un límite de análisis por IP y otro por dominio."
    ),
    dependencies=[ClientLimitDep],
    responses={
        **problem_responses(403, 422, 429, 500, 502, 504),
        200: {
            "model": AnalysisResponse,
            "description": "Informe reciente de la caché (`desde_cache: true`).",
        },
    },
)
async def create_analysis(
    request: AnalysisRequest,
    response: Response,
    service: ServiceDep,
    guard: GuardDep,
    repository: RepositoryDep,
    session: SessionDep,
) -> AnalysisResponse:
    """Analiza una URL (o devuelve el análisis reciente) y guarda el informe."""
    outcome = await guard.analyze(service, request.url)
    report = outcome.report
    evolution = await evolution_of(report, repository)
    if outcome.from_cache:
        response.status_code = 200
    else:
        await repository.add(report)
        await session.commit()
        guard.remember(outcome)
        response.headers["Location"] = f"/api/v1/analisis/{report.id}"
    return AnalysisResponse.from_report(
        report, evolution, from_cache=outcome.from_cache
    )


@router.get(
    "/analisis/{analysis_id}",
    response_model=AnalysisResponse,
    status_code=200,
    summary="Consultar un análisis guardado",
    description=(
        "Devuelve el informe de un análisis anterior, tal como se guardó. La "
        "evolución es la que tenía respecto al análisis anterior de esa URL."
    ),
    responses=problem_responses(404, 422, 500),
)
async def get_analysis(
    analysis_id: UUID, repository: RepositoryDep
) -> AnalysisResponse:
    """Devuelve un análisis guardado."""
    return await _stored_response(analysis_id, repository)


async def _stored_response(
    analysis_id: UUID, repository: AnalysisRepository
) -> AnalysisResponse:
    """El informe guardado con su evolución, o `AnalysisNotFoundError`."""
    report = await repository.get(analysis_id)
    if report is None:
        raise AnalysisNotFoundError
    return AnalysisResponse.from_report(report, await evolution_of(report, repository))


@router.get(
    "/analisis/{analysis_id}/exportar",
    response_class=Response,
    status_code=200,
    summary="Exportar un análisis",
    description=(
        "Descarga el informe de un análisis guardado como archivo (`attachment`): "
        "`json` es el mismo informe que devuelve la consulta, y `html` es un "
        "documento autocontenido, sin scripts y con una CSP que bloquea cualquier "
        "código. Los valores de las cabeceras analizadas se muestran siempre como "
        "texto."
    ),
    responses={
        **problem_responses(404, 422, 500),
        200: {
            "description": "El informe como archivo descargable.",
            "content": {
                "application/json": {"schema": AnalysisResponse.model_json_schema()},
                "text/html": {"schema": {"type": "string"}},
            },
        },
    },
)
async def export_analysis(
    analysis_id: UUID,
    export_format: Annotated[
        ExportFormat,
        Query(alias="formato", description="Formato del archivo: `html` o `json`."),
    ],
    repository: RepositoryDep,
) -> Response:
    """Devuelve un análisis guardado como archivo descargable."""
    report = await _stored_response(analysis_id, repository)
    if export_format is ExportFormat.HTML:
        content, media_type = render_html(report), "text/html; charset=utf-8"
    else:
        content = report.model_dump_json(by_alias=True, indent=2)
        media_type = "application/json"
    filename = f"celada-{analysis_id}.{export_format.value}"
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/analisis",
    response_model=list[HistoryItemResponse],
    status_code=200,
    summary="Historial de una URL",
    description=(
        "Lista los análisis guardados de una URL, del más reciente al más antiguo. "
        "La URL se normaliza como al analizar: se ignoran la query y el fragmento. "
        "No hace ninguna petición a esa web."
    ),
    responses=problem_responses(422, 500),
)
async def list_analyses(
    repository: RepositoryDep,
    url: Annotated[str, Query(description="URL de la web, como al analizarla.")],
    limit: Annotated[
        int,
        Query(
            alias="limite",
            ge=1,
            le=MAX_HISTORY,
            description=f"Cuántos análisis como máximo (hasta {MAX_HISTORY}).",
        ),
    ] = DEFAULT_HISTORY,
) -> list[HistoryItemResponse]:
    """Devuelve el historial de una URL."""
    key = without_query(validate_url(url).url)
    reports = await repository.history(key, limit)
    return [HistoryItemResponse.from_report(report) for report in reports]
