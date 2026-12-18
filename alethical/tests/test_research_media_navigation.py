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


def test_all_years_snapshot_matches_browse_on_all_media_tabs(ready, monkeypatch):  # noqa: F811
    monkeypatch.setattr(search.FILES, "current", lambda _: ready)
    for filters in (
        {"tab": "all-filings"},
        {"tab": "all-filings", "sort": "name"},
        {"tab": "all-filings", "q": "sen", "pdf_only": True},
        {"tab": "advertisers"},
        {"tab": "stations-and-providers"},
    ):
        scope = {"topic": "media-buys", "all_years": True, **filters}
        result = research.read(None, scope)
        assert result["scope"]["year"] is None
        assert result["scope"]["all_years"] is True
        assert result["total"] == (2 if filters.get("q") else 5)
        if filters["tab"] == "advertisers":
            for folder in result["findings"]:
                year = parse_qs(urlsplit(folder["path"]).query)["year"]
                assert year == [str(folder["fields"]["year"])]
        pages = research.iter_snapshot_pages(
            None, result["scope"], result["source_version"], 2
        )
        assert [row for page in pages for row in page] == result["findings"]
    default = research.read(None, {"topic": "media-buys"})
    assert default["scope"]["year"] == 2026
    assert "all_years" not in default["scope"]


def test_all_years_is_exclusive_to_media_without_a_single_year():
    from fastapi import HTTPException
    import pytest

    for invalid in ({"topic": "media-buys", "year": 2024}, {"topic": "bills"}):
        with pytest.raises(HTTPException) as caught:
            research.check(research.ResearchScope(all_years=True, **invalid))
        assert caught.value.status_code == 422
