"""Keep verified facts and locators while enforcing current access on old and new links."""

import re
from urllib.parse import parse_qs, urlsplit
from uuid import UUID
from sqlalchemy import select

from alethical.api.services import investigation_documents as documents
from alethical.api.services.tv_ads import STATIONS
from alethical.db.models import TVAdPublication

BOARD_DIRECTORY = "https://cfb.mn.gov/reports-and-data/"
FCC_DIRECTORY = "https://publicfiles.fcc.gov/"
COPY_PATH = "/api/v1/finance/media-buys/public-copies/"


ELECTION_DIRECTORY = "https://www.sos.mn.gov/elections-voting/election-results/"
FEC_DIRECTORY = "https://www.fec.gov/data/"
RESULT_FILES = {
    "allracesbyprecinct.txt",
    "allracesbycounty.txt",
    "prcttbl.txt",
    "cntytbl.txt",
    "pctstats.txt",
    "cand.txt",
}


def public_directory(url, default=BOARD_DIRECTORY):
    """For a known restricted publication, keep only its publisher's catalogue."""
    if not isinstance(url, str):
        return default
    try:
        parsed = urlsplit(url)
    except ValueError:
        return default
    host = parsed.hostname or ""
    if host == "fec.gov" or host.endswith(".fec.gov"):
        return FEC_DIRECTORY
    if host == "sos.mn.gov" or host.endswith(".sos.mn.gov"):
        return ELECTION_DIRECTORY
    if host == "cfb.mn.gov" or host.endswith(".cfb.mn.gov"):
        return BOARD_DIRECTORY
    if (
        parsed.scheme == "https"
        and host
        and not parsed.username
        and not parsed.password
    ):
        return f"https://{host}/"
    return default


def private_street(label):
    if not isinstance(label, str):
        return False
    key = re.sub(r"[^a-z0-9]", "", label.lower())
    return key in {
        "street",
        "street1",
        "street2",
        "streetaddress",
        "filedstreet",
        "payeestreet",
        "payeestreet1",
        "payeestreet2",
        "contributorstreet",
        "donorstreet",
        "payeeaddressasfiled",
        "filedaddress",
        "underlyingvendoraddress",
        "address1",
        "address2",
        "addressline1",
        "addressline2",
        "payeeaddress1",
        "payeeaddress2",
        "contributoraddress1",
        "contributoraddress2",
        "donoraddress1",
        "donoraddress2",
    }


def is_vote_table(source):
    url = urlsplit(source.get("url") or "")
    return (
        url.hostname == "electionresultsfiles.sos.mn.gov"
        and url.path.rsplit("/", 1)[-1].lower() in RESULT_FILES
    )


