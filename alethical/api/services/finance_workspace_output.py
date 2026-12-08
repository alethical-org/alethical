"""Download complete frozen findings. Each export reads the stored rows once in pages."""

from __future__ import annotations

from collections import deque
import csv
from decimal import Decimal
from io import StringIO
import json
import re
from uuid import UUID
from urllib.parse import quote, urlencode

from alethical.api.services import finance_large_evidence as bulk

COLUMNS = {
    "payment": (
        "payer",
        "payer_registration",
        "payee_as_filed",
        "payment_date",
        "amount",
        "purpose_as_filed",
        "scope_and_period",
        "match_basis",
        "source",
        "source_url",
        "source_retrieved",
        "row_or_page_locator",
        "filing_version",
    ),
    "chart": (
        "chart",
        "basis_and_period",
        "group",
        "amount",
        "share_of_in_scope_dollars",
        "rows_behind_group",
        "denominator",
        "outside_state_share",
        "source",
    ),
    "filing_changes": (
        "race",
        "item_id",
        "spender",
        "purpose",
        "change_type",
        "cutoff_before",
        "cutoff_after",
        "amount_before",
        "amount_after",
        "difference",
        "before_reference",
        "after_reference",
        "source",
    ),
}
ALIASES = {
    "source_link": "source_url",
    "row_locator": "row_or_page_locator",
    "source_version": "filing_version",
}


