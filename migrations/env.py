"""Entorno de Alembic: aplica las migraciones de forma asíncrona.

Se conecta con las credenciales de `Settings`. Las migraciones deben ejecutarse
con el usuario propietario del esquema (`BD_USUARIO=celada_owner`), nunca con el
de la aplicación, que no puede crear ni modificar tablas.
"""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.db import models  # noqa: F401  (registra las tablas en Base.metadata)
from app.db.base import Base

target_metadata = Base.metadata


def run_migrations(connection: Connection) -> None:
    """Aplica las migraciones pendientes con una conexión ya abierta."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Abre una conexión asíncrona y ejecuta las migraciones en ella."""
    engine = create_async_engine(Settings().database_url, poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    msg = "Las migraciones sin conexión no están soportadas."
    raise RuntimeError(msg)

asyncio.run(run_async_migrations())
