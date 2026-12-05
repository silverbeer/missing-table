"""Instagram posts of the owner's live-scored matches (SB-2017): the Graph
client over a fake Meta, the public card link, and the poster over fakes."""

from __future__ import annotations

import io

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from api import share_cards
from notifications import instagram_posts
from services import instagram
from services.instagram import InstagramClient, InstagramConfig, InstagramError, QuotaExhausted

pytestmark = [pytest.mark.unit, pytest.mark.backend]

TOKEN = "EAA-secret-token"
CONFIG = InstagramConfig(enabled=True, access_token=TOKEN, ig_user_id="1784", poster_user_ids=frozenset({"tom"}))
FEST_MATCH = {
    "id": 501,
    "home_team_name": "IFA",
    "away_team_name": "Oakwood SC",
    "home_score": 3,
    "away_score": 1,
    "age_group_name": "U15",
    "tournament_group": "Showcase · Group 12",
    "tournament_round": "group_stage",
    "league_name": "Homegrown",
}


def _png(rgba=(10, 20, 30, 128)) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (4, 4), rgba).save(out, format="PNG")
    return out.getvalue()


class FakeCache:
    def __init__(self):
        self.data: dict[str, bytes] = {}
        self.ttls: dict[str, int] = {}

    def get(self, key):
        return self.data.get(key)

    def setex(self, key, ttl, value):
        self.data[key] = value
        self.ttls[key] = ttl

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.data:
            return None
        self.data[key] = value
        self.ttls[key] = ex
        return True

    def delete(self, key):
        self.data.pop(key, None)


# ── config ─────────────────────────────────────────────────────────────────


class TestConfig:
    def test_off_unless_enabled(self, monkeypatch):
        monkeypatch.delenv("INSTAGRAM_POSTING_ENABLED", raising=False)
        monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
        monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
        monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")
        assert not InstagramConfig.from_env().posts_for("tom")

    def test_posts_only_for_listed_scorers(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
        monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
        monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
        monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", " tom , ann ")
        config = InstagramConfig.from_env()
        assert config.posts_for("tom") and config.posts_for("ann")
        assert not config.posts_for("someone-else")
        assert not config.posts_for(None)

    def test_enabled_without_a_token_does_not_post(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
        monkeypatch.delenv("INSTAGRAM_ACCESS_TOKEN", raising=False)
        monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
        monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")
        assert not InstagramConfig.from_env().posts_for("tom")


# ── Graph client ───────────────────────────────────────────────────────────


@pytest.fixture
def meta(monkeypatch):
    """A fake Graph API. Steer it through state; read the calls it saw."""
    state = {"quota": (0, 100), "statuses": ["IN_PROGRESS", "FINISHED"], "calls": [], "fail": {}}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = (
            dict(request.url.params) if request.method == "GET" else dict(httpx.QueryParams(request.content.decode()))
        )
        state["calls"].append((request.method, path, params))
        for fragment, (status, body) in state["fail"].items():
            if fragment in path:
                return httpx.Response(status, json=body)
        if path.endswith("/content_publishing_limit"):
            used, total = state["quota"]
            return httpx.Response(200, json={"data": [{"quota_usage": used, "config": {"quota_total": total}}]})
        if path.endswith("/media"):
            return httpx.Response(200, json={"id": "container-1"})
        if path.endswith("/container-1"):
            return httpx.Response(200, json={"status_code": state["statuses"].pop(0)})
        if path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "media-9"})
        return httpx.Response(404, json={"error": {"message": "unknown"}})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        instagram.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    return state


def _client():
    return InstagramClient(CONFIG, poll_interval=0)


class TestPublish:
    async def test_feed_post_creates_waits_and_publishes(self, meta):
        media = await _client().publish_image("https://x/card.jpg", "IFA 3–1 Oakwood")
        assert media == "media-9"
        create = next(c for c in meta["calls"] if c[1].endswith("/media"))
        assert create[2]["image_url"] == "https://x/card.jpg"
        assert create[2]["caption"] == "IFA 3–1 Oakwood"
        assert "media_type" not in create[2]
        publish = next(c for c in meta["calls"] if c[1].endswith("/media_publish"))
        assert publish[2]["creation_id"] == "container-1"

    async def test_story_has_media_type_and_no_caption(self, meta):
        await _client().publish_image("https://x/card.jpg", "ignored", kind="story")
        create = next(c for c in meta["calls"] if c[1].endswith("/media"))
        assert create[2]["media_type"] == "STORIES"
        assert "caption" not in create[2]

    async def test_no_quota_left_publishes_nothing(self, meta):
        meta["quota"] = (100, 100)
        with pytest.raises(QuotaExhausted):
            await _client().publish_image("https://x/card.jpg", "c")
        assert not any(c[1].endswith("/media") for c in meta["calls"])

    async def test_unknown_quota_still_publishes(self, meta):
        meta["fail"]["content_publishing_limit"] = (500, {"error": {"message": "oops"}})
        assert await _client().publish_image("https://x/card.jpg", "c") == "media-9"

    async def test_container_error_stops_before_publish(self, meta):
        meta["statuses"] = ["ERROR"]
        with pytest.raises(InstagramError, match="ERROR"):
            await _client().publish_image("https://x/card.jpg", "c")
        assert not any(c[1].endswith("/media_publish") for c in meta["calls"])

    async def test_meta_error_names_the_problem_not_the_token(self, meta):
        meta["fail"]["/media"] = (400, {"error": {"message": "Only photo or video can be accepted", "code": 9004}})
        with pytest.raises(InstagramError) as exc:
            await _client().publish_image("https://x/card.png", "c")
        assert "Only photo or video" in str(exc.value)
        assert TOKEN not in str(exc.value)


