"""Exercise private watches across real Board publications and their live API."""

# ruff: noqa: F811

import pytest
from datetime import datetime
from sqlalchemy import delete, select

from alethical.api.services import finance_tracking as tracking
from alethical.db import models as m
from alethical.pipeline import campaign_finance as cf
from alethical.tests.test_campaign_finance_load import (
    MemoryStore,
    failed_comparison_waivers,
    run,
)
from alethical.tests.test_campaign_finance_reader import (  # noqa: F401
    CONTRIBUTIONS,
    EXPENDITURES,
    board,
    db,
    release,
)
from alethical.tests.test_finance_workspace import api  # noqa: F401

pytestmark = pytest.mark.usefixtures("board", "db", "api")
Dataset = m.CampaignFinanceDataset


@pytest.fixture
def subscribed(db, release, api):
    def add(role, key, **extra):
        r = api(
            "POST",
            "/tracking",
            {"role": role, "subject_kind": "spelling", "subject_key": key, **extra},
        )
        assert r.status_code == 200, r.text
        return r.json()["data"]

    try:
        yield add
    finally:
        db.rollback()
        db.execute(delete(tracking.Watch))
        db.commit()


def publish(db, board):
    store = MemoryStore()
    tested = run(db, board, store, dry_run=True)
    if failed_comparison_waivers(tested):
        hashes = [
            o.measurements.record_set_hash for o in tested.outcomes if o.measurements
        ]
        tested = run(
            db,
            board,
            store,
            publish_hashes=hashes,
            waive=failed_comparison_waivers(tested),
            decision="test: checked the exact changed source rows",
        )
    else:
        tested = run(db, board, store)
    assert tested.published and not tested.refusal, tested.summary()
    return cf.live_release(db)


def activity(api, **query):
    from urllib.parse import urlencode

    result = api("GET", "/tracking/activity?" + urlencode(query)).json()["data"]
    assert len(result["items"]) == result["total"]
    return result["items"]


def test_private_activity_from_publication_keeps_duplicate_rows_and_dates(
    subscribed, board, db, api
):
    donor = subscribed("donor", "Giver, Grace")
    vendor = subscribed("vendor", "Seven Corners Print")
    assert subscribed("vendor", "Seven Corners Print")["id"] == vendor["id"]
    assert api("GET", "/summary").json()["data"]["following_count"] == 2
    assert api("GET", "/summary", who="B").json()["data"]["following_count"] == 0
    assert api("GET", "/summary", who="shared").status_code == 401
    assert activity(api, alerts_only="true") == []
    assert len(activity(api)) == 2
    assert api("GET", "/tracking", who="B").json()["data"]["total"] == 0
    assert (
        api(
            "PATCH", "/tracking/" + donor["id"], {"mentions": True}, who="B"
        ).status_code
        == 404
    )
    assert (
        api("GET", "/tracking/activity?watch_id=" + vendor["id"], who="B").json()[
            "data"
        ]["items"]
        == []
    )
    assert api("GET", "/tracking", who="other").status_code == 401
    gift = (
        CONTRIBUTIONS[0]
        .replace("5000.0000", "653.1200")
        .replace("2025-03-04", "2025-01-04")
    )
    payment = EXPENDITURES[0].replace("853.1800", "200.0000")
    board.set_rows(Dataset.contributions, [*CONTRIBUTIONS, gift])
    board.set_rows(Dataset.expenditures, [*EXPENDITURES, payment])
    published = publish(db, board)
    new = activity(api, alerts_only="true")
    assert {r["amount"] for r in new} == {"653.1200", "200.0000"}
    assert len(new) == 2 and all(
        r["source_url"] and r["source_version"] and r["row_number"] for r in new
    )
    gift_event = next(r for r in new if r["role"] == "donor")
    assert gift_event["transaction_date"] == "2025-01-04"
    assert datetime.fromisoformat(gift_event["first_seen"]) == published.published_at
    board.set_rows(Dataset.contributions, list(reversed([*CONTRIBUTIONS, gift])))
    board.set_rows(Dataset.expenditures, list(reversed([*EXPENDITURES, payment])))
    publish(db, board)
    assert len(activity(api, alerts_only="true")) == 2
    board.set_rows(Dataset.expenditures, [payment, *EXPENDITURES, payment])
    publish(db, board)
    assert len(activity(api, alerts_only="true")) == 3
    for stale_change in (
        {"paused": True},
        {"paused": False},
        {"paused": True, "mentions": True},
    ):
        assert (
            api("PATCH", "/tracking/" + vendor["id"], stale_change).status_code == 422
        )
    board.set_rows(Dataset.expenditures, [payment, *EXPENDITURES, payment, payment])
    publish(db, board)
    assert len(activity(api, alerts_only="true")) == 4
    assert len(activity(api, watch_id=vendor["id"])) == 4
    assert api("DELETE", "/tracking/" + vendor["id"]).status_code == 204
    assert activity(api, watch_id=vendor["id"]) == []


