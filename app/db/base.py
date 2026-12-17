"""Base declarativa de los modelos de SQLAlchemy."""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Nombres predecibles para índices y restricciones: Alembic puede así
# modificarlos o borrarlos por su nombre en migraciones posteriores.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Clase base de todos los modelos (todavía no hay ninguno)."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
