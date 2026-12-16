"""The published ingestion guide must render the feed status as a table."""

from pathlib import Path

GUIDE = (
    Path(__file__).resolve().parents[3]
    / "docs/operations/public-record-refresh-status.md"
)


def test_status_table_has_matching_columns_and_totals():
    status = GUIDE.read_text().split("### Live status\n", 1)[1].split("\n### ", 1)[0]
    table = next(
        block for block in status.split("\n\n") if block.startswith("| Check |")
    )
    header, divider, *rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in table.splitlines()
    ]
    # A mismatched divider silently turns the whole table into one paragraph.
    assert len(divider) == len(header)
    assert all(len(row) == len(header) for row in rows)
    start = header.index("Tries")
    assert rows[-1][0] == "**All**"
    counts = [[int(cell.strip("*")) for cell in row[start:]] for row in rows]
    assert all(row[0] == sum(row[1:]) for row in counts)
    assert counts[-1] == [sum(column) for column in zip(*counts[:-1], strict=True)]


def test_record_calendar_teaches_publication_before_collection():
    guide = GUIDE.read_text()
    sections = (
        "### Fixed recurring dates",
        "### Recurring dates that vary",
        "### Records posted as events happen",
        "### January to December",
        "## How updates run",
        "### What reaches each site",
        "### Reliability and safeguards",
        "## Current state",
        "## Year-change checks",
    )
    positions = [guide.index(section + "\n") for section in sections]
    assert positions == sorted(positions)
    for i in (0, 1, 2, 3, 5):
        section = guide[positions[i] : positions[i + 1]]
        rows = [line for line in section.splitlines() if line.startswith("|")]
        assert len(rows) >= 3
        assert all(row.count("|") == rows[0].count("|") for row in rows)
    months = guide[positions[3] : positions[4]]
    assert [
        row.split("|")[1].strip() for row in months.splitlines() if row.startswith("|")
    ][2:] == (
        "January February March April May June July August September October November December".split()
    )
