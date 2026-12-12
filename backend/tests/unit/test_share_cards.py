"""Share cards as PNGs for the phone apps (SB-2008): the endpoint over a fake
renderer, cache and match read."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from api import share_cards
from auth import get_current_user_required, security

pytestmark = [pytest.mark.unit, pytest.mark.backend]

PNG = b"\x89PNG\r\n\x1a\nfake"
USER = {"user_id": "u-1", "role": "team-fan"}
MATCH = {
    "id": 501,
    "updated_at": "2026-12-04T10:00:00Z",
    "match_status": "scheduled",
    "home_score": None,
    "away_score": None,
}
URL = "/api/matches/501/share-card"


class FakeCache:
    def __init__(self, broken: bool = False):
        self.data: dict[str, bytes] = {}
        self.ttls: dict[str, int] = {}
        self.broken = broken

    def get(self, key):
        if self.broken:
            raise ConnectionError("down")
        return self.data.get(key)

    def setex(self, key, ttl, value):
        if self.broken:
            raise ConnectionError("down")
        self.data[key] = value
        self.ttls[key] = ttl


@pytest.fixture
def env(monkeypatch):
    """Wires the endpoint to fakes; returns them so a test can steer each."""
    import app as app_module

    state = {"match": dict(MATCH), "cache": FakeCache(), "calls": [], "reply": (200, PNG)}

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"].append(json.loads(request.content))
        status, body = state["reply"]
        if isinstance(body, Exception):
            raise body
        if isinstance(body, bytes):
            return httpx.Response(status, content=body, headers={"content-type": "image/png"})
        return httpx.Response(status, json=body)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        share_cards.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    monkeypatch.setenv("CARD_RENDERER_URL", "http://renderer:8090")

    def fake_match(match_id):
        m = state["match"]
        if isinstance(m, Exception):
            raise m
        return m

    monkeypatch.setattr(share_cards, "get_match", fake_match)
    monkeypatch.setattr(share_cards, "get_cache", lambda: state["cache"])
    app_module.app.dependency_overrides[get_current_user_required] = lambda: USER
    app_module.app.dependency_overrides[security] = lambda: HTTPAuthorizationCredentials(
        scheme="Bearer", credentials="tok-abc"
    )
    state["client"] = TestClient(app_module.app)
    yield state
    app_module.app.dependency_overrides.clear()


def get(env, **params):
    return env["client"].get(URL, params={"template": "fest", **params})


class TestRender:
    def test_returns_the_renderers_png(self, env):
        r = get(env)
        assert r.status_code == 200
        assert r.headers["content-type"] == "image/png"
        assert r.content == PNG
        assert r.headers["x-cache"] == "miss"

    def test_renders_as_the_caller_with_the_card_asked_for(self, env):
        get(env, template="fest-schedule", mode="result", side="away")
        assert env["calls"] == [
            {"match_id": 501, "template": "fest-schedule", "mode": "result", "side": "away", "token": "tok-abc"}
        ]

    def test_a_table_after_a_day_tells_the_renderer_the_day(self, env):
        """SB-2112: the preview is the post, cut off after the same day."""
        get(env, template="fest-conference-story", through="2026-12-05")
        assert env["calls"][0]["through"] == "2026-12-05"

    def test_without_a_day_the_renderer_is_not_told_one(self, env):
        get(env)
        assert "through" not in env["calls"][0]

    def test_mode_defaults_to_the_cards_own_and_side_to_home(self, env):
        get(env)
        assert env["calls"][0]["mode"] is None
        assert env["calls"][0]["side"] == "home"

    @pytest.mark.parametrize(
        "params",
        [
            {"template": "overlay"},
            {"template": "fest-photo"},
            {"mode": "live"},
            {"side": "neutral"},
            {"through": "Saturday"},
        ],
    )
    def test_bad_parameters_never_reach_the_renderer(self, env, params):
        assert get(env, **params).status_code == 422
        assert env["calls"] == []


class TestCache:
    def test_a_second_ask_is_served_from_the_cache(self, env):
        get(env)
        r = get(env)
        assert r.headers["x-cache"] == "hit"
        assert r.content == PNG
        assert len(env["calls"]) == 1
        assert list(env["cache"].ttls.values()) == [share_cards.CACHE_TTL_SECONDS]

    def test_a_score_change_draws_a_fresh_card(self, env):
        get(env)
        env["match"] = {**MATCH, "match_status": "completed", "home_score": 2, "away_score": 1}
        assert get(env).headers["x-cache"] == "miss"
        assert len(env["calls"]) == 2

    def test_a_shootout_arriving_draws_a_fresh_card(self, env):
        # SB-2126: result cards print the PK score, so it is part of the stamp.
        level = {**MATCH, "match_status": "completed", "home_score": 2, "away_score": 2}
        env["match"] = level
        get(env)
        env["match"] = {**level, "home_penalty_score": 3, "away_penalty_score": 1}
        get(env)
        assert len(env["calls"]) == 2

    def test_each_day_a_table_stands_after_is_its_own_entry(self, env):
        get(env, template="fest-conference-story")
        get(env, template="fest-conference-story", through="2026-12-05")
        get(env, template="fest-conference-story", through="2026-12-06")
        assert len(env["calls"]) == 3

    def test_each_card_and_side_is_its_own_entry(self, env):
        get(env, template="fest")
        get(env, template="fest-post")
        get(env, template="fest-post", side="away")
        assert len(env["calls"]) == 3

    def test_keys_are_per_user(self):
        a = share_cards.cache_key("u-1", 1, "fest", None, "home", "s")
        b = share_cards.cache_key("u-2", 1, "fest", None, "home", "s")
        assert a != b
        assert a.startswith("mt:share-card:v2:u-1:1:fest:-:home:")

    def test_a_broken_cache_still_renders(self, env):
        env["cache"] = FakeCache(broken=True)
        r = get(env)
        assert r.status_code == 200
        assert r.content == PNG

    def test_no_cache_still_renders(self, env):
        env["cache"] = None
        assert get(env).status_code == 200


class TestFailures:
    def test_unknown_match_is_404_and_skips_the_renderer(self, env):
        env["match"] = None
        assert get(env).status_code == 404
        assert env["calls"] == []

    def test_a_failed_match_read_is_503(self, env):
        env["match"] = RuntimeError("db down")
        r = get(env)
        assert r.status_code == 503
        assert r.headers["retry-after"] == share_cards.RETRY_AFTER_SECONDS

    def test_not_deployed_is_503(self, env, monkeypatch):
        monkeypatch.delenv("CARD_RENDERER_URL")
        assert get(env).status_code == 503
        assert env["calls"] == []

    def test_the_pages_reason_comes_through(self, env):
        env["reply"] = (422, {"detail": "template-unavailable"})
        r = get(env, template="fest-motd")
        assert r.status_code == 422
        assert r.json()["detail"] == "template-unavailable"

    def test_a_renderer_timeout_is_504(self, env):
        env["reply"] = (504, {"detail": "render timed out"})
        assert get(env).status_code == 504

    def test_a_slow_renderer_is_504(self, env):
        env["reply"] = (0, httpx.ReadTimeout("slow"))
        assert get(env).status_code == 504

    def test_an_unreachable_renderer_is_503(self, env):
        env["reply"] = (0, httpx.ConnectError("refused"))
        assert get(env).status_code == 503

    def test_a_renderer_error_is_503_and_nothing_is_cached(self, env):
        env["reply"] = (503, {"detail": "renderer error"})
        assert get(env).status_code == 503
        assert env["cache"].data == {}

    def test_logged_out_is_refused(self, env):
        import app as app_module

        app_module.app.dependency_overrides.clear()
        r = env["client"].get(URL, params={"template": "fest"})
        assert r.status_code in (401, 403)
        assert env["calls"] == []
