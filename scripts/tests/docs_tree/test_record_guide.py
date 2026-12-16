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
