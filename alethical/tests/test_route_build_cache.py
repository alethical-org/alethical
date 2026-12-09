"""The shared route descriptions never share one test application's overrides."""

from __future__ import annotations

import fastapi.routing
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from alethical.tests import route_build_cache


def who_is_asking() -> str:
    return "real"


def needs_a_name(name: str = Depends(who_is_asking)) -> str:
    return name


router = APIRouter()


@router.get("/name")
def read_name(name: str = Depends(needs_a_name), page: int = 1) -> dict:
    return {"name": name, "page": page}


def _app(answer: str) -> FastAPI:
    app = FastAPI()
    app.include_router(router, prefix="/api", dependencies=[Depends(who_is_asking)])
    app.dependency_overrides[who_is_asking] = lambda: answer
    return app


def test_fastapi_still_has_the_route_builder_the_test_suite_reuses():
    # If this fails after a FastAPI upgrade, the suite still passes but every
    # test pays to rebuild every route again: update route_build_cache.py.
    assert route_build_cache.install()
    builder = fastapi.routing._build_dependant_with_parameterless_dependencies
    assert builder._alethical_route_build_cache


def test_2_applications_reuse_1_route_description_and_keep_their_own_overrides():
    first, second = _app("first"), _app("second")
    plain = FastAPI()
    plain.include_router(router, prefix="/api", dependencies=[Depends(who_is_asking)])

    assert TestClient(first).get("/api/name?page=2").json() == {
        "name": "first",
        "page": 2,
    }
    assert TestClient(second).get("/api/name").json() == {"name": "second", "page": 1}
    assert TestClient(plain).get("/api/name").json() == {"name": "real", "page": 1}
    # Overrides changed after the routes were prepared still apply.
    second.dependency_overrides[who_is_asking] = lambda: "changed"
    assert TestClient(second).get("/api/name").json()["name"] == "changed"
    assert TestClient(first).get("/api/name").json()["name"] == "first"

    def prepared(app: FastAPI):
        [included] = [
            r for r in app.router.routes if hasattr(r, "effective_candidates")
        ]
        [route] = included.effective_candidates()
        return route.dependant

    assert prepared(first) is prepared(second) is prepared(plain)
