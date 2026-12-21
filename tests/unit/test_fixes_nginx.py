"""Tests de las correcciones para nginx (especificación 4.3)."""

import re

import pytest

from app.scanner.fetcher import HttpCheck
from app.scanner.fixes import fixes_for
from app.scanner.rules.base import RuleContext, RuleResult
from app.scanner.service import DEFAULT_RULES

# Respuestas que hacen fallar cada comprobación que puede restar.
FAILING: dict[str, tuple[tuple[str, str], ...]] = {
    "https": (),
    "strict-transport-security": (),
    "content-security-policy": (),
    "clickjacking": (),
    "x-content-type-options": (),
    "referrer-policy": (),
    "permissions-policy": (),
    "cookies": (("set-cookie", "a=1"),),
    "information-exposure": (("server", "nginx/1.2"), ("x-powered-by", "PHP")),
}
HEADER_CHECKS = [
    "strict-transport-security",
    "content-security-policy",
    "clickjacking",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy",
]
ADD_HEADER = re.compile(r'^add_header (\S+) "([^"]*)" always;$', re.MULTILINE)


def results(
    headers: tuple[tuple[str, str], ...],
    *,
    https: bool = True,
    http_check: HttpCheck = HttpCheck.NO_REDIRECT,
) -> dict[str, RuleResult]:
    context = RuleContext(headers, https, http_check)
    evaluated = (rule.evaluate(context) for rule in DEFAULT_RULES)
    return {result.check: result for result in evaluated}


def nginx(check: str, *, https: bool = True) -> str:
    result = results(FAILING[check], https=https)[check]
    assert result.points > 0
    return fixes_for(result, https=https)["nginx"]


@pytest.mark.parametrize("check", FAILING)
def test_every_failure_has_an_nginx_fix(check: str) -> None:
    assert nginx(check).strip()


def test_the_table_covers_every_check_that_can_subtract() -> None:
    informative = {"x-xss-protection", "cross-origin-opener-policy"}

    assert set(results(())) - informative == set(FAILING)


@pytest.mark.parametrize("check", HEADER_CHECKS)
def test_header_values_match_the_recommendation(check: str) -> None:
    recommendation = results(FAILING[check])[check].recommendation
    headers = ADD_HEADER.findall(nginx(check))

    assert headers
    for name, value in headers:
        assert f"{name}: {value}" in recommendation


@pytest.mark.parametrize("check", HEADER_CHECKS)
def test_applying_the_fix_stops_the_rule_from_subtracting(check: str) -> None:
    headers = tuple(ADD_HEADER.findall(nginx(check)))

    assert results(headers)[check].points == 0


def test_no_https_gets_a_certificate_and_a_redirect() -> None:
    fix = nginx("https", https=False)

    assert "listen 443 ssl;" in fix
    assert "return 301 https://$host$request_uri;" in fix


def test_a_missing_redirect_only_gets_the_redirect() -> None:
    fix = nginx("https")

    assert "return 301 https://$host$request_uri;" in fix
    assert "ssl_certificate" not in fix


@pytest.mark.parametrize(
    ("https", "line"),
    [
        (True, "proxy_cookie_flags ~ secure httponly samesite=lax;"),
        (False, "proxy_cookie_flags ~ httponly samesite=lax;"),
    ],
)
def test_cookie_fix_asks_for_secure_only_with_https(https: bool, line: str) -> None:
    assert line in nginx("cookies", https=https)


def test_exposure_fix_hides_versions_and_technology_headers() -> None:
    fix = nginx("information-exposure")

    assert "server_tokens off;" in fix
    for name in ("X-Powered-By", "X-AspNet-Version", "X-AspNetMvc-Version"):
        assert f"proxy_hide_header {name};" in fix
        assert f"fastcgi_hide_header {name};" in fix


def test_results_without_failures_have_no_fixes() -> None:
    for result in results((), http_check=HttpCheck.REDIRECTS).values():
        if not result.points:
            assert fixes_for(result, https=True) == {}
