"""One row per member of the dated official roster, including unmatched accounts."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
from statistics import median

from fastapi import HTTPException
from sqlalchemy import select, func
from alethical.api.services import committee_finance
from alethical.api.services.finance_workspace_evidence import digest
from alethical.db import models as m
from alethical.pipeline.roster_pdf import normalize_name_tokens

FUNDS = {
    "20006": ("house", "DFL"),
    "20010": ("house", "R"),
    "20011": ("senate", "DFL"),
    "20013": ("senate", "R"),
}
ROOT = Path(__file__).resolve().parents[2] / "data/roles"
ROSTER_SOURCE = "https://www.house.mn.gov/hinfo/leginfo/memroster.pdf"
APPOINTMENTS = "https://www.mnsenaterepublicans.com/senator-jasinski-named-deputy-republican-leader-senators-heintzeman-mathews-added-to-senate-republican-leadership-team/"
ROSTER_HASH = "019eed38701eebd63072c52e5b1243e47797e7404385ded9d638ec96d254645e"
POST_HASH = "15cecb1100e5b36a90de96e94a30a3a9c57c5ca975bc5d4defa886a4e770fb1b"
POSTS = {
    "John Jasinski": "Deputy Republican leader · appointed Nov 13, 2026; previously elected assistant leader",
    "Keri Heintzeman": "Assistant leader · appointed",
    "Andrew Mathews": "Assistant leader · appointed",
    "Julia Coleman": "Assistant leader · elected the prior week",
    "Karin Housley": "Assistant leader · elected the prior week",
    "Jeremy Munson": "Assistant leader · elected the prior week",
    "Jordan Rasmusson": "Caucus leader · selection method not supplied",
}


@lru_cache(maxsize=1)
def roster():
    return json.loads((ROOT / "roster-2026-06-21.json").read_text())


def source(name, url, locator, version):
    return {
        "source": name,
        "source_url": url,
        "locator": locator,
        "source_version": version,
    }


def accounts(db, chamber):
    person, period, session, district = (
        m.Legislator,
        m.LegislatorServicePeriod,
        m.LegislativeSession,
        m.District,
    )
    links = m.LegislatorCampaignCommittee
    stmt = (
        select(
            person.id,
            person.full_name,
            district.code,
            links.registration_number,
            links.first_year_as_reviewed,
            links.last_year_as_reviewed,
        )
        .join(period, period.legislator_id == person.id)
        .join(session, period.session_id == session.id)
        .join(district, period.district_id == district.id)
        .join(m.Chamber, period.chamber_id == m.Chamber.id)
        .outerjoin(
            links,
            (links.legislator_id == person.id)
            & (links.decision == m.CommitteeLinkReviewDecision.confirmed),
        )
        .where(
            session.year_start == 2025,
            session.year_end == 2026,
            m.Chamber.chamber_type == m.ChamberType(chamber),
        )
    )
    found = defaultdict(lambda: defaultdict(set))
    for uid, name, code, reg, start, end in db.execute(stmt):
        terms = normalize_name_tokens(name)
        key = (code.lstrip("0").upper(), tuple(terms))
        found[key][str(uid)]
        if reg and (not start or start <= "2026") and (not end or end >= "2026"):
            found[key][str(uid)].add(reg)
    return found


def money_records(db, release, fund, cutoff):
    p, r = m.CampaignFinanceExpenditureRow, m.CampaignFinanceContributionRow
    pairs = defaultdict(lambda: [[], []])
    if not release:
        return pairs
    for direction, model, snap, number, reg, day, kind, conditions in (
        (
            0,
            p,
            release.expenditures,
            p.row_number,
            p.committee_reg_num,
            p.transaction_date,
            p.in_kind,
            [p.affected_committee_reg_num == fund, p.type == "Contribution"],
        ),
        (
            1,
            r,
            release.contributions,
            r.row_number,
            r.contrib_reg_num,
            r.receipt_date,
            r.in_kind,
            [r.recipient_reg_num == fund, r.contrib_reg_num.is_not(None)],
        ),
    ):
        statement = (
            select(number, reg, day, model.amount, kind)
            .where(
                model.snapshot_id == snap.snapshot_id,
                model.year == cutoff.year,
                day <= cutoff,
                *conditions,
            )
            .order_by(number)
        )
        for num, account, dt, amount, in_kind in db.execute(statement):
            pairs[(account, dt, amount, (in_kind or "").strip().casefold())][
                direction
            ].append(num)
    return pairs


def covered_accounts(db, release, cutoff, registrations, dataset):
    """A checked, regular filing through the cutoff is needed to establish zero."""
    if not release or not registrations:
        return {}
    paired = release.paired_filings(dataset)
    if not paired:
        return {}
    report = m.CampaignFinanceFilingReport
    excluded = committee_finance.withheld_filer_years(db, release)
    result = db.execute(
        select(report.registration_number, func.max(report.cut_off_date))
        .where(
            report.snapshot_id == paired,
            report.filing_year == cutoff.year,
            report.registration_number.in_(registrations),
            report.special_election.is_(False),
            report.cut_off_date >= cutoff,
        )
        .group_by(report.registration_number)
    )
    return {
        account: day
        for account, day in result
        if (account, cutoff.year) not in excluded
    }


def compare(db, s, version, ids, offset, limit):
    from alethical.api.services.finance_role_records import finding

    if s.committee not in FUNDS:
        raise HTTPException(422, "Choose a House or Senate caucus fund")
    cutoff = s.cutoff or date(2026, 10, 19)
    if cutoff.year != 2026:
        raise HTTPException(422, "The held membership roster covers 2026")
    chamber, party = FUNDS[s.committee]
    release = committee_finance.current_release(db)
    found = accounts(db, chamber)
    registrations = {
        reg for people in found.values() for regs in people.values() for reg in regs
    }
    payer_coverage = covered_accounts(
        db, release, cutoff, registrations, m.CampaignFinanceDataset.expenditures
    )
    recipient_coverage = covered_accounts(
        db, release, cutoff, {s.committee}, m.CampaignFinanceDataset.contributions
    )
    grouped = defaultdict(list)
    for key, pair in money_records(db, release, s.committee, cutoff).items():
        grouped[key[0]].append((key, pair))
    candidates = []
    for member in roster():
        if member["chamber"] != chamber or member["party"] != party:
            continue
        member_name = member["first_name"] + " " + member["last_name"]
        keyed = found.get(
            (
                member["district_code"].lstrip("0").upper(),
                tuple(normalize_name_tokens(member_name)),
            ),
            {},
        )
        reg = sorted(next(iter(keyed.values()))) if len(keyed) == 1 else []
        refs = [
            source(
                "Minnesota Legislature",
                ROSTER_SOURCE,
                "Member roster, district "
                + member["district_code"]
                + " · June 21, 2026",
                ROSTER_HASH,
            )
        ]
        postings = chamber == "senate" and party == "R"
        post = POSTS.get(member_name) if postings else None
        if postings:
            refs.append(
                source(
                    "Minnesota Senate Republican Caucus",
                    APPOINTMENTS,
                    "Leadership announcement, Nov 13, 2026",
                    POST_HASH,
                )
            )
        total = Decimal(0)
        unresolved = 0
        observed = 0
        records = []
        for account in reg:
            for (_, dt, amount, kind), (payer, recipient) in grouped[account]:
                observed += len(payer) + len(recipient)
                aligned = len(payer) == len(recipient) == 1 and amount is not None
                if aligned:
                    total += amount
                else:
                    unresolved += 1
                for nums, file, label in (
                    (payer, release.expenditures, "Payer"),
                    (recipient, release.contributions, "Recipient"),
                ):
                    for num in nums:
                        loc = f"{label} download, record {num}"
                        refs.append(
                            source(
                                "Minnesota Campaign Finance Board",
                                file.source_url,
                                loc,
                                str(file.snapshot_id),
                            )
                        )
                        records.append(
                            f"{dt.isoformat()} · {label} #{num} · "
                            + (
                                format(amount, "f")
                                if amount is not None
                                else "Amount not reported"
                            )
                        )
        measured = bool(reg and release)
        through_cutoff = bool(
            measured
            and s.committee in recipient_coverage
            and all(a in payer_coverage for a in reg)
        )
        amount = format(total, "f") if through_cutoff and not unresolved else None
        entry = finding(
            f"caucus:{s.committee}:{member['district_code']}:{member_name}",
            "caucus_member",
            member_name,
            {
                "district": member["district_code"],
                "party": party,
                "chamber": chamber.title(),
                "recipient_registration": s.committee,
                "candidate_registrations": ", ".join(reg) or None,
                "legislator_id": next(iter(keyed)) if len(keyed) == 1 else None,
                "reconciled_amount": amount,
                "payer_reports_through": min(
                    (payer_coverage[a] for a in reg if a in payer_coverage),
                    default=None,
                ).isoformat()
                if reg and all(a in payer_coverage for a in reg)
                else None,
                "recipient_report_through": recipient_coverage[s.committee].isoformat()
                if s.committee in recipient_coverage
                else None,
                "transfer_status": "Account or file unavailable"
                if not measured
                else (
                    "One-sided or ambiguous filings"
                    if unresolved
                    else (
                        "Filing coverage through cutoff unavailable"
                        if not through_cutoff
                        else "No transfers observed in held rows"
                        if not observed
                        else "Both files agree"
                    )
                ),
                "underlying_rows": "\n".join(records) or None,
                "roster_date": "2026-06-21",
                "financial_cutoff": cutoff.isoformat(),
                "leadership_post": post
                or (
                    "No post named in this announcement"
                    if postings
                    else "Leadership record unavailable"
                ),
                "leadership_source_date": "2026-11-13" if postings else None,
            },
            refs,
        )
        candidates.append(entry)
    all_count = len(candidates)
    known = [
        Decimal(f["fields"]["reconciled_amount"])
        for f in candidates
        if f["fields"]["reconciled_amount"] is not None
    ]
    stats = {
        "members": all_count,
        "covered_members": len(known),
        "median": str(median(known)) if known else None,
        "minimum": str(min(known)) if known else None,
        "maximum": str(max(known)) if known else None,
        "roster_date": "2026-06-21",
        "financial_cutoff": cutoff.isoformat(),
    }
    stamp = digest(
        [ROSTER_HASH, POST_HASH, str(release.id) if release else None, candidates]
    )
    if version is not None and version != stamp:
        raise HTTPException(409, "The roster or finance source changed")
    if ids is not None:
        selected = set(ids)
        candidates = [f for f in candidates if f["id"] in selected]
        if selected != {f["id"] for f in candidates}:
            raise HTTPException(422, "The member is outside this comparison")
    return {
        "scope": s.model_dump(mode="json"),
        "source_version": stamp,
        "total": len(candidates),
        "stats": stats,
        "findings": candidates[offset : None if limit is None else offset + limit],
        "gaps": [
            "Membership follows the party designation on the June roster. Later leadership announcements can cover a different group.",
            "Totals use matched payer and recipient rows dated through the cutoff. Comparisons require filing coverage on both sides. Missing amounts and one-sided records are excluded.",
        ],
    }
