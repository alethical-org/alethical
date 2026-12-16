"""Code-owned roll-call findings shared by the legislative collectors and health report."""

import hashlib
import re

PENDING_ROLL_CALL_REVIEW = "pending_roll_call_review"
# Leave room under the scheduler's 128-KiB input cap for both kinds of
# review item and for unrelated findings in a mixed result.
_REPORTED_LIMIT = 200
_BILL_KEY = re.compile(r"\d{1,3}-\d{4}(?:s\d+)?-[HS]F\d{1,6}", re.IGNORECASE)
_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def failure_check(bill_key: str, step: str, reason: str) -> str:
    """Name the bill and code-owned reason without forwarding names or source text."""
    reason = re.sub(r"[^A-Za-z0-9_ ./-]+", " ", reason.split(":", 1)[0]).strip()
    return f"{bill_key} {step}: {reason or 'failed'}"[:80].rstrip()


def review_item(item: dict) -> dict:
    number = item.get("action_number")
    step = f"roll call {number}" if type(number) is int else "roll call"
    chamber = item.get("acting_chamber")
    if chamber in ("house", "senate"):
        step = f"{chamber.title()} {step}"
    return {
        "bill_key": item["bill_key"],
        "action_number": number,
        "bill_action_id": item.get("bill_action_id"),
        "vote_event_id": item.get("vote_event_id"),
        "check": failure_check(
            item["bill_key"], step, item.get("reason") or "rejected"
        ),
    }


def roll_call_identity(item: dict) -> str | None:
    """Prefer the action ID: 2 chambers can each use the same action number."""
    for field in ("bill_action_id", "vote_event_id"):
        value = item.get(field)
        if isinstance(value, str) and _UUID.fullmatch(value):
            return f"{field}:{value}"
    bill = item.get("bill_key")
    number = item.get("action_number")
    if isinstance(bill, str) and _BILL_KEY.fullmatch(bill) and type(number) is int:
        return f"{bill.upper()}:{number}"
    return None


def review_finding(items, stage: str) -> dict:
    calls, bills = {}, {}
    for item in items:
        if identity := roll_call_identity(item):
            calls.setdefault(identity, item)
        else:
            bills.setdefault(item["bill_key"], item)
    # Older saved progress has only a bill and one reason. Keep that report
    # without turning the number of bills into a count of roll calls.
    checks = [item["check"] for item in [*calls.values(), *bills.values()]]
    keys = sorted(calls) + [f"bill:{key}" for key in sorted(bills)]
    rejected = len(calls) if calls else len(bills)
    extra = []
    for found in (calls, bills):
        if len(found) > _REPORTED_LIMIT:
            for key in sorted(found)[_REPORTED_LIMIT:]:
                extra.append(key)
                del found[key]
    result = {
        "corrections": {"rejected": rejected},
        "stages": [
            {"stage": stage, "status": "review_required", "failed_checks": checks[:12]}
        ],
        "rejected_roll_calls": list(calls.values()),
        "bills_with_unidentified_roll_calls": list(bills.values()),
        "finding_key": hashlib.sha256("|".join(keys).encode()).hexdigest()[:16],
    }
    if extra:
        result["roll_call_review_overflow"] = hashlib.sha256(
            "|".join(extra).encode()
        ).hexdigest()[:16]
    return result
