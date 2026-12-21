"""flat_routes: the app's route tree as the flat list it used to be (SB-2289)."""

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute
from starlette.routing import Router

from route_table import flat_routes


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/top")
    def top():
        return {}

    inner = APIRouter(prefix="/inner")

    @inner.post("/thing/{thing_id}")
    def thing(thing_id: int):
        return {}

    middle = APIRouter()
    middle.include_router(inner, prefix="/v2")
    app.include_router(middle, prefix="/api")
    app.mount("/static", Router())
    return app


@pytest.mark.unit
class TestFlatRoutes:
    def test_included_routers_are_expanded_with_their_served_path(self):
        paths = {(type(r).__name__, r.path) for r in flat_routes(_app().routes)}
        assert ("APIRoute", "/top") in paths
        assert ("APIRoute", "/api/v2/inner/thing/{thing_id}") in paths
        assert ("Mount", "/static") in paths

    def test_no_router_node_is_left_in_the_list(self):
        assert not any("IncludedRouter" in type(r).__name__ for r in flat_routes(_app().routes))

    def test_each_item_keeps_its_methods_endpoint_and_dependencies(self):
        route = next(r for r in flat_routes(_app().routes) if r.path.endswith("{thing_id}"))
        assert isinstance(route, APIRoute)
        assert route.methods == {"POST"}
        assert route.endpoint.__name__ == "thing"
        assert route.dependant is not None

    def test_the_declared_route_is_not_mutated(self):
        inner = APIRouter(prefix="/inner")

        @inner.get("/x")
        def x():
            return {}

        app = FastAPI()
        app.include_router(inner, prefix="/api")
        assert [r.path for r in flat_routes(app.routes)][-1] == "/api/inner/x"
        assert inner.routes[0].path == "/inner/x"
