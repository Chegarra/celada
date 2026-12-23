"""Retención de los análisis guardados (especificación 6.8).

Los análisis se conservan `RETENCION_DIAS` días. Con `BORRADO_AUTOMATICO=true`,
una tarea de fondo borra los caducados al arrancar la aplicación y después cada
hora. Un análisis caducado puede seguir siendo legible hasta la siguiente pasada.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.repository import SqlAnalysisRepository

PURGE_INTERVAL_SECONDS = 3600


def cutoff(now: datetime, days: int) -> datetime:
    """Fecha anterior a la cual un análisis ha caducado.

    Args:
        now: Momento actual.
        days: Días de retención.
    """
    return now - timedelta(days=days)


def _utc_now() -> datetime:
    return datetime.now(UTC)


async def purge_expired(
    session_factory: async_sessionmaker[AsyncSession],
    days: int,
    *,
    clock: Callable[[], datetime] = _utc_now,
) -> int:
    """Borra los análisis que llevan guardados más de `days` días.

    Args:
        session_factory: Fábrica de sesiones con el usuario de la aplicación.
        days: Días de retención.
        clock: Reloj, para poder fijar «ahora» en los tests.

    Returns:
        Cuántos análisis se han borrado.
    """
    async with session_factory() as session:
        deleted = await SqlAnalysisRepository(session).delete_older_than(
            cutoff(clock(), days)
        )
        await session.commit()
    structlog.get_logger().info("análisis caducados borrados", deleted=deleted)
    return deleted


async def run_purge_loop(
    purge: Callable[[], Awaitable[object]],
    interval: float = PURGE_INTERVAL_SECONDS,
) -> None:
    """Ejecuta `purge` al empezar y después cada `interval` segundos.

    Un fallo se registra, sin su detalle (puede incluir datos de conexión), y no
    detiene el bucle. Solo termina cuando se cancela la tarea.

    Args:
        purge: El borrado que se repite.
        interval: Segundos entre una pasada y la siguiente.
    """
    while True:
        try:
            await purge()
        except Exception as error:
            structlog.get_logger().error(
                "no se pudieron borrar los análisis caducados",
                error=type(error).__name__,
            )
        await asyncio.sleep(interval)
