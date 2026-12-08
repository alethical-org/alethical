"""Match filed committee registrations and checked officer terms, never officer names."""

from sqlalchemy import and_, false, or_

from alethical.api.services import finance_role_records as roles


def terms(key):
    if not roles.confirmed_person(key):
        return []
    return [
        a
        for a in roles.catalog()["appointments"]
        if a["person_id"] == key
        and a["jurisdiction"] == "Minnesota"
        and a["role"] in {"Treasurer", "Deputy treasurer"}
        and a["registration"]
    ]


def supported(appointment, reg, when):
    start, end = appointment.get("activity_start"), appointment.get("activity_end")
    return bool(
        when
        and start
        and end
        and appointment["registration"] == reg
        and start <= when.isoformat() <= end
    )


def officer_proof(key, reg, when):
    for a in terms(key):
        if supported(a, reg, when):
            return {
                **roles.citation(a["source"]),
                "role": a["role"],
                "period": a["period"],
            }
    return None


def predicate(watch, kind, model, registered_types):
    gift = kind == "donor_name"
    account = (
        model.recipient_reg_num
        if gift
        else model.spender_reg_num
        if kind == "independent_payee_name"
        else model.committee_reg_num
    )
    if watch.role == "committee":
        return (account == watch.subject_key) | (
            and_(
                model.contrib_reg_num == watch.subject_key,
                model.contrib_type.in_(registered_types),
            )
            if gift
            else false()
        )
    when = model.receipt_date if gift else model.transaction_date
    from datetime import date

    return or_(
        false(),
        *[
            and_(
                account == a["registration"],
                when.between(
                    date.fromisoformat(a["activity_start"]),
                    date.fromisoformat(a["activity_end"]),
                ),
            )
            for a in terms(watch.subject_key)
            if a.get("activity_start") and a.get("activity_end")
        ],
    )
