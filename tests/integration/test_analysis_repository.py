"""Comprueba con PostgreSQL real el repositorio de análisis (F4-01)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.db.base import Base
from app.db.repository import SqlAnalysisRepository
from app.scanner.report import AnalysisReport
from app.scanner.repository import AnalysisRepository
from app.scanner.service import AnalysisService
from tests.fakes import NOW, SECURE_HEADERS, FakeSite

pytestmark = [
    pytest.mark.allow_hosts(["127.0.0.1"]),
    pytest.mark.usefixtures("migrated_database"),
]

DENIED = "permission denied|must be owner"


def new_host() -> str:
    """Dominio propio de cada test, para no mezclarse con otros análisis."""
    return f"{uuid.uuid4().hex}.example.com"


async def analyze(
    url: str,
    *,
    date: datetime = NOW,
    headers: tuple[tuple[str, str], ...] = SECURE_HEADERS,
) -> AnalysisReport:
    site = FakeSite(headers, final=url.split("?")[0].split("#")[0])
    return await AnalysisService(site, clock=lambda: date).analyze(url)


@pytest_asyncio.fixture
async def sessions(app_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Sesión de la aplicación; al acabar borra lo que guardó el test."""
    factory = async_sessionmaker(app_engine, expire_on_commit=False)
    stored: list[uuid.UUID] = []
    async with factory() as session:
        session.info["stored"] = stored
        yield session
    async with factory() as cleanup, cleanup.begin():
        for analysis_id in stored:
            await cleanup.execute(
                text("DELETE FROM analyses WHERE id = :id"), {"id": analysis_id}
            )


async def save(session: AsyncSession, *reports: AnalysisReport) -> None:
    repository: AnalysisRepository = SqlAnalysisRepository(session)
    for report in reports:
        await repository.add(report)
        session.info["stored"].append(report.id)
    await session.commit()


@pytest.mark.asyncio
async def test_a_saved_report_is_read_back_identical(sessions: AsyncSession) -> None:
    report = await analyze(
        f"https://{new_host()}/", headers=(("set-cookie", "a=1"), ("server", "x/1"))
    )
    await save(sessions, report)
    sessions.expunge_all()

    found = await SqlAnalysisRepository(sessions).get(report.id)

    assert found == report
    assert found is not report
    assert any(result.fixes for result in report.results)


@pytest.mark.asyncio
async def test_an_unknown_id_is_none(sessions: AsyncSession) -> None:
    assert await SqlAnalysisRepository(sessions).get(uuid.uuid4()) is None


@pytest.mark.asyncio
async def test_a_report_is_not_stored_until_the_caller_commits(
    sessions: AsyncSession, app_engine: AsyncEngine
) -> None:
    report = await analyze(f"https://{new_host()}/")

    await SqlAnalysisRepository(sessions).add(report)
    await sessions.rollback()

    other = async_sessionmaker(app_engine)()
    async with other:
        assert await SqlAnalysisRepository(other).get(report.id) is None


@pytest.mark.asyncio
async def test_history_lists_one_url_newest_first_up_to_the_limit(
    sessions: AsyncSession,
) -> None:
    host = new_host()
    url = f"https://{host}/"
    reports = [
        await analyze(url, date=NOW + timedelta(days=days)) for days in (0, 2, 1, 3)
    ]
    elsewhere = await analyze(f"https://{new_host()}/", date=NOW + timedelta(days=9))
    await save(sessions, *reports, elsewhere)

    history = await SqlAnalysisRepository(sessions).history(url, limit=3)

    assert history == (reports[3], reports[1], reports[2])


@pytest.mark.asyncio
async def test_the_previous_report_is_the_closest_older_one_of_the_same_url(
    sessions: AsyncSession,
) -> None:
    url = f"https://{new_host()}/"
    oldest, middle, newest = [
        await analyze(url, date=NOW + timedelta(days=days)) for days in (0, 2, 5)
    ]
    elsewhere = await analyze(f"https://{new_host()}/", date=NOW + timedelta(days=1))
    await save(sessions, newest, oldest, middle, elsewhere)
    repository = SqlAnalysisRepository(sessions)

    assert await repository.previous(newest) == middle
    assert await repository.previous(middle) == oldest
    assert await repository.previous(oldest) is None