def test_follow_a_dated_committee_profile_by_its_documented_registration(
    subscribed, api
):
    watch = subscribed("committee", "41301", subject_kind="registration")
    assert watch["label"] == "Rescue Minnesota"
    assert watch["path"] == "/money/committees/41301"
    assert (
        api(
            "POST",
            "/tracking",
            {
                "role": "committee",
                "subject_kind": "registration",
                "subject_key": "Rescue Minnesota",
            },
        ).status_code
        == 404
    )


def test_mention_is_separate_and_checked_changes_require_two_source_coordinates(
    subscribed, board, db, api, monkeypatch
):
    vendor = subscribed("vendor", "Seven Corners Print")
    mention = EXPENDITURES[1].replace(
        "Advertising,", "Press work from Seven Corners Print,"
    )
    board.set_rows(Dataset.expenditures, [*EXPENDITURES, mention])
    publish(db, board)
    assert activity(api, alerts_only=True) == []
    assert (
        api("PATCH", "/tracking/" + vendor["id"], {"mentions": True}).status_code == 200
    )
    rows = activity(api)
    mentioned = next(r for r in rows if r["match"] == "mention")
    assert (
        mentioned["payee"] == "Ad Shop"
        and mentioned["mention_term"] == "Seven Corners Print"
    )
    assert mentioned["kind"] == "history" and not mentioned["alert"]
    prior = next(r for r in rows if r["match"] == "direct")
    old_id = cf.live_release(db).expenditures_snapshot_id
    fixed = EXPENDITURES[0].replace("853.1800", "835.1800")
    board.set_rows(Dataset.expenditures, [fixed, *EXPENDITURES[1:], mention])
    # This replacement needs documentary evidence, independently of names/dates.
    proof = tracking.Evidence(vendor_aliases=[], changes=[])
    original_publish = tracking.published

    def with_proof(database, release, previous, **kwargs):
        proof.changes = [
            tracking.Change(
                kind="correction",
                before_snapshot=old_id,
                before_row=1,
                after_snapshot=release.expenditures_snapshot_id,
                after_row=1,
                document_url="https://cfb.mn.gov/example",
                locator="Amended filing, page 3",
                basis="The amended filing identifies the replaced entry and corrected amount",
            )
        ]
        monkeypatch.setattr(tracking, "reviewed", lambda: proof)
        return original_publish(database, release, previous, **kwargs)

    monkeypatch.setattr(tracking, "published", with_proof)
    publish(db, board)
    changes = activity(api, alerts_only=True)
    assert len(changes) == 1
    assert (
        changes[0]["kind"] == "correction" and changes[0]["previous_id"] == prior["id"]
    )
    assert (
        changes[0]["amount"] == "835.1800" and changes[0]["change_evidence"]["locator"]
    )
    assert changes[0]["event_key"] == prior["event_key"]
    monkeypatch.setattr(tracking, "published", original_publish)
    board.set_rows(
        Dataset.expenditures,
        [fixed.replace("835.1800", "800.0000"), *EXPENDITURES[1:], mention],
    )
    publish(db, board)
    assert sorted(r["kind"] for r in activity(api, alerts_only=True)) == [
        "correction",
        "new",
        "no_longer_reported",
    ]


