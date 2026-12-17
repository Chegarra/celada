"""Modelos Pydantic de entrada y salida de la API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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
