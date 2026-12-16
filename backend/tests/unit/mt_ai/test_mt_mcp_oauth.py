"""OAuth connector tokens on mt-mcp (SB-1970).

Supabase's OAuth 2.1 server issues a connector (Claude Desktop, claude.ai) a normal
session token plus a `client_id` claim. mt-mcp accepts it, capped to read/my/self
whatever the role, and advertises where to log in: a 401 names the RFC 9728
protected-resource metadata, which names Supabase auth as the authorization server.
"""

import httpx2
import pytest
from mt_mcp_harness import ISSUER_URL, MCP_HEADERS, initialize_body, served
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Mount, Route

from mt_mcp import config as mcp_config
from mt_mcp.auth import CLAIM, MTTokenVerifier, Principal
from mt_mcp.scopes import OAUTH_CAP, allowed_tiers
from mt_mcp.server import ExactMountPath, protected_resource_routes

pytestmark = [pytest.mark.unit, pytest.mark.backend]

PUBLIC_URL = "https://api.missingtable.com/mcp"
METADATA_PATH = "/.well-known/oauth-protected-resource/mcp"
READ_AND_MY = {
    "search_teams",
    "get_upcoming_matches",
    "get_recent_results",
    "get_live_match",
    "get_standings",
    "list_divisions",
    "suggest_motw_candidates",
    "get_leaderboards",
    "get_team_dossier",
    "get_matchup",
    "get_match_preview",
    "get_match_result",
    "get_power_rating",
    "get_power_rating_team",
    "list_tournaments",
    "get_tournament",
    "get_tournament_matches",
    "get_tournament_standings",
    "get_my_team",
}


class TestAllowedTiers:
    @pytest.mark.parametrize("client", [None, "claude-code", "made-up"])
    def test_an_oauth_admin_gets_no_admin_or_writes(self, client):
        assert allowed_tiers("admin", client, oauth=True) == OAUTH_CAP
        assert "team_write" not in allowed_tiers("team-manager", client, oauth=True)

    def test_an_oauth_fan_keeps_read_and_my(self):
        assert allowed_tiers("team-fan", None, oauth=True) == frozenset({"read", "my"})

    def test_a_plain_session_is_unchanged(self):
        assert "admin" in allowed_tiers("admin", None)


class TestPrincipal:
    async def test_the_client_id_travels_with_the_principal(self):
        user = {"user_id": "u-admin", "role": "admin", "oauth_client_id": "claude-connector"}
        verifier = MTTokenVerifier(lambda t: user, lambda t: None)

        token = await verifier.verify_token("x")

        assert token.client_id == "claude-connector"
        assert Principal(**token.claims[CLAIM]).oauth_client_id == "claude-connector"

    async def test_a_session_token_has_no_client(self):
        verifier = MTTokenVerifier(lambda t: {"user_id": "u", "role": "admin"}, lambda t: None)

        token = await verifier.verify_token("x")

        assert token.client_id == "mt"
        assert Principal(**token.claims[CLAIM]).oauth_client_id is None


class TestOverMcp:
    @pytest.mark.parametrize("token", ["oauth-admin", "oauth-mgr"])
    async def test_an_oauth_token_lists_read_and_my_tools_only(self, make_deps, token):
        async with served(make_deps()) as s, s.session(token) as session:
            tools = await session.list_tools()
        assert {t.name for t in tools.tools} == READ_AND_MY

    async def test_an_admin_tool_is_not_callable_with_an_oauth_token(self, make_deps):
        async with served(make_deps()) as s, s.session("oauth-admin") as session:
            result = await session.call_tool("list_ingest_failures", {})
        assert result.is_error

    async def test_the_same_admin_with_a_session_still_sees_admin_tools(self, make_deps):
        async with served(make_deps()) as s, s.session("admin") as session:
            tools = await session.list_tools()
        assert "list_ingest_failures" in {t.name for t in tools.tools}


class TestDiscovery:
    async def test_a_401_names_the_metadata_when_public(self, make_deps):
        async with served(make_deps(), resource_url=PUBLIC_URL) as s, s.http(MCP_HEADERS) as http:
            resp = await http.post("/", json=initialize_body())
        assert resp.status_code == 401
        challenge = resp.headers["www-authenticate"]
        assert f'resource_metadata="https://api.missingtable.com{METADATA_PATH}"' in challenge

    async def test_a_401_names_nothing_when_not_public(self, make_deps):
        async with served(make_deps()) as s, s.http(MCP_HEADERS) as http:
            resp = await http.post("/", json=initialize_body())
        assert resp.status_code == 401
        assert "resource_metadata" not in resp.headers["www-authenticate"]

    async def test_a_session_token_still_works_when_public(self, make_deps):
        async with served(make_deps(), resource_url=PUBLIC_URL) as s, s.session("fan") as session:
            tools = await session.list_tools()
        assert "get_standings" in {t.name for t in tools.tools}

    async def test_the_metadata_names_supabase_as_the_authorization_server(self):
        app = Starlette(routes=protected_resource_routes(PUBLIC_URL, ISSUER_URL))
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://t") as http:
            resp = await http.get(METADATA_PATH)
        assert resp.status_code == 200
        body = resp.json()
        assert body["resource"] == PUBLIC_URL
        assert body["authorization_servers"] == [ISSUER_URL]
        assert body["resource_name"] == "MissingTable"


class TestBareMountPath:
    """Claude calls the advertised resource, "/mcp", exactly. A 307 to "/mcp/" became
    an http:// Location behind the ingress and the connector stopped there."""

    @staticmethod
    def _app() -> ExactMountPath:
        async def root(request):
            return PlainTextResponse(request.url.path)

        inner = Starlette(routes=[Route("/", root, methods=["GET", "POST"])])
        return ExactMountPath(Starlette(routes=[Mount("/mcp", inner)]), path="/mcp")

    @pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
    async def test_both_spellings_are_served_without_a_redirect(self, path):
        transport = httpx2.ASGITransport(app=self._app())
        async with httpx2.AsyncClient(transport=transport, base_url="http://t") as http:
            resp = await http.post(path, follow_redirects=False)
        assert resp.status_code == 200
        assert resp.text == "/mcp/"

    async def test_other_paths_are_untouched(self):
        transport = httpx2.ASGITransport(app=self._app())
        async with httpx2.AsyncClient(transport=transport, base_url="http://t") as http:
            resp = await http.post("/mcpx", follow_redirects=False)
        assert resp.status_code == 404


class TestConfig:
    def test_unset_advertises_nothing(self, monkeypatch):
        monkeypatch.delenv("MT_MCP_PUBLIC_URL", raising=False)
        assert mcp_config.public_url() is None

    def test_a_trailing_slash_is_dropped(self, monkeypatch):
        monkeypatch.setenv("MT_MCP_PUBLIC_URL", f"{PUBLIC_URL}/")
        assert mcp_config.public_url() == PUBLIC_URL
