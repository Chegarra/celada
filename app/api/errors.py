"""Traducción de errores a Problem Details (RFC 9457).

Es el único sitio que construye respuestas de error. Ninguna incluye trazas,
mensajes internos ni los valores que envió el cliente.
"""

from http import HTTPStatus
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.scanner import errors
from app.schemas import ProblemDetail
from app.security_headers import headers_for

MEDIA_TYPE = "application/problem+json"

# Título y explicación por defecto de cada código.
_MESSAGES: dict[int, tuple[str, str]] = {
    403: ("Destino no permitido", "El destino no está permitido."),
    404: ("No encontrado", "El recurso solicitado no existe."),
    405: ("Método no permitido", "Este recurso no admite ese método HTTP."),
    422: ("Datos no válidos", "La petición no es válida."),
    429: ("Demasiadas peticiones", "Se ha superado el límite de uso."),
    500: ("Error interno", "Se ha producido un error inesperado."),
    502: ("Respuesta no válida del destino", "No se pudo analizar la web."),
    504: ("Tiempo agotado", "La web no respondió a tiempo."),
}

# Código HTTP de cada error del escáner (especificación 4.1).
_SCANNER_STATUS: dict[type[errors.ScannerError], int] = {
    errors.InvalidURLError: 422,
    errors.DestinationNotAllowedError: 403,
    errors.AnalysisNotFoundError: 404,
    errors.RateLimitedError: 429,
    errors.DNSResolutionError: 502,
    errors.ConnectionFailedError: 502,
    errors.TooManyRedirectsError: 502,
    errors.FetchTimeoutError: 504,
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
            "content": {
                MEDIA_TYPE: {"schema": {**schema, "examples": [_example(status)]}}
            },
        }
        for status in statuses
    }


def _example(status: int) -> dict[str, Any]:
    title, detail = _MESSAGES[status]
    return {"type": "about:blank", "title": title, "status": status, "detail": detail}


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

    @app.exception_handler(errors.ScannerError)
    async def handle_scanner(
        request: Request, error: errors.ScannerError
    ) -> JSONResponse:
        status = _SCANNER_STATUS.get(type(error))
        if status is None:
            structlog.get_logger().error(
                "error del escáner sin código HTTP",
                error=type(error).__name__,
                exc_info=error,
            )
            return _problem(500)
        # Sin URL ni IP: los mensajes de estos errores ya son fijos o genéricos.
        context: dict[str, str] = {}
        headers: dict[str, str] | None = None
        if isinstance(error, errors.RateLimitedError):
            context["scope"] = error.scope
            headers = {"Retry-After": str(error.retry_after)}
        structlog.get_logger().warning(
            "análisis rechazado", status=status, error=type(error).__name__, **context
        )
        return _problem(status, str(error), headers)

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
        # Esta respuesta la envía `ServerErrorMiddleware`, que está fuera del
        # middleware de cabeceras de seguridad.
        return _problem(500, headers=headers_for(request.url.path))
