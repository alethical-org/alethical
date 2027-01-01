"""Check the ImageMath block from clean interpreters, including file entry points."""

import importlib
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES = ("PIL.ImageMath", "PIL._imagingmath")


def _start(entry):
    if entry == "alethical":
        sys.path.insert(0, str(ROOT))
        importlib.import_module(entry)
    else:
        # Load the file outside the checkout, without running its command.
        runpy.run_path(str(ROOT / entry))


def _probe(entry, preload):
    if preload:
        # A plugin can retain the module on PIL after clearing the import cache.
        stale = preload == "uncached"
        if stale:
            preload = "PIL._imagingmath"
        importlib.import_module(preload)
        if stale:
            del sys.modules[preload]
        with pytest.raises(RuntimeError, match=f"{preload} was loaded"):
            _start(entry)
        return
    _start(entry)
    from PIL import Image

    Image.init()
    assert Image.new("RGB", (1, 1), "red").tobytes() == b"\xff\x00\x00"
    for module in MODULES:
        with pytest.raises(ModuleNotFoundError) as error:
            importlib.import_module(module)
        assert error.value.name == module
    with pytest.raises(ImportError):
        from PIL import ImageMath  # noqa: F401
    with pytest.raises(ImportError):
        from PIL import _imagingmath  # noqa: F401


@pytest.mark.parametrize(
    "entry",
    [
        "alethical",
        "alethical/pipeline/election_source_image_reader.py",
        "scripts/national_fcc_collect.py",
        "scripts/national_fcc_objects.py",
    ],
)
@pytest.mark.parametrize("preload", ["", *MODULES, "uncached"])
def test_no_imagemath_in_document_readers(entry, preload, tmp_path):
    subprocess.run(
        [sys.executable, "-I", __file__, entry, preload],
        cwd=tmp_path,
        timeout=15,
        check=True,
    )


if __name__ == "__main__":
    _probe(*sys.argv[1:])
