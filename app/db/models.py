"""Modelos de la base de datos."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AnalysisRecord(Base):
    """Un análisis guardado (ADR 0014).

    Las columnas permiten buscar y ordenar; el informe completo está en `report`.
    Las filas no se modifican: `celada_app` solo puede insertar, leer y borrar.
    """

    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),
        CheckConstraint("grade IN ('A', 'B', 'C', 'D', 'E', 'F')", name="grade_valid"),
        Index("ix_analyses_url_date", "url", "date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    score: Mapped[int] = mapped_column(SmallInteger)
    grade: Mapped[str] = mapped_column(String(1))
    report: Mapped[dict[str, Any]] = mapped_column(JSONB)
