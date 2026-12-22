"""Modelos Pydantic de entrada y salida de la API."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.config import JsonDict

from app.scanner.report import AnalysisReport
from app.scanner.rules.base import Status
from app.scanner.scoring import Grade


class HealthResponse(BaseModel):
    """Estado del servicio."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"estado": "ok"}]})

    status: Literal["ok"] = Field("ok", serialization_alias="estado")


class ProblemDetail(BaseModel):
    """Error en formato Problem Details (RFC 9457)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "type": "about:blank",
                    "title": "Datos no válidos",
                    "status": 422,
                    "detail": "Datos no válidos en: url.",
                }
            ]
        }
    )

    type: str = "about:blank"
    title: str
    status: int
    detail: str


class AnalysisRequest(BaseModel):
    """Petición de un análisis."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"url": "https://ejemplo.com"}]}
    )

    url: str = Field(description="URL de la web que se quiere analizar (http o https).")


class _Output(BaseModel):
    """Base de los modelos de salida: nombres en español en el JSON."""

    model_config = ConfigDict(populate_by_name=True, frozen=True)


class SummaryResponse(_Output):
    """Recuento de las comprobaciones. Las informativas no cuentan."""

    correct: int = Field(alias="correctas", description="Comprobaciones correctas.")
    improvable: int = Field(
        alias="mejorables", description="Comprobaciones mejorables."
    )
    failed: int = Field(alias="con_fallos", description="Comprobaciones con fallos.")


class CheckResultResponse(_Output):
    """Resultado de una comprobación."""

    check: str = Field(
        alias="comprobacion",
        description="Identificador de la comprobación, como `x-content-type-options`.",
    )
    status: Status = Field(alias="estado", description="Cómo ha quedado.")
    value: str | None = Field(
        alias="valor",
        description="Lo que envió el servidor, o `null` si no envió nada.",
    )
    points: int = Field(alias="puntos", description="Puntos restados (0 si está bien).")
    explanation: str = Field(
        alias="explicacion", description="Qué hace esta protección."
    )
    recommendation: str = Field(
        alias="recomendacion", description="Cómo corregirlo, con un ejemplo."
    )
    fixes: dict[str, str] = Field(
        alias="correcciones",
        description="Configuración lista para copiar, por servidor.",
    )
    reference: str = Field(alias="referencia", description="Enlace a MDN u OWASP.")


class HeaderResponse(_Output):
    """Una cabecera de la respuesta analizada. Las cookies van sin valor."""

    name: str = Field(alias="nombre", description="Nombre de la cabecera.")
    value: str = Field(alias="valor", description="Valor de la cabecera.")


_EXAMPLE_FIX = 'add_header Permissions-Policy "camera=(), microphone=()" always;'
_EXAMPLE_REFERENCE = (
    "https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/"
    "Permissions-Policy"
)
_EXAMPLE_REPORT: JsonDict = {
    "id": "6f1c2a4e-8b7d-4c1e-9a52-3d0f5b7e9a10",
    "url": "https://ejemplo.com/",
    "url_final": "https://ejemplo.com/",
    "redirecciones": [],
    "fecha": "2026-12-21T10:30:00Z",
    "peticiones_realizadas": 2,
    "desde_cache": False,
    "nota": "B",
    "puntuacion": 80,
    "tope_aplicado": None,
    "resumen": {"correctas": 7, "mejorables": 1, "con_fallos": 1},
    "resultados": [
        {
            "comprobacion": "permissions-policy",
            "estado": "falta",
            "valor": None,
            "puntos": 5,
            "explicacion": "Limita qué funciones del navegador puede usar tu web.",
            "recomendacion": "Permissions-Policy: camera=(), microphone=().",
            "correcciones": {"nginx": _EXAMPLE_FIX},
            "referencia": _EXAMPLE_REFERENCE,
        }
    ],
    "bonus": ["HSTS con «preload»."],
    "limitaciones": [],
    "cabeceras": [{"nombre": "server", "valor": "nginx"}],
}


class AnalysisResponse(_Output):
    """Informe de un análisis (especificación 4.3)."""

    model_config = ConfigDict(
        populate_by_name=True,
        frozen=True,
        json_schema_extra={"examples": [_EXAMPLE_REPORT]},
    )

    id: UUID = Field(description="Identificador del análisis.")
    url: str = Field(description="URL pedida, sin query ni fragmento.")
    final_url: str = Field(
        alias="url_final",
        description="URL de la respuesta evaluada, tras redirecciones.",
    )
    redirects: list[str] = Field(
        alias="redirecciones", description="URLs visitadas después de la pedida."
    )
    date: datetime = Field(alias="fecha", description="Momento del análisis, en UTC.")
    requests_made: int = Field(
        alias="peticiones_realizadas", description="Peticiones hechas a la web."
    )
    from_cache: bool = Field(
        alias="desde_cache", description="`true` si el informe viene de la caché."
    )
    grade: Grade = Field(alias="nota", description="Nota de la A a la F.")
    score: int = Field(alias="puntuacion", description="Puntuación de 0 a 100.")
    applied_cap: str | None = Field(
        alias="tope_aplicado",
        description="Motivo por el que la nota está limitada, o `null`.",
    )
    summary: SummaryResponse = Field(alias="resumen")
    results: list[CheckResultResponse] = Field(
        alias="resultados", description="Una entrada por comprobación."
    )
    bonuses: list[str] = Field(
        alias="bonus", description="Buenas prácticas adicionales detectadas."
    )
    limitations: list[str] = Field(
        alias="limitaciones", description="Lo que el análisis no puede ver."
    )
    headers: list[HeaderResponse] = Field(
        alias="cabeceras", description="Cabeceras recibidas; las cookies, sin valor."
    )

    @classmethod
    def from_report(cls, report: AnalysisReport) -> Self:
        """Convierte el informe del dominio en la respuesta de la API."""
        return cls(
            id=report.id,
            url=report.url,
            final_url=report.final_url,
            redirects=list(report.redirects),
            date=report.date,
            requests_made=report.requests_made,
            from_cache=False,
            grade=report.grade,
            score=report.score,
            applied_cap=report.applied_cap,
            summary=SummaryResponse(
                correct=report.summary.correct,
                improvable=report.summary.improvable,
                failed=report.summary.failed,
            ),
            results=[
                CheckResultResponse(
                    check=result.check,
                    status=result.status,
                    value=result.value,
                    points=result.points,
                    explanation=result.explanation,
                    recommendation=result.recommendation,
                    fixes=dict(result.fixes),
                    reference=result.reference,
                )
                for result in report.results
            ],
            bonuses=list(report.bonuses),
            limitations=list(report.limitations),
            headers=[HeaderResponse(name=n, value=v) for n, v in report.headers],
        )
