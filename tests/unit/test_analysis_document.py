"""Tests de la conversión del informe al documento que se guarda en JSONB."""

import asyncio
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.db.repository import report_from_document, report_to_document
from app.scanner.report import AnalysisReport
from app.scanner.service import AnalysisService
from tests.fakes import NOW, SECURE_HEADERS, FakeSite


async def make_report(headers: tuple[tuple[str, str], ...]) -> AnalysisReport:
    site = FakeSite(headers)
    return await AnalysisService(site, clock=lambda: NOW).analyze("https://example.com")


@pytest.mark.asyncio
async def test_the_document_is_plain_json_and_gives_back_the_same_report() -> None:
    report = await make_report((*SECURE_HEADERS, ("set-cookie", "a=1; Secure")))

    document = report_to_document(report)

    assert json.loads(json.dumps(document)) == document
    assert document["grade"] == "A"
    assert document["date"] == "2026-12-21T10:30:00Z"
    assert report_from_document(document) == report


@given(st.text(alphabet=st.characters(blacklist_characters="\x00"), max_size=40))
def test_any_header_text_survives_the_round_trip(value: str) -> None:
    report = asyncio.run(make_report((("referrer-policy", value),)))

    assert report_from_document(report_to_document(report)) == report
