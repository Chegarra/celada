"""Tests de `fetch_site`: redirecciones revalidadas y comprobación `http://`.

Se usa un `fetch` falso (una tabla de URL a respuesta), así que no hay red. La
protección real de cada salto la prueban los tests de integración.
"""

import asyncio
from collections.abc import Mapping

import pytest
from structlog.testing import capture_logs

from app.scanner import fetcher
from app.scanner.errors import (
    ConnectionFailedError,
    DestinationNotAllowedError,
    DNSResolutionError,
    FetchTimeoutError,
    ScannerError,
    TooManyRedirectsError,
)
from app.scanner.fetcher import FetchedResponse, HttpCheck, SiteResponse, fetch_site
from app.scanner.url_guard import ValidatedURL, validate_url

pytestmark = pytest.mark.asyncio

OK = FetchedResponse(200, ())


def redirect(location: str, status: int = 301) -> FetchedResponse:
    return FetchedResponse(status, (("location", location),))


class FakeWeb:
    """`fetch` falso: responde según una tabla y anota las URLs pedidas."""

    def __init__(
        self,
        pages: Mapping[str, FetchedResponse | ScannerError],
        delay: dict[str, float] | None = None,
    ) -> None:
        """Prepara las respuestas y, opcionalmente, lo que tarda cada URL."""
        self.pages = pages
        self.delay = delay or {}
        self.requested: list[str] = []

    async def __call__(self, url: ValidatedURL) -> FetchedResponse:
        self.requested.append(url.url)
        await asyncio.sleep(self.delay.get(url.url, 0))
        page = self.pages[url.url]
        if isinstance(page, ScannerError):
            raise page
        return page


async def analyze(web: FakeWeb, raw: str) -> SiteResponse:
    return await fetch_site(validate_url(raw), fetch=web)


def chain(hops: int, *, scheme: str = "http") -> dict[str, FetchedResponse]:
    """`/0` redirige a `/1`, este a `/2`… y el último responde 200."""
    base = f"{scheme}://ejemplo.com/"
    pages: dict[str, FetchedResponse] = {
        f"{base}{n}": redirect(f"/{n + 1}") for n in range(hops)
    }
    pages[f"{base}{hops}"] = OK
    return pages


# --- Cadena principal ---------------------------------------------------------


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
async def test_each_redirect_status_is_followed(status: int) -> None:
    web = FakeWeb(
        {
            "http://ejemplo.com/": redirect("http://otro.com/fin", status),
            "http://otro.com/fin": OK,
        }
    )

    site = await analyze(web, "http://ejemplo.com")

    assert site.final_url.url == "http://otro.com/fin"
    assert site.response == OK
    assert site.redirects == ("http://otro.com/fin",)
    assert site.requests_made == 2


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("/otra", "http://ejemplo.com/otra"),
        ("otra", "http://ejemplo.com/a/otra"),
        ("?q=1", "http://ejemplo.com/a/b?q=1"),
        ("//otro.com/x", "http://otro.com/x"),
        ("http://ejemplo.com/c#trozo", "http://ejemplo.com/c"),
    ],
)
async def test_relative_location_is_resolved_against_the_current_url(
    location: str, expected: str
) -> None:
    web = FakeWeb({"http://ejemplo.com/a/b": redirect(location), expected: OK})

    site = await analyze(web, "http://ejemplo.com/a/b")

    assert site.final_url.url == expected


@pytest.mark.parametrize(
    "response",
    [
        FetchedResponse(302, ()),
        FetchedResponse(200, (("location", "http://otro.com/"),)),
        FetchedResponse(201, (("location", "http://otro.com/"),)),
        FetchedResponse(304, (("location", "http://otro.com/"),)),
    ],
)
async def test_answer_that_is_not_a_redirect_is_final(
    response: FetchedResponse,
) -> None:
    web = FakeWeb({"http://ejemplo.com/": response})

    site = await analyze(web, "http://ejemplo.com")

    assert site.response == response
    assert site.redirects == ()
    assert site.requests_made == 1


