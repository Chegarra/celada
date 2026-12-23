"""Comprueba que el servicio sirve la página web y sus archivos (F5-01)."""

import re
from pathlib import Path

import httpx
import pytest

from tests.webparse import STATIC, Document, read

pytestmark = pytest.mark.asyncio


async def test_the_home_page_is_the_html_of_the_site(client: httpx.AsyncClient) -> None:
    response = await client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.text == read("index.html")


async def test_the_home_page_only_answers_to_get(client: httpx.AsyncClient) -> None:
    response = await client.post("/")

    assert response.status_code == 405


async def test_the_page_is_not_part_of_the_api_documentation(
    client: httpx.AsyncClient,
) -> None:
    schema = (await client.get("/openapi.json")).json()

    assert "/" not in schema["paths"]
    assert not any(path.startswith("/static") for path in schema["paths"])


async def test_the_api_and_its_documentation_still_work(
    client: httpx.AsyncClient,
) -> None:
    assert (await client.get("/api/v1/salud")).json() == {"estado": "ok"}
    assert (await client.get("/docs")).status_code == 200


TYPES = {
    ".css": "text/css",
    ".js": "text/javascript",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


async def test_every_file_the_page_and_the_styles_need_is_served(
    client: httpx.AsyncClient,
) -> None:
    html = Document(read("index.html"))
    css = read("css/estilos.css")
    urls = html.local_resources()
    urls += [
        "/static/css/" + url for url in re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css)
    ]
    assert len(urls) >= 7

    for url in urls:
        resolved = httpx.URL("http://test/static/css/").join(url).path
        response = await client.get(resolved)

        assert response.status_code == 200, url
        content_type = response.headers["content-type"].split(";")[0]
        assert content_type == TYPES[Path(url).suffix], url
        assert (
            response.content
            == (STATIC / resolved.removeprefix("/static/")).read_bytes()
        )


async def test_a_served_file_can_be_cached_by_its_validators(
    client: httpx.AsyncClient,
) -> None:
    first = await client.get("/static/css/estilos.css")

    again = await client.get(
        "/static/css/estilos.css", headers={"If-None-Match": first.headers["etag"]}
    )

    assert again.status_code == 304


@pytest.mark.parametrize(
    "path",
    [
        "/static/%2e%2e/main.py",
        "/static/..%2fmain.py",
        "/static/css/../../main.py",
        "/static/%2e%2e%2f%2e%2e%2fpyproject.toml",
        "/static/",
        "/static/css/",
        "/static/no-existe.css",
    ],
)
async def test_nothing_outside_the_static_files_is_served(
    client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)

    assert response.status_code == 404
    assert "def create_app" not in response.text
    assert "[project]" not in response.text


async def test_static_files_only_answer_to_get_and_head(
    client: httpx.AsyncClient,
) -> None:
    assert (await client.post("/static/css/estilos.css")).status_code == 405
    assert (await client.head("/static/css/estilos.css")).status_code == 200
