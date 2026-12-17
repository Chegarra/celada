"""Dependencias de FastAPI compartidas por los endpoints."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Entrega una sesión de base de datos y la cierra al acabar la petición.

    Args:
        request: Petición en curso; la fábrica de sesiones está en la aplicación.

    Yields:
        Una sesión nueva, que no confirma nada por su cuenta.
    """
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
