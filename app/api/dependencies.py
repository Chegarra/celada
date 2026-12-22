"""Dependencias de FastAPI compartidas por los endpoints."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.repository import SqlAnalysisRepository
from app.scanner.fetcher import fetch_site
from app.scanner.repository import AnalysisRepository
from app.scanner.service import AnalysisService, SiteFetcher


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


def get_site_fetcher() -> SiteFetcher:
    """Entrega quien hace las peticiones a la web analizada. Los tests lo sustituyen."""
    return fetch_site


def get_analysis_service(
    fetcher: Annotated[SiteFetcher, Depends(get_site_fetcher)],
) -> AnalysisService:
    """Crea el servicio de análisis con su cliente HTTP."""
    return AnalysisService(fetcher)


def get_repository(session: SessionDep) -> AnalysisRepository:
    """Crea el repositorio de análisis sobre la sesión de la petición."""
    return SqlAnalysisRepository(session)


ServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
RepositoryDep = Annotated[AnalysisRepository, Depends(get_repository)]
