"""The app's routes as a flat list.

Since FastAPI 0.137, ``app.routes`` is a tree: an included router appears as
one ``_IncludedRouter`` node rather than as its routes, and FastAPI calls the
list an implementation detail. Anything that wants every route (the auth
guard, the rate-limit check, the API inventory) walks it through
``fastapi.routing.iter_route_contexts`` instead, the replacement FastAPI
provides for that.

Each item is the route object itself (``APIRoute``, ``APIWebSocketRoute``,
``Mount``, ...), so its type, ``methods``, ``endpoint`` and ``dependant`` are
as declared. ``path`` is the path the app actually serves: when an
``include_router(prefix=...)`` adds to it, the item is a copy carrying the full
path. Dependencies added at ``include_router(dependencies=...)`` are not in
``dependant``; MT does not use them, and the auth guard would not see them.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable

from fastapi.routing import iter_route_contexts
from starlette.routing import BaseRoute


def flat_routes(routes: Iterable[BaseRoute]) -> list[BaseRoute]:
    """Every route in ``routes``, included routers expanded, served paths."""
    flat = []
    for context in iter_route_contexts(list(routes)):
        route = context.original_route
        if context.path is not None and getattr(route, "path", None) != context.path:
            route = copy.copy(route)
            route.path = context.path
        flat.append(route)
    return flat