@pytest.mark.asyncio
async def test_the_previous_report_of_one_not_yet_saved_is_the_latest_saved(
    sessions: AsyncSession,
) -> None:
    url = f"https://{new_host()}/"
    saved = await analyze(url, date=NOW)
    new = await analyze(url, date=NOW + timedelta(days=1))
    await save(sessions, saved)

    assert await SqlAnalysisRepository(sessions).previous(new) == saved


@pytest.mark.asyncio
async def test_a_tie_in_the_date_is_broken_by_the_id_like_the_history(
    sessions: AsyncSession,
) -> None:
    url = f"https://{new_host()}/"
    first, second, third = sorted(
        [await analyze(url) for _ in range(3)], key=lambda report: report.id
    )
    await save(sessions, third, first, second)
    repository = SqlAnalysisRepository(sessions)

    history = await repository.history(url, 10)

    assert history == (first, second, third)
    assert await repository.previous(first) == second
    assert await repository.previous(second) == third
    assert await repository.previous(third) is None


@pytest.mark.asyncio
async def test_delete_older_than_removes_only_what_is_before_the_cutoff(
    sessions: AsyncSession,
) -> None:
    cutoff = NOW + timedelta(days=500)
    old = await analyze(f"https://{new_host()}/", date=cutoff - timedelta(seconds=1))
    older = await analyze(f"https://{new_host()}/", date=cutoff - timedelta(days=30))
    exact = await analyze(f"https://{new_host()}/", date=cutoff)
    recent = await analyze(f"https://{new_host()}/", date=cutoff + timedelta(days=1))
    await save(sessions, old, older, exact, recent)
    repository = SqlAnalysisRepository(sessions)

    deleted = await repository.delete_older_than(cutoff)
    await sessions.commit()

    assert deleted >= 2
    assert await repository.get(old.id) is None
    assert await repository.get(older.id) is None
    assert await repository.get(exact.id) == exact
    assert await repository.get(recent.id) == recent
    assert await repository.delete_older_than(cutoff) == 0


@pytest.mark.asyncio
async def test_delete_older_than_is_not_confirmed_until_the_caller_commits(
    sessions: AsyncSession, app_engine: AsyncEngine
) -> None:
    report = await analyze(f"https://{new_host()}/", date=NOW - timedelta(days=9000))
    await save(sessions, report)

    await SqlAnalysisRepository(sessions).delete_older_than(NOW - timedelta(days=1))
    await sessions.rollback()

    assert await SqlAnalysisRepository(sessions).get(report.id) == report


@pytest.mark.asyncio
async def test_history_of_an_unknown_url_is_empty(sessions: AsyncSession) -> None:
    history = await SqlAnalysisRepository(sessions).history("https://no.example/", 5)

    assert history == ()


@pytest.mark.asyncio
async def test_the_url_is_stored_without_query_or_fragment(
    sessions: AsyncSession, owner_engine: AsyncEngine
) -> None:
    host = new_host()
    report = await analyze(f"https://{host}/ruta?token=secreto#fragmento")
    await save(sessions, report)

    async with owner_engine.connect() as connection:
        row = (
            await connection.execute(
                text("SELECT url, report::text FROM analyses WHERE id = :id"),
                {"id": report.id},
            )
        ).one()

    assert row.url == f"https://{host}/ruta"
    assert "secreto" not in row.report
    assert "fragmento" not in row.report


@pytest.mark.asyncio
async def test_dates_are_stored_in_utc_with_time_zone(
    sessions: AsyncSession, owner_engine: AsyncEngine
) -> None:
    report = await analyze(f"https://{new_host()}/", date=datetime.now(UTC))
    await save(sessions, report)

    async with owner_engine.connect() as connection:
        column, date = (
            await connection.execute(
                text("SELECT pg_typeof(date)::text, date FROM analyses WHERE id = :id"),
                {"id": report.id},
            )
        ).one()
    found = await SqlAnalysisRepository(sessions).get(report.id)

    assert column == "timestamp with time zone"
    assert date == report.date
    assert date.utcoffset() == timedelta(0)
    assert found is not None
    assert found.date == report.date