# ── the public card link ───────────────────────────────────────────────────


class TestPublicCard:
    def test_png_becomes_an_opaque_jpeg(self):
        jpeg = share_cards.png_to_jpeg(_png())
        assert jpeg[:3] == b"\xff\xd8\xff"
        with Image.open(io.BytesIO(jpeg)) as img:
            assert img.mode == "RGB"

    def test_parked_card_is_served_without_a_login_then_expires(self, monkeypatch):
        import app as app_module

        cache = FakeCache()
        monkeypatch.setattr(share_cards, "get_cache", lambda: cache)
        monkeypatch.setenv("APP_BASE_URL", "https://missingtable.com")
        monkeypatch.delenv("PUBLIC_API_BASE_URL", raising=False)
        url = share_cards.stash_public_card(b"\xff\xd8\xffjpeg")
        assert url.startswith("https://missingtable.com/api/share-cards/public/") and url.endswith(".jpg")
        key = next(iter(cache.ttls))
        assert cache.ttls[key] == share_cards.PUBLIC_CARD_TTL_SECONDS

        client = TestClient(app_module.app)
        path = url.removeprefix("https://missingtable.com")
        r = client.get(path)
        assert r.status_code == 200
        assert r.headers["content-type"] == "image/jpeg"
        assert r.content == b"\xff\xd8\xffjpeg"

        cache.data.clear()  # the hour is up
        assert client.get(path).status_code == 404

    def test_unknown_key_is_404(self, monkeypatch):
        import app as app_module

        monkeypatch.setattr(share_cards, "get_cache", lambda: FakeCache())
        assert TestClient(app_module.app).get("/api/share-cards/public/nope.jpg").status_code == 404

    def test_no_cache_means_no_link(self, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(RuntimeError):
            share_cards.stash_public_card(b"jpeg")


# ── the poster ─────────────────────────────────────────────────────────────


@pytest.fixture
def poster(monkeypatch):
    state = {
        "cache": FakeCache(),
        "match": dict(FEST_MATCH),
        "renders": [],
        "refuse": set(),
        "published": [],
        "publish_error": None,
        "alerts": [],
    }
    monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
    monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")
    monkeypatch.setenv("CARD_RENDERER_URL", "http://renderer:8090")
    monkeypatch.setattr(share_cards, "get_cache", lambda: state["cache"])
    monkeypatch.setattr(share_cards, "get_match", lambda match_id: state["match"])

    async def fake_render(base, payload):
        state["renders"].append(payload)
        if payload["template"] in state["refuse"]:
            raise HTTPException(422, "Not a Fest match")
        return _png()

    monkeypatch.setattr(share_cards, "render_png", fake_render)

    async def fake_publish(self, image_url, caption=None, kind="feed"):
        if state["publish_error"]:
            raise state["publish_error"]
        state["published"].append((image_url, caption, kind))
        return "media-9"

    monkeypatch.setattr(InstagramClient, "publish_image", fake_publish)
    monkeypatch.setattr(instagram_posts, "_alert", lambda match_id, reason: state["alerts"].append(reason))
    return state


def _claimed(state) -> bool:
    return instagram_posts.POSTED_KEY.format(match_id=501) in state["cache"].data


class TestPoster:
    async def test_posts_the_fest_card_with_the_feed_caption(self, poster):
        await instagram_posts.post_final_task(501, "user-token")
        assert [r["template"] for r in poster["renders"]] == ["fest-post"]
        assert poster["renders"][0]["token"] == "user-token"
        assert poster["renders"][0]["mode"] == "result"
        (url, caption, kind) = poster["published"][0]
        assert "/api/share-cards/public/" in url and url.endswith(".jpg")
        assert kind == "feed"
        assert caption.splitlines()[0] == "⚽ IFA 3–1 Oakwood SC"
        assert "missingtable.com" in caption
        assert _claimed(poster)

    async def test_a_match_posts_once(self, poster):
        await instagram_posts.post_final_task(501, "user-token")
        await instagram_posts.post_final_task(501, "user-token")
        assert len(poster["published"]) == 1

    async def test_non_fest_match_falls_back_to_the_stadium_card(self, poster):
        poster["refuse"] = {"fest-post"}
        await instagram_posts.post_final_task(501, "user-token")
        assert [r["template"] for r in poster["renders"]] == ["fest-post", "stadium"]
        assert len(poster["published"]) == 1

    async def test_failure_alerts_and_frees_the_match_for_a_retry(self, poster):
        poster["publish_error"] = InstagramError("HTTP 400: bad image")
        await instagram_posts.post_final_task(501, "user-token")
        assert poster["alerts"] == ["HTTP 400: bad image"]
        assert not _claimed(poster)

        poster["publish_error"] = None
        await instagram_posts.post_final_task(501, "user-token")
        assert len(poster["published"]) == 1

    async def test_a_card_nobody_can_draw_alerts(self, poster):
        poster["refuse"] = {"fest-post", "stadium"}
        await instagram_posts.post_final_task(501, "user-token")
        assert not poster["published"]
        assert poster["alerts"] and "422" in poster["alerts"][0]
        assert not _claimed(poster)

    async def test_a_test_match_never_posts(self, poster):
        poster["match"]["is_test"] = True
        await instagram_posts.post_final_task(501, "user-token")
        assert not poster["published"] and not poster["alerts"]

    async def test_switched_off_does_nothing(self, poster, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        await instagram_posts.post_final_task(501, "user-token")
        assert not poster["renders"] and not poster["published"]

    def test_gate_is_the_scorer(self, poster):
        assert instagram_posts.should_post("tom")
        assert not instagram_posts.should_post("ann")


class TestAlertRoute:
    def test_failure_kind_routes_to_the_admin_channel(self):
        import tomllib
        from pathlib import Path

        config = tomllib.loads(
            (Path(__file__).parents[3] / "helm/missing-table/files/sb-notify/config.toml").read_text()
        )
        routes = [r for r in config["routes"] if instagram_posts.FAILED_KIND in r["match"].get("kind", [])]
        assert routes and routes[0]["sinks"] == ["slack-mt-admin"]


def test_caption_needs_a_score():
    assert instagram_posts.build_caption({"id": 1, "home_score": None, "away_score": None}) is None


class TestLiveClockQueuesThePost:
    """end_match by a listed scorer queues the post with their token; nobody else's does."""

    LIVE = {
        "id": 7,
        "home_team_id": 1,
        "away_team_id": 2,
        "home_score": 2,
        "away_score": 0,
        "match_status": "live",
        "kickoff_time": "2026-12-05T13:00:00+00:00",
        "match_end_time": None,
    }

    def _clock(self, monkeypatch, action, scorer):
        from unittest.mock import patch

        from app import app
        from auth import require_match_management_permission

        queued = []

        async def fake_post(match_id, token):
            queued.append((match_id, token))

        monkeypatch.setattr(instagram_posts, "post_final_task", fake_post)
        monkeypatch.setattr("app.notify_event_task", lambda *a, **k: None)
        app.dependency_overrides[require_match_management_permission] = lambda: {
            "user_id": scorer,
            "id": scorer,
            "username": scorer,
            "role": "admin",
        }
        try:
            with (
                patch("app.match_dao") as match_dao,
                patch("app.match_event_dao"),
                patch("app.player_stats_dao"),
                patch("app.lineup_dao"),
                patch("app.auth_manager") as auth,
            ):
                match_dao.get_match_by_id.return_value = dict(self.LIVE)
                match_dao.update_match_clock.return_value = {"match_id": 7}
                match_dao.get_live_match_state.return_value = {"match_id": 7}
                auth.can_edit_match.return_value = True
                r = TestClient(app).post(
                    "/api/matches/7/live/clock",
                    json={"action": action},
                    headers={"Authorization": "Bearer scorer-token"},
                )
        finally:
            app.dependency_overrides.clear()
        assert r.status_code == 200
        return queued

    @pytest.fixture(autouse=True)
    def _on(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
        monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
        monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
        monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")

    def test_the_owner_ending_a_match_queues_it(self, monkeypatch):
        assert self._clock(monkeypatch, "end_match", "tom") == [(7, "scorer-token")]

    def test_another_scorer_does_not(self, monkeypatch):
        assert self._clock(monkeypatch, "end_match", "ann") == []

    def test_halftime_does_not(self, monkeypatch):
        assert self._clock(monkeypatch, "start_halftime", "tom") == []
