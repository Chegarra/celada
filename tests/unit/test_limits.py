"""Tests del limitador de peticiones y de la caché de informes (F4-06)."""

import pytest

from app.scanner.limits import ReportCache, SlidingWindowLimiter, cache_key
from tests.fakes import make_report


class Clock:
    """Reloj que solo avanza cuando el test lo dice."""

    def __init__(self) -> None:
        """Empieza en un instante cualquiera."""
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_it_lets_through_up_to_the_limit_and_rejects_the_next() -> None:
    limiter = SlidingWindowLimiter(3, 60, Clock())

    assert [limiter.hit("a") for _ in range(3)] == [None, None, None]
    assert limiter.hit("a") is not None


def test_a_rejected_hit_does_not_extend_the_block() -> None:
    clock = Clock()
    limiter = SlidingWindowLimiter(1, 60, clock)
    assert limiter.hit("a") is None
    clock.now += 30
    assert limiter.hit("a") == 30
    clock.now += 30

    assert limiter.hit("a") is None


def test_the_window_slides_one_hit_at_a_time() -> None:
    clock = Clock()
    limiter = SlidingWindowLimiter(2, 60, clock)
    assert limiter.hit("a") is None
    clock.now += 20
    assert limiter.hit("a") is None
    clock.now += 39.9
    assert limiter.hit("a") is not None
    clock.now += 0.1  # el primero cumple justo 60 s: ya no cuenta
    assert limiter.hit("a") is None
    assert limiter.hit("a") is not None


def test_the_wait_is_the_time_until_the_oldest_hit_leaves_the_window() -> None:
    clock = Clock()
    limiter = SlidingWindowLimiter(2, 60, clock)
    limiter.hit("a")
    clock.now += 10
    limiter.hit("a")
    clock.now += 5

    assert limiter.hit("a") == 45


def test_the_wait_is_rounded_up_to_whole_seconds() -> None:
    clock = Clock()
    limiter = SlidingWindowLimiter(1, 60, clock)
    limiter.hit("a")
    clock.now += 30.5

    assert limiter.hit("a") == 30


def test_the_wait_is_never_zero() -> None:
    clock = Clock()
    limiter = SlidingWindowLimiter(1, 60, clock)
    limiter.hit("a")
    clock.now += 59.2
    assert limiter.hit("a") == 1
    clock.now += 0.7
    assert limiter.hit("a") == 1


def test_each_key_has_its_own_allowance() -> None:
    limiter = SlidingWindowLimiter(1, 60, Clock())

    assert limiter.hit("a") is None
    assert limiter.hit("b") is None
    assert limiter.hit("a") is not None
    assert limiter.hit("b") is not None


def test_expired_keys_are_purged_when_the_table_is_full() -> None:
    clock = Clock()
    limiter = SlidingWindowLimiter(1, 10, clock, max_keys=3)
    for key in "abc":
        limiter.hit(key)
    assert len(limiter) == 3
    clock.now += 11

    limiter.hit("d")

    assert len(limiter) == 1


def test_the_oldest_key_is_dropped_when_nothing_has_expired() -> None:
    limiter = SlidingWindowLimiter(1, 3600, Clock(), max_keys=3)
    for key in "abc":
        limiter.hit(key)

    limiter.hit("d")

    assert len(limiter) == 3
    assert limiter.hit("a") is None  # «a» se descartó: vuelve a empezar
    assert limiter.hit("d") is not None  # «d» sigue limitada


def test_a_known_key_never_evicts_another() -> None:
    limiter = SlidingWindowLimiter(2, 3600, Clock(), max_keys=2)
    limiter.hit("a")
    limiter.hit("b")

    limiter.hit("a")

    assert len(limiter) == 2
    assert limiter.hit("b") is None
    assert limiter.hit("a") is not None


def test_the_cache_key_is_a_hash_that_hides_the_url() -> None:
    url = "https://example.com/ruta?token=secreto"

    key = cache_key(url)

    assert len(key) == 64
    assert "secreto" not in key
    assert "example" not in key
    assert key == cache_key(url)


def test_a_different_query_is_a_different_cache_key() -> None:
    assert cache_key("https://example.com/?a=1") != cache_key(
        "https://example.com/?a=2"
    )
    assert cache_key("https://example.com/") != cache_key("https://example.com/?a=1")


def test_the_cache_returns_what_was_stored_until_it_expires() -> None:
    clock = Clock()
    cache = ReportCache(300, clock)
    report = make_report()
    cache.put("k", report)

    assert cache.get("k") is report
    clock.now += 299.9
    assert cache.get("k") is report
    clock.now += 0.1
    assert cache.get("k") is None


def test_an_unknown_key_is_a_miss() -> None:
    assert ReportCache(300, Clock()).get("k") is None


def test_a_zero_ttl_disables_the_cache() -> None:
    cache = ReportCache(0, Clock())

    cache.put("k", make_report())

    assert len(cache) == 0
    assert cache.get("k") is None


def test_putting_again_replaces_the_report_and_restarts_the_clock() -> None:
    clock = Clock()
    cache = ReportCache(100, clock)
    cache.put("k", make_report())
    clock.now += 90
    newer = make_report()
    cache.put("k", newer)
    clock.now += 90

    assert cache.get("k") is newer


def test_the_cache_never_holds_more_than_its_maximum() -> None:
    cache = ReportCache(300, Clock(), max_entries=2)
    reports = [make_report() for _ in range(3)]
    for index, report in enumerate(reports):
        cache.put(str(index), report)

    assert len(cache) == 2
    assert cache.get("0") is None
    assert cache.get("1") is reports[1]
    assert cache.get("2") is reports[2]


def test_putting_an_existing_key_makes_it_the_newest_and_evicts_the_oldest() -> None:
    cache = ReportCache(300, Clock(), max_entries=2)
    first, second, third = make_report(), make_report(), make_report()
    cache.put("a", first)
    cache.put("b", second)
    cache.put("a", first)
    cache.put("c", third)

    assert len(cache) == 2
    assert cache.get("a") is first
    assert cache.get("b") is None
    assert cache.get("c") is third


def test_replacing_a_key_never_evicts_another_one() -> None:
    cache = ReportCache(300, Clock(), max_entries=2)
    first, second, newer = make_report(), make_report(), make_report()
    cache.put("a", first)
    cache.put("b", second)

    cache.put("b", newer)

    assert len(cache) == 2
    assert cache.get("a") is first
    assert cache.get("b") is newer


def test_every_expired_entry_is_purged_when_the_cache_is_full() -> None:
    clock = Clock()
    cache = ReportCache(100, clock, max_entries=3)
    cache.put("a", make_report())
    clock.now += 10
    cache.put("b", make_report())
    clock.now += 10
    live = make_report()
    cache.put("c", live)
    clock.now += 95  # «a» y «b» ya han caducado; «c» no

    cache.put("d", make_report())

    assert len(cache) == 2
    assert cache.get("c") is live


def test_expired_entries_are_purged_before_dropping_a_live_one() -> None:
    clock = Clock()
    cache = ReportCache(100, clock, max_entries=2)
    cache.put("old", make_report())
    clock.now += 60
    live = make_report()
    cache.put("live", live)
    clock.now += 50

    cache.put("new", make_report())

    assert cache.get("live") is live
    assert len(cache) == 2


@pytest.mark.parametrize("limit", [0, -1])
def test_a_limit_below_one_is_a_programming_error(limit: int) -> None:
    with pytest.raises(ValueError, match="límite"):
        SlidingWindowLimiter(limit, 60, Clock())
