"""Both media entry points describe the same held FCC records."""

from urllib.parse import parse_qs, urlsplit

from alethical.api.services import finance_national_search as search
from alethical.api.services import investigation_research as research
from alethical.tests.test_national_fcc_search import ready  # noqa: F401


def test_only_an_available_copy_gets_a_viewer_and_its_saved_date(ready, monkeypatch):  # noqa: F811
    monkeypatch.setattr(search.FILES, "current", lambda _: ready)
    by_state = set()
    saved_hashes = set()
    for year in (2024, 2026):
        result = research.read(
            None, {"topic": "media-buys", "tab": "all-filings", "year": year}
        )
        for filing in result["findings"]:
            key = filing["id"].split("/", 1)[1]
            official = search.filing(ready, key)
            status = official["pdf"]
            by_state.add(status)
            assert filing["fields"]["pdf"] == status
            assert filing["citations"][0]["locator"] == official["file_id"]
            if status == "saved":
                assert (
                    filing["citations"][0].get("source_content_hash")
                    == official["content_hash"]
                )
                saved_hashes.add(official["content_hash"])
                assert filing["fields"]["saved_on"] == official["saved_on"]
                assert filing["path"].startswith("/media-buys/files/")
            else:
                assert "path" not in filing
        streamed = list(
            research.iter_snapshot_pages(
                None, result["scope"], result["source_version"], 2
            )
        )
        assert [row for page in streamed for row in page] == result["findings"]
    assert by_state == {"saved", "unavailable", "unchecked"}
    assert None in saved_hashes and any(saved_hashes)


def test_folder_drill_down_keeps_research_selection_available(ready, monkeypatch):  # noqa: F811
    monkeypatch.setattr(search.FILES, "current", lambda _: ready)
    result = research.read(
        None, {"topic": "media-buys", "tab": "advertisers", "year": 2026}
    )
    folder = result["findings"][0]
    link = urlsplit(folder["path"])
    assert link.path == "/research/media-buys"
    assert parse_qs(link.query) == {
        "q": [folder["title"]],
        "tab": ["all-filings"],
        "year": ["2026"],
    }


def test_national_coverage_does_not_shrink_to_one_folder_or_year(ready, monkeypatch):  # noqa: F811
    monkeypatch.setattr(search.FILES, "current", lambda _: ready)
    result = research.read(
        None, {"topic": "media-buys", "tab": "all-filings", "year": 2024, "q": "Bucki"}
    )
    assert result["total"] == 1
    assert result["filing_about"] == search.about(ready.meta)
    assert result["filing_about"]["filings"] == 5
    assert (
        result["filing_about"]["index_through"]
        != result["filing_about"]["saved_updated"]
    )