def test_complete_notice_import_groups_verified_receipts_and_preserves_amendment(
    subscribed, db, api, monkeypatch
):
    from datetime import UTC, timedelta
    from alethical.pipeline import campaign_finance_notices as pipeline
    from alethical.tests import test_campaign_finance_notices as fixtures

    # The private endpoint uses the same parsed notice fields as the public committee page.
    start = datetime(2026, 8, 7, tzinfo=UTC)
    try:
        baseline, _ = fixtures._collect(
            db, monkeypatch, fixtures.RESTORE_TEXTS, now=start
        )
        assert baseline.ok
        post = api(
            "POST",
            "/tracking",
            {
                "role": "committee",
                "subject_kind": "registration",
                "subject_key": fixtures.RESTORE_SANITY,
            },
        )
        assert post.status_code == 200, post.text
        ident = post.json()["data"]["id"]
        assert activity(api, watch_id=ident, alerts_only=True) == []
        initial = activity(api, watch_id=ident)
        assert initial and all(
            r["kind"] == "notice" and not r["counts_toward_payment_total"]
            for r in initial
        )
        # A later list adds an older transaction; an unavailable PDF must not advance the checkpoint.
        old_id = "260806_140546_N1"
        new_id = "260807_170000_N1"
        page = fixtures.NOTICE_PAGE.replace(old_id, new_id)
        texts = {
            **fixtures.RESTORE_TEXTS,
            new_id: fixtures.BOARD_LAYOUT.replace("50,000.00", "75,000.00"),
        }
        second = start + timedelta(days=2)
        done, _ = fixtures._collect(db, monkeypatch, texts, page=page, now=second)
        assert done.ok
        rows = activity(api, watch_id=ident, alerts_only=True)
        assert len(rows) == 1
        notice = rows[0]
        assert notice["board_notice_id"] == new_id and notice["amount"] == "75000.00"
        assert notice["payee_path"].endswith("/41412") and notice["payer_path"] is None
        assert (
            notice["transaction_date"] == "2026-08-06"
            and datetime.fromisoformat(notice["first_seen"]) == second
        )
        assert notice["kind"] == "notice" and notice["match"] == "receipt"
        result = api("GET", "/tracking/activity?watch_id=" + ident, who="B")
        assert result.json()["data"]["items"] == []
        assert result.headers["cache-control"] == "private, no-store"
        assert fixtures._collect(
            db, monkeypatch, texts, page=page, now=second + timedelta(days=1)
        )[0].ok
        assert len(activity(api, watch_id=ident, alerts_only=True)) == 1
        monkeypatch.setattr(
            pipeline, "fetch_pdf", lambda *args: (b"Changed PDF bytes", None)
        )
        monkeypatch.setattr(
            pipeline,
            "pdf_text",
            lambda body: fixtures.BOARD_LAYOUT.replace("50,000.00", "76,000.00"),
        )
        assert pipeline.record_notice_amendment(
            db,
            None,
            MemoryStore(),
            registration_number=fixtures.RESTORE_SANITY,
            filing_year=2026,
            board_notice_id=new_id,
            amendment_index=1,
            now=second + timedelta(days=2),
        )
        rows = activity(api, watch_id=ident, alerts_only=True)
        assert len(rows) == 2 and rows[0]["kind"] == "notice_correction"
        assert (
            rows[0]["previous_id"] == notice["id"]
            and rows[0]["previous"]["amount"] == "75000.00"
        )
        assert (
            rows[0]["amount"] == "76000.00"
            and rows[0]["event_key"] == notice["event_key"]
        )
        # Account B follows after this accepted amendment, before the next whole list.
        other = api(
            "POST",
            "/tracking",
            {
                "role": "committee",
                "subject_kind": "registration",
                "subject_key": fixtures.RESTORE_SANITY,
            },
            who="B",
        ).json()["data"]["id"]
        copies = api("GET", "/tracking/activity?watch_id=" + other, who="B").json()[
            "data"
        ]["items"]
        assert any(r["amount"] == "76000.00" and not r["alert"] for r in copies)
        # A partial source run must not replace the successful version used by a new watch.
        raw = db.scalar(
            select(m.CampaignFinanceContributionNotice).where(
                m.CampaignFinanceContributionNotice.board_notice_id == new_id
            )
        )
        raw.amount = 1
        raw.fetched_at = second + timedelta(days=3)
        db.commit()
        api("DELETE", "/tracking/" + other, who="B")
        other = api(
            "POST",
            "/tracking",
            {
                "role": "committee",
                "subject_kind": "registration",
                "subject_key": fixtures.RESTORE_SANITY,
            },
            who="B",
        ).json()["data"]["id"]
        copies = api("GET", "/tracking/activity?watch_id=" + other, who="B").json()[
            "data"
        ]["items"]
        assert any(r["amount"] == "76000.00" and not r["alert"] for r in copies)
        assert not any(r["amount"] in {"1", "1.00"} for r in copies)
    finally:
        db.rollback()
        db.execute(delete(m.CampaignFinanceContributionNotice))
        db.execute(delete(m.CampaignFinanceNoticeListCopy))
        db.commit()


