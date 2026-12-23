"""Interfaz de la persistencia de análisis.

El servicio depende de este `Protocol`, no de SQLAlchemy ni de PostgreSQL; la
implementación está en `app/db/repository.py`.
"""

from datetime import datetime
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

    async def previous(self, report: AnalysisReport) -> AnalysisReport | None:
        """El análisis anterior de la misma URL, o `None` si es el primero.

        «Anterior» sigue el orden de `history`: el siguiente que aparece después de
        este informe. El propio informe nunca se devuelve a sí mismo.
        """
        ...

    async def delete_older_than(self, cutoff: datetime) -> int:
        """Borra los informes anteriores a `cutoff` y devuelve cuántos son.

        El informe que lleva exactamente esa fecha se conserva.
        """
        ...
