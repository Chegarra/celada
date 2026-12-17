"""Motor y sesiones asíncronas de PostgreSQL."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings

CONNECT_TIMEOUT_SECONDS = 5


def create_engine(settings: Settings) -> AsyncEngine:
    """Crea el motor de conexiones. No se conecta hasta la primera consulta.

    Args:
        settings: Configuración con las credenciales del proceso.

    Returns:
        El motor, que debe cerrarse con `dispose()` al parar la aplicación.
    """
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_timeout=CONNECT_TIMEOUT_SECONDS,
        connect_args={"timeout": CONNECT_TIMEOUT_SECONDS},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Crea la fábrica de sesiones de un motor.

    Args:
        engine: Motor del que salen las conexiones.

    Returns:
        Fábrica de sesiones; sus objetos siguen siendo legibles tras `commit`.
    """
    return async_sessionmaker(engine, expire_on_commit=False)