def test_identity_and_spelling_watches_keep_two_people_separate(
    subscribed, db, api, board, monkeypatch
):
    import hashlib
    from datetime import UTC, timedelta
    from alethical.pipeline import campaign_finance_notices as pipeline
    from alethical.tests import test_campaign_finance_notices as fixtures
    from alethical.api.services import identity_confirmations as identity

    printed = identity._PRINTED["donor_name"]
    field = "Giver, Grace"
    same_name = (
        CONTRIBUTIONS[0].replace("5000.0000", "100.0000").replace("55101", "55116")
    )
    board.set_rows(Dataset.contributions, [*CONTRIBUTIONS, same_name])
    current = publish(db, board)
    fp = db.scalar(
        select(printed.fingerprint("donor_name")).where(
            printed.model.snapshot_id == current.contributions_snapshot_id,
            printed.model.row_number == 1,
        )
    )
    entity = identity.create(
        db,
        {
            "kind": "person",
            "name": "Grace Giver",
            "confirmation": {
                "record_kind": "donor_name",
                "record_key": field,
                "relation": "Donor as filed",
                "evidence_source": "cf_contribution_row",
                "evidence_snapshot_id": str(current.contributions_snapshot_id),
                "evidence_locator": 1,
                "evidence_quote": field,
                "basis": "The reviewed registration and address identify this particular receipt.",
                "fingerprints": [fp],
            },
        },
        team=True,
    )
    db.commit()
    try:
        direct = api(
            "POST",
            "/tracking",
            {
                "subject_key": str(entity.id),
                "subject_kind": "identity",
                "role": "donor",
            },
        )
        assert direct.status_code == 200, direct.text
        watch = direct.json()["data"]
        exact = subscribed("donor", field)
        assert exact["id"] != watch["id"]
        assert len(activity(api, watch_id=watch["id"])) == 1
        assert len(activity(api, watch_id=exact["id"])) == 2
        third = same_name.replace("100.0000", "101.0000")
        board.set_rows(Dataset.contributions, [*CONTRIBUTIONS, same_name, third])
        publish(db, board)
        assert len(activity(api, watch_id=exact["id"], alerts_only=True)) == 1
        assert activity(api, watch_id=watch["id"], alerts_only=True) == []
        start = datetime(2026, 8, 7, tzinfo=UTC)
        assert fixtures._collect(db, monkeypatch, fixtures.RESTORE_TEXTS, now=start)[
            0
        ].ok
        former = "260806_140546_N1"
        unresolved = "260807_180000_N1"
        checked = "260807_190000_N1"
        texts = {
            **fixtures.RESTORE_TEXTS,
            unresolved: fixtures.BOARD_LAYOUT.replace("HEAD, MARTHA M", field),
            checked: fixtures.BOARD_LAYOUT.replace("HEAD, MARTHA M", field),
        }
        page = fixtures.NOTICE_PAGE.replace(former, unresolved)
        assert fixtures._collect(
            db, monkeypatch, texts, page=page, now=start + timedelta(days=1)
        )[0].ok
        assert activity(api, watch_id=watch["id"], alerts_only=True) == []
        page = fixtures.NOTICE_PAGE.replace(former, checked)
        notice = next(
            n
            for n in pipeline.parse_notice_list(page)[0]
            if n.board_notice_id == checked
        )
        proof = tracking.NoticeDonor(
            entity_id=entity.id,
            notice_key=f"{notice.registration_number}:{notice.filing_year}:{notice.notice_period}:{int(notice.special_election)}:{checked}",
            document_hash=hashlib.sha256(notice.pdf_url.encode() + b"%PDF").hexdigest(),
            document_url=notice.pdf_url,
            locator="Notice page 1 and checked registration",
            basis="Reviewed registration records identify this giver on this specific source document.",
        )
        monkeypatch.setattr(
            tracking,
            "reviewed",
            lambda: tracking.Evidence(
                vendor_aliases=[], changes=[], notice_donors=[proof]
            ),
        )
        assert fixtures._collect(
            db, monkeypatch, texts, page=page, now=start + timedelta(days=2)
        )[0].ok
        verified = activity(api, watch_id=watch["id"], alerts_only=True)
        assert len(verified) == 1 and verified[0]["match"] == "giver"
        assert verified[0]["identity_evidence"]["document_hash"] == proof.document_hash
        assert all(
            r["kind"] != "notice"
            for r in activity(api, watch_id=exact["id"], alerts_only=True)
        )
    finally:
        db.rollback()
        db.execute(delete(m.CampaignFinanceContributionNotice))
        db.execute(delete(m.CampaignFinanceNoticeListCopy))
        clear_identity(db, entity.id)


def clear_identity(db, entity_id):
    cid = select(m.IdentityConfirmation.id).where(
        m.IdentityConfirmation.entity_id == entity_id
    )
    db.execute(
        delete(m.IdentityConfirmedRecord).where(
            m.IdentityConfirmedRecord.confirmation_id.in_(cid)
        )
    )
    db.execute(
        delete(m.IdentityConfirmation).where(
            m.IdentityConfirmation.entity_id == entity_id
        )
    )
    db.execute(delete(m.IdentityEvent).where(m.IdentityEvent.entity_id == entity_id))
    db.execute(delete(m.IdentityEntity).where(m.IdentityEntity.id == entity_id))
    db.commit()


