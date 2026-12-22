"""Tabla de análisis.

El informe completo va en `report` (JSONB) y las columnas repiten lo que se usa
para buscar y ordenar (ADR 0014). La fecha lleva zona horaria. Los permisos por
defecto de la migración 0001 dan a `celada_app` solo SELECT, INSERT y DELETE.

Revisión: 0002
Anterior: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea la tabla `analyses` y su índice por URL y fecha.

    Los nombres de las restricciones CHECK llevan solo la parte final: el convenio
    de nombres de `Base` añade el prefijo `ck_analyses_`.
    """
    op.create_table(
        "analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column("grade", sa.String(length=1), nullable=False),
        sa.Column("report", JSONB(), nullable=False),
        sa.CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),
        sa.CheckConstraint(
            "grade IN ('A', 'B', 'C', 'D', 'E', 'F')", name="grade_valid"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_analyses"),
    )
    op.create_index("ix_analyses_url_date", "analyses", ["url", "date"])


def downgrade() -> None:
    """Borra la tabla y, con ella, todos los análisis guardados."""
    op.drop_index("ix_analyses_url_date", table_name="analyses")
    op.drop_table("analyses")
