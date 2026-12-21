"""Tests de la regla de Content-Security-Policy (especificación 5.1 y 5.2)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.scanner.fetcher import HttpCheck
from app.scanner.rules.base import RuleContext, RuleResult, Status
from app.scanner.rules.csp import CspRule, parse_policies

NAME = "content-security-policy"
REPORT_ONLY = "content-security-policy-report-only"
STRICT = "default-src 'self'; object-src 'none'"
NONCE = "'nonce-r4nd0m+/_-='"
HASH = "'sha256-47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWG3hSuFU='"


def context(*headers: tuple[str, str]) -> RuleContext:
    return RuleContext(headers, True, HttpCheck.REDIRECTS)


def evaluate(*values: str) -> RuleResult:
    return CspRule().evaluate(context(*((NAME, value) for value in values)))


def test_policies_split_on_commas_and_the_first_directive_wins() -> None:
    policies = parse_policies(
        ("Default-Src 'Self' ; ; script-src a; script-src b", "object-src 'none', ,")
    )

    assert policies == (
        {"default-src": ("'self'",), "script-src": ("a",)},
        {"object-src": ("'none'",)},
    )


@pytest.mark.parametrize(
    "value",
    [
        STRICT,
        "default-src 'self'",
        "default-src 'none'",
        "script-src 'self'; object-src 'none'",
        "DEFAULT-SRC 'SELF'",
        "default-src 'self'; script-src https://cdn.example.com *.example.org",
        "default-src 'self'; img-src * https:; style-src 'unsafe-inline'",
        "default-src *; script-src 'self'; object-src 'none'",
        "default-src 'unsafe-inline'; script-src 'self'; object-src 'none'",
        "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'",
        "default-src 'self'; img-src 'self' data:",
        "default-src 'self' data:; script-src 'self'; object-src 'none'",
        f"{STRICT}; script-src 'strict-dynamic' {NONCE} data:",
    ],
)
def test_policy_that_restricts_scripts_and_objects_is_correct(value: str) -> None:
    result = evaluate(value)

    assert (result.check, result.status, result.points) == (NAME, Status.CORRECT, 0)
    assert result.value == value
    assert result.limitations == ()


@pytest.mark.parametrize(
    "value",
    [
        f"{STRICT}; script-src 'unsafe-inline' {NONCE}",
        f"{STRICT}; script-src 'unsafe-inline' {HASH}",
        f"{STRICT}; script-src 'unsafe-inline' 'strict-dynamic' {NONCE}",
        f"{STRICT}; script-src 'Unsafe-Inline' 'STRICT-DYNAMIC' https: http: *",
        f"default-src 'self' 'unsafe-inline' {NONCE}",
    ],
)
def test_unsafe_inline_neutralized_does_not_subtract_and_is_explained(
    value: str,
) -> None:
    result = evaluate(value)

    assert (result.status, result.points) == (Status.CORRECT, 0)
    assert "'unsafe-inline' no resta" in result.explanation


def test_neutralization_is_not_mentioned_without_unsafe_inline() -> None:
    assert "no resta" not in evaluate(STRICT).explanation


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        (f"{STRICT}; script-src 'unsafe-inline'", "'unsafe-inline'"),
        ("default-src 'self' 'unsafe-inline'", "'unsafe-inline'"),
        (f"{STRICT}; script-src 'unsafe-inline' 'nonce-'", "'unsafe-inline'"),
        (f"{STRICT}; script-src 'unsafe-inline' nonce-abc", "'unsafe-inline'"),
        (f"{STRICT}; script-src 'unsafe-inline' 'sha1-abc='", "'unsafe-inline'"),
        (f"{STRICT}; script-src-elem 'unsafe-inline'", "'unsafe-inline'"),
        (f"{STRICT}; script-src-attr 'unsafe-inline'", "'unsafe-inline'"),
        (f"{STRICT}; script-src 'unsafe-eval'", "'unsafe-eval'"),
        (f"{STRICT}; script-src 'unsafe-eval' {NONCE}", "'unsafe-eval'"),
        (f"{STRICT}; script-src *", "cualquier servidor"),
        (f"{STRICT}; script-src https:", "cualquier servidor"),
        (f"{STRICT}; script-src HTTP:", "cualquier servidor"),
        (f"{STRICT}; script-src https://*", "cualquier servidor"),
        (f"{STRICT}; script-src-elem *", "cualquier servidor"),
        ("default-src *", "cualquier servidor"),
        (f"{STRICT}; script-src 'self' data:", "data:"),
        (f"{STRICT}; script-src 'self' DATA: {NONCE}", "data:"),
        (f"{STRICT}; script-src-elem data:", "data:"),
        ("default-src 'self' data:", "data:"),
        ("upgrade-insecure-requests", "no limita los scripts"),
        ("frame-ancestors 'none'; object-src 'none'", "no limita los scripts"),
        ("script-src 'self'", "object-src"),
        ("default-src 'self'; object-src *", "object-src"),
    ],
)
def test_weak_policy_is_improvable_and_says_why(value: str, problem: str) -> None:
    result = evaluate(value)

    assert (result.status, result.points) == (Status.IMPROVABLE, 10)
    assert problem in result.recommendation
    assert result.limitations == ()


@pytest.mark.parametrize(
    "values",
    [
        ("default-src 'self' 'unsafe-inline' 'unsafe-eval' *", STRICT),
        (STRICT, "default-src * 'unsafe-inline' 'unsafe-eval'"),
        ("script-src 'self'", "object-src 'none'"),
        ("script-src 'unsafe-inline'; object-src 'none'", f"script-src {NONCE}"),
        (f"default-src * 'unsafe-inline', {STRICT}",),
    ],
)
def test_several_policies_apply_at_once(values: tuple[str, ...]) -> None:
    result = evaluate(*values)

    assert (result.status, result.points) == (Status.CORRECT, 0)
    assert result.value == ", ".join(values)


@pytest.mark.parametrize("weak", ["'unsafe-inline'", "'unsafe-eval'", "*", "data:"])
def test_a_policy_without_script_limits_does_not_hide_the_other_ones(
    weak: str,
) -> None:
    result = evaluate("object-src 'none'", f"script-src {weak}")

    assert (result.status, result.points) == (Status.IMPROVABLE, 10)


def test_a_weakness_in_every_policy_still_subtracts() -> None:
    result = evaluate(
        "default-src 'self' 'unsafe-eval'", "script-src 'unsafe-eval'; img-src *"
    )

    assert (result.status, result.points) == (Status.IMPROVABLE, 10)


@pytest.mark.parametrize("values", [(), ("",), (" ; , ; ",)])
def test_no_policy_is_missing_and_warns_about_meta(values: tuple[str, ...]) -> None:
    result = evaluate(*values)

    assert (result.status, result.points) == (Status.MISSING, 25)
    assert result.value == (values[0] if values else None)
    assert "<meta>" in result.limitations[0]


def test_report_only_alone_is_missing_with_its_own_message() -> None:
    result = CspRule().evaluate(context((REPORT_ONLY, STRICT)))

    assert (result.status, result.points, result.value) == (Status.MISSING, 25, None)
    assert result.recommendation.startswith(
        "Tienes una CSP en modo prueba; actívala cuando hayas revisado los informes"
    )
    assert "<meta>" in result.limitations[0]


def test_report_only_is_ignored_next_to_an_enforced_policy() -> None:
    result = CspRule().evaluate(context((REPORT_ONLY, "default-src *"), (NAME, STRICT)))

    assert (result.status, result.value) == (Status.CORRECT, STRICT)


@given(st.lists(st.text(), max_size=3))
def test_any_header_values_give_a_result(values: list[str]) -> None:
    assert evaluate(*values).points in {0, 10, 25}
