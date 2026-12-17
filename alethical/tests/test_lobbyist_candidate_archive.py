"""The only recovery inputs are a private receipt and verified storage bytes."""

from hashlib import sha256
import json
from pathlib import Path

import pytest

from alethical.pipeline import lobbyist_candidate_archive as archive


class Bucket:
    def __init__(self, fail_at=None):
        self.objects = {}
        self.fail_at = fail_at

    def put_and_verify(self, key, path, expected_sha256):
        body = Path(path).read_bytes()
        assert len(body) <= archive.PART_BYTES
        assert sha256(body).hexdigest() == expected_sha256
        if len(self.objects) == self.fail_at:
            raise OSError("private storage detail")
        self.objects[key] = body

    def get(self, key, destination, *, max_bytes):
        body = self.objects[key]
        assert len(body) <= max_bytes
        Path(destination).write_bytes(body)


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "PART_BYTES", 1024)
    path = tmp_path / "source"
    path.write_bytes(b"a" * 1024 + b"b" * 1024 + b"c")
    return path


def retain(store, source):
    digest = sha256(source.read_bytes()).hexdigest()
    return {
        "object_key": archive.retain_archive(store, source, digest),
        "compressed_hash": digest,
    }


@pytest.mark.parametrize("size", [1, 1024, 1025, 2048, 2049])
def test_exact_bytes_and_no_overwrite(source, size):
    source.write_bytes(source.read_bytes()[:size])
    store = Bucket()
    receipt = retain(store, source)
    assert receipt["object_key"].endswith(".tar.gz") == (size <= 1024)
    assert list(store.objects)[-1] == receipt["object_key"]
    assert retain(store, source) == receipt
    output = source.with_name("restored")
    archive.restore_archive(store, receipt, output)
    assert output.read_bytes() == source.read_bytes()
    assert output.stat().st_mode & 0o777 == 0o600
    output.write_bytes(b"other review")
    with pytest.raises(FileExistsError):
        archive.restore_archive(store, receipt, output)
    assert output.read_bytes() == b"other review"


@pytest.mark.parametrize("fail_at", [0, 1, 3])
def test_interrupted_write_never_records_an_index(source, fail_at):
    store = Bucket(fail_at)
    with pytest.raises(OSError):
        retain(store, source)
    assert not any(k.endswith(".json") for k in store.objects)
    store.fail_at = None
    archive.restore_archive(store, retain(store, source), source.with_name("ok"))


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "corrupt",
        "truncated",
        "index",
        "reorder",
        "duplicate",
        "path",
        "wrong_hash",
        "too_many",
        "wrong_size",
    ],
)
def test_no_partial_restore(source, failure):
    store = Bucket()
    receipt = retain(store, source)
    first = next(iter(store.objects))
    key = receipt["object_key"]
    if failure == "missing":
        del store.objects[first]
    elif failure == "corrupt":
        store.objects[first] = b"x" * 1024
    elif failure == "truncated":
        store.objects[first] = b"x"
    elif failure == "index":
        store.objects[key] += b" "
    elif failure == "wrong_hash":
        receipt["compressed_hash"] = "0" * 64
    else:
        index = json.loads(store.objects[key])
        if failure == "reorder":
            index["parts"][:2] = reversed(index["parts"][:2])
        if failure == "duplicate":
            index["parts"][1] = index["parts"][0]
        if failure == "path":
            index["parts"][0] = "../private"
        if failure == "too_many":
            index["parts"].append("f" * 64)
        if failure == "wrong_size":
            index["size"] += 1
        body = json.dumps(index, sort_keys=True).encode()
        receipt["object_key"] = (
            key.rsplit("/", 1)[0] + "/" + sha256(body).hexdigest() + ".json"
        )
        store.objects[receipt["object_key"]] = body
    output = source.with_name("restored")
    with pytest.raises((ValueError, KeyError)):
        archive.restore_archive(store, receipt, output)
    assert not output.exists()
    assert list(source.parent.iterdir()) == [source]


def test_maximum_index_reloads_all_512_parts(source, monkeypatch):
    # Keep the real index bound and part count, with smaller data blocks.
    monkeypatch.setattr(archive, "PART_BYTES", 65536)
    source.write_bytes(b"".join(i.to_bytes(2, "big") * 32768 for i in range(512)))
    store = Bucket()
    receipt = retain(store, source)
    index = store.objects[receipt["object_key"]]
    assert len(index) <= archive.MAX_INDEX and len(json.loads(index)["parts"]) == 512
    output = source.with_name("restored")
    archive.restore_archive(store, receipt, output)
    assert output.read_bytes() == source.read_bytes()


def test_writer_refuses_an_index_the_reader_cannot_load(source, monkeypatch):
    store = Bucket()
    monkeypatch.setattr(archive, "MAX_INDEX", 64)
    with pytest.raises(ValueError, match="index_too_large"):
        retain(store, source)
    assert not any(key.endswith(".json") for key in store.objects)
