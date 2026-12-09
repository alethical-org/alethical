"""Build each API route's request inputs once per test process, not once per test.

The `client` fixture creates a new application for every test, so no test can
see another's dependency overrides, rate-limit counters or other app state.
FastAPI 0.141 prepares an included router's routes the first time a request
reaches it, separately for each application, and most of that work is
`_build_dependant_with_parameterless_dependencies`: reading every endpoint's and
dependency's signature into a description of the request inputs it takes. That
description depends only on the route's path, its endpoint and its declared
dependencies. It holds no reference to the application, whose dependency
overrides FastAPI reads from the route when it serves a request. Rebuilding it
for every test spent more than half of the backend suite's time on GitHub's
runners and grew with every route added.

This module remembers the description for identical inputs, so every new test
application still gets its own routes, state and overrides, and only this pure
calculation is shared. Production is unchanged: it builds 1 application per
process. `test_route_build_cache.py` fails by name if a FastAPI release removes
or renames the function, and proves 2 applications keep separate overrides.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import fastapi.routing

_ORIGINAL_NAME = "_build_dependant_with_parameterless_dependencies"
_cache: dict[tuple[str, Any, tuple[Any, ...]], Any] = {}


def install() -> bool:
    """Wrap FastAPI's route-input builder once; report whether it is wrapped."""
    original = getattr(fastapi.routing, _ORIGINAL_NAME, None)
    if original is None:
        return False
    if getattr(original, "_alethical_route_build_cache", False):
        return True

    def build_once(
        *, path: str, call: Callable[..., Any], dependencies: Sequence[Any]
    ) -> Any:
        key = (path, call, tuple(dependencies))
        try:
            return _cache[key]
        except TypeError:
            # An unhashable declared dependency: build it fresh, as FastAPI does.
            return original(path=path, call=call, dependencies=dependencies)
        except KeyError:
            result = original(path=path, call=call, dependencies=dependencies)
            _cache[key] = result
            return result

    build_once._alethical_route_build_cache = True  # type: ignore[attr-defined]
    build_once.__wrapped__ = original  # type: ignore[attr-defined]
    setattr(fastapi.routing, _ORIGINAL_NAME, build_once)
    return True
