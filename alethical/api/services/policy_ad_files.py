"""Private storage for policy ad files and legislators' own videos, plus the open settings.

Bytes live in their own private Supabase Storage bucket, never in Postgres and never in
the public source archive. Nobody reads a stored object directly: the API checks who is
asking, then hands back a link that expires in minutes.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from fastapi import Request

from alethical.api.problems import problem_exception

URL_SECONDS = 300
CHUNK = 1 << 20

# kind -> (largest accepted file, accepted content types)
LIMITS: dict[str, tuple[int, frozenset[str]]] = {
    "supporting": (
        25 * 1024 * 1024,
        frozenset(
            {
                "application/pdf",
                "image/jpeg",
                "image/png",
                "image/webp",
                "text/plain",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            }
        ),
    ),
    "video": (
        500 * 1024 * 1024,
        frozenset({"video/mp4", "video/quicktime", "video/webm"}),
    ),
    "captions": (
        1024 * 1024,
        frozenset({"text/vtt", "application/x-subrip", "text/plain"}),
    ),
}
_UNSAFE = re.compile(r"[^A-Za-z0-9._ -]+")
_FORBIDDEN_BUCKETS = {"raw-source-files"}


def fail(status: int, detail: str, slug: str = "policy-ads-unavailable"):
    return problem_exception(status, "Policy ads", detail, type_slug=slug)


# --- Open choices, each a setting with the safer side as its default -------------


@dataclass(frozen=True)
class Settings:
    own_video_review: str  # "required": held until an admin approves; or "none"
    own_video_captions: str  # "optional_file" or "required_file"
    show_suspension_reason: bool
    ended_placement_playable: bool
    written_positions_from: str  # "reviewed_requests"


def _choice(name: str, default: str, allowed: set[str]) -> str:
    value = os.getenv(name, "").strip().lower() or default
    # An unknown value falls back to the safe default, never to the loose one.
    return value if value in allowed else default


def settings() -> Settings:
    return Settings(
        own_video_review=_choice(
            "POLICY_ADS_OWN_VIDEO_REVIEW", "required", {"required", "none"}
        ),
        own_video_captions=_choice(
            "POLICY_ADS_OWN_VIDEO_CAPTIONS",
            "optional_file",
            {"optional_file", "required_file"},
        ),
        show_suspension_reason=_choice(
            "POLICY_ADS_SHOW_SUSPENSION_REASON", "false", {"true", "false"}
        )
        == "true",
        ended_placement_playable=_choice(
            "POLICY_ADS_ENDED_PLACEMENT_PLAYABLE", "false", {"true", "false"}
        )
        == "true",
        written_positions_from=_choice(
            "POLICY_ADS_WRITTEN_POSITIONS_FROM",
            "reviewed_requests",
            {"reviewed_requests"},
        ),
    )


def settings_payload() -> dict:
    s = settings()
    return {
        "own_video_review": s.own_video_review,
        "own_video_captions": s.own_video_captions,
        "show_suspension_reason": s.show_suspension_reason,
        "ended_placement_playable": s.ended_placement_playable,
        "written_positions_from": s.written_positions_from,
        "print_format": "free_text",
    }


# --- Storage ---------------------------------------------------------------------


class Store(Protocol):
    def put_and_verify(self, key: str, path: str, expected_sha256: str) -> None: ...

    def url(self, key: str, seconds: int) -> str: ...


class _BucketStore:
    def __init__(self, raw) -> None:
        self._raw = raw

    def put_and_verify(self, key: str, path: str, expected_sha256: str) -> None:
        self._raw.put_and_verify(key, path, expected_sha256)

    def url(self, key: str, seconds: int) -> str:
        return self._raw._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._raw.bucket, "Key": key},
            ExpiresIn=seconds,
        )


@lru_cache(maxsize=1)
def _configured() -> Store:
    from alethical.pipeline.raw_file_store import raw_file_store_from_env

    bucket = os.getenv("POLICY_AD_SUPABASE_BUCKET", "").strip()
    if (
        not bucket
        or bucket in _FORBIDDEN_BUCKETS
        or bucket == os.getenv("MAIL_UPLOAD_SUPABASE_BUCKET")
    ):
        raise RuntimeError("Policy ad storage is not configured")
    return _BucketStore(raw_file_store_from_env(bucket))


def store() -> Store:
    """The private bucket. Tests replace this function."""
    try:
        return _configured()
    except Exception:
        raise fail(503, "File storage is not available right now") from None


@dataclass(frozen=True)
class Received:
    path: str
    sha256: str
    size: int
    content_type: str
    filename: str


def clean_filename(raw: str | None) -> str:
    name = _UNSAFE.sub("", (raw or "").strip())[:200].strip(" .")
    return name or "file"


async def receive(request: Request, kind: str, filename: str | None) -> Received:
    """Stream the body to a private temporary file, refusing what we would not keep."""
    limit, types = LIMITS[kind]
    content_type = (
        request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    )
    if content_type not in types:
        raise fail(
            415, "This kind of file is not accepted here", "policy-ads-file-type"
        )
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise fail(413, "This file is too large", "policy-ads-file-size")
    digest = hashlib.sha256()
    size = 0
    handle = tempfile.NamedTemporaryFile(delete=False, prefix="policy-ad-")
    try:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                raise fail(413, "This file is too large", "policy-ads-file-size")
            digest.update(chunk)
            handle.write(chunk)
    except BaseException:
        handle.close()
        os.unlink(handle.name)
        raise
    handle.close()
    if size == 0:
        os.unlink(handle.name)
        raise fail(422, "This file is empty", "policy-ads-file-empty")
    return Received(
        handle.name, digest.hexdigest(), size, content_type, clean_filename(filename)
    )


def keep(key: str, received: Received) -> None:
    """Store and read back; the temporary copy is always removed."""
    try:
        target = store()
        try:
            target.put_and_verify(key, received.path, received.sha256)
        except Exception:
            raise fail(503, "The file could not be saved. Try again") from None
    finally:
        try:
            os.unlink(received.path)
        except OSError:
            pass


def short_url(key: str) -> str:
    try:
        return store().url(key, URL_SECONDS)
    except Exception as exc:
        if getattr(exc, "status_code", None):
            raise
        raise fail(503, "File storage is not available right now") from None
