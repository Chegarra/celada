"""Repositorio de análisis con SQLAlchemy asíncrono y PostgreSQL."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AnalysisRecord
from app.scanner.report import AnalysisReport

_REPORT = TypeAdapter(AnalysisReport)


def report_to_document(report: AnalysisReport) -> dict[str, Any]:
    """Convierte un informe en el documento JSON que se guarda."""
    document: dict[str, Any] = _REPORT.dump_python(report, mode="json")
    return document


def report_from_document(document: dict[str, Any]) -> AnalysisReport:
    """Reconstruye el informe de un documento guardado."""
    return _REPORT.validate_python(document)


class SqlAnalysisRepository:
    """Guarda los informes en la tabla `analyses`.

    Trabaja dentro de la sesión que recibe y no confirma nada: quien la creó decide
    cuándo hacer `commit`.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Crea el repositorio.

        Args:
            session: Sesión con el usuario de la aplicación.
        """
        self._session = session

    async def add(self, report: AnalysisReport) -> None:
        """Guarda un informe nuevo, sin confirmar la transacción."""
        self._session.add(
            AnalysisRecord(
                id=report.id,
                url=report.url,
                date=report.date,
                score=report.score,
                grade=report.grade.value,
                report=report_to_document(report),
            )
        )
        await self._session.flush()

    async def get(self, analysis_id: UUID) -> AnalysisReport | None:
        """Devuelve un informe, o `None` si no existe."""
        record = await self._session.get(AnalysisRecord, analysis_id)
        return report_from_document(record.report) if record else None

    async def history(self, url: str, limit: int) -> tuple[AnalysisReport, ...]:
        """Informes de una URL, del más reciente al más antiguo."""
        query = (
            select(AnalysisRecord.report)
            .where(AnalysisRecord.url == url)
            .order_by(AnalysisRecord.date.desc(), AnalysisRecord.id)
            .limit(limit)
        )
        documents = await self._session.scalars(query)
        return tuple(report_from_document(document) for document in documents)

    async def previous(self, report: AnalysisReport) -> AnalysisReport | None:
        """El análisis anterior de la misma URL, o `None` si es el primero.

        Es el primero que aparece después de este informe en el orden de `history`
        (fecha descendente y, si empatan, identificador ascendente).
        """
        query = (
            select(AnalysisRecord.report)
            .where(
                AnalysisRecord.url == report.url,
                or_(
                    AnalysisRecord.date < report.date,
                    and_(
                        AnalysisRecord.date == report.date,
                        AnalysisRecord.id > report.id,
                    ),
                ),
            )
            .order_by(AnalysisRecord.date.desc(), AnalysisRecord.id)
            .limit(1)
        )
        document = await self._session.scalar(query)
        return report_from_document(document) if document else None

    async def delete_older_than(self, cutoff: datetime) -> int:
        """Borra los informes anteriores a `cutoff`, sin confirmar la transacción."""
        result = await self._session.execute(
            delete(AnalysisRecord).where(AnalysisRecord.date < cutoff)
        )
        return int(result.rowcount)  # type: ignore[attr-defined]
