"""1 short token naming the exact source state an Alethical.AI list read.

An Alethical.AI list is paged, so its pages are separate requests. Sources change between
them: a campaign-money release publishes, an identity is confirmed or merged, a
station file is checked, a roster refreshes. Joining pages read from different states
can repeat or skip a record and mix 2 sets of figures. Each list therefore answers
with ``version``, and a request that sends a ``version`` back is refused with 409
when the state it names is gone, so the client reloads rather than mixing.

The token covers only the sources that list reads (``MARKS``): the published payment
release by its id (its files never change), and for every mutable table, a digest
of ordered row keys and revisions. Observation timestamps alone do not prove that
a row stayed unchanged. People also includes the local date used for membership.
The token is computed in the request's pinned view
(``committee_finance.pin_to_one_view``), before the list itself is read, so the token
and the page describe 1 instant. A changed token says only that something the list
reads changed, never what; a matching token proves that nothing it covers did.
"""

from __future__ import annotations

import hashlib
from datetime import date

from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from alethical.api.problems import problem_exception
from alethical.api.services import committee_finance
from alethical.pipeline import campaign_finance_filings as filings


def _digest(table: str, order: str) -> str:
    # PostgreSQL xmin changes whenever a row is replaced. Hash ordered keys and
    # row revisions, not large text/JSON bodies. This also catches in-place edits
    # where the source table has no updated_at. Vacuum/restore may invalidate a
    # token conservatively; tokens are opaque and never persistent record IDs.
    return (
        "(SELECT md5(coalesce(string_agg(ROW("
        + order
        + ", r.xmin)::text, '|' ORDER BY "
        + order
        + "), '')) FROM "
        + table
        + " r)"
    )


# The public Past roster reads only legislative records. Keep unrelated
# candidate and identity changes out of its version and its query cost.
_ROSTER_TABLES = (
    "legislator",
    "legislator_service_period",
    "legislative_session",
    "chamber",
    "district",
)

MARKS = {
    # Summary writers share PUBLISH_LOCK_KEY and replace rows, never update them
    # in place. A same-release metadata rebuild therefore gets newer row IDs.
    # The PK backward read stays cheap; unrelated rebuilds may safely invalidate.
    "graph_summary": "(SELECT id::text FROM cf_graph_money_summary ORDER BY id DESC LIMIT 1)",
    # Each identity-queue summary build writes a fresh revision with its rows.
    "name_summary": _digest(
        "cf_identity_name_summary_build", "r.snapshot_id, r.record_kind, r.revision"
    ),
    "filing_register": "(SELECT snapshot_id::text FROM cf_filing_current WHERE id)",
    "candidate_gift_proof": """jsonb_build_array(
        (SELECT evidence_id FROM lobbyist_donation_evidence_current WHERE id),
        (SELECT md5(coalesce(string_agg(ROW(s.registration_number, s.xmin)::text,
                                      '|' ORDER BY s.registration_number), ''))
         FROM cf_stated_split s
         JOIN cf_release r ON r.contributions_snapshot_id = s.snapshot_id
         JOIN cf_current_release c ON c.release_id = r.id AND c.id
         WHERE s.filing_year = 2026))""",
    "money": "(SELECT release_id::text FROM cf_current_release WHERE id)",
    "identity": _digest("identity_event", "r.id"),
    "accounts": "jsonb_build_array("
    + _digest("legislator_campaign_committee", "r.id")
    + ", "
    + _digest("legislator", "r.id")
    + ")",
    "lobbying": "(SELECT release_id::text FROM lobbying_current_release WHERE id)",
    # Checked invoice links do not read extraction suggestions or page text.
    "invoice_links": "jsonb_build_array("
    + ", ".join(
        _digest(table, key)
        for table, key in [
            ("finance_tv_fact", "r.id"),
            ("finance_tv_connection", "r.id"),
            ("tv_ad_fact", "r.id"),
            ("tv_ad_connection", "r.id"),
            ("finance_tv_copy_withdrawal", "r.id"),
            ("tv_ad_publication", "r.id"),
            ("fcc_document", "r.facility_id, r.file_id, r.content_hash"),
            ("fcc_expense_link", "r.id"),
        ]
    )
    + ")",
    "station": "jsonb_build_array("
    + ", ".join(
        [
            _digest("finance_tv_fact", "r.id"),
            _digest("finance_tv_connection", "r.id"),
            _digest("tv_ad_fact", "r.id"),
            _digest("tv_ad_connection", "r.id"),
            _digest("finance_tv_copy_withdrawal", "r.id"),
            _digest("fcc_document", "r.facility_id, r.file_id, r.content_hash"),
            _digest("tv_ad_publication", "r.id"),
            _digest("fcc_extraction", "r.content_hash, r.version"),
            _digest("fcc_expense_link", "r.id"),
            _digest("fcc_page", "r.content_hash, r.version, r.page"),
        ]
    )
    + ")",
    "roster": "jsonb_build_array("
    + ", ".join(_digest(table, "r.id") for table in _ROSTER_TABLES)
    + ")",
    "people": "jsonb_build_array("
    + ", ".join(
        _digest(table, "r.id")
        for table in [
            *_ROSTER_TABLES,
            "candidate_record",
            "public_person",
            "person_service_record",
            "identity_entity",
            "identity_confirmation",
        ]
    )
    + ", "
    + _digest("person_candidacy", "r.person_id, r.candidate_id")
    + ")",
}


