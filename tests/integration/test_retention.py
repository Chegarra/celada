"""Comprueba con PostgreSQL real el borrado de análisis caducados (F4-05)."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.testing import capture_logs

from app.config import Settings
from app.db.repository import SqlAnalysisRepository
from app.db.session import create_engine, create_session_factory
from app.main import create_app
from app.retention import purge_expired
from app.scanner.report import AnalysisReport
from app.scanner.service import AnalysisService
from tests.fakes import NOW, FakeSite

pytestmark = [
    pytest.mark.allow_hosts(["127.0.0.1"]),
    pytest.mark.usefixtures("migrated_database"),
    pytest.mark.asyncio,
]


async def analysis_from(days_ago: int, *, now: datetime) -> AnalysisReport:
    url = f"https://{uuid.uuid4().hex}.example.com/"
    when = now - timedelta(days=days_ago)
    return await AnalysisService(FakeSite(final=url), clock=lambda: when).analyze(url)


class Store:
    """Sesiones de la aplicación y limpieza de lo que guardan los tests."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        """Guarda la fábrica de sesiones."""
        self.factory = factory
        self.ids: list[uuid.UUID] = []

    async def save(self, report: AnalysisReport) -> None:
        async with self.factory() as session:
            await SqlAnalysisRepository(session).add(report)
            await session.commit()
        self.ids.append(report.id)

    async def exists(self, report: AnalysisReport) -> bool:
        async with self.factory() as session:
            return await SqlAnalysisRepository(session).get(report.id) is not None


@pytest_asyncio.fixture
async def store(app_config: Settings) -> AsyncIterator[Store]:
    engine = create_engine(app_config)
    value = Store(create_session_factory(engine))
    yield value
    async with value.factory() as session:
        for analysis_id in value.ids:
            await session.execute(
                text("DELETE FROM analyses WHERE id = :id"), {"id": analysis_id}
            )
        await session.commit()
    await engine.dispose()


async def wait_until_gone(
    store: Store, report: AnalysisReport, *, tries: int = 100
) -> bool:
    for _ in range(tries):
        if not await store.exists(report):
            return True
        await asyncio.sleep(0.05)
    return False


async def test_purge_expired_deletes_what_is_older_than_the_retention(
    store: Store,
) -> None:
    far = NOW + timedelta(days=3000)
    expired = await analysis_from(91, now=far)
    on_the_limit = await analysis_from(90, now=far)
    kept = await analysis_from(89, now=far)
    for report in (expired, on_the_limit, kept):
        await store.save(report)

    deleted = await purge_expired(store.factory, 90, clock=lambda: far)

    assert deleted >= 1
    assert not await store.exists(expired)
    assert await store.exists(on_the_limit)
    assert await store.exists(kept)


async def test_the_app_deletes_expired_analyses_on_startup(
    app_config: Settings, store: Store
) -> None:
    now = datetime.now(UTC)
    expired = await analysis_from(91, now=now)
    kept = await analysis_from(89, now=now)
    await store.save(expired)
    await store.save(kept)
    application = create_app(app_config)

    async with application.router.lifespan_context(application):
        assert await wait_until_gone(store, expired)

    assert await store.exists(kept)


async def test_with_automatic_deletion_off_nothing_is_deleted(
    app_config: Settings, store: Store
) -> None:
    expired = await analysis_from(400, now=datetime.now(UTC))
    await store.save(expired)
    application = create_app(app_config.model_copy(update={"auto_delete": False}))

    async with application.router.lifespan_context(application):
        assert not await wait_until_gone(store, expired, tries=10)

    assert await store.exists(expired)


async def test_the_retention_period_comes_from_the_configuration(
    app_config: Settings, store: Store
) -> None:
    now = datetime.now(UTC)
    report = await analysis_from(10, now=now)
    await store.save(report)
    application = create_app(app_config.model_copy(update={"retention_days": 7}))

    async with application.router.lifespan_context(application):
        assert await wait_until_gone(store, report)


def purge_tasks() -> list[asyncio.Task[None]]:
    return [
        task
        for task in asyncio.all_tasks()
        if task.get_coro().__qualname__ == "run_purge_loop"  # type: ignore[union-attr]
    ]


async def test_the_purge_task_stops_when_the_app_stops(app_config: Settings) -> None:
    application = create_app(app_config)

    async with application.router.lifespan_context(application):
        running = purge_tasks()
        assert len(running) == 1
        assert not running[0].done()

    assert running[0].cancelled()


async def test_without_automatic_deletion_there_is_no_purge_task(
    app_config: Settings,
) -> None:
    application = create_app(app_config.model_copy(update={"auto_delete": False}))

    async with application.router.lifespan_context(application):
        assert purge_tasks() == []


async def test_the_purge_logs_how_many_analyses_it_deleted(store: Store) -> None:
    far = NOW + timedelta(days=4000)
    expired = [await analysis_from(100, now=far) for _ in range(3)]
    for report in expired:
        await store.save(report)

    with capture_logs() as logs:
        deleted = await purge_expired(store.factory, 90, clock=lambda: far)

    assert deleted >= 3
    assert logs == [
        {
            "event": "análisis caducados borrados",
            "deleted": deleted,
            "log_level": "info",
        }
    ]
