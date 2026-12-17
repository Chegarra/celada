"""Traducción de errores a Problem Details (RFC 9457).

Es el único sitio que construye respuestas de error. Ninguna incluye trazas,
mensajes internos ni los valores que envió el cliente.
"""

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.schemas import ProblemDetail

MEDIA_TYPE = "application/problem+json"

# Título y explicación por defecto de cada código.
_MESSAGES: dict[int, tuple[str, str]] = {
    404: ("No encontrado", "El recurso solicitado no existe."),
    405: ("Método no permitido", "Este recurso no admite ese método HTTP."),
    422: ("Datos no válidos", "La petición no es válida."),
    500: ("Error interno", "Se ha producido un error inesperado."),
}


def _problem(
    status: int, detail: str | None = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    title, default_detail = _MESSAGES.get(
        status, (HTTPStatus(status).phrase, HTTPStatus(status).phrase)
    )
    problem = ProblemDetail(title=title, status=status, detail=detail or default_detail)
    return JSONResponse(
        problem.model_dump(),
        status_code=status,
        headers=headers,
        media_type=MEDIA_TYPE,
    )


def _describe_validation_error(error: RequestValidationError) -> str:
    """Indica qué campos fallan sin repetir su contenido."""
    errors = error.errors()
    if any(item["type"] == "json_invalid" for item in errors):
        return "El cuerpo no es un JSON válido."
    # `loc` empieza por el origen del dato ("body", "query"...).
    fields = sorted(
        {".".join(map(str, item["loc"][1:])) or "cuerpo" for item in errors}
    )
    return f"Datos no válidos en: {', '.join(fields)}."


def problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Documenta en OpenAPI las respuestas de error de un endpoint.

    Args:
        statuses: Códigos HTTP que puede devolver.

    Returns:
        Valor para el parámetro `responses` de una ruta (`Any` es el tipo que
        define FastAPI).
    """
    schema = ProblemDetail.model_json_schema()
    return {
        status: {
            "description": _MESSAGES[status][0],
            "content": {MEDIA_TYPE: {"schema": schema}},
        }
        for status in statuses
    }


def register_error_handlers(app: FastAPI) -> None:
    """Sustituye los manejadores de error de FastAPI por los de Problem Details.

    Args:
        app: Aplicación en la que se registran.
    """

    @app.exception_handler(RequestValidationError)
    async def handle_validation(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        return _problem(422, _describe_validation_error(error))

    @app.exception_handler(HTTPException)
    async def handle_http(request: Request, error: HTTPException) -> JSONResponse:
        # FastAPI responde 400 si no puede leer el cuerpo. Para Celada cualquier
        # entrada no válida es un 422 (ADR 0003).
        if error.status_code == 400:
            return _problem(422, "No se ha podido leer el cuerpo de la petición.")
        # Starlette rellena `detail` en inglés; solo se conserva uno propio.
        phrase = HTTPStatus(error.status_code).phrase
        detail = None if error.detail == phrase else str(error.detail)
        headers = dict(error.headers) if error.headers else None
        return _problem(error.status_code, detail, headers)

    # La traza la registra el servidor, que vuelve a recibir la excepción.
    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, error: Exception) -> JSONResponse:
        return _problem(500)