def text(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def csv_line(values):
    def cell(value):
        string = text(value)
        if string.lstrip().startswith(("=", "+", "-", "@")) and not re.fullmatch(
            r"[+-]?\d+(?:\.\d+)?", string
        ):
            return "'" + string
        return string

    line = StringIO()
    csv.writer(line).writerow(map(cell, values))
    return line.getvalue()


def all_findings(db, owner, report, reader_sources=None):
    yield from report["findings"]
    for _, finding in bulk.frozen_rows(db, owner, report):
        yield reader_sources.project(finding) if reader_sources else finding


def csv_output(db, owner, report, kind, *, reader_sources=None):
    relationship_chart = (
        kind == "chart"
        and not report.get("evidence_sets")
        and all(
            "relationship" in row
            for finding in report["findings"]
            for row in finding.get("export_rows", {}).get(kind, [])
        )
    )
    names = [] if relationship_chart else list(COLUMNS[kind])

    def include(keys):
        for key in keys:
            name = ALIASES.get(key, key) if kind == "payment" else key
            if name not in names:
                names.append(name)

    for finding in report["findings"]:
        for row in finding.get("export_rows", {}).get(kind, []):
            include(row)
    for group in report.get("evidence_sets", []):
        include(
            bulk.require(db, owner, UUID(group["id"])).summary["columns"].get(kind, [])
        )
    yield "\ufeff" + csv_line(["report", report["title"]])
    yield csv_line(["saved_version", report["version"] or "Draft"])
    yield csv_line(["as_of", report["as_of"] or report["updated_at"]])
    for context in report["contexts"]:
        yield csv_line(["question", context["question"]])
        scope = scope_line(context, report)
        yield csv_line(["scope_and_filters", scope or context["scope"]])
        if scope:
            yield csv_line(["scope_json", context["scope"]])
        yield csv_line(["trail", " > ".join(t["label"] for t in context["trail"])])
        yield csv_line(["reopen_address", context["position"]])
    yield csv_line([])
    yield csv_line(names)
    for finding in all_findings(db, owner, report, reader_sources):
        for entry in finding.get("export_rows", {}).get(kind, []):
            row = dict(entry)
            if kind == "payment":
                for key, target in ALIASES.items():
                    row.setdefault(target, row.get(key))
                citation = next(iter(finding.get("citations", [])), {})
                for key, source in (
                    ("source_url", "source_url"),
                    ("source_retrieved", "retrieved_at"),
                    ("row_or_page_locator", "locator"),
                    ("filing_version", "source_version"),
                ):
                    if row.get(key) is None:
                        row[key] = citation.get(source)
            yield csv_line(row.get(name) for name in names)
    if kind == "payment":
        for total in report["totals"]:
            yield csv_line(
                "Total of these payments (calculated)"
                if i == 0
                else total["amount"]
                if name == "amount"
                else None
                for i, name in enumerate(names)
            )


class PageBytes:
    """Cairo writes each completed PDF page to the HTTP iterator."""

    def __init__(self):
        self.chunks = deque()

    def write(self, data):
        self.chunks.append(bytes(data))
        return len(data)

    def drain(self):
        if self.chunks:
            data = b"".join(self.chunks)
            self.chunks.clear()
            yield data


def scope_line(context, report):
    scope = context["scope"]
    kind = scope.get("kind")
    parts = []

    def add(label, key, readable=False):
        value = scope.get(key)
        if value is None or value == "":
            return
        value = text(value)
        if readable:
            value = value.replace("_", " ").replace("-", " ")
        parts.append(f"{label}: {value}")

    if kind in {"payee", "purpose", "vendor_names", "vendor_combined"}:
        add(
            {
                "payee": "Payee as filed",
                "purpose": "Filed purpose",
                "vendor_names": "Vendor name",
                "vendor_combined": "Vendor as filed",
            }[kind],
            "term",
        )
    if kind == "filing_flow":
        fields = next(
            (
                f["fields"]
                for f in report["findings"]
                if f["kind"] == "filing_flow"
                and (
                    context.get("id") in f.get("context_ids", [])
                    or len(report["contexts"]) == 1
                )
            ),
            {},
        )
        if fields.get("period_start") and fields.get("period_end"):
            label = (
                "Original filing period"
                if fields.get("amendment_index") == 0
                else "Filing period"
            )
            parts.append(f"{label}: {fields['period_start']} to {fields['period_end']}")
    if kind == "research":
        add("Research topic", "topic", True)
        add("Records", "tab", True)
        add("Search", "q")
        add("Account type", "account_type", True)
        if scope.get("doctype") == "orders":
            parts.append("Document type: Orders and contracts")
        if scope.get("pdf_only"):
            parts.append("Has filing PDF")
    if kind == "printed_payments":
        add("Name as reported", "name")
        add("Role", "role", True)
        add("Filer registration", "filer")
    if kind == "race_payments":
        election = scope.get("election_key", "").split("-")
        if len(election) == 5:
            parts.append(
                f"Minnesota {election[4]} election · {'-'.join(election[1:4])}"
            )
        if category := {
            "PCF": "Political committees and funds",
            "PTU": "Party units",
            "other": "Other filed spender types",
        }.get(scope.get("spender_type")):
            parts.append(category)
        if direction := scope.get("direction"):
            parts.append(
                "Position not specified" if direction == "unknown" else direction
            )
        parts.append(
            "Outside checked account dates"
            if scope.get("scope") == "outside_reviewed_period"
            else "Within checked account dates"
        )
    if kind == "advertising":
        group_names = {
            "committee": "Committee’s own advertising expenses",
            "independent": "Independent ads paid for by this committee",
            "about": "Outside ads about this committee",
            "gifts": "In-kind advertising",
            "orders": "Orders and invoices",
        }
        if scope.get("group") in group_names:
            parts.append(group_names[scope["group"]])
    if kind == "race_watch":
        add("Race", "race")
        add("Earlier filing cutoff", "baseline")
        add("Later filing cutoff", "comparison")
    if kind == "role_records":
        for label, key in (
            ("Records", "view"),
            ("Search", "q"),
            ("Person", "person"),
            ("Role", "role"),
            ("Committee registration", "committee"),
            ("Jurisdiction", "jurisdiction"),
            ("Filing cutoff", "cutoff"),
        ):
            add(label, key)
        if scope.get("view") == "connections":
            parts.append("During service" if scope.get("during") else "Any time")
        if scope.get("view") == "transfers":
            add("Transfers", "direction")
    if kind in {"payee", "purpose"}:
        parts.append("Record type: Campaign expenditures")
        if not scope.get("year"):
            parts.append("All filing years")
            cid = context.get("id")
            has_paged_rows = any(
                cid in bulk.context_ids(item)
                for item in report.get("evidence_sets", [])
            )
            if not has_paged_rows:
                years = sorted(
                    {
                        str(f["fields"].get("filing_year"))
                        for f in report["findings"]
                        if cid in f.get("context_ids", [])
                        and re.fullmatch(
                            r"[0-9]{4}", str(f["fields"].get("filing_year"))
                        )
                    }
                )
                if years:
                    label = "Filing year" if len(years) == 1 else "Filing years"
                    parts.append(label + " in saved findings: " + ", ".join(years))
    add("Filing year", "year")
    add("Payer registration", "payer")
    add("Committee registration", "registration")
    return " · ".join(parts)


MONEY_FIELDS = {
    "cash",
    "in_kind",
    "denominator",
    "amount",
    "total",
    "gross",
    "net",
    "commission",
    "difference",
    "unpaid",
    "unpaid_amount",
    "gross_amount",
    "net_amount",
    "commission_amount",
    "amount_due",
    "gross_billed",
    "listed_commission",
    "net_amount_due",
    "scheduled_gross",
    "scheduled_net",
    "sum_disbursements",
    "contract_total_according_to_letter",
    "Minnesota",
    "Outside Minnesota",
    "Unknown location",
    "reconciled_amount",
}


def field_value(key, value):
    if value is None:
        return "Not reported"
    if key in MONEY_FIELDS and re.fullmatch(r"-?\d+(?:\.\d+)?", text(value)):
        number = int(Decimal(text(value)))
        return ("−" if number < 0 else "") + f"${abs(number):,}"
    return text(value)


def retrieval_line(citation):
    date = citation.get("retrieved_at")
    if not date:
        return "Retrieval date not recorded"
    if citation.get("document_id") or citation.get("original_url"):
        label = "Original retrieved"
    elif re.search(r"\bdownload\b", citation.get("locator") or "", re.I) or re.search(
        r"\.csv(?:[?#]|$)", citation.get("source_url") or "", re.I
    ):
        label = "Download retrieved"
    else:
        label = "Retrieved"
    return f"{label} {date}"


def pdf_output(db, owner, report, *, reader_sources=None):
    import cairocffi as cairo

    output = PageBytes()
    surface = cairo.PDFSurface(output, 612, 792)
    ctx = cairo.Context(surface)
    page = 0
    y = 740

    def next_page():
        nonlocal y, page
        if page:
            ctx.show_page()
        page += 1
        ctx.set_source_rgb(0.04, 0.32, 0.4)
        ctx.select_font_face("Inter", weight=cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(11)
        ctx.move_to(48, 40)
        ctx.show_text("ALETHICAL.AI")
        ctx.set_source_rgb(0.08, 0.13, 0.15)
        ctx.set_font_size(9)
        ctx.move_to(543, 755)
        ctx.show_text(str(page))
        y = 72

    def lines(value, size=10, bold=False, gap=3, uri=None):
        nonlocal y
        remaining = text(value).replace("\x00", "").splitlines()
        for paragraph in remaining:
            rest = paragraph
            while rest:
                if y + size >= 735:
                    next_page()
                ctx.select_font_face(
                    "Inter",
                    weight=cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
                )
                ctx.set_font_size(size)
                # Fit by actual glyph widths, breaking up an unusually long locator if necessary.
                left, right = 1, min(1024, len(rest))
                while left < right:
                    mid = (left + right + 1) // 2
                    if ctx.text_extents(rest[:mid])[4] <= 516:
                        left = mid
                    else:
                        right = mid - 1
                cut = left
                if cut < len(rest):
                    cut = rest.rfind(" ", 0, left + 1) or left
                    if cut < 1:
                        cut = left
                line, rest = rest[:cut], rest[cut:].lstrip()
                valid_uri = (
                    uri
                    and uri.startswith(("https://", "http://"))
                    and not any(ord(c) < 32 for c in uri)
                )
                if valid_uri:
                    attr = uri.replace("\\", "\\\\").replace("'", "\\'")
                    ctx.tag_begin("Link", "uri='" + attr + "'")
                ctx.move_to(48, y)
                ctx.show_text(line)
                if valid_uri:
                    ctx.tag_end("Link")
                y += size * 1.5
        y += gap

    try:
        surface.set_metadata(cairo.PDF_METADATA_TITLE, report["title"])
        next_page()
        lines(report["title"], 19, True)
        lines(f"Version {report['version']}" if report["version"] else "Draft")
        stamp = report["as_of"] or report["updated_at"]
        lines("As of " + str(stamp)[:10], gap=7)
        for context in report["contexts"]:

            def norm(value):
                return value.strip().rstrip("!?.").casefold()

            if context["question"] and norm(context["question"]) != norm(
                report["title"]
            ):
                lines(context["question"], 12, True)
            scope = scope_line(context, report)
            if scope:
                lines(scope)
            trail = [
                t["label"]
                for t in context["trail"]
                if t["path"] not in {"/", "/home", context["position"]}
            ]
            if trail:
                lines(" › ".join(trail))
        for finding in all_findings(db, owner, report, reader_sources):
            lines(finding["title"], 13, True, gap=2)
            flow = finding["kind"] == "filing_flow"
            for name, val in finding.get("fields", {}).items():
                if flow and (
                    name
                    in {"from_name", "to_name", "relationship", "from_path", "to_path"}
                    or (name == "amount" and val is None)
                ):
                    continue
                lines(
                    name.replace("_", " ").capitalize() + ": " + field_value(name, val)
                )
            for entry in (
                [] if flow else finding.get("export_rows", {}).get("chart", [])
            ):
                share = entry.get("share_of_in_scope_dollars")
                if share is None:
                    shown_share = "Undetermined"
                else:
                    percent = Decimal(str(share)) * 100
                    shown_share = (
                        "<0.1%"
                        if 0 < percent < Decimal("0.1")
                        else format(percent.quantize(Decimal("0.1")), "f").removesuffix(
                            ".0"
                        )
                        + "%"
                    )
                count = entry.get("rows_behind_group")
                group = entry.get("group")
                lines(
                    f"{group if group is not None else 'Not reported'} · {field_value('amount', entry.get('amount'))} · {shown_share} · {count if count is not None else 'Unknown'} rows"
                )
                if entry.get("denominator") is not None:
                    lines(
                        "In-scope total: "
                        + field_value("amount", entry["denominator"]),
                        9,
                    )
            for q in finding.get("qualifications", []):
                lines(q)
            exact = [
                name.replace("_", " ").capitalize() + " " + text(val)
                for name, val in finding.get("fields", {}).items()
                if name in MONEY_FIELDS
                and val is not None
                and re.fullmatch(r"-?\d+\.\d+", text(val))
                and Decimal(text(val)) % 1
            ]
            if exact and finding.get("citations"):
                lines("As filed · " + " · ".join(exact), 9)
            for c in finding.get("citations", []):
                lines(
                    " · ".join(
                        text(s)
                        for s in (
                            c.get("source"),
                            c.get("locator"),
                            f"Page {c['pdf_page']}" if c.get("pdf_page") else None,
                            c.get("source_version"),
                            retrieval_line(c),
                        )
                        if s
                    )
                )
                if c.get("document_id"):
                    path = quote(str(c["document_id"]), safe="")
                    query = urlencode(
                        {
                            "page": c.get("pdf_page") or 1,
                            "version": c.get("source_version") or "",
                        }
                    )
                    lines(
                        "Open original",
                        9,
                        uri=f"https://alethical.ai/research/documents/{path}?{query}",
                    )
                if c.get("source_url"):
                    lines(c["source_url"], 9, uri=c["source_url"])
            y += 8
            yield from output.drain()
        for total in report["totals"]:
            lines(
                f"{field_value('amount', total['amount'])} from {total['count']} payment rows",
                12,
                True,
            )
            if total.get("missing_count"):
                lines(f"{total['missing_count']} rows have no reported amount")
        for gap in report.get("gaps", []):
            lines(gap)
        ctx.show_page()
        surface.finish()
        yield from output.drain()
    finally:
        surface.finish()


def chunks(pieces, size=65536):
    """Avoid scheduling an HTTP thread-pool send for each short CSV or PDF fragment."""
    buffer = bytearray()
    try:
        for piece in pieces:
            buffer.extend(piece.encode("utf-8") if isinstance(piece, str) else piece)
            if len(buffer) >= size:
                yield bytes(buffer)
                buffer.clear()
        if buffer:
            yield bytes(buffer)
    finally:
        pieces.close()