async def test_five_redirects_are_accepted() -> None:
    web = FakeWeb(chain(5))

    site = await analyze(web, "http://ejemplo.com/0")

    assert site.final_url.url == "http://ejemplo.com/5"
    assert len(site.redirects) == 5
    assert site.requests_made == 6


async def test_sixth_redirect_is_an_error_and_is_not_requested() -> None:
    web = FakeWeb(chain(6))

    with pytest.raises(TooManyRedirectsError, match=r"^Demasiadas redirecciones\.$"):
        await analyze(web, "http://ejemplo.com/0")

    assert len(web.requested) == 6


async def test_redirect_loop_is_cut() -> None:
    web = FakeWeb({"http://ejemplo.com/": redirect("/")})

    with pytest.raises(TooManyRedirectsError):
        await analyze(web, "http://ejemplo.com")

    assert len(web.requested) == 6


@pytest.mark.parametrize(
    "location",
    [
        "ftp://ejemplo.com/",
        "file:///etc/passwd",
        "gopher://ejemplo.com/",
        "javascript:alert(1)",
        "http://ejemplo.com:8080/",
        "http://usuario:clave@ejemplo.com/",
        "http://2130706433/",
        "http://127.1/",
        "http://[",
        "http://ejemplo.com/con espacio",
    ],
)
async def test_location_that_breaks_the_url_rules_is_forbidden(location: str) -> None:
    web = FakeWeb({"http://ejemplo.com/": redirect(location)})

    with capture_logs() as logs, pytest.raises(DestinationNotAllowedError):
        await analyze(web, "http://ejemplo.com")

    assert web.requested == ["http://ejemplo.com/"]
    assert logs == [
        {
            "event": "destino no permitido",
            "log_level": "warning",
            "host": "ejemplo.com",
            "reason": "redireccion_no_valida",
        }
    ]


@pytest.mark.parametrize(
    "error", [DestinationNotAllowedError(), ConnectionFailedError()]
)
async def test_failure_in_a_redirect_hop_fails_the_analysis(
    error: ScannerError,
) -> None:
    web = FakeWeb(
        {"http://ejemplo.com/": redirect("http://10.0.0.1/"), "http://10.0.0.1/": error}
    )

    with pytest.raises(type(error)):
        await analyze(web, "http://ejemplo.com")


# --- Comprobación http:// -----------------------------------------------------


async def test_chain_that_already_went_from_http_to_https_needs_no_extra_request() -> (
    None
):
    web = FakeWeb(
        {
            "http://ejemplo.com/": redirect("https://ejemplo.com/"),
            "https://ejemplo.com/": OK,
        }
    )

    site = await analyze(web, "http://ejemplo.com")

    assert site.http_check is HttpCheck.REDIRECTS
    assert site.requests_made == 2


async def test_http_hop_in_the_middle_of_the_chain_also_counts() -> None:
    web = FakeWeb(
        {
            "https://ejemplo.com/": redirect("http://ejemplo.com/a"),
            "http://ejemplo.com/a": redirect("https://ejemplo.com/b"),
            "https://ejemplo.com/b": OK,
        }
    )

    site = await analyze(web, "https://ejemplo.com")

    assert site.http_check is HttpCheck.REDIRECTS
    assert site.requests_made == 3


async def test_final_url_without_https_is_not_checked() -> None:
    web = FakeWeb({"http://ejemplo.com/": OK})

    site = await analyze(web, "http://ejemplo.com")

    assert site.http_check is HttpCheck.NOT_APPLICABLE
    assert site.requests_made == 1


