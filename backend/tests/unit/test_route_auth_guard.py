"""Every route requires a login unless it is on PUBLIC_ROUTES (SB-1768).

MT is invite-only: no club, team, player or match data is served to a caller
who is not logged in. This walks the real app's route table — included
routers expanded by ``route_table.flat_routes`` — and fails on any route whose
dependency tree does not reach an auth dependency that rejects a missing or bad token. A new route
without auth fails CI here; making it public means adding it below with the
reason, in review.
"""

import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute
from starlette.routing import Mount, Route

from route_table import flat_routes

# (method, path) → why a logged-out caller may reach it.
PUBLIC_ROUTES = {
    ("POST", "/api/auth/signup"): "creating an account is how an invitee gets a login",
    ("POST", "/api/auth/login"): "obtains the token every other route needs",
    ("POST", "/api/auth/forgot-password"): "a user who cannot log in asks for a reset",
    ("POST", "/api/auth/reset-password"): "completes the reset without a session",
    ("GET", "/api/auth/username-available/{username}"): "signup form checks a name before an account exists",
    ("POST", "/api/auth/oauth/callback"): "OAuth provider returns here before a session exists",
    ("POST", "/api/auth/refresh"): "swaps a refresh token for an access token; the old one has expired",
    ("GET", "/api/csrf-token"): "issues the CSRF token the login form posts with",
    ("GET", "/api/invites/validate/{invite_code}"): "an invitee checks their code before signing up",
    ("POST", "/api/invite-requests"): "a visitor asks for an invite; writes only, returns no data",
    ("POST", "/api/webhooks/email/inbound"): "inbound mail provider webhook, verified by its own signature",
    ("GET", "/api/push/vapid-public-key"): "a public key by definition; needed to subscribe a browser",
    ("GET", "/api/version"): "build version shown in the footer, no data",
    ("GET", "/api/share-cards/public/{key}.jpg"): (
        "Instagram downloads the card itself without a login (SB-2017); serves only a card "
        "parked under a random 256-bit key for an hour, names nothing but the key"
    ),
    ("GET", "/api/share-cards/public/{key}.mp4"): (
        "Instagram downloads a reel's video itself without a login (SB-2179); same random "
        "256-bit key and one-hour life as a card, names nothing but the key"
    ),
    ("GET", "/health"): "liveness probe",
    ("GET", "/health/full"): "readiness probe",
    ("GET", "/metrics"): "Prometheus scrape",
    ("GET", "/api/motw"): "TEMPORARY until SB-1863: sb-agents MOTW readers call it without a token",
}


# Callables that verify the bearer token and raise 401 without one. Everything
# else that requires a login (require_admin, require_motw_editor, ...) depends
# on one of these, so the walk finds it.
def _auth_dependencies():
    import auth

    return {auth.get_current_user_required, auth.get_ai_user}


def _calls(dependant):
    for dep in dependant.dependencies:
        yield dep.call
        yield from _calls(dep)


def _requires_login(route: APIRoute | APIWebSocketRoute, auth_deps) -> bool:
    return any(call in auth_deps for call in _calls(route.dependant))


# FastAPI's own docs and schema pages: served outside production only
# (api_docs_urls), so present or absent depending on ENVIRONMENT.
DOCS_PATHS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}


def _skipped_paths() -> set[str]:
    """The docs pages and the /mcp mount (it verifies its own tokens)."""
    from mt_mcp import config as mcp_config

    return DOCS_PATHS | {mcp_config.MOUNT_PATH}


def _unguarded(routes, auth_deps, skipped) -> list[str]:
    """Every route in `routes` reachable without a login and not allow-listed.

    A route type the walk does not know (a plain WebSocketRoute, a Host, a
    future kind) has no dependency tree to inspect, so it is reported unless
    allow-listed rather than silently passed. A websocket is allow-listed
    as ("WEBSOCKET", path) in PUBLIC_ROUTES.
    """
    unguarded = []
    for route in routes:
        if isinstance(route, APIRoute):
            if _requires_login(route, auth_deps):
                continue
            for method in route.methods:
                if (method, route.path) not in PUBLIC_ROUTES:
                    unguarded.append(f"{method} {route.path}")
        elif isinstance(route, APIWebSocketRoute):
            if not _requires_login(route, auth_deps) and ("WEBSOCKET", route.path) not in PUBLIC_ROUTES:
                unguarded.append(f"{type(route).__name__} {route.path}")
        elif isinstance(route, Mount | Route):
            if route.path not in skipped:
                unguarded.append(f"{type(route).__name__} {route.path}")
        else:
            where = getattr(route, "path", None) or getattr(route, "host", None) or repr(route)
            if where not in skipped and ("WEBSOCKET", where) not in PUBLIC_ROUTES:
                unguarded.append(f"{type(route).__name__} {where}")
    return unguarded


