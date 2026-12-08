"""Freeze only canonical evidence returned by the investigation record readers."""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
from collections import defaultdict

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder


MAX_SNAPSHOT_FINDINGS = 1000


def bounded_findings(rows):
    if len(rows) > MAX_SNAPSHOT_FINDINGS:
        raise HTTPException(
            413,
            "Prepare the complete filtered result before adding more than 1,000 findings",
        )
    return rows


def digest(value):
    return sha256(
        json.dumps(
            jsonable_encoder(value),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()


def canonical(db, scope, version, ids):
    from alethical.api.services.finance_investigations import resolve_findings

    return resolve_findings(db, scope, version, ids=ids)


def empty():
    return {"contexts": [], "findings": [], "groups": [], "gaps": []}


def add_context(draft, context):
    values = context.model_dump(mode="json")
    key = digest(values)
    if not any(c["id"] == key for c in draft["contexts"]):
        draft["contexts"].append({**values, "id": key})
    return key


def safe_finding(finding):
    item = deepcopy(finding)
    item["id"] = str(item["id"])
    item["evidence_key"] = str(item.get("evidence_key") or item["id"])
    for key, default in (
        ("fields", {}),
        ("citations", []),
        ("qualifications", []),
        ("export_rows", {}),
    ):
        item[key] = item.get(key) or default
    return item


def count_findings(draft):
    return len(draft["findings"]) + draft.get("bulk_summary", {}).get("count", 0)


def _merge_evidence(kept, incoming):
    """One finding can carry distinct evidence from each path that established it."""
    for key in ("citations", "qualifications"):
        for value in incoming[key]:
            if value not in kept[key]:
                kept[key].append(value)
    for key, value in incoming["fields"].items():
        if kept["fields"].get(key) is None:
            kept["fields"][key] = value
    for kind, new_rows in incoming["export_rows"].items():
        stored = kept["export_rows"].setdefault(kind, [])
        if kind != "payment":
            for row in new_rows:
                if row not in stored:
                    stored.append(row)
            continue

        # Older single-payment exports omit their implicit parent evidence key.
        def row_id(row, index, count):
            return row.get("evidence_key") or (
                kept["evidence_key"] if count == 1 else (kept["evidence_key"], index)
            )

        by_key = {row_id(row, i, len(stored)): row for i, row in enumerate(stored)}
        for i, row in enumerate(new_rows):
            key = row_id(row, i, len(new_rows))
            same = by_key.get(key)
            if same is None:
                stored.append(row)
                by_key[key] = row
                continue
            for field, value in row.items():
                if same.get(field) is None:
                    same[field] = value
                elif (
                    field == "match_basis"
                    and value
                    and value not in same[field].split(" | ")
                ):
                    same[field] += " | " + value


def add_groups(db, draft, groups, contexts, owner=None):
    from alethical.api.services import finance_large_evidence as bulk

    before = count_findings(draft)
    requested = 0
    for context in contexts:
        add_context(draft, context)
    known = {f["evidence_key"]: f for f in draft["findings"]}
    for group in groups:
        cid = add_context(draft, group.context)
        if group.evidence_set_id:
            requested += bulk.attach(db, owner, draft, group, cid)
            continue
        ids = list(dict.fromkeys(group.ids)) if group.ids is not None else None
        result = canonical(db, group.context.scope, group.source_version, ids)
        if result["source_version"] != group.source_version:
            raise HTTPException(409, "The source changed. Review the results again.")
        findings = [safe_finding(f) for f in bounded_findings(result["findings"])]
        if ids is not None and {f["id"] for f in findings} != set(ids):
            raise HTTPException(409, "The selection no longer matches this scope.")
        info = {"context_id": cid, "source_version": group.source_version}
        if info not in draft["groups"]:
            draft["groups"].append(info)
        for gap in result.get("gaps", []):
            if gap not in draft["gaps"]:
                draft["gaps"].append(gap)
        requested += len(findings)
        for finding in findings:
            key = finding["evidence_key"]
            if key in known:
                existing = known[key]
                _merge_evidence(existing, finding)
                if existing.get("source_id") != finding["id"]:
                    existing.setdefault("source_ids", {})[cid] = finding["id"]
                if cid not in known[key]["context_ids"]:
                    known[key]["context_ids"].append(cid)
            else:
                finding["source_id"] = finding["id"]
                finding["id"] = key
                finding["context_ids"] = [cid]
                draft["findings"].append(finding)
                known[key] = finding
    if groups and draft.get("evidence_sets"):
        bulk.prepare_summary(db, owner, draft)
    added = count_findings(draft) - before
    return {"added": added, "already_present": requested - added, "removed": 0}


def totals(draft):
    rows = {}
    kinds = set()
    for finding in draft["findings"]:
        for kind, entries in finding.get("export_rows", {}).items():
            if entries and kind in {"payment", "chart", "filing_changes"}:
                kinds.add(kind)
            if kind == "payment":
                for i, row in enumerate(entries):
                    key = row.get("evidence_key") or (finding["evidence_key"], i)
                    rows[key] = row.get("amount")
    totals = []
    known = [Decimal(str(v)) for v in rows.values() if v is not None]
    bulk = draft.get("bulk_summary", {})
    kinds.update(bulk.get("kinds", []))
    if known or bulk.get("known_count"):
        amount = sum(known) + Decimal(bulk.get("amount", "0"))
        totals = [
            {
                "type": "payment",
                "amount": format(amount, "f"),
                "currency": "USD",
                "count": len(known) + bulk.get("known_count", 0),
                "missing_count": len(rows) - len(known) + bulk.get("missing_count", 0),
            }
        ]
    return totals, sorted(kinds)


def updated(db, draft):
    """Compare this frozen selection. A new download alone does not establish an amendment."""
    result = deepcopy(draft)
    new_data = {}
    changes = []
    gaps = list(draft["gaps"])
    if draft.get("evidence_sets"):
        gaps.append(
            "Complete filtered results are kept as saved. Rerun the search to check the current records"
        )
    contexts = {c["id"]: c["scope"] for c in draft["contexts"]}
    saved_ids = defaultdict(set)
    for finding in draft["findings"]:
        for cid in finding["context_ids"]:
            if source_id := finding.get("source_ids", {}).get(
                cid, finding.get("source_id")
            ):
                saved_ids[cid].add(source_id)
    for group in draft["groups"]:
        cid = group["context_id"]
        if cid in new_data:
            continue
        scope = contexts[cid]
        if scope.get("kind") == "research":
            from alethical.api.services import investigation_research

            # Check the exact saved selections, including a candidate inside a race.
            # A row absent in the current source is reported below as unavailable.
            latest = investigation_research.read(
                db, scope, ids=saved_ids[cid], freeze=True, checking_saved=True
            )
        elif scope.get("kind") in {"race_payments", "printed_payments", "advertising"}:
            latest = canonical(db, scope, None, saved_ids[cid])
        else:
            latest = canonical(db, scope, None, None)
        new_data[cid] = latest
        for gap in latest.get("gaps", []):
            if gap not in gaps:
                gaps.append(gap)
    # Index each current record once even when thousands of selected findings
    # share a scope. No file-wide scan per selected finding.
    by_context = {}
    for cid, data in new_data.items():
        current = {}
        successors = defaultdict(list)
        for raw in data["findings"]:
            finding = safe_finding(raw)
            current[finding["evidence_key"]] = finding
            previous = finding.get("supersedes_evidence_key")
            if previous:
                successors[previous].append(finding)
        by_context[cid] = current, successors
    for old, target in zip(draft["findings"], result["findings"], strict=True):
        previous_key = old["evidence_key"]
        matched = {}
        present = False
        for cid in old["context_ids"]:
            if cid not in by_context:
                continue
            current, successors = by_context[cid]
            present = present or previous_key in current
            for candidate in successors.get(previous_key, []):
                matched[candidate["evidence_key"]] = candidate
        matches = list(matched.values())
        if len(matches) == 1:
            after = deepcopy(matches[0])
            after["source_id"] = after["id"]
            after["id"] = after["evidence_key"]
            after["context_ids"] = old["context_ids"]
            old_total, _ = totals({"findings": [old]})
            new_total, _ = totals({"findings": [after]})
            difference = (
                format(
                    Decimal(new_total[0]["amount"]) - Decimal(old_total[0]["amount"]),
                    "f",
                )
                if old_total and new_total
                else None
            )
            changes.append(
                {
                    "finding_id": old["id"],
                    "title": old["title"],
                    "status": "changed",
                    "before": old,
                    "after": after,
                    "difference": difference,
                }
            )
            target.clear()
            target.update(after)
        elif not present or matches:
            status = "ambiguous" if matches else "unavailable"
            changes.append(
                {
                    "finding_id": old["id"],
                    "title": old["title"],
                    "status": status,
                    "before": old,
                    "after": None,
                    "difference": None,
                }
            )
            gaps.append(f"A newer filing for {old['title']} could not be established")
    result["gaps"] = list(dict.fromkeys(gaps))
    result["groups"] = [
        {
            **g,
            "source_version": new_data[g["context_id"]]["source_version"]
            or g["source_version"],
        }
        for g in draft["groups"]
    ]
    return (
        result,
        changes,
        result["gaps"],
        digest([result["groups"], changes, result["gaps"]]),
    )
