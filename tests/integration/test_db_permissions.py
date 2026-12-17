"""Comprueba con PostgreSQL real el mínimo privilegio de cada usuario (ADR 0001)."""

import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import TableClause, column, delete, func, insert, select, table, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from tests.integration.conftest import run_migrations

# Estos tests abren conexiones al PostgreSQL local y a ningún otro destino.
pytestmark = pytest.mark.allow_hosts(["127.0.0.1"])

DENIED = "permission denied|must be owner"


@pytest_asyncio.fixture
async def probe_table(
    owner_engine: AsyncEngine, migrated_database: None
) -> AsyncIterator[TableClause]:
    """Tabla creada por el propietario, como lo harán las migraciones futuras."""
    name = f"permission_probe_{uuid.uuid4().hex}"
    async with owner_engine.begin() as connection:
        await connection.execute(text(f"CREATE TABLE {name} (id int, note text)"))
    yield table(name, column("id"), column("note"))
    async with owner_engine.begin() as connection:
        await connection.execute(text(f"DROP TABLE IF EXISTS {name}"))


@pytest.mark.asyncio
async def test_database_users_are_neither_superusers_nor_can_create_roles_or_dbs(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    query = text(
        "SELECT rolsuper, rolcreaterole, rolcreatedb "
        "FROM pg_roles WHERE rolname = current_user"
    )

    for engine in (owner_engine, app_engine):
        async with engine.connect() as connection:
            assert (await connection.execute(query)).one() == (False, False, False)


@pytest.mark.asyncio
async def test_app_user_can_select_insert_and_delete_in_owner_tables(
    app_engine: AsyncEngine, probe_table: TableClause
) -> None:
    async with app_engine.begin() as connection:
        await connection.execute(insert(probe_table).values(id=1, note="a"))
        rows = await connection.execute(select(probe_table.c.id))
        assert rows.scalars().all() == [1]
        await connection.execute(delete(probe_table))
        remaining = await connection.execute(
            select(func.count()).select_from(probe_table)
        )
        assert remaining.scalar_one() == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE {table} SET note = 'b'",
        "TRUNCATE {table}",
        "DROP TABLE {table}",
        "ALTER TABLE {table} ADD COLUMN extra int",
        "CREATE TABLE created_by_app (id int)",
        "CREATE SCHEMA created_by_app",
        "CREATE ROLE created_by_app",
        "CREATE DATABASE created_by_app",
        "SELECT * FROM pg_authid",
    ],
)
async def test_app_user_cannot_modify_rows_change_the_schema_or_read_secrets(
    app_engine: AsyncEngine, probe_table: TableClause, statement: str
) -> None:
    # Sin transacción: CREATE DATABASE no puede ejecutarse dentro de una.
    autocommit = app_engine.execution_options(isolation_level="AUTOCOMMIT")
    async with autocommit.connect() as connection:
        with pytest.raises(DBAPIError, match=DENIED):
            await connection.execute(text(statement.format(table=probe_table.name)))


def test_migrations_can_be_applied_twice(
    owner_config: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_migrations(owner_config, monkeypatch)

    command.upgrade(Config("alembic.ini"), "head")
