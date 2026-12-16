"""Endpoints de la API."""

from fastapi import APIRouter

from app.api.errors import problem_responses
from app.schemas import HealthResponse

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
