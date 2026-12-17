"""${message}

Revisión: ${up_revision}
Anterior: ${down_revision | comma,n}
"""

from alembic import op
${imports if imports else ""}

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


def upgrade() -> None:
    """Aplica la migración."""
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    """Deshace la migración."""
    ${downgrades if downgrades else "pass"}