def test_confirmed_vendor_alias_preserves_filed_name_and_ignores_near_spelling(
    subscribed, db, api, board, monkeypatch
):
    from alethical.api.services import identity_confirmations as identity

    current = cf.live_release(db)
    pid = current.expenditures_snapshot_id
    printed = identity._PRINTED["payee_name"]
    name = "Seven Corners Print"
    alias = "Seven Corners Printing LLC"
    fp = db.scalar(
        select(printed.fingerprint("payee_name")).where(
            printed.model.snapshot_id == pid, printed.model.row_number == 1
        )
    )
    entity = identity.create(
        db,
        {
            "kind": "organization",
            "name": name,
            "confirmation": {
                "record_kind": "payee_name",
                "record_key": name,
                "relation": "Payee as filed",
                "evidence_source": "cf_expenditure_row",
                "evidence_snapshot_id": str(pid),
                "evidence_locator": 1,
                "evidence_quote": name,
                "fingerprints": [fp],
                "basis": "The checked filed receipt identifies this vendor.",
            },
        },
        team=True,
    )
    db.commit()
    try:
        proof = tracking.VendorAlias(
            entity_id=entity.id,
            name=alias,
            document_url="https://cfb.mn.gov/example",
            locator="Registration page 2",
            basis="The Board's record explicitly identifies the company's alternate name.",
        )
        monkeypatch.setattr(
            tracking,
            "reviewed",
            lambda: tracking.Evidence(vendor_aliases=[proof], changes=[]),
        )
        direct = api(
            "POST",
            "/tracking",
            {
                "subject_key": str(entity.id),
                "subject_kind": "identity",
                "role": "vendor",
            },
        )
        assert direct.status_code == 200, direct.text
        watch = direct.json()["data"]["id"]
        exact = subscribed("vendor", name)
        board.set_rows(
            Dataset.expenditures,
            [
                *EXPENDITURES,
                EXPENDITURES[0].replace(name, alias),
                EXPENDITURES[0].replace(name, "Seven Corner Printing LLC"),
            ],
        )
        publish(db, board)
        matches = activity(api, watch_id=watch, alerts_only=True)
        assert len(matches) == 1 and matches[0]["payee"] == alias
        assert matches[0]["payee_path"] == "/organizations/" + str(entity.id)
        assert matches[0]["alias_evidence"]["locator"] == proof.locator
        assert activity(api, watch_id=exact["id"], alerts_only=True) == []
    finally:
        clear_identity(db, entity.id)


def test_documented_refund_survives_unchanged_in_later_copy_then_withdrawal(
    subscribed, db, api, board, monkeypatch
):
    watch = subscribed("vendor", "Seven Corners Print")
    initial = activity(api, watch_id=watch["id"])[0]
    original = tracking.published
    before = cf.live_release(db)
    refund = (
        EXPENDITURES[0]
        .replace("853.1800", "-100.0000")
        .replace("Printing,2025", "Refund of printing,2025")
    )
    board.set_rows(Dataset.expenditures, [*EXPENDITURES, refund])

    def refund_proof(database, release, previous, **kwargs):
        change = tracking.Change(
            kind="refund",
            before_snapshot=before.expenditures_snapshot_id,
            before_row=1,
            after_snapshot=release.expenditures_snapshot_id,
            after_row=len(EXPENDITURES) + 1,
            document_url="https://cfb.mn.gov/refund",
            locator="Refund list page 3",
            basis="The document identifies the prior transaction and this separate refund.",
        )
        monkeypatch.setattr(
            tracking,
            "reviewed",
            lambda: tracking.Evidence(vendor_aliases=[], changes=[change]),
        )
        original(database, release, previous, **kwargs)

    monkeypatch.setattr(tracking, "published", refund_proof)
    publish(db, board)
    changes = activity(api, watch_id=watch["id"], alerts_only=True)
    assert len(changes) == 1 and changes[0]["kind"] == "refund"
    assert (
        changes[0]["previous_id"] == initial["id"]
        and changes[0]["amount"] == "-100.0000"
    )
    assert changes[0]["event_key"] != initial["event_key"]
    assert changes[0]["related_event_key"] == initial["event_key"]
    monkeypatch.setattr(tracking, "published", original)
    payer = EXPENDITURES[1].replace("1200.0000", "1300.0000")
    board.set_rows(Dataset.expenditures, [refund, payer, *EXPENDITURES])
    second = publish(db, board)
    assert len(activity(api, watch_id=watch["id"], alerts_only=True)) == 1
    board.set_rows(Dataset.expenditures, [refund, payer, *EXPENDITURES[1:]])

    def withdrawal_proof(database, release, previous, **kwargs):
        change = tracking.Change(
            kind="withdrawal",
            before_snapshot=second.expenditures_snapshot_id,
            before_row=3,
            after_snapshot=release.expenditures_snapshot_id,
            document_url="https://cfb.mn.gov/revised",
            locator="Amendment row 3",
            basis="The filer explicitly removed the earlier record.",
        )
        monkeypatch.setattr(
            tracking,
            "reviewed",
            lambda: tracking.Evidence(vendor_aliases=[], changes=[change]),
        )
        original(database, release, previous, **kwargs)

    monkeypatch.setattr(tracking, "published", withdrawal_proof)
    publish(db, board)
    changes = activity(api, watch_id=watch["id"], alerts_only=True)
    assert (
        changes[0]["kind"] == "withdrawal"
        and changes[0]["previous_id"] == initial["id"]
    )
    assert [c["kind"] for c in changes] == ["withdrawal", "refund"]


