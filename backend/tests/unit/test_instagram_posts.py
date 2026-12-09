"""Instagram posts of the owner's live-scored matches (SB-2017 feed, SB-2018
Stories): the Graph client over a fake Meta, the public card link, and the
poster over fakes."""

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

    async def test_a_reserve_stops_short_of_the_cap(self, meta):
        meta["quota"] = (90, 100)
        with pytest.raises(QuotaExhausted):
            await _client().publish_image("https://x/c.jpg", kind="story", reserve=10)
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

    async def fake_publish(self, image_url, caption=None, kind="feed", *, reserve=0):
        if state["publish_error"]:
            raise state["publish_error"]
        state["published"].append((image_url, caption, kind))
        state["reserve"] = reserve
        return "media-9"

    monkeypatch.setattr(InstagramClient, "publish_image", fake_publish)
    monkeypatch.setattr(instagram_posts, "_alert", lambda match_id, reason: state["alerts"].append(reason))
    # SB-2037: no database here; test_instagram_tags.py covers the tags.
    monkeypatch.setattr(instagram_posts, "match_tags", lambda match: state.get("tags"))
    return state


def _claimed(state) -> bool:
    return instagram_posts.POSTED_KEY.format(match_id=501) in state["cache"].data


HASHTAGS = ["mlsnextfest", "missingtable"]


async def _publish(hashtags=HASHTAGS):
    return await instagram_posts.publish_final(501, "user-token", hashtags)


