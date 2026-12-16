"""Confirm unchanged vote files between full comparisons. Never supply publishable bytes."""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import requests

from alethical.pipeline.election_source_capture import (
    CaptureError,
    bounded_body,
    request_headers,
    strong_tag,
)


def validation(votes: list[dict], receipts: dict) -> dict | None:
    """Seed only after comparing every file with the current published hashes."""
    tags = {}
    for spec in votes:
        receipt = receipts[spec["id"]]
        url = spec["url"]
        tag = strong_tag(url, receipt.get("etag"))
        if (
            not tag
            or receipt.get("state") != "captured"
            or receipt.get("http_status") != 200
            or receipt.get("redirects") != []
            or receipt.get("requested_url") != url
            or receipt.get("final_url") != url
        ):
            return None
        tags[spec["id"]] = tag
    if not tags:
        return None
    return {"full_at": datetime.now(UTC).isoformat(), "tags": tags}


@dataclass(frozen=True)
class ChangedFile:
    name: str
    digest: str


def confirm(
    votes: list[dict],
    prior: dict | None,
    key: str,
    snapshot: str,
    held: dict,
    max_bytes: int,
) -> dict | ChangedFile | None:
    """Any uncertainty returns to the normal full download and publication guards."""
    if not votes or not isinstance(prior, dict) or prior.get("status") != "complete":
        return None
    elections = prior.get("elections")
    if not isinstance(elections, list):
        return None
    matches = [
        r for r in elections if isinstance(r, dict) and r.get("election_key") == key
    ]
    if (
        len(matches) != 1
        or matches[0].get("status") != "unchanged"
        or matches[0].get("published") != snapshot
    ):
        return None
    evidence = matches[0].get("validation")
    if not isinstance(evidence, dict):
        return None
    try:
        age = datetime.now(UTC) - datetime.fromisoformat(evidence["full_at"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not timedelta() <= age < timedelta(hours=6):
        return None
    tags = evidence.get("tags")
    if not isinstance(tags, dict) or tags.keys() != {v["id"] for v in votes}:
        return None
    updated = tags.copy()
    compared = 0
    for spec in votes:
        url = spec["url"]
        tag = strong_tag(url, tags[spec["id"]])
        if not tag:
            return None
        try:
            with requests.get(
                url,
                stream=True,
                timeout=(5, 10),
                allow_redirects=False,
                headers={**request_headers(url), "If-None-Match": tag},
            ) as response:
                returned = strong_tag(url, response.headers.get("ETag"))
                if response.status_code == 304 and returned == tag:
                    continue
                # Replicas sometimes give identical official files different tags.
                # Accept a full response only after hashing its exact contents.
                if response.status_code != 200:
                    return None
                digest = hashlib.sha256(bounded_body(response, max_bytes)).hexdigest()
                if digest != held[spec["id"]]["sha256"]:
                    return ChangedFile(spec["id"], digest)
                if not returned:
                    return None
                updated[spec["id"]] = returned
                compared += 1
        except (requests.RequestException, CaptureError):
            return None
        finally:
            time.sleep(0.25)
    return {
        "election_key": key,
        "published": snapshot,
        "status": "unchanged",
        "changed_files": [],
        "revalidated_files": len(votes),
        "compared_files": compared,
        "validation": {"full_at": evidence["full_at"], "tags": updated},
        "checked_at": datetime.now(UTC).isoformat(),
    }
