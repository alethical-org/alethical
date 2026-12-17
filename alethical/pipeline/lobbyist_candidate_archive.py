"""Private donor review input. Only a verified receipt identifies a complete archive."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from alethical.pipeline.raw_file_store import sha256_of_file

PREFIX = "campaign-finance/lobbyist-evidence/prepared"
# v1 uses fixed boundaries below the store's multipart threshold. Multipart
# transfers are still subject to the provider's cumulative object size limit.
PART_BYTES = 7 * 1024**2
MAX_PARTS = 512
MAX_INDEX = 64 * 1024
HASH = re.compile("[a-f0-9]{64}")


def _part_key(digest):
    return f"{PREFIX}/parts/{digest}"


def retain_archive(store, archive: Path, digest: str) -> str:
    size = archive.stat().st_size
    if not 0 < size <= PART_BYTES * MAX_PARTS or not HASH.fullmatch(digest):
        raise ValueError("invalid_candidate_archive")
    if size <= PART_BYTES:
        key = f"{PREFIX}/{digest}.tar.gz"
        store.put_and_verify(key, str(archive), digest)
        return key
    parts = []
    combined = sha256()
    with TemporaryDirectory() as temp, archive.open("rb") as source:
        path = Path(temp) / "part"
        for offset in range(0, size, PART_BYTES):
            body = source.read(PART_BYTES)
            if len(body) != min(PART_BYTES, size - offset):
                raise ValueError("candidate_archive_size_changed")
            part = sha256(body).hexdigest()
            path.write_bytes(body)
            # Verifies the exact stored bytes, including on an idempotent retry.
            store.put_and_verify(_part_key(part), str(path), part)
            parts.append(part)
            combined.update(body)
        if source.read(1) or combined.hexdigest() != digest:
            raise ValueError("candidate_archive_changed")
        index = json.dumps(
            {"version": 1, "sha256": digest, "size": size, "parts": parts},
            sort_keys=True,
        ).encode()
        if len(index) > MAX_INDEX:
            raise ValueError("candidate_index_too_large")
        index_hash = sha256(index).hexdigest()
        key = f"{PREFIX}/{index_hash}.json"
        path.write_bytes(index)
        # Last write is the commit point. A loose piece is never a candidate.
        store.put_and_verify(key, str(path), index_hash)
        return key


def _assemble(store, key, digest, output):
    match = re.fullmatch(rf"{PREFIX}/([a-f0-9]{{64}})\.json", key)
    if not match:
        raise ValueError("invalid_candidate_key")
    path = output.with_name("piece")
    store.get(key, str(path), max_bytes=MAX_INDEX)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != match[1]:
        raise ValueError("invalid_candidate_index_hash")
    index = json.loads(raw)
    if not isinstance(index, dict):
        raise ValueError("invalid_candidate_index")
    size, parts = index.get("size"), index.get("parts")
    if (
        type(size) is not int
        or not PART_BYTES < size <= MAX_PARTS * PART_BYTES
        or not isinstance(parts, list)
        or len(parts) != (size + PART_BYTES - 1) // PART_BYTES
        or not all(isinstance(part, str) and HASH.fullmatch(part) for part in parts)
        or json.dumps(
            {"version": 1, "sha256": digest, "size": size, "parts": parts},
            sort_keys=True,
        ).encode()
        != raw
    ):
        raise ValueError("invalid_candidate_index")
    with output.open("xb") as dest:
        for i, part in enumerate(parts):
            expected = min(PART_BYTES, size - i * PART_BYTES)
            store.get(_part_key(part), str(path), max_bytes=expected)
            body = path.read_bytes()
            if len(body) != expected or sha256(body).hexdigest() != part:
                raise ValueError("invalid_candidate_piece")
            dest.write(body)


def restore_archive(store, receipt: dict, destination: Path) -> None:
    """Rebuild the original tar.gz privately, without extracting or approving it."""
    key, digest = receipt["object_key"], receipt["compressed_hash"]
    if not HASH.fullmatch(digest):
        raise ValueError("invalid_candidate_hash")
    with TemporaryDirectory(dir=destination.parent) as temp:
        output = Path(temp) / "candidate.tar.gz"
        if key == f"{PREFIX}/{digest}.tar.gz":
            store.get(key, str(output), max_bytes=MAX_PARTS * PART_BYTES)
        else:
            _assemble(store, key, digest, output)
        if sha256_of_file(str(output)) != digest:
            raise ValueError("invalid_candidate_archive_hash")
        output.chmod(0o600)
        # Publish the local copy atomically without replacing another review.
        os.link(output, destination)
