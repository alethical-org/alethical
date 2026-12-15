"""Session-parameterization unit tests (no database required)."""

from __future__ import annotations

import pytest

from alethical.pipeline.minnesota import BillSearchResult, parse_bill_xml
from alethical.pipeline.sessions import (
    CURRENT_SESSION_SLUG,
    DEFAULT_SESSION_CODE,
    SESSION_DEFINITIONS,
    SPECIAL_SESSION_2025_SLUG,
    build_bill_key,
    parse_session_code,
    session_definition,
    special_session_number,
)


def test_parse_session_code_splits_number_and_year():
    assert parse_session_code("0942025") == (94, 2025)
    assert parse_session_code("0942026") == (94, 2026)
    # The leading digit is the special-session number, not a zero-pad, so a
    # special-session code must still read as the 94th Legislature — not the 194th.
    assert parse_session_code("1942025") == (94, 2025)
    assert parse_session_code("7912020") == (91, 2020)


def test_special_session_number_reads_the_leading_digit():
    """Codes taken verbatim from the Revisor's own search form (#746)."""
    assert special_session_number("0942025") == 0  # 94th Legislature, 2025-2026
    assert special_session_number("1942025") == 1  # 2025 1st Special Session
    assert special_session_number("1922021") == 1  # 2021 1st Special Session
    assert special_session_number("7912020") == 7  # 2020 7th Special Session


def test_build_bill_key_leaves_every_regular_session_key_unchanged():
    """The suffix appears only for a special session.

    This is the compatibility guarantee the whole change rests on: `bill_key` is
    unique and drives ingestion dedup, so if a regular-session key changed shape,
    a re-ingest would orphan all 10,471 production bills instead of updating them.
    """
    assert build_bill_key(94, 2025, "HF", 5) == "94-2025-HF5"
    assert build_bill_key(94, 2025, "HF", 5, 0) == "94-2025-HF5"
    assert build_bill_key("94", "2026", "SF", "1599", "0") == "94-2026-SF1599"
    # Same Legislature, same year, same file number — a DIFFERENT bill.
    assert build_bill_key(94, 2025, "HF", 5, 1) == "94-2025s1-HF5"
    assert build_bill_key(94, 2025, "HF", 5, 1) != build_bill_key(94, 2025, "HF", 5)


def test_bill_key_from_status_uri_carries_the_special_session():
    """The status URI's third segment is the special-session number. Verified live:
    /94/2025/0/HF/5/ is a tax bill and /94/2025/1/HF/5/ is a K12 education bill, so
    collapsing them onto one key would merge two unrelated bills."""

    def result(uri: str) -> BillSearchResult:
        return BillSearchResult(
            chamber="House",
            file_type="HF",
            file_number=5,
            description="",
            status_xml_uri=uri,
            latest_text_html_uri="https://example/text",
        )

    regular = result("https://api.revisor.mn.gov/bills/v1/94/2025/0/HF/5/")
    special = result("https://api.revisor.mn.gov/bills/v1/94/2025/1/HF/5/")
    assert regular.bill_key == "94-2025-HF5"
    assert special.bill_key == "94-2025s1-HF5"

    # A URI that does not match falls back to the search code, which must read the
    # special session from its leading digit rather than mangling the Legislature.
    fallback = BillSearchResult(
        chamber="House",
        file_type="HF",
        file_number=5,
        description="",
        status_xml_uri="https://example/no-session-segment",
        latest_text_html_uri="https://example/text",
        session_code="1942025",
    )
    assert fallback.bill_key == "94-2025s1-HF5"


def test_both_biennium_codes_share_one_session_row():
    """One drawer per biennium (#155): the 2025 and 2026 bill lists are the same
    session, so neither year may mint a second row."""
    assert session_definition("0942025").slug == CURRENT_SESSION_SLUG
    assert session_definition("0942026").slug == CURRENT_SESSION_SLUG


def test_the_special_session_is_its_own_row_and_is_not_current():
    definition = session_definition("1942025")
    assert definition.slug == SPECIAL_SESSION_2025_SLUG
    assert definition.slug != CURRENT_SESSION_SLUG
    assert definition.session_type == "special"
    assert definition.name == "94th Legislature (2025) First Special Session"
    # The API reads "the current session" as a single row; a second current row
    # would make that read pick arbitrarily between the two.
    assert definition.is_current is False
    assert {item.slug for item in SESSION_DEFINITIONS.values() if item.is_current} == {
        session_definition(DEFAULT_SESSION_CODE).slug
    }


def test_an_unmapped_session_code_raises_instead_of_guessing():
    """Silently filing another session's bills under the current biennium is the
    collision #746 is about, and it is invisible once written."""
    with pytest.raises(ValueError, match="0932023"):
        session_definition("0932023")