class TestPublishFinal:
    """SB-2038: the final-score post goes out only from the preview sheet."""

    async def test_posts_the_fest_card_with_the_approved_hashtags(self, poster):
        assert await _publish() == "media-9"
        assert [r["template"] for r in poster["renders"]] == ["fest-post"]
        assert poster["renders"][0]["token"] == "user-token"
        assert poster["renders"][0]["mode"] == "result"
        (url, caption, kind) = poster["published"][0]
        assert "/api/share-cards/public/" in url and url.endswith(".jpg")
        assert kind == "feed"
        assert caption.splitlines()[0] == "⚽ IFA 3–1 Oakwood SC"
        assert "missingtable.com" in caption
        assert caption.splitlines()[-1] == "#mlsnextfest #missingtable"
        assert _claimed(poster)

    async def test_the_scorer_can_post_with_no_hashtags(self, poster):
        await _publish([])
        (_url, caption, _kind) = poster["published"][0]
        assert "#" not in caption

    async def test_a_match_posts_once(self, poster):
        await _publish()
        with pytest.raises(instagram_posts.FinalPostError) as e:
            await _publish()
        assert e.value.status == 409
        assert len(poster["published"]) == 1

    async def test_non_fest_match_falls_back_to_the_stadium_card(self, poster):
        poster["refuse"] = {"fest-post"}
        await _publish()
        assert [r["template"] for r in poster["renders"]] == ["fest-post", "stadium"]
        assert len(poster["published"]) == 1

    async def test_failure_tells_the_scorer_and_frees_the_match_for_a_retry(self, poster):
        poster["publish_error"] = InstagramError("HTTP 400: bad image")
        with pytest.raises(instagram_posts.FinalPostError) as e:
            await _publish()
        assert e.value.status == 502 and "HTTP 400" not in e.value.message
        assert not _claimed(poster)

        poster["publish_error"] = None
        await _publish()
        assert len(poster["published"]) == 1

    async def test_quota_is_a_429(self, poster):
        poster["publish_error"] = QuotaExhausted("used up")
        with pytest.raises(instagram_posts.FinalPostError) as e:
            await _publish()
        assert e.value.status == 429 and not _claimed(poster)

    async def test_a_card_nobody_can_draw(self, poster):
        poster["refuse"] = {"fest-post", "stadium"}
        with pytest.raises(instagram_posts.FinalPostError) as e:
            await _publish()
        assert e.value.status == 502
        assert not poster["published"] and not _claimed(poster)

    async def test_a_test_match_never_posts(self, poster):
        poster["match"]["is_test"] = True
        with pytest.raises(instagram_posts.FinalPostError):
            await _publish()
        assert not poster["published"] and not _claimed(poster)

    async def test_switched_off_does_nothing(self, poster, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        with pytest.raises(instagram_posts.FinalPostError) as e:
            await _publish()
        assert e.value.status == 503
        assert not poster["renders"] and not poster["published"]

    async def test_mentions_ride_only_when_switched_on(self, poster, monkeypatch):
        from services.instagram_tags import PostTags

        poster["tags"] = PostTags(hashtags=["x"], mentions=["ifanewengland"])
        monkeypatch.setenv("INSTAGRAM_MENTIONS_ENABLED", "true")
        await _publish(["mlsnextfest"])
        (_url, caption, _kind) = poster["published"][0]
        assert caption.splitlines()[-2:] == ["@ifanewengland", "#mlsnextfest"]

    async def test_mentions_off_by_default(self, poster, monkeypatch):
        from services.instagram_tags import PostTags

        monkeypatch.delenv("INSTAGRAM_MENTIONS_ENABLED", raising=False)
        poster["tags"] = PostTags(hashtags=["x"], mentions=["ifanewengland"])
        await _publish(["mlsnextfest"])
        assert "@" not in poster["published"][0][1]

    def test_gate_is_the_scorer(self, poster):
        assert instagram_posts.should_post("tom")
        assert not instagram_posts.should_post("ann")


class TestFinalDraft:
    def test_draft_has_caption_suggestion_and_card_order(self, poster, monkeypatch):
        from services.instagram_tags import PostTags

        monkeypatch.delenv("INSTAGRAM_MENTIONS_ENABLED", raising=False)
        poster["tags"] = PostTags(hashtags=["mlsnextfest", "missingtable"], mentions=["ifanewengland"])
        draft = instagram_posts.final_draft(poster["match"])
        assert draft["caption"].splitlines()[0] == "⚽ IFA 3–1 Oakwood SC"
        assert "#" not in draft["caption"]
        assert draft["hashtags"] == ["mlsnextfest", "missingtable"]
        assert draft["mentions"] == [] and draft["mentions_enabled"] is False
        assert draft["templates"] == ["fest-post", "stadium"]
        assert draft["posted"] is False

    def test_draft_shows_mentions_when_on(self, poster, monkeypatch):
        from services.instagram_tags import PostTags

        monkeypatch.setenv("INSTAGRAM_MENTIONS_ENABLED", "true")
        poster["tags"] = PostTags(hashtags=[], mentions=["ifanewengland"])
        assert instagram_posts.final_draft(poster["match"])["mentions"] == ["ifanewengland"]

    async def test_final_state_after_posting(self, poster):
        assert instagram_posts.final_state(501, "tom") == {"available": True, "posted": False}
        await _publish()
        assert instagram_posts.final_state(501, "tom") == {"available": True, "posted": True}
        assert instagram_posts.final_state(501, "ann") == {"available": False, "posted": False}


def _story_claimed(state, moment) -> bool:
    return instagram_posts.STORY_KEY.format(match_id=501, moment=moment) in state["cache"].data


class TestStories:
    """SB-2018: kickoff, goals and half-time of a Fest match as Stories."""

    @pytest.fixture(autouse=True)
    def _switched_on(self, poster):
        instagram_posts.set_stories(501, True)

    async def test_kickoff_is_the_matchup_on_the_story_card(self, poster):
        await instagram_posts.post_story_task(501, "user-token", "kickoff")
        (render,) = poster["renders"]
        assert render["template"] == "fest" and render["mode"] == "preview" and render["token"] == "user-token"
        ((url, caption, kind),) = poster["published"]
        assert kind == "story" and caption is None and url.endswith(".jpg")
        assert poster["reserve"] == instagram_posts.STORY_QUOTA_RESERVE
        assert _story_claimed(poster, "kickoff")

    async def test_halftime_shows_the_score_so_far(self, poster):
        await instagram_posts.post_story_task(501, "user-token", "halftime")
        assert poster["renders"][0]["mode"] == "result"
        assert len(poster["published"]) == 1

    async def test_each_goal_posts_once(self, poster):
        await instagram_posts.post_story_task(501, "t", "goal", goal_event_id=1)
        await instagram_posts.post_story_task(501, "t", "goal", goal_event_id=1)
        await instagram_posts.post_story_task(501, "t", "goal", goal_event_id=2)
        assert len(poster["published"]) == 2
        assert _story_claimed(poster, "goal:1") and _story_claimed(poster, "goal:2")

    async def test_a_goal_story_names_its_goal_for_the_card(self, poster):
        """SB-2097: the card is told which goal, to name its scorer and assist."""
        await instagram_posts.post_story_task(501, "t", "goal", goal_event_id=77)
        (render,) = poster["renders"]
        assert render["mode"] == "result" and render["goal"] == 77

    async def test_kickoff_and_halftime_name_no_goal(self, poster):
        await instagram_posts.post_story_task(501, "t", "kickoff")
        await instagram_posts.post_story_task(501, "t", "halftime")
        assert all("goal" not in r for r in poster["renders"])

    async def test_an_undone_goal_never_posts(self, poster, monkeypatch):
        slept = []

        async def fake_sleep(seconds):
            slept.append(seconds)

        monkeypatch.setattr(instagram_posts.asyncio, "sleep", fake_sleep)
        await instagram_posts.post_story_task(501, "t", "goal", goal_event_id=1, still_stands=lambda: False, delay=45)
        assert slept == [45]
        assert not poster["renders"] and not poster["published"] and not poster["alerts"]
        assert not _story_claimed(poster, "goal:1")

    async def test_a_goal_that_stands_posts_after_the_wait(self, poster, monkeypatch):
        async def fake_sleep(seconds):
            pass

        monkeypatch.setattr(instagram_posts.asyncio, "sleep", fake_sleep)
        await instagram_posts.post_story_task(501, "t", "goal", goal_event_id=1, still_stands=lambda: True, delay=45)
        assert len(poster["published"]) == 1

    async def test_a_match_with_no_story_card_is_quietly_skipped(self, poster):
        poster["refuse"] = {"fest"}
        await instagram_posts.post_story_task(501, "t", "kickoff")
        assert not poster["published"] and not poster["alerts"]

    async def test_the_reserve_holds_stories_back_without_an_alert(self, poster):
        poster["publish_error"] = QuotaExhausted("cap")
        await instagram_posts.post_story_task(501, "t", "halftime")
        assert not poster["alerts"]
        assert not _story_claimed(poster, "halftime")

    async def test_failure_alerts_and_frees_the_moment(self, poster):
        poster["publish_error"] = InstagramError("HTTP 400: bad image")
        await instagram_posts.post_story_task(501, "t", "kickoff")
        assert poster["alerts"] == ["The kickoff Story did not post: HTTP 400: bad image"]
        assert not _story_claimed(poster, "kickoff")

    async def test_a_test_match_never_posts(self, poster):
        poster["match"]["is_test"] = True
        await instagram_posts.post_story_task(501, "t", "kickoff")
        assert not poster["published"] and not poster["alerts"]

    async def test_switched_off_does_nothing(self, poster, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        await instagram_posts.post_story_task(501, "t", "kickoff")
        assert not poster["renders"]


class TestStoriesSwitch:
    """SB-2021: Stories are off per match until the scorer turns them on."""

    async def test_off_by_default(self, poster):
        assert not instagram_posts.stories_on(501)
        await instagram_posts.post_story_task(501, "t", "kickoff")
        assert not poster["renders"] and not poster["published"]

    async def test_turned_on_then_off(self, poster):
        instagram_posts.set_stories(501, True)
        assert instagram_posts.stories_on(501)
        instagram_posts.set_stories(501, False)
        assert not instagram_posts.stories_on(501)

    async def test_switched_off_during_the_goal_wait_cancels_it(self, poster, monkeypatch):
        instagram_posts.set_stories(501, True)

        async def scorer_turns_it_off(seconds):
            instagram_posts.set_stories(501, False)

        monkeypatch.setattr(instagram_posts.asyncio, "sleep", scorer_turns_it_off)
        await instagram_posts.post_story_task(501, "t", "goal", goal_event_id=1, still_stands=lambda: True, delay=45)
        assert not poster["published"]

    def test_only_a_listed_scorer_sees_the_switch(self, poster):
        instagram_posts.set_stories(501, True)
        assert instagram_posts.stories_state(501, "tom") == {"available": True, "enabled": True}
        assert instagram_posts.stories_state(501, "ann") == {"available": False, "enabled": False}

    def test_no_cache_reads_as_off_and_refuses_to_switch(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        assert not instagram_posts.stories_on(501)
        with pytest.raises(RuntimeError):
            instagram_posts.set_stories(501, True)


class TestStoriesSwitchEndpoint:
    def _put(self, monkeypatch, scorer, enabled=True, cache=None):
        from unittest.mock import patch

        from app import app
        from auth import require_match_management_permission

        monkeypatch.setattr(share_cards, "get_cache", lambda: cache)
        app.dependency_overrides[require_match_management_permission] = lambda: {
            "user_id": scorer,
            "id": scorer,
            "username": scorer,
            "role": "admin",
        }
        try:
            with patch("app.match_dao") as match_dao, patch("app.auth_manager") as auth:
                match_dao.get_match_by_id.return_value = dict(TestLiveClockQueuesThePost.LIVE)
                auth.can_edit_match.return_value = True
                return TestClient(app).put("/api/matches/7/live/instagram-stories", json={"enabled": enabled})
        finally:
            app.dependency_overrides.clear()

    @pytest.fixture(autouse=True)
    def _on(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
        monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
        monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
        monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")

    def test_the_owner_turns_it_on_and_off(self, monkeypatch):
        cache = FakeCache()
        r = self._put(monkeypatch, "tom", True, cache)
        assert r.status_code == 200 and r.json() == {"available": True, "enabled": True}
        assert instagram_posts.STORIES_KEY.format(match_id=7) in cache.data
        r = self._put(monkeypatch, "tom", False, cache)
        assert r.json() == {"available": True, "enabled": False}

    def test_anyone_else_is_refused(self, monkeypatch):
        cache = FakeCache()
        r = self._put(monkeypatch, "ann", True, cache)
        assert r.status_code == 403
        assert not cache.data

    def test_no_cache_is_503_without_details(self, monkeypatch):
        r = self._put(monkeypatch, "tom", True, None)
        assert r.status_code == 503
        assert "cache" not in r.json()["detail"].lower()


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
    """Kickoff and half-time queue Stories for a listed scorer. end_match posts
    nothing: the final post waits for the preview sheet (SB-2038)."""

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

    def _clock(self, monkeypatch, action, scorer, **match):
        from unittest.mock import patch

        from app import app
        from auth import require_match_management_permission

        queued = []

        async def fake_story(match_id, token, moment, **kwargs):
            queued.append((match_id, token, moment))

        async def fake_publish(*args, **kwargs):
            queued.append(("published", args))

        monkeypatch.setattr(instagram_posts, "publish_final", fake_publish)
        monkeypatch.setattr(instagram_posts, "post_story_task", fake_story)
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
                match_dao.get_match_by_id.return_value = {**self.LIVE, **match}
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

    def test_ending_a_match_posts_nothing_without_a_preview(self, monkeypatch):
        assert self._clock(monkeypatch, "end_match", "tom") == []

    def test_another_scorer_does_not(self, monkeypatch):
        assert self._clock(monkeypatch, "end_match", "ann") == []

    def test_kickoff_queues_a_story(self, monkeypatch):
        queued = self._clock(monkeypatch, "start_first_half", "tom", kickoff_time=None, match_status="scheduled")
        assert queued == [(7, "scorer-token", "kickoff")]

    def test_halftime_queues_a_story(self, monkeypatch):
        assert self._clock(monkeypatch, "start_halftime", "tom") == [(7, "scorer-token", "halftime")]

    def test_second_half_does_not(self, monkeypatch):
        assert self._clock(monkeypatch, "start_second_half", "tom") == []

    def test_another_scorer_kickoff_does_not(self, monkeypatch):
        assert self._clock(monkeypatch, "start_first_half", "ann", kickoff_time=None, match_status="scheduled") == []


class TestFinalEndpoints:
    """SB-2038: GET the preview, POST what the scorer approved."""

    def _call(self, monkeypatch, method, scorer, json=None, publish=None):
        from unittest.mock import patch

        from app import app
        from auth import require_match_management_permission

        calls = []

        async def fake_publish(match_id, token, hashtags):
            calls.append((match_id, token, hashtags))
            if publish:
                raise publish
            return "media-1"

        monkeypatch.setattr(instagram_posts, "publish_final", fake_publish)
        monkeypatch.setattr(
            instagram_posts, "final_draft", lambda m: {"hashtags": ["missingtable"], "match_id": m["id"]}
        )
        app.dependency_overrides[require_match_management_permission] = lambda: {
            "user_id": scorer,
            "id": scorer,
            "role": "admin",
        }
        try:
            with patch("app.match_dao") as match_dao, patch("app.auth_manager") as auth:
                match_dao.get_match_by_id.return_value = {"id": 7, "home_team_id": 1, "away_team_id": 2}
                auth.can_edit_match.return_value = True
                client = TestClient(app)
                r = client.request(
                    method,
                    "/api/matches/7/live/instagram-final",
                    json=json,
                    headers={"Authorization": "Bearer scorer-token"},
                )
        finally:
            app.dependency_overrides.clear()
        return r, calls

    @pytest.fixture(autouse=True)
    def _on(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
        monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
        monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
        monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")

    def test_get_is_the_draft(self, monkeypatch):
        r, _ = self._call(monkeypatch, "GET", "tom")
        assert r.status_code == 200 and r.json()["hashtags"] == ["missingtable"]

    def test_post_publishes_the_edited_hashtags_as_the_scorer(self, monkeypatch):
        r, calls = self._call(monkeypatch, "POST", "tom", json={"hashtags": "#ifa, MLSNext ifa"})
        assert r.status_code == 200 and r.json() == {"posted": True, "media_id": "media-1"}
        assert calls == [(7, "scorer-token", ["ifa", "MLSNext"])]

    def test_bad_hashtag_is_422_and_nothing_posts(self, monkeypatch):
        r, calls = self._call(monkeypatch, "POST", "tom", json={"hashtags": ["mls-next"]})
        assert r.status_code == 422 and "letters, digits" in r.json()["detail"]
        assert calls == []

    def test_a_publish_failure_is_its_status_and_message(self, monkeypatch):
        err = instagram_posts.FinalPostError(409, "This match is already on Instagram.")
        r, _ = self._call(monkeypatch, "POST", "tom", json={"hashtags": []}, publish=err)
        assert r.status_code == 409 and r.json()["detail"] == "This match is already on Instagram."

    def test_another_scorer_is_refused(self, monkeypatch):
        r, calls = self._call(monkeypatch, "POST", "ann", json={"hashtags": []})
        assert r.status_code == 403 and calls == []
        assert self._call(monkeypatch, "GET", "ann")[0].status_code == 403


class TestLiveGoalQueuesTheStory:
    """A listed scorer's goal queues a delayed Story keyed by the goal's event."""

    def _goal(self, monkeypatch, scorer):
        from unittest.mock import patch

        from app import app
        from auth import require_match_management_permission

        queued = []

        async def fake_story(match_id, token, moment, **kwargs):
            queued.append((match_id, token, moment, kwargs))

        monkeypatch.setattr(instagram_posts, "post_story_task", fake_story)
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
                patch("app.match_event_dao") as events,
                patch("app.player_stats_dao"),
                patch("app.auth_manager") as auth,
            ):
                match_dao.get_match_by_id.return_value = dict(TestLiveClockQueuesThePost.LIVE)
                match_dao.update_match_score.return_value = {"match_id": 7}
                events.create_event.return_value = {"id": 55}
                events.get_event_by_id.return_value = {"id": 55, "is_deleted": True}
                auth.can_edit_match.return_value = True
                r = TestClient(app).post(
                    "/api/matches/7/live/goal",
                    json={"team_id": 1, "player_name": "#9"},
                    headers={"Authorization": "Bearer scorer-token"},
                )
                assert r.status_code == 200, r.text
                # The undo check reads the event when the task runs, not now.
                stands = [q[3]["still_stands"]() for q in queued]
        finally:
            app.dependency_overrides.clear()
        return queued, stands

    @pytest.fixture(autouse=True)
    def _on(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
        monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
        monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
        monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")

    def test_the_owners_goal_queues_a_delayed_story(self, monkeypatch):
        queued, stands = self._goal(monkeypatch, "tom")
        ((match_id, token, moment, kwargs),) = queued
        assert (match_id, token, moment) == (7, "scorer-token", "goal")
        assert kwargs["goal_event_id"] == 55
        assert kwargs["delay"] == instagram_posts.GOAL_STORY_DELAY_SECONDS
        assert stands == [False]  # the fake event was undone

    def test_another_scorers_goal_does_not(self, monkeypatch):
        queued, _ = self._goal(monkeypatch, "ann")
        assert queued == []