def test_restore_known_release_and_repeat_its_replacement_keep_one_alert(
    subscribed, db, api, board
):
    vendor = subscribed("vendor", "Seven Corners Print")
    before = cf.live_release(db)
    payment = EXPENDITURES[0].replace("853.1800", "200.0000")
    board.set_rows(Dataset.expenditures, [*EXPENDITURES, payment])
    after = publish(db, board)
    assert len(activity(api, watch_id=vendor["id"], alerts_only=True)) == 1
    cf.rollback_release(db, before.id)
    assert len(activity(api, watch_id=vendor["id"], alerts_only=True)) == 1
    cf.rollback_release(db, after.id)
    assert len(activity(api, watch_id=vendor["id"], alerts_only=True)) == 1
    assert len(activity(api, watch_id=vendor["id"])) == 2


def test_private_tracking_tables_deny_direct_browser_roles(db):
    from sqlalchemy import text

    tables = db.execute(
        text("""
        SELECT c.relname, c.relrowsecurity,
          EXISTS (SELECT FROM aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) a
                  WHERE a.grantee = 0) AS public_grant,
          EXISTS (SELECT FROM pg_roles r WHERE r.rolname IN ('anon', 'authenticated')
                  AND has_table_privilege(r.oid, c.oid, 'SELECT,INSERT,UPDATE,DELETE')) AS browser_grant
        FROM pg_class c WHERE c.oid IN ('finance_tracking_watch'::regclass,
                                        'finance_tracking_activity'::regclass)
    """)
    ).all()
    assert len(tables) == 2 and all(
        row.relrowsecurity and not row.public_grant and not row.browser_grant
        for row in tables
    )


def test_demuth_shortened_bulk_purpose_uses_original_filing_for_mentions(
    subscribed, board, db, api
):
    from decimal import Decimal
    from pathlib import Path

    direct_name = "Strategic Media Services Inc"
    # The Board export for account 19287, checked against pre-general filing pages 225 and 226.
    source = (
        Path(__file__).parent
        / "fixtures"
        / "demuth_2026_strategic_media_expenditures.csv"
    )
    rows = source.read_text().splitlines()[1:]
    direct = [line for line in rows if direct_name in line]
    mention = next(line for line in rows if "501760.0000" in line)
    board.set_rows(Dataset.expenditures, [*EXPENDITURES, *direct])
    publish(db, board)
    watch = subscribed("vendor", direct_name)
    # A different transaction with the same shortened phrase has no such proof.
    board.set_rows(
        Dataset.expenditures,
        [*EXPENDITURES, *rows, mention.replace("501760", "321000")],
    )
    publish(db, board)
    records = activity(api, watch_id=watch["id"])
    assert len(records) == 15 and all(r["match"] == "direct" for r in records)
    assert sum(Decimal(r["amount"]) for r in records) == 2190700
    september_8 = [r for r in records if r["transaction_date"] == "2026-09-08"]
    assert len(september_8) == 1 and Decimal(september_8[0]["amount"]) == 527000
    assert september_8[0]["purpose"] == "Advertising - general: TV & Digital Ads"
    assert (
        api("PATCH", "/tracking/" + watch["id"], {"mentions": True}).status_code == 200
    )
    matches = [
        r for r in activity(api, watch_id=watch["id"]) if r["match"] == "mention"
    ]
    assert len(matches) == 4 and all(
        r["payee"] == "Republican Party of Minn" for r in matches
    )
    sep29 = [r for r in matches if r["transaction_date"] == "2026-09-29"]
    assert len(sep29) == 1 and Decimal(sep29[0]["amount"]) == 501760
    assert sep29[0]["mention_term"] == "Strategic Media"
    assert sep29[0]["mention_evidence"]["document_url"].endswith("#page=225")