@pytest.mark.unit
class TestRouteAuthGuard:
    def test_every_route_requires_login_unless_listed_public(self):
        from app import app

        unguarded = _unguarded(flat_routes(app.routes), _auth_dependencies(), _skipped_paths())
        assert not unguarded, (
            f"Routes reachable without a login (add auth, or PUBLIC_ROUTES with a reason): {unguarded}"
        )

    def test_websockets_and_unknown_route_types_are_not_skipped(self):
        # Routes injected in memory alongside the real table; the app is untouched.
        from fastapi import Depends, FastAPI
        from starlette.routing import Host, Router, WebSocketRoute

        import auth
        from app import app

        async def stream(websocket):
            await websocket.close()

        async def guarded_stream(websocket, user=Depends(auth.get_current_user_required)):
            await websocket.close()

        extra = FastAPI()
        extra.add_api_websocket_route("/api/live/{match_id}", stream)
        extra.add_api_websocket_route("/api/live-guarded/{match_id}", guarded_stream)
        injected = [
            *extra.routes,
            WebSocketRoute("/api/raw-live", stream),
            Host("internal.example", app=Router()),
        ]
        assert any(isinstance(r, APIWebSocketRoute) for r in injected)

        unguarded = _unguarded(flat_routes([*app.routes, *injected]), _auth_dependencies(), _skipped_paths())

        assert unguarded == [
            "APIWebSocketRoute /api/live/{match_id}",
            "WebSocketRoute /api/raw-live",
            "Host internal.example",
        ]

    def test_public_routes_still_exist(self):
        # A stale entry would let a later route reuse the path unguarded.
        from app import app

        present = {(m, r.path) for r in flat_routes(app.routes) if isinstance(r, APIRoute) for m in r.methods}
        assert set(PUBLIC_ROUTES) - present == set()

    def test_public_routes_really_are_public(self):
        # Something listed public that now needs a login should leave the list.
        from app import app

        auth_deps = _auth_dependencies()
        guarded = {
            (m, r.path)
            for r in flat_routes(app.routes)
            if isinstance(r, APIRoute) and _requires_login(r, auth_deps)
            for m in r.methods
        }
        assert set(PUBLIC_ROUTES) & guarded == set()

    def test_no_route_resolves_the_viewer_optionally(self):
        # Optional auth served logged-out callers; it was removed in SB-1768.
        # Belt and braces, in case it is re-added under the old name.
        import auth
        from app import app

        assert not hasattr(auth, "get_current_user_optional")
        offenders = [
            f"{sorted(r.methods)} {r.path}"
            for r in flat_routes(app.routes)
            if isinstance(r, APIRoute)
            and any(getattr(c, "__name__", "") == "get_current_user_optional" for c in _calls(r.dependant))
        ]
        assert offenders == []


@pytest.mark.unit
class TestApiDocsUrls:
    def test_production_serves_no_docs_or_schema(self):
        from app import api_docs_urls

        assert api_docs_urls("production") == {"docs_url": None, "redoc_url": None, "openapi_url": None}

    @pytest.mark.parametrize("environment", ["development", "dev", "local", ""])
    def test_elsewhere_they_are_served(self, environment):
        from app import api_docs_urls

        assert api_docs_urls(environment) == {
            "docs_url": "/docs",
            "redoc_url": "/redoc",
            "openapi_url": "/openapi.json",
        }

    def test_the_schema_is_still_built_in_process(self):
        # export_openapi.py, generate_api_models.py and the inventory read it this way.
        from app import app

        assert "/api/tournaments" in app.openapi()["paths"]
