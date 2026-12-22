"""Interfaz de la persistencia de análisis.

El servicio depende de este `Protocol`, no de SQLAlchemy ni de PostgreSQL; la
implementación está en `app/db/repository.py`.
"""

from typing import Protocol
from uuid import UUID

from app.scanner.report import AnalysisReport


class AnalysisRepository(Protocol):
    """Guarda y recupera informes de análisis. No confirma la transacción."""

    async def add(self, report: AnalysisReport) -> None:
        """Guarda un informe nuevo. Los informes no se modifican después."""
        ...

    async def get(self, analysis_id: UUID) -> AnalysisReport | None:
        """Devuelve un informe, o `None` si no existe."""
        ...

    async def history(self, url: str, limit: int) -> tuple[AnalysisReport, ...]:
        """Informes de una URL, del más reciente al más antiguo."""
        ...
