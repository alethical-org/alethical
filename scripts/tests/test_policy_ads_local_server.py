"""The policy ads test backend reads and writes only its own stored files."""

import hashlib
from pathlib import Path

import pytest

from scripts.policy_ads_local_server import LocalFileStore

KEPT = "policy-ads/3f1c2a4e-9b7d-4c1e-8f2a-6d5b4c3a2e1f"
VIDEO = (
    "profile-videos/legislator/95461ed0-d936-433f-a6b2-e464b8381272/"
    "f5c0132e-3475-47ea-9f0e-06ad5b202b4c-captions"
)
LINKED = "policy-ads/0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"


def store_with_files(tmp_path: Path) -> tuple[LocalFileStore, Path]:
    folder = tmp_path / "files"
    for key, content in ((KEPT, b"kept"), (VIDEO, b"WEBVTT")):
        (folder / key).parent.mkdir(parents=True, exist_ok=True)
        (folder / key).write_bytes(content)
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"private")
    (folder / LINKED).symlink_to(outside)
    (folder / "profile-videos" / "candidate").symlink_to(tmp_path)
    return LocalFileStore(folder), outside


def test_stored_files_are_found_by_their_keys(tmp_path):
    store, _ = store_with_files(tmp_path)
    assert store.find(KEPT).read_bytes() == b"kept"
    assert store.find(VIDEO).read_bytes() == b"WEBVTT"


@pytest.mark.parametrize(
    "key",
    [
        "../outside.txt",
        "policy-ads/../../outside.txt",
        "policy-ads/../" + KEPT,
        "/etc/passwd",
        KEPT.upper(),
        KEPT + "/x",
        "policy-ads/00000000-0000-4000-8000-000000000000",
        "profile-videos/candidate/x/outside.txt",
        "",
    ],
)
def test_any_other_key_finds_nothing(tmp_path, key):
    store, _ = store_with_files(tmp_path)
    assert store.find(key) is None


def test_a_link_out_of_the_folder_is_never_followed(tmp_path):
    store, outside = store_with_files(tmp_path)
    assert (tmp_path / "files" / LINKED).read_bytes() == outside.read_bytes()
    assert store.find(LINKED) is None


def test_writing_keeps_the_api_key_shapes_inside_the_folder(tmp_path):
    store, _ = store_with_files(tmp_path)
    source = tmp_path / "upload"
    source.write_bytes(b"new")
    digest = hashlib.sha256(b"new").hexdigest()
    key = "profile-videos/legislator/abc/0f0e0d0c-0b0a-4909-8807-060504030201"
    store.put_and_verify(key, str(source), digest)
    assert store.find(key).read_bytes() == b"new"
    for bad in ("../escaped", "/tmp/escaped", "policy-ads/../../escaped"):
        with pytest.raises(ValueError):
            store.put_and_verify(bad, str(source), digest)
    with pytest.raises(ValueError):
        store.put_and_verify("profile-videos/candidate/x/escaped", str(source), digest)
    assert not (tmp_path / "escaped").exists()
    assert not (tmp_path / "x").exists()
