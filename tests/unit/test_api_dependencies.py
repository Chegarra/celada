"""Tests del cableado de las dependencias de la API."""

import pytest

from app.api.dependencies import get_analysis_service, get_site_fetcher
from app.scanner.fetcher import fetch_site
from tests.fakes import FakeSite


def test_by_default_the_service_fetches_the_real_site() -> None:
    assert get_site_fetcher() is fetch_site


@pytest.mark.asyncio
async def test_the_service_uses_the_fetcher_it_is_given() -> None:
    site = FakeSite()

    await get_analysis_service(site).analyze("https://example.com")

    assert [url.host for url in site.requested] == ["example.com"]
