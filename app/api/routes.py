"""Endpoints de la API."""

from uuid import UUID

from fastapi import APIRouter, Response

from app.api.dependencies import RepositoryDep, ServiceDep, SessionDep
from app.api.errors import problem_responses
from app.scanner.errors import AnalysisNotFoundError
from app.schemas import AnalysisRequest, AnalysisResponse, HealthResponse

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
        "puede consultar después por su identificador."
    ),
    responses=problem_responses(403, 422, 500, 502, 504),
)
async def create_analysis(
    request: AnalysisRequest,
    response: Response,
    service: ServiceDep,
    repository: RepositoryDep,
    session: SessionDep,
) -> AnalysisResponse:
    """Analiza una URL y guarda el informe."""
    report = await service.analyze(request.url)
    await repository.add(report)
    await session.commit()
    response.headers["Location"] = f"/api/v1/analisis/{report.id}"
    return AnalysisResponse.from_report(report)


@router.get(
    "/analisis/{analysis_id}",
    response_model=AnalysisResponse,
    status_code=200,
    summary="Consultar un análisis guardado",
    description="Devuelve el informe de un análisis anterior, tal como se guardó.",
    responses=problem_responses(404, 422, 500),
)
async def get_analysis(
    analysis_id: UUID, repository: RepositoryDep
) -> AnalysisResponse:
    """Devuelve un análisis guardado."""
    report = await repository.get(analysis_id)
    if report is None:
        raise AnalysisNotFoundError
    return AnalysisResponse.from_report(report)
