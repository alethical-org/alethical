"""Build each API route's request and response descriptions once per test process.

The `client` fixture creates a new application for every test, so no test can
see another's dependency overrides, rate-limit counters or other app state.
FastAPI 0.141 prepares an included router's routes the first time a request
reaches it, separately for each application. Most of that work is 2 pure
calculations:

- `_build_dependant_with_parameterless_dependencies` reads every endpoint's and
  dependency's signature into a description of the request inputs it takes.
- `create_model_field` turns a route's response model into the validator that
  shapes its answer.

Each result depends only on the route's own declaration (path, endpoint,
declared dependencies, response model and the route's generated name). Neither
holds a reference to the application: FastAPI reads dependency overrides from
the route when it serves a request. Rebuilding both for every test spent more
than half of the backend suite's time on GitHub's runners and grew with every
route added.

This module remembers each result for identical inputs, so every new test
application still gets its own routes, state and overrides, and only these
calculations are shared. Production is unchanged: it builds 1 application per
process. `test_route_build_cache.py` fails by name if a FastAPI release removes
or renames either function, and proves 2 applications keep separate overrides.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import fastapi.routing

BUILDERS = ("_build_dependant_with_parameterless_dependencies", "create_model_field")
_cache: dict[tuple[Any, ...], Any] = {}


def _remember(name: str, original: Callable[..., Any]) -> Callable[..., Any]:
    def build_once(*args: Any, **kwargs: Any) -> Any:
        try:
            key = (
                name,
                args,
                tuple(
                    (k, tuple(v) if isinstance(v, list) else v)
                    for k, v in sorted(kwargs.items())
                ),
            )
            return _cache[key]
        except TypeError:
            # An unhashable input: build it fresh, exactly as FastAPI does.
            return original(*args, **kwargs)
        except KeyError:
            result = original(*args, **kwargs)
            _cache[key] = result
            return result

    build_once._alethical_route_build_cache = True  # type: ignore[attr-defined]
    build_once.__wrapped__ = original  # type: ignore[attr-defined]
    return build_once


def install() -> bool:
    """Wrap FastAPI's route builders once; report whether both are wrapped."""
    installed = True
    for name in BUILDERS:
        original = getattr(fastapi.routing, name, None)
        if original is None:
            installed = False
        elif not getattr(original, "_alethical_route_build_cache", False):
            setattr(fastapi.routing, name, _remember(name, original))
    return installed