class ReaderSources:
    def __init__(self, db):
        self.db = db
        self.portable_links = False
        self.copies = {}
        self.vote_tables = set()

    def export_links(self):
        self.portable_links = True
        return self

    def portable_copy(self, value, page=None):
        if (
            not self.portable_links
            or not isinstance(value, str)
            or not value.startswith(COPY_PATH)
        ):
            return value
        try:
            ident = UUID(value.removeprefix(COPY_PATH))
        except ValueError:
            return value
        viewer = f"https://alethical.ai/media-buys/public-copies/{ident}"
        return viewer + (f"?page={page}" if isinstance(page, int) and page > 0 else "")

    def _load_public_copies(self, fingerprints):
        missing = {
            h
            for h in fingerprints
            if isinstance(h, str)
            and re.fullmatch(r"[0-9a-f]{64}", h)
            and h not in self.copies
        }
        if not missing:
            return
        self.copies.update(dict.fromkeys(missing))
        rows = self.db.execute(
            select(TVAdPublication.content_hash, TVAdPublication.id)
            .where(
                TVAdPublication.content_hash.in_(missing),
                TVAdPublication.facility_id.in_(STATIONS),
                TVAdPublication.status == "approved",
            )
            .distinct(TVAdPublication.content_hash)
            .order_by(
                TVAdPublication.content_hash,
                TVAdPublication.created_at.desc(),
                TVAdPublication.id,
            )
        )
        for fingerprint, ident in rows:
            self.copies[fingerprint] = COPY_PATH + str(ident)

    def link_public_copies(self, rows, hash_key):
        self._load_public_copies(row.get(hash_key) for row in rows)
        for row in rows:
            row["approved_copy_url"] = self.copies.get(row.get(hash_key))

    def public_copy(self, fingerprint):
        self._load_public_copies([fingerprint])
        return self.copies.get(fingerprint) if isinstance(fingerprint, str) else None

    def replacement(self, value, fingerprint=None):
        if not isinstance(value, str) or not value.startswith(
            ("https://", "http://", "/")
        ):
            return None
        try:
            address = urlsplit(value)
        except ValueError:
            return None
        host, path = address.hostname or "", address.path
        if host == "files.fcc.gov" and (
            path.startswith("/download/") or path.lower().endswith(".pdf")
        ):
            return self.public_copy(fingerprint) or FCC_DIRECTORY
        if host in {"cfb.mn.gov", "www.cfb.mn.gov"} and (
            path.lower().startswith("/rptviewer/")
            or "download" in parse_qs(address.query)
        ):
            return BOARD_DIRECTORY
        if host not in {"", "alethical.ai", "www.alethical.ai", "api.alethical.com"}:
            return None
        for prefix in (documents.DOCUMENT_PATH + "/", "/research/documents/"):
            if path.startswith(prefix):
                key = path[len(prefix) :]
                entry = documents.catalog_source(key)
                if entry and entry["retained"] and documents.reader_can_open(entry):
                    return None
                if entry and entry["official_url"].startswith(
                    "https://files.fcc.gov/download/"
                ):
                    return self.public_copy(entry["sha256"]) or FCC_DIRECTORY
                return BOARD_DIRECTORY if key.startswith("board-") else None
        if "/elections/" in path:
            source_hash = path.rstrip("/").split("/")[-1]
            if (
                "/sources/" in path
                and "/finance/sources/" not in path
                and "/analytics/sources/" not in path
                and "/external-finance/" not in path
                and parse_qs(address.query).get("kind", ["election"]) == ["election"]
                and source_hash not in self.vote_tables
            ):
                return ELECTION_DIRECTORY
            if "/external-finance/sources/" in path or parse_qs(address.query).get(
                "kind"
            ) == ["external"]:
                return FEC_DIRECTORY
            if (
                "/finance/sources/" in path
                or "/analytics/sources/" in path
                or "/outside-spending/source" in path
                or parse_qs(address.query).get("kind", [None])[0]
                in {"report", "finance", "analytics", "outside"}
            ):
                return BOARD_DIRECTORY
        if path.startswith(
            (
                "/media-buys/files/",
                "/api/v1/finance/media-buys/files/",
                "/api/v1/finance/media-buys/national-files/",
            )
        ):
            return self.public_copy(fingerprint) or FCC_DIRECTORY
        return None

    def project(self, value):
        if isinstance(value, list):
            return [self.project(item) for item in value]
        if not isinstance(value, dict):
            return value
        fingerprint = (
            value.get("content_hash")
            or value.get("version_id")
            or value.get("source_content_hash")
        )
        document = (
            documents.catalog_source(value["document_id"])
            if isinstance(value.get("document_id"), str)
            else None
        )
        if document:
            fingerprint = document["sha256"]
        result = {}
        retained = self.replacement(value.get("retained_source_url"))
        if value.get("sha256") and is_vote_table(value):
            self.vote_tables.add(value["sha256"])
        if (
            retained is None
            and value.get("sha256")
            and value.get("url")
            and "file" in value
            and not is_vote_table(value)
        ):
            retained = ELECTION_DIRECTORY
        if (
            document
            and document["retained"]
            and not documents.reader_can_open(document)
        ):
            retained = self.replacement(
                f"{documents.DOCUMENT_PATH}/{value['document_id']}"
            )
        if value.get("sha256") and value.get("authority") and value.get("url"):
            retained = public_directory(value["url"])
        if retained == FEC_DIRECTORY:
            retained = public_directory(
                value.get("url") or value.get("source_url"), FEC_DIRECTORY
            )
        if value.get("dataset") == "station_file":
            retained = self.public_copy(fingerprint) or FCC_DIRECTORY
        address_keys = {
            "address",
            "payee_address",
            "filer_address",
            "vendor_address",
            "donor_address",
        }
        changed_link = None
        for key, item in value.items():
            if key in {
                "title",
                "notes",
                "paragraphs",
                "question",
                "scope",
                "filters",
                "trail",
                "position",
                "label",
                "description",
            }:
                result[key] = item
                continue
            if key == "excerpt" and isinstance(item, list):
                result[key] = [
                    [pair[0], None]
                    if isinstance(pair, list)
                    and len(pair) == 2
                    and private_street(pair[0])
                    else pair
                    for pair in item
                ]
                continue
            if key in address_keys and isinstance(item, dict):
                result[key] = {
                    a: (
                        None
                        if a
                        in {
                            "street",
                            "street_1",
                            "street_2",
                            "as_filed",
                            "address_1",
                            "address_2",
                        }
                        else []
                        if a == "lines"
                        else v
                    )
                    for a, v in item.items()
                }
                continue
            if private_street(key) or (key in address_keys and isinstance(item, str)):
                result[key] = None
                continue
            if value.get("dataset") == "station_file" and key in {"quote", "excerpt"}:
                continue
            if retained and key in {"literal", "request_form"}:
                continue
            replacement = (
                retained
                if key in {"url", "source_url", "original_url", "retained_source_url"}
                else None
            )
            if key in {
                "href",
                "path",
                "url",
                "source_url",
                "original_url",
                "retained_source_url",
                "source_link",
                "source",
                "Original URL",
                "Source URL",
                "Official source URL",
            } or key.endswith(("_url", " source URL")):
                replacement = replacement or self.replacement(item, fingerprint)
            if replacement:
                if key in {"source_url", "original_url", "retained_source_url"}:
                    changed_link = replacement
                if key == "path":
                    # This field is an application navigation path, never an external URL.
                    continue
                result[key] = replacement
            else:
                result[key] = (
                    self.project(item) if isinstance(item, (dict, list)) else item
                )
        if changed_link and (
            "document_id" in value or "link_purpose" in value or "locator" in value
        ):
            result.pop("document_id", None)
            result.pop("original_url", None)
            result["source_url"] = changed_link
            if changed_link.startswith(COPY_PATH):
                result["approved_copy_url"] = changed_link
                result["original_url"] = changed_link
                result["link_purpose"] = "Open public copy"
            else:
                result["link_purpose"] = "View source directory"
        if changed_link and changed_link.startswith(COPY_PATH):
            result["approved_copy_url"] = changed_link
        if self.portable_links:
            page = value.get("pdf_page") or value.get("page")
            return {key: self.portable_copy(item, page) for key, item in result.items()}
        return result
