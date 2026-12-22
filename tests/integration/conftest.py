"""Fixtures de los tests de la API."""

import ssl
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.main import create_app
from tests.integration.database import (
    START_HINT,
    app_settings,
    explain_missing_configuration,
    owner_settings,
)
from tests.integration.tls import PUBLIC_DOMAIN, CertificateAuthority


class Sample(BaseModel):
    """Cuerpo de la ruta de prueba."""

    url: str


@pytest.fixture
def app() -> FastAPI:
    """Aplicación real con dos rutas añadidas para provocar errores."""
    application = create_app(Settings(_env_file=None, BD_CLAVE="no-se-usa"))

    @application.post("/prueba")
    async def validate(sample: Sample) -> None:
        return None

    @application.get("/fallo")
    async def fail() -> None:
        raise RuntimeError("detalle interno secreto")

    return application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Cliente que llama a la aplicación en memoria, sin abrir sockets."""
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as value:
        yield value


def load_settings(factory: Callable[[], Settings]) -> Settings:
    """Lee la configuración de la base de datos o falla explicando qué falta."""
    try:
        return factory()
    except ValidationError as error:
        pytest.fail(explain_missing_configuration(error), pytrace=False)


async def open_engine(settings: Settings) -> AsyncEngine:
    """Crea un motor sin pool y comprueba que la base de datos responde."""
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        async with engine.connect():
            pass
    except (OperationalError, OSError) as error:
        await engine.dispose()
        pytest.fail(f"No se puede conectar a PostgreSQL. {START_HINT}", pytrace=False)
        raise AssertionError from error  # pragma: no cover
    return engine


@pytest.fixture
def owner_config() -> Settings:
    """Configuración del propietario del esquema."""
    return load_settings(owner_settings)


@pytest.fixture
def app_config() -> Settings:
    """Configuración del usuario de la aplicación."""
    return load_settings(app_settings)


@pytest_asyncio.fixture
async def owner_engine(owner_config: Settings) -> AsyncIterator[AsyncEngine]:
    """Motor conectado como propietario."""
    engine = await open_engine(owner_config)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def app_engine(app_config: Settings) -> AsyncIterator[AsyncEngine]:
    """Motor conectado como el usuario de la aplicación."""
    engine = await open_engine(app_config)
    yield engine
    await engine.dispose()


def run_migrations(owner: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ejecuta `alembic upgrade head` como propietario, igual que el servicio.

    Las variables del propietario solo existen mientras dura la migración: si se
    quedaran puestas, los fixtures que se preparen después (como `app_config`)
    conectarían con el usuario equivocado.
    """
    configuration = Config("alembic.ini")
    with monkeypatch.context() as patch:
        patch.setenv("BD_USUARIO", owner.db_user)
        patch.setenv("BD_CLAVE", owner.db_password.get_secret_value())
        try:
            command.upgrade(configuration, "head")
        except (OperationalError, OSError) as error:
            pytest.fail(
                f"No se puede conectar a PostgreSQL. {START_HINT}", pytrace=False
            )
            raise AssertionError from error  # pragma: no cover


@pytest.fixture
def migrated_database(owner_config: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Garantiza que las migraciones están aplicadas antes del test."""
    run_migrations(owner_config, monkeypatch)


@pytest.fixture(scope="module")
def authority(tmp_path_factory: pytest.TempPathFactory) -> CertificateAuthority:
    """Autoridad de certificación de prueba, creada una vez por módulo."""
    return CertificateAuthority.create(tmp_path_factory.mktemp("ca"))


@pytest.fixture(scope="module")
def certificate(authority: CertificateAuthority) -> tuple[Path, Path]:
    """Certificado y clave del dominio público de pruebas."""
    return authority.issue(PUBLIC_DOMAIN)


@pytest.fixture(scope="module")
def trusted(authority: CertificateAuthority) -> ssl.SSLContext:
    """Contexto TLS que solo confía en la CA de prueba."""
    return ssl.create_default_context(cafile=str(authority.certificate))
