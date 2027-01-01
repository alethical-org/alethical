"""Alethical application package."""


def _disable_pillow_imagemath() -> None:
    """Keep the unused ImageMath operators out of this process (CVE-2026-137940)."""
    import sys

    # A None cache entry refuses both direct and dynamic imports. A module
    # loaded earlier may still be reachable from PIL or another caller.
    for module in ("ImageMath", "_imagingmath"):
        name = f"PIL.{module}"
        if (
            sys.modules.setdefault(name, None) is not None
            or getattr(sys.modules.get("PIL"), module, None) is not None
        ):
            raise RuntimeError(f"{name} was loaded before Alethical could block it")


_disable_pillow_imagemath()