def test_following_groups_one_approved_purchase_across_payer_candidate_and_vendor(
    subscribed, db, api
):
    from datetime import UTC
    from uuid import uuid4
    from alethical.tests import test_party_approved_spending as party
    from alethical.db.approved_spending import (
        ApprovedRow,
        ApprovedCatalogue,
        ApprovedReport,
    )

    try:
        batch = uuid4()
        party.record_catalogue(
            db,
            payer="20003",
            year=2026,
            batch=batch,
            checked_at=datetime.now(UTC),
            editions=[party.ORIGINAL],
        )
        party.publish(db, party.ORIGINAL, party.parse(), batch)
        db.commit()
        for role, kind, key in [
            ("committee", "registration", "20003"),
            ("committee", "registration", "19069"),
            ("vendor", "spelling", "Four Lions Media"),
        ]:
            assert (
                api(
                    "POST",
                    "/tracking",
                    {"role": role, "subject_kind": kind, "subject_key": key},
                ).status_code
                == 200
            )

        def feed():
            return api("GET", "/tracking/feed").json()["data"]

        stored = feed()
        assert stored["sources"]["party_approved_spending"]["checked_at"]
        assert stored["new"]["total"] == 0 and stored["watches"]["total"] == 3
        duplicates = [
            r for r in stored["history"]["items"] if r["payee"] == "Four Lions Media"
        ]
        assert len(duplicates) == 2 and all(len(r["reasons"]) == 3 for r in duplicates)
        # The amendment adds a third separately reported payment for the same vendor.
        updated = party.parse(
            [
                party.COVER,
                party.HEAD
                + "\n10/12/2026    Direct mail         20.00       0.00       20.00",
                party.TAIL.replace("30.00", "50.00").replace("34.00", "54.00"),
            ]
        )
        amended_batch = uuid4()
        party.record_catalogue(
            db,
            payer="20003",
            year=2026,
            batch=amended_batch,
            checked_at=datetime.now(UTC),
            editions=[party.AMENDED],
        )
        party.publish(db, party.AMENDED, updated, amended_batch)
        db.commit()
        activity = feed()["new"]
        assert activity["total"] == 1 and {
            r["match"] for r in activity["items"][0]["reasons"]
        } == {"paying_party", "beneficiary", "vendor"}
        assert (
            api("GET", "/tracking/feed", who="B").json()["data"]["new"]["items"] == []
        )
    finally:
        db.rollback()
        db.execute(delete(ApprovedRow))
        db.execute(delete(ApprovedReport))
        db.execute(delete(ApprovedCatalogue))
        db.commit()


def test_treasurer_activity_uses_confirmed_identity_and_source_supported_days(
    subscribed, board, db, api
):
    key = "thomas-datwyler-rescue-wardlow"
    subscribed("treasurer", key, subject_kind="officer")
    for unconfirmed in ["thomas-datwyler-bold-north", "people-letter-30686-20240514"]:
        r = api(
            "POST",
            "/tracking",
            {
                "role": "treasurer",
                "subject_kind": "officer",
                "subject_key": unconfirmed,
            },
        )
        assert r.status_code == 404

    def row(reg, name, when):
        return (
            EXPENDITURES[0]
            .replace("20010,HRCC,PTU,CAU", f"{reg},{name},PCC,")
            .replace("2025-07-02", when)
            .replace(",2025,", ",2022,")
        )

    board.set_rows(
        Dataset.expenditures,
        [
            *EXPENDITURES,
            row("18133", "Wardlow", "2022-05-04"),  # Inside the Board's stated period.
            row("18133", "Wardlow", "2022-07-04"),  # Exact last day in July is unknown.
            row(
                "41301", "Rescue", "2022-06-04"
            ),  # Registered in June; exact start unknown.
            row("41380", "Bold North", "2022-05-04"),  # Same spelling; another record.
        ],
    )
    publish(db, board)
    events = activity(api, alerts_only="true")
    assert [(r["payer"], r["transaction_date"]) for r in events] == [
        ("Wardlow", "2022-05-04")
    ]
    assert (
        "1628_Conciliation_Agreement.pdf" in events[0]["officer_evidence"]["source_url"]
    )
    assert events[0]["matched_role"] == "treasurer"


def test_party_batch_rollback_restores_prior_follow_state_and_clean_replay(
    subscribed, db, api
):
    from dataclasses import replace
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm import Session
    from alethical.db.session import get_engine
    from datetime import UTC
    from uuid import uuid4
    from alethical.db.approved_spending import (
        ApprovedCatalogue,
        ApprovedReport,
        ApprovedRow,
    )
    from alethical.tests import test_party_approved_spending as party
    from scripts import index_party_approved_spending as cli

    original, changed, separate = uuid4(), uuid4(), uuid4()
    initial = party.parse()
    revised = party.parse(
        [party.COVER, party.HEAD.replace("Direct mail", "Revised purpose"), party.TAIL]
    )

    def index(batch, edition, parsed):
        party.record_catalogue(
            db,
            payer=edition.payer,
            year=2026,
            batch=batch,
            checked_at=datetime.now(UTC),
            editions=[edition],
        )
        report_id, created = party.publish(db, edition, parsed, batch)
        db.commit()
        return report_id, created

    def rows(who):
        return api("GET", "/tracking/activity", who=who).json()["data"]["items"]

    try:
        index(original, party.ORIGINAL, initial)
        for who in ["A", "B"]:
            assert (
                api(
                    "POST",
                    "/tracking",
                    {
                        "role": "vendor",
                        "subject_kind": "spelling",
                        "subject_key": "Four Lions Media",
                    },
                    who=who,
                ).status_code
                == 200
            )
        # Another active payer using the same vendor and amounts must survive intact.
        index(
            separate,
            replace(party.ORIGINAL, payer="20006"),
            replace(initial, payer="20006", payer_name="Separate payer"),
        )
        before = {who: rows(who) for who in ["A", "B"]}
        assert all(len(existing) == 4 for existing in before.values())
        index(changed, party.AMENDED, revised)
        for who in before:
            assert {r["kind"] for r in rows(who) if r["alert"]} == {
                "new",
                "no_longer_reported",
            }
        plan = cli.rollback_batch(db, changed, apply=False)
        assert (
            plan["report_editions"] == 1
            and plan["payment_rows"] == 3
            and plan["catalogue_reads"] == 1
        )
        assert plan["following_entries"] == 4 and plan["following_alerts"] == 4
        assert all(len(rows(who)) == 6 for who in before)
        applied = cli.rollback_batch(db, changed, apply=True)
        # A second connection cannot insert even an identical edition in the
        # gap between source rollback and restoring private history.
        with Session(get_engine()) as concurrent:
            concurrent.execute(text("SET LOCAL lock_timeout = '100ms'"))
            with pytest.raises(OperationalError) as blocked:
                party.publish(concurrent, party.ORIGINAL, initial, uuid4())
            assert blocked.value.orig.sqlstate == "55P03"
            concurrent.rollback()
            db.commit()
            assert (
                party.publish(concurrent, party.ORIGINAL, initial, uuid4())[1] is False
            )
            concurrent.commit()
        assert applied == plan
        assert all(rows(who) == past for who, past in before.items())
        assert not cli.rollback_batch(db, changed, apply=True)["following_entries"]
        db.commit()
        assert index(changed, party.AMENDED, revised)[1]
        assert not index(changed, party.AMENDED, revised)[1]
        for who in before:
            history = rows(who)
            assert len(history) == 6 and sum(x["alert"] for x in history) == 2
            assert all("tracking_batch" not in x for x in history)
    finally:
        db.rollback()
        db.execute(delete(ApprovedRow))
        db.execute(delete(ApprovedReport))
        db.execute(delete(ApprovedCatalogue))
        db.commit()