async def test_https_site_is_checked_at_the_root_of_the_final_host_without_query() -> (
    None
):
    web = FakeWeb(
        {
            "https://ejemplo.com/a?token=secreto": redirect("https://otro.com/b?t=1"),
            "https://otro.com/b?t=1": OK,
            "http://otro.com/": redirect("https://otro.com/"),
        }
    )

    site = await analyze(web, "https://ejemplo.com/a?token=secreto")

    # La petición a https de la comprobación no hace falta: basta el `Location`.
    assert web.requested[2:] == ["http://otro.com/"]
    assert site.http_check is HttpCheck.REDIRECTS
    assert site.requests_made == 3
    assert site.redirects == ("https://otro.com/b?t=1",)


async def test_check_follows_redirects_until_one_goes_to_https() -> None:
    web = FakeWeb(
        {
            "https://ejemplo.com/": OK,
            "http://ejemplo.com/": redirect("http://www.ejemplo.com/"),
            "http://www.ejemplo.com/": redirect("https://www.ejemplo.com/"),
        }
    )

    site = await analyze(web, "https://ejemplo.com")

    assert site.http_check is HttpCheck.REDIRECTS
    assert site.requests_made == 3
    assert site.final_url.url == "https://ejemplo.com/"


@pytest.mark.parametrize(
    "answer",
    [
        OK,
        FetchedResponse(404, ()),
        redirect("http://ejemplo.com:8080/"),
        redirect("http://ejemplo.com/"),
    ],
    ids=["200", "404", "destino-no-valido", "bucle"],
)
async def test_port_80_that_does_not_lead_to_https_is_reported(
    answer: FetchedResponse,
) -> None:
    web = FakeWeb({"https://ejemplo.com/": OK, "http://ejemplo.com/": answer})

    site = await analyze(web, "https://ejemplo.com")

    assert site.http_check is HttpCheck.NO_REDIRECT
    assert site.response == OK


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ConnectionFailedError(), HttpCheck.NO_RESPONSE),
        (FetchTimeoutError(), HttpCheck.NO_RESPONSE),
        (DNSResolutionError(), HttpCheck.NO_RESPONSE),
        (DestinationNotAllowedError(), HttpCheck.NO_REDIRECT),
    ],
)
async def test_failure_of_the_check_never_fails_the_analysis(
    error: ScannerError, expected: HttpCheck
) -> None:
    web = FakeWeb({"https://ejemplo.com/": OK, "http://ejemplo.com/": error})

    site = await analyze(web, "https://ejemplo.com")

    assert site.http_check is expected
    assert site.requests_made == 2


async def test_worst_case_makes_exactly_twelve_requests() -> None:
    pages: dict[str, FetchedResponse | ScannerError] = dict(chain(5, scheme="https"))
    pages["http://ejemplo.com/"] = redirect("http://ejemplo.com/h1")
    for n in range(1, 6):
        pages[f"http://ejemplo.com/h{n}"] = redirect(f"/h{n + 1}")
    web = FakeWeb(pages)

    site = await analyze(web, "https://ejemplo.com/0")

    assert site.requests_made == 12
    assert len(web.requested) == 12
    assert site.http_check is HttpCheck.NO_REDIRECT


# --- Tiempo total -------------------------------------------------------------


async def test_total_timeout_covers_the_whole_redirect_chain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT_SECONDS", 0.1)
    pages = chain(3)
    web = FakeWeb(dict(pages), delay=dict.fromkeys(pages, 0.04))

    with pytest.raises(FetchTimeoutError):
        await analyze(web, "http://ejemplo.com/0")


async def test_check_only_gets_the_time_left_and_keeps_the_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT_SECONDS", 0.3)
    web = FakeWeb(
        {
            "https://ejemplo.com/": OK,
            "http://ejemplo.com/": redirect("https://ejemplo.com/"),
        },
        delay={"https://ejemplo.com/": 0.2, "http://ejemplo.com/": 0.2},
    )

    site = await analyze(web, "https://ejemplo.com")

    assert site.response == OK
    assert site.http_check is HttpCheck.NO_RESPONSE
