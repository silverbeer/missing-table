"""The Match of the Day card posted to the Instagram Story by hand (SB-2082):
the poster over fakes, and the two endpoints."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import share_cards
from notifications import instagram_posts
from services.instagram import InstagramClient, InstagramError, QuotaExhausted
from tests.unit.test_instagram_day import ADMIN, MANAGER, FakeCache, _png, on  # noqa: F401  (fixture)

pytestmark = [pytest.mark.unit, pytest.mark.backend]

NOW = "2026-12-08T15:00:00+00:00"
MATCH = {"id": 501, "tournament_id": 9, "match_date": "2026-12-08", "is_test": False}
PICK = {"match": {"id": 501}, "age_group_id": 4, "stage": "ga_cup_qualifier"}


@pytest.fixture
def poster(monkeypatch, on):  # noqa: F811
    state = {"cache": FakeCache(), "renders": [], "refuse": None, "published": [], "publish_error": None}
    monkeypatch.setenv("CARD_RENDERER_URL", "http://renderer:8090")
    monkeypatch.setattr(share_cards, "get_cache", lambda: state["cache"])

    async def fake_render(base, payload):
        state["renders"].append(payload)
        if state["refuse"]:
            raise HTTPException(state["refuse"], "no card")
        return _png()

    monkeypatch.setattr(share_cards, "render_png", fake_render)

    async def fake_publish(self, image_url, caption=None, kind="feed", *, reserve=0):
        if state["publish_error"]:
            raise state["publish_error"]
        state["published"].append((image_url, caption, kind, reserve))
        return "media-1"

    monkeypatch.setattr(InstagramClient, "publish_image", fake_publish)
    return state


async def _post():
    return await instagram_posts.post_motd_story(501, "user-token", NOW)


class TestPostMotdStory:
    async def test_draws_the_motd_card_as_the_admin_and_posts_a_story(self, poster):
        assert await _post() == "media-1"
        assert poster["renders"] == [{"match_id": 501, "template": "fest-motd", "side": "home", "token": "user-token"}]
        (_url, caption, kind, reserve) = poster["published"][0]
        # A Story takes no caption; it leaves the final-score posts their reserve.
        assert caption is None
        assert kind == "story"
        assert reserve == instagram_posts.STORY_QUOTA_RESERVE

    async def test_records_when_it_posted(self, poster):
        await _post()
        assert instagram_posts.motd_story_posted_at(501) == NOW

    async def test_posts_once(self, poster):
        await _post()
        with pytest.raises(instagram_posts.MotdPostError) as e:
            await _post()
        assert e.value.status == 409
        assert len(poster["published"]) == 1

    async def test_a_card_the_page_will_not_draw_is_not_a_motd(self, poster):
        poster["refuse"] = 422
        with pytest.raises(instagram_posts.MotdPostError) as e:
            await _post()
        assert e.value.status == 404
        assert instagram_posts.motd_story_posted_at(501) is None

    async def test_a_render_failure_releases_the_claim(self, poster):
        poster["refuse"] = 504
        with pytest.raises(instagram_posts.MotdPostError) as e:
            await _post()
        assert e.value.status == 502
        poster["refuse"] = None
        assert await _post() == "media-1"

    async def test_near_the_daily_limit_is_429_and_can_be_retried(self, poster):
        poster["publish_error"] = QuotaExhausted("reserve")
        with pytest.raises(instagram_posts.MotdPostError) as e:
            await _post()
        assert e.value.status == 429
        assert instagram_posts.motd_story_posted_at(501) is None

    async def test_instagram_refusing_is_502(self, poster):
        poster["publish_error"] = InstagramError("bad image")
        with pytest.raises(instagram_posts.MotdPostError) as e:
            await _post()
        assert e.value.status == 502
        assert instagram_posts.motd_story_posted_at(501) is None

    async def test_without_redis_nothing_posts(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(instagram_posts.MotdPostError) as e:
            await _post()
        assert e.value.status == 503
        assert poster["renders"] == []


class TestEndpoints:
    def _call(self, monkeypatch, user, method, *, match=MATCH, picks=(PICK,), error=None, posted_at=None):
        from app import app
        from auth import get_current_user_required

        calls = {}

        async def fake_post(match_id, token, now_iso):
            calls.update(match_id=match_id, token=token)
            if error:
                raise error
            return "media-1"

        monkeypatch.setattr(instagram_posts, "post_motd_story", fake_post)
        monkeypatch.setattr(instagram_posts, "motd_story_posted_at", lambda mid: posted_at)
        monkeypatch.setattr("app._visible_tournament_or_404", lambda tid, user: {"id": tid})
        app.dependency_overrides[get_current_user_required] = lambda: user
        try:
            with patch("app.match_dao") as mdao, patch("app.motd_dao") as motd:
                mdao.get_match_by_id.return_value = match
                motd.list_for_day.return_value = list(picks)
                client = TestClient(app)
                url = "/api/matches/501/instagram-motd-story"
                headers = {"Authorization": "Bearer user-token"}
                r = client.get(url, headers=headers) if method == "GET" else client.post(url, headers=headers)
                calls["list_for_day"] = motd.list_for_day.call_args
        finally:
            app.dependency_overrides.clear()
        return r, calls

    def test_an_admin_sees_the_button_on_a_motd(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "GET")
        assert r.status_code == 200
        assert r.json() == {"available": True, "posted_at": None}
        assert calls["list_for_day"].args == (9, "2026-12-08")

    def test_says_when_it_already_posted(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", posted_at=NOW)
        assert r.json() == {"available": True, "posted_at": NOW}

    def test_anyone_else_sees_no_button(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, MANAGER, "GET")
        assert r.json() == {"available": False, "posted_at": None}

    def test_no_button_while_instagram_is_off(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        r, _ = self._call(monkeypatch, ADMIN, "GET")
        assert r.json()["available"] is False

    def test_no_button_on_a_match_that_is_not_a_motd(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", picks=({"match": {"id": 777}},))
        assert r.json()["available"] is False

    def test_no_button_on_a_test_match(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", match={**MATCH, "is_test": True})
        assert r.json()["available"] is False

    def test_an_admin_posts_it(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST")
        assert r.status_code == 200
        assert r.json()["media_id"] == "media-1"
        assert r.json()["posted_at"]
        # Drawn as the caller.
        assert calls["match_id"] == 501 and calls["token"] == "user-token"

    def test_anyone_else_is_403(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, MANAGER, "POST")
        assert r.status_code == 403
        assert "match_id" not in calls

    def test_not_a_motd_is_404(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST", picks=())
        assert r.status_code == 404
        assert "match_id" not in calls

    def test_the_posters_reason_comes_through(self, monkeypatch, on):  # noqa: F811
        err = instagram_posts.MotdPostError(409, "This Match of the Day is already on the Story.")
        r, _ = self._call(monkeypatch, ADMIN, "POST", error=err)
        assert r.status_code == 409
        assert r.json()["detail"] == "This Match of the Day is already on the Story."