def test_parse_bill_xml_keys_a_special_session_bill_apart():
    """SESSION_TYPE in the canonical XML is the special-session number."""

    def xml(session_type: str) -> str:
        return f"""<BILL>
            <FILE_TYPE>HF</FILE_TYPE><FILE_NUMBER>5</FILE_NUMBER>
            <SESSION_NUMBER>94</SESSION_NUMBER><SESSION_YEAR>2025</SESSION_YEAR>
            <SESSION_TYPE>{session_type}</SESSION_TYPE>
            <DESCRIPTION>x</DESCRIPTION>
        </BILL>"""

    assert parse_bill_xml(xml("0"))["bill_key"] == "94-2025-HF5"
    assert parse_bill_xml(xml("1"))["bill_key"] == "94-2025s1-HF5"


def _result(session_code: str) -> BillSearchResult:
    return BillSearchResult(
        chamber="House",
        file_type="HF",
        file_number=4138,
        description="social media accounts for minors",
        status_xml_uri="https://example/status",
        latest_text_html_uri="https://example/text",
        session_code=session_code,
    )


def test_bill_key_defaults_to_2025_for_backward_compatibility():
    assert DEFAULT_SESSION_CODE == "0942025"
    result = BillSearchResult(
        chamber="House",
        file_type="HF",
        file_number=2136,
        description="",
        status_xml_uri="https://example/status",
        latest_text_html_uri="https://example/text",
    )
    assert result.bill_key == "94-2025-HF2136"
    assert result.target.session_code == "0942025"


def test_bill_key_and_target_follow_the_2026_session_code():
    result = _result("0942026")
    # Must match the canonical key parse_bill_xml derives from the bill's own
    # SESSION_YEAR, so full-session discovery dedup lines up for 2026 bills.
    assert result.bill_key == "94-2026-HF4138"
    assert result.target.session_code == "0942026"


def test_bill_key_prefers_the_year_in_the_status_uri():
    """The Revisor search returns the whole biennium regardless of the year in the
    search code, so the status URI — not the search code — identifies the year."""
    carryover = BillSearchResult(
        chamber="House",
        file_type="HF",
        file_number=2136,
        description="a 2025 bill listed by the 0942026 search",
        status_xml_uri="https://api.revisor.mn.gov/bills/v1/94/2025/0/HF/2136/",
        latest_text_html_uri="https://example/text",
        session_code="0942026",
    )
    assert carryover.bill_key == "94-2025-HF2136"

    introduced_2026 = BillSearchResult(
        chamber="House",
        file_type="HF",
        file_number=4138,
        description="a 2026 bill listed by the 0942025 search",
        status_xml_uri="https://api.revisor.mn.gov/bills/v1/94/2026/0/HF/4138/",
        latest_text_html_uri="https://example/text",
        session_code="0942025",
    )
    assert introduced_2026.bill_key == "94-2026-HF4138"


def test_a_cli_alias_and_an_api_model_id_record_the_same_provenance():
    """#746: the subscription path takes a CLI alias (`sonnet`) and the API path takes
    the model id (`claude-sonnet-5`). They are the same model, so both must record one
    `ai_enrichment.model_name` — otherwise a later "which model wrote this?" query
    splits one model into two labels and undercounts. (46 rows recorded
    `claude:sonnet` against the corpus's 10,471 `claude:claude-sonnet-5` before this.)
    """
    from alethical.pipeline.anthropic_enrichment import (
        DEFAULT_MODEL,
        resolved_model_name,
    )

    assert resolved_model_name("sonnet") == "claude:claude-sonnet-5"
    assert resolved_model_name(DEFAULT_MODEL) == "claude:claude-sonnet-5"
    assert resolved_model_name("sonnet") == resolved_model_name(DEFAULT_MODEL)
    # An unmapped id passes through untouched, and an explicit override still wins.
    assert resolved_model_name("claude-opus-4-5") == "claude:claude-opus-4-5"
    assert resolved_model_name("sonnet", "claude:pinned") == "claude:pinned"


def test_reviewed_future_session_preserves_current_and_unknown_end():
    from datetime import UTC, datetime

    future = session_definition("0952027")
    assert future.slug == "95-2027-regular"
    assert future.start_date == datetime(2027, 1, 12, tzinfo=UTC)
    assert future.end_date is None
    assert not future.is_current
    assert session_definition("0942026").is_current


def test_legislature_term_starts_on_the_first_monday_in_january():
    """Members take office before the session convenes (Const. art. VII sec. 7)."""
    from datetime import date

    from alethical.pipeline.sessions import legislature_term_start

    # The Legislative Reference Library's Term of Office starts for both terms.
    assert legislature_term_start(session_definition("0942025")) == date(2025, 1, 6)
    assert legislature_term_start(session_definition("0952027")) == date(2027, 1, 4)
    # The term begins before the convening day, never after it.
    future = session_definition("0952027")
    assert legislature_term_start(future) < future.start_date.date()
    with pytest.raises(ValueError, match="regular"):
        legislature_term_start(session_definition("1942025"))