@pytest.mark.asyncio
async def test_the_queryable_columns_repeat_the_report(
    sessions: AsyncSession, owner_engine: AsyncEngine
) -> None:
    host = new_host()
    site = FakeSite(
        (), final=f"https://{host}/final", redirects=(f"https://{host}/final",)
    )
    report = await AnalysisService(site, clock=lambda: NOW).analyze(f"http://{host}/")
    assert report.url != report.final_url
    assert report.grade.value != "A"
    await save(sessions, report)

    async with owner_engine.connect() as connection:
        row = (
            await connection.execute(
                text("SELECT id, url, score, grade FROM analyses WHERE id = :id"),
                {"id": report.id},
            )
        ).one()

    assert tuple(row) == (report.id, report.url, report.score, report.grade.value)


@pytest.mark.asyncio
async def test_the_same_report_cannot_be_saved_twice(sessions: AsyncSession) -> None:
    report = await analyze(f"https://{new_host()}/")
    await save(sessions, report)

    # El error salta en `add`, no más tarde al confirmar.
    with pytest.raises(IntegrityError):
        await SqlAnalysisRepository(sessions).add(report)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "assignments",
    ["score = 101", "score = -1", "grade = 'G'", "grade = 'a'"],
)
async def test_the_database_rejects_impossible_scores_and_grades(
    sessions: AsyncSession, app_engine: AsyncEngine, assignments: str
) -> None:
    report = await analyze(f"https://{new_host()}/")
    column, _, value = assignments.partition(" = ")
    values = {"score": report.score, "grade": report.grade.value}
    values[column] = int(value) if column == "score" else value.strip("'")

    with pytest.raises(IntegrityError):
        async with app_engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO analyses (id, url, date, score, grade, report) "
                    "VALUES (:id, :url, :date, :score, :grade, '{}')"
                ),
                {"id": report.id, "url": report.url, "date": report.date, **values},
            )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE analyses SET score = 0",
        "TRUNCATE analyses",
        "DROP TABLE analyses",
        "ALTER TABLE analyses ADD COLUMN extra int",
        "CREATE INDEX ix_extra ON analyses (score)",
    ],
)
async def test_the_app_user_cannot_modify_stored_reports_or_the_table(
    app_engine: AsyncEngine, statement: str
) -> None:
    autocommit = app_engine.execution_options(isolation_level="AUTOCOMMIT")

    async with autocommit.connect() as connection:
        with pytest.raises(DBAPIError, match=DENIED):
            await connection.execute(text(statement))


@pytest.mark.asyncio
async def test_the_models_match_the_migrations(owner_engine: AsyncEngine) -> None:
    def differences(connection: object) -> list[object]:
        context = MigrationContext.configure(connection)  # type: ignore[arg-type]
        found: list[object] = compare_metadata(context, Base.metadata)
        return found

    async with owner_engine.connect() as connection:
        assert await connection.run_sync(differences) == []


@pytest.mark.asyncio
async def test_the_model_declares_the_same_constraints_as_the_migration(
    owner_engine: AsyncEngine,
) -> None:
    """Alembic no compara las restricciones CHECK, así que se comparan aquí."""
    query = text(
        "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conrelid = to_regclass(:table) AND contype IN ('c', 'p')"
    )
    scratch = f"model_{uuid.uuid4().hex}"
    async with owner_engine.begin() as connection:
        await connection.execute(text(f"CREATE SCHEMA {scratch}"))
        try:
            translated = await connection.execution_options(
                schema_translate_map={None: scratch}
            )
            await translated.run_sync(Base.metadata.create_all)
            from_model = set(
                (
                    await connection.execute(query, {"table": f"{scratch}.analyses"})
                ).all()
            )
            from_migration = set(
                (await connection.execute(query, {"table": "public.analyses"})).all()
            )
        finally:
            await connection.execute(text(f"DROP SCHEMA {scratch} CASCADE"))

    assert from_model == from_migration
    assert len(from_model) == 3


@pytest.mark.asyncio
async def test_the_app_engine_connects_as_the_app_user(
    app_engine: AsyncEngine,
) -> None:
    async with app_engine.connect() as connection:
        user = (await connection.execute(text("SELECT current_user"))).scalar_one()

    assert user == "celada_app"
