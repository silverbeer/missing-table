"""No route handler is `async def` without awaiting anything (SB-2284).

An `async def` handler runs on the event loop. When its body only makes
blocking calls (the supabase client's `.execute()`, file reads), every other
request in the process waits until it returns: before SB-2284, ten parallel
page requests ran one after another and `/api/version` took 700 ms under
load. A plain `def` handler runs in FastAPI's thread pool instead.

So: write `def` unless the handler awaits something (an async client, a
`request.json()`, a websocket). This test fails on any `async def` route
whose own body has no `await`, `async for` or `async with`.
"""

import ast
import inspect
import textwrap

import pytest
from fastapi.routing import APIRoute

from route_table import flat_routes


def _awaits(func) -> bool:
    tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
    handler = tree.body[0]
    nested = {
        id(node)
        for inner in ast.walk(handler)
        if inner is not handler and isinstance(inner, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda)
        for node in ast.walk(inner)
    }
    return any(
        isinstance(node, ast.Await | ast.AsyncFor | ast.AsyncWith) and id(node) not in nested
        for node in ast.walk(handler)
    )


def blocking_async_handlers(routes) -> list[str]:
    found = []
    for route in flat_routes(routes):
        if not isinstance(route, APIRoute):
            continue
        func = inspect.unwrap(route.endpoint)
        if inspect.iscoroutinefunction(func) and not _awaits(func):
            found.append(f"{sorted(route.methods)} {route.path} ({func.__module__}.{func.__name__})")
    return found


@pytest.mark.unit
class TestNoBlockingAsyncRoutes:
    def test_every_async_route_awaits_something(self):
        from app import app

        offenders = blocking_async_handlers(app.routes)
        assert offenders == [], (
            "These handlers are `async def` but never await, so they block every other request. "
            "Make them plain `def` (SB-2284):\n" + "\n".join(offenders)
        )

    def test_the_check_catches_one(self):
        from fastapi import FastAPI

        app = FastAPI()

        @app.get("/blocks")
        async def blocks():
            return {"rows": []}

        @app.get("/awaits")
        async def awaits():
            async def fetch():
                return []

            return {"rows": await fetch()}

        @app.get("/threaded")
        def threaded():
            return {}

        assert [o.split(" (")[0] for o in blocking_async_handlers(app.routes)] == ["['GET'] /blocks"]