def pin(db: Session) -> None:
    """Keep all reads in this request in one stable database snapshot.

    Pinned before the first statement of a fresh request. An already-open
    transaction must actually have a stable snapshot; READ COMMITTED cannot
    establish consistency between the token and the page's later statements.
    """
    bind = db.get_bind()
    if db.in_transaction() or (isinstance(bind, Connection) and bind.in_transaction()):
        if db.connection().get_isolation_level() not in {
            "REPEATABLE READ",
            "SERIALIZABLE",
        }:
            raise problem_exception(
                503,
                "Service Unavailable",
                "Records are temporarily unavailable. Try again.",
                type_slug="service-unavailable",
            )
        filings.mark_pinned_read(db)
    else:
        committee_finance.pin_to_one_view(db)


def current(
    db: Session,
    *marks: str,
    on_date: date | None = None,
    source_digest: str | None = None,
) -> str:
    """The token for these sources, read in this request's pinned view."""
    pin(db)
    statement = "SELECT jsonb_build_array(" + ", ".join(MARKS[m] for m in marks) + ")"
    state = db.execute(text(statement)).scalar_one()
    return _token(marks, state, on_date, source_digest)


def _token(marks, state, on_date=None, source_digest=None) -> str:
    payload = repr((marks, state, on_date)).encode()
    if source_digest is not None:
        payload += source_digest.encode()
    return hashlib.sha256(payload).hexdigest()[:16]


def check(
    db: Session,
    requested: str | None,
    *marks: str,
    on_date: date | None = None,
    source_digest: str | None = None,
) -> str:
    """The current token; 409 when the caller's token names a state that changed."""
    version = current(db, *marks, on_date=on_date, source_digest=source_digest)
    return _check_token(requested, version)


def _check_token(requested: str | None, version: str) -> str:
    if requested is not None and requested != version:
        raise problem_exception(
            409,
            "Conflict",
            "These records changed. Reload the list.",
            type_slug="records-changed",
        )
    return version


def check_money_release(db: Session, requested: str | None):
    """Read the source version and accepted release in the same database trip."""
    pin(db)
    release = committee_finance.current_release(db)
    register = filings.live_filings_snapshot(db)
    state = [
        str(release.id) if release else None,
        str(register.id) if register else None,
    ]
    token = _token(("money", "filing_register"), state)
    return release, _check_token(requested, token)