def test_rollback_catalogue_only_and_superseded_batch_keeps_other_editions(
    subscribed, db, api
):
    from dataclasses import replace
    from datetime import UTC
    from uuid import uuid4
    from alethical.db.approved_spending import (
        ApprovedCatalogue,
        ApprovedReport,
        ApprovedRow,
    )
    from alethical.tests import test_party_approved_spending as party
    from scripts.index_party_approved_spending import rollback_batch

    original, amended = party.ORIGINAL, party.AMENDED
    baseline, preread, changed, newer = (uuid4() for _ in range(4))

    def check(batch, edition):
        party.record_catalogue(
            db,
            payer=edition.payer,
            year=edition.year,
            batch=batch,
            checked_at=datetime.now(UTC),
            editions=[edition],
        )

    def items():
        return activity(api)

    try:
        check(baseline, original)
        party.publish(db, original, party.parse(), baseline)
        # A different batch retains an edition before the register designates it current.
        rev = party.parse(
            [
                party.COVER,
                party.HEAD.replace("Direct mail", "Updated purpose"),
                party.TAIL,
            ]
        )
        party.publish(db, amended, rev, preread)
        db.commit()
        subscribed("vendor", "Four Lions Media")
        initial = items()
        check(changed, amended)
        db.commit()
        assert {r["kind"] for r in items() if r["alert"]} == {
            "new",
            "no_longer_reported",
        }
        plan = rollback_batch(db, changed)
        assert (
            plan["report_editions"] == 0
            and plan["catalogue_reads"] == 1
            and plan["following_alerts"] == 2
        )
        rollback_batch(db, changed, apply=True)
        db.commit()
        assert items() == initial
        assert db.scalar(
            select(ApprovedReport.id).where(ApprovedReport.batch_id == preread)
        )
        # The selected edition is restored by replaying that same catalogue alone.
        check(changed, amended)
        db.commit()
        second = replace(amended, amendment=2)
        check(newer, second)
        final = party.parse(
            [
                party.COVER,
                party.HEAD.replace("Direct mail", "Updated purpose")
                + "\n10/12/2026    Later purpose         20.00       0.00       20.00",
                party.TAIL.replace("30.00", "50.00").replace("34.00", "54.00"),
            ]
        )
        party.publish(db, second, final, newer)
        db.commit()
        before = items()
        independent = next(r for r in before if r["purpose"] == "Later purpose")
        assert independent["alert"]
        # Removing an intermediate source never retracts a later independently published alert.
        rollback_batch(db, preread, apply=True)
        db.commit()
        after = items()
        assert next(r for r in after if r["purpose"] == "Later purpose") == independent
        surviving = next(
            r for r in after if r["purpose"] == "Updated purpose" and r["active"]
        )
        assert not surviving["alert"] and surviving["amendment"] == 2
        assert all("tracking_catalogue_batch" not in r for r in after)
    finally:
        db.rollback()
        db.execute(delete(ApprovedRow))
        db.execute(delete(ApprovedReport))
        db.execute(delete(ApprovedCatalogue))
        db.commit()
