"""Dependencias de FastAPI compartidas por los endpoints."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.client_ip import client_key
from app.db.repository import SqlAnalysisRepository
from app.scanner.errors import RateLimitedError
from app.scanner.fetcher import fetch_site
from app.scanner.limits import SlidingWindowLimiter
from app.scanner.protection import AnalysisGuard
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


def get_guard(request: Request) -> AnalysisGuard:
    """Entrega la caché y el límite por dominio de la aplicación."""
    guard: AnalysisGuard = request.app.state.guard
    return guard


def enforce_client_limit(request: Request) -> None:
    """Cuenta una petición de análisis contra el límite de su IP.

    Se aplica antes que cualquier otra comprobación, también a las peticiones que
    luego resulten no válidas o se sirvan de la caché.

    Raises:
        RateLimitedError: Si esa IP ha hecho demasiados análisis en el último minuto.
    """
    state = request.app.state
    limiter: SlidingWindowLimiter = state.client_limiter
    peer = request.client.host if request.client else None
    forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
    retry_after = limiter.hit(client_key(peer, forwarded, state.trusted_proxies))
    if retry_after is not None:
        raise RateLimitedError("client", retry_after)


ServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]
RepositoryDep = Annotated[AnalysisRepository, Depends(get_repository)]
GuardDep = Annotated[AnalysisGuard, Depends(get_guard)]
ClientLimitDep = Depends(enforce_client_limit)
