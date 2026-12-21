"""Tests de la regla de cookies (especificación 5.1 y 5.4)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import Bonus, RuleContext, RuleResult, Status
from app.scanner.rules.cookies import CookiesRule, redact_cookie

GOOD = "id=s3cr3t; Secure; HttpOnly; SameSite=Lax"


def evaluate(*cookies: str, https: bool = True) -> RuleResult:
    headers = tuple(("Set-Cookie", cookie) for cookie in cookies)
    return CookiesRule().evaluate(RuleContext(headers, https, HttpCheck.REDIRECTS))


def test_without_cookies_it_is_informative() -> None:
    result = evaluate()

    assert (result.check, result.status, result.points, result.value) == (
        "cookies",
        Status.INFORMATIVE,
        0,
        None,
    )


@pytest.mark.parametrize(
    "cookie",
    [
        GOOD,
        "a=1; secure; HTTPONLY; samesite=STRICT",
        "a=1; Secure; HttpOnly; SameSite=None",
        "a=1; Secure; HttpOnly; SameSite=raro; SameSite=Lax",
    ],
)
def test_cookie_with_every_attribute_is_correct(cookie: str) -> None:
    result = evaluate(cookie)

    assert (result.status, result.points) == (Status.CORRECT, 0)


@pytest.mark.parametrize(
    ("cookie", "status", "points"),
    [
        ("a=1; Secure; HttpOnly", Status.IMPROVABLE, 2),
        ("a=1; Secure; HttpOnly; SameSite", Status.IMPROVABLE, 2),
        ("a=1; Secure; HttpOnly; SameSite=Lax; SameSite=raro", Status.IMPROVABLE, 2),
        ("a=1; HttpOnly; SameSite=Lax", Status.RISK, 5),
        ("a=1; Secure; SameSite=Lax", Status.RISK, 5),
        ("a=1; SameSite=Lax", Status.RISK, 5),
        ("a=1; Secure", Status.RISK, 7),
        ("a=1", Status.RISK, 7),
    ],
)
def test_points_of_each_cookie(cookie: str, status: Status, points: int) -> None:
    result = evaluate(cookie)

    assert (result.status, result.points) == (status, points)


def test_points_add_up_across_cookies_up_to_15() -> None:
    assert evaluate("a=1", GOOD, "b=1; Secure; HttpOnly").points == 9
    assert evaluate("a=1", "b=1", "c=1", "d=1").points == 15


def test_secure_is_not_required_without_https() -> None:
    result = evaluate("a=1; HttpOnly; SameSite=Lax", https=False)

    assert (result.status, result.points) == (Status.CORRECT, 0)


def test_recommendation_names_the_cookies_to_fix() -> None:
    result = evaluate("uno=1; HttpOnly", "dos=2; Secure; SameSite=Lax", GOOD)

    assert "Secure a: uno." in result.recommendation
    assert "HttpOnly a: dos." in result.recommendation
    assert "SameSite a: uno." in result.recommendation
    assert "id" not in result.recommendation.split("a: ")[1]


def test_values_never_appear_in_the_result() -> None:
    result = evaluate("sesion=abc123; Path=/; Secure", "tok-sin-nombre; HttpOnly")

    assert result.value == "sesion=[oculto]; Path=/; Secure\n[oculto]; HttpOnly"
    assert "abc123" not in repr(result)
    assert "tok-sin-nombre" not in repr(result)


@pytest.mark.parametrize(
    ("cookie", "redacted"),
    [
        ('a="x;secreto"; Secure', "a=[oculto]; Secure"),
        (
            "a=b=c; Domain=example.com; Max-Age=60; otra=secreto",
            "a=[oculto]; Domain=example.com; Max-Age=60",
        ),
        ("a=", "a=[oculto]"),
    ],
)
def test_redaction_keeps_only_known_attributes(cookie: str, redacted: str) -> None:
    assert redact_cookie(cookie) == redacted


@pytest.mark.parametrize("name", ["__Host-id", "__host-id"])
def test_valid_host_prefix_is_a_bonus(name: str) -> None:
    cookie = f"{name}=1; Secure; HttpOnly; SameSite=Lax; Path=/"

    assert evaluate(cookie, cookie).bonuses == (Bonus.HOST_COOKIE_PREFIX,)


@pytest.mark.parametrize(
    "cookie",
    [
        "__Host-id=1; Path=/",
        "__Host-id=1; Secure",
        "__Host-id=1; Secure; Path=/app",
        "__Host-id=1; Secure; Path=/; Domain=example.com",
        "id=1; Secure; Path=/",
    ],
)
def test_host_prefix_that_browsers_reject_gives_no_bonus(cookie: str) -> None:
    assert evaluate(cookie).bonuses == ()


def test_host_prefix_without_https_gives_no_bonus() -> None:
    assert evaluate("__Host-id=1; Secure; Path=/", https=False).bonuses == ()


@given(st.lists(st.text(), max_size=4))
def test_any_cookies_give_a_result(cookies: list[str]) -> None:
    assert 0 <= evaluate(*cookies).points <= 15
