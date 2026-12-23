"""Modelos Pydantic de entrada y salida de la API."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.config import JsonDict

from app.scanner.evolution import Change, Evolution, Trend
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


class ChangeResponse(_Output):
    """Una comprobación que ha mejorado o empeorado desde el análisis anterior."""

    check: str = Field(alias="comprobacion", description="Identificador.")
    trend: Trend = Field(
        alias="tendencia",
        description="`mejora` si resta menos puntos; si no, `empeora`.",
    )
    previous_status: Status | None = Field(
        alias="estado_anterior",
        description="Estado anterior, o `null` si la comprobación no existía.",
    )
    status: Status | None = Field(
        description="Estado actual, o `null` si la comprobación ya no existe.",
        alias="estado",
    )
    previous_points: int = Field(
        alias="puntos_anteriores", description="Puntos restados antes."
    )
    points: int = Field(alias="puntos", description="Puntos restados ahora.")

    @classmethod
    def from_change(cls, change: Change) -> Self:
        """Convierte un cambio del dominio en su respuesta."""
        return cls(
            check=change.check,
            trend=change.trend,
            previous_status=change.previous_status,
            status=change.status,
            previous_points=change.previous_points,
            points=change.points,
        )


class EvolutionResponse(_Output):
    """Qué ha cambiado respecto al análisis anterior de la misma URL."""

    previous_id: UUID = Field(
        alias="id_anterior", description="Identificador del análisis anterior."
    )
    previous_grade: Grade = Field(alias="nota_anterior", description="Nota anterior.")
    previous_score: int = Field(
        alias="puntuacion_anterior", description="Puntuación anterior."
    )
    previous_date: datetime = Field(
        alias="fecha_anterior", description="Fecha del análisis anterior, en UTC."
    )
    changes: list[ChangeResponse] = Field(
        alias="cambios", description="Comprobaciones que han mejorado o empeorado."
    )

    @classmethod
    def from_evolution(cls, evolution: Evolution) -> Self:
        """Convierte la evolución del dominio en su respuesta."""
        return cls(
            previous_id=evolution.previous_id,
            previous_grade=evolution.previous_grade,
            previous_score=evolution.previous_score,
            previous_date=evolution.previous_date,
            changes=[ChangeResponse.from_change(c) for c in evolution.changes],
        )


class HistoryItemResponse(_Output):
    """Un análisis en el historial de una URL. El detalle está en su identificador."""

    id: UUID = Field(description="Identificador del análisis.")
    date: datetime = Field(alias="fecha", description="Momento del análisis, en UTC.")
    grade: Grade = Field(alias="nota", description="Nota de la A a la F.")
    score: int = Field(alias="puntuacion", description="Puntuación de 0 a 100.")
    final_url: str = Field(
        alias="url_final",
        description="URL de la respuesta evaluada, tras redirecciones.",
    )

    @classmethod
    def from_report(cls, report: AnalysisReport) -> Self:
        """Resume un informe para el historial."""
        return cls(
            id=report.id,
            date=report.date,
            grade=report.grade,
            score=report.score,
            final_url=report.final_url,
        )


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
    "evolucion": {
        "id_anterior": "0b9d3c1a-52e4-4f7b-8a16-7c2e4d9f1b33",
        "nota_anterior": "C",
        "puntuacion_anterior": 65,
        "fecha_anterior": "2026-12-14T09:00:00Z",
        "cambios": [
            {
                "comprobacion": "strict-transport-security",
                "tendencia": "mejora",
                "estado_anterior": "falta",
                "estado": "correcto",
                "puntos_anteriores": 15,
                "puntos": 0,
            }
        ],
    },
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
    evolution: EvolutionResponse | None = Field(
        alias="evolucion",
        description="Cambios desde el análisis anterior; `null` si es el primero.",
    )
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
    def from_report(
        cls,
        report: AnalysisReport,
        evolution: Evolution | None = None,
        *,
        from_cache: bool = False,
    ) -> Self:
        """Convierte el informe del dominio en la respuesta de la API.

        Args:
            report: El informe.
            evolution: Su comparación con el análisis anterior, si lo hay.
            from_cache: Si el informe viene de la caché y no se ha vuelto a analizar.
        """
        return cls(
            id=report.id,
            url=report.url,
            final_url=report.final_url,
            redirects=list(report.redirects),
            date=report.date,
            requests_made=report.requests_made,
            from_cache=from_cache,
            grade=report.grade,
            score=report.score,
            applied_cap=report.applied_cap,
            summary=SummaryResponse(
                correct=report.summary.correct,
                improvable=report.summary.improvable,
                failed=report.summary.failed,
            ),
            evolution=EvolutionResponse.from_evolution(evolution)
            if evolution
            else None,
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
