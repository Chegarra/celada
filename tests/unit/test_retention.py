"""Tests del borrado de análisis caducados (F4-05), sin base de datos."""

import asyncio
from datetime import timedelta

import pytest
from structlog.testing import capture_logs

from app.retention import PURGE_INTERVAL_SECONDS, cutoff, run_purge_loop
from tests.fakes import NOW


def test_the_cutoff_is_the_retention_period_before_now() -> None:
    assert cutoff(NOW, 90) == NOW - timedelta(days=90)
    assert cutoff(NOW, 1) == NOW - timedelta(days=1)


def test_the_loop_runs_every_hour() -> None:
    assert PURGE_INTERVAL_SECONDS == 3600


@pytest.mark.asyncio
async def test_the_loop_purges_at_once_and_then_waits_the_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    delays: list[float] = []

    async def purge() -> int:
        calls.append("purga")
        return 0

    async def sleep(delay: float) -> None:
        delays.append(delay)
        raise asyncio.CancelledError

    monkeypatch.setattr(asyncio, "sleep", sleep)

    with pytest.raises(asyncio.CancelledError):
        await run_purge_loop(purge)

    assert calls == ["purga"]
    assert delays == [PURGE_INTERVAL_SECONDS]


@pytest.mark.asyncio
async def test_the_loop_keeps_purging_until_it_is_cancelled() -> None:
    count = 0
    enough = asyncio.Event()

    async def purge() -> int:
        nonlocal count
        count += 1
        if count == 3:
            enough.set()
        return 0

    task = asyncio.create_task(run_purge_loop(purge, interval=0.001))
    await asyncio.wait_for(enough.wait(), timeout=5)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert count >= 3


@pytest.mark.asyncio
async def test_a_failed_purge_is_logged_without_details_and_the_loop_goes_on() -> None:
    attempts = 0
    done = asyncio.Event()

    async def purge() -> int:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("contraseña=secreta en el detalle")
        done.set()
        return 0

    with capture_logs() as logs:
        task = asyncio.create_task(run_purge_loop(purge, interval=0.001))
        await asyncio.wait_for(done.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    errors = [log for log in logs if log["log_level"] == "error"]
    assert len(errors) == 1
    assert errors[0]["event"] == "no se pudieron borrar los análisis caducados"
    assert errors[0]["error"] == "RuntimeError"
    assert "secreta" not in str(logs)
