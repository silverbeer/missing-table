"""Any Fest match's preview or result card posted to the Instagram Story by
hand (SB-2099): the poster over fakes, and the two endpoints."""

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

NOW = "2026-12-09T15:00:00+00:00"
# The default fixture: a scraped Fest match, scheduled, no score yet.
MATCH = {
    "id": 501,
    "tournament_id": 9,
    "tournament_name": "2026 MLS NEXT Fest",
    "match_date": "2026-12-09",
    "is_test": False,
    "home_score": None,
    "away_score": None,
}
SCORED = {**MATCH, "home_score": 2, "away_score": 0}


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


async def _post(mode="preview"):
    return await instagram_posts.post_match_story(501, mode, "user-token", NOW)


class TestPure:
    def test_fest_is_read_from_the_tournament_name(self):
        assert instagram_posts.is_fest_match(MATCH)
        assert not instagram_posts.is_fest_match({**MATCH, "tournament_name": "GA Cup"})
        assert not instagram_posts.is_fest_match({**MATCH, "tournament_name": None})
        assert not instagram_posts.is_fest_match(None)

    def test_absent_score_is_not_a_score(self):
        assert not instagram_posts.has_score(MATCH)
        assert not instagram_posts.has_score({**MATCH, "home_score": 1})
        # 0-0 is a score.
        assert instagram_posts.has_score({**MATCH, "home_score": 0, "away_score": 0})


class TestPostMatchStory:
    @pytest.mark.parametrize("mode", ["preview", "result"])
    async def test_draws_the_fest_story_card_in_the_mode_as_the_admin(self, poster, mode):
        assert await _post(mode) == "media-1"
        assert poster["renders"] == [
            {"match_id": 501, "template": "fest", "mode": mode, "side": "home", "token": "user-token"}
        ]
        (_url, caption, kind, reserve) = poster["published"][0]
        assert caption is None
        assert kind == "story"
        assert reserve == instagram_posts.STORY_QUOTA_RESERVE

    async def test_records_when_each_mode_posted(self, poster):
        await _post("preview")
        assert instagram_posts.match_story_posted_at(501, "preview") == NOW
        assert instagram_posts.match_story_posted_at(501, "result") is None

    async def test_the_same_tap_twice_is_409(self, poster):
        await _post("result")
        with pytest.raises(instagram_posts.MatchStoryPostError) as e:
            await _post("result")
        assert e.value.status == 409
        assert len(poster["published"]) == 1

    async def test_preview_and_result_are_separate(self, poster):
        await _post("preview")
        assert await _post("result") == "media-1"
        assert len(poster["published"]) == 2

    async def test_an_unknown_mode_is_400(self, poster):
        with pytest.raises(instagram_posts.MatchStoryPostError) as e:
            await _post("final")
        assert e.value.status == 400
        assert poster["renders"] == []

    async def test_a_card_the_page_will_not_draw_is_404_and_released(self, poster):
        poster["refuse"] = 422
        with pytest.raises(instagram_posts.MatchStoryPostError) as e:
            await _post()
        assert e.value.status == 404
        poster["refuse"] = None
        assert await _post() == "media-1"

    async def test_a_render_failure_is_502_and_can_be_retried(self, poster):
        poster["refuse"] = 504
        with pytest.raises(instagram_posts.MatchStoryPostError) as e:
            await _post()
        assert e.value.status == 502
        poster["refuse"] = None
        assert await _post() == "media-1"

    async def test_near_the_daily_limit_is_429(self, poster):
        poster["publish_error"] = QuotaExhausted("reserve")
        with pytest.raises(instagram_posts.MatchStoryPostError) as e:
            await _post()
        assert e.value.status == 429
        assert instagram_posts.match_story_posted_at(501, "preview") is None

    async def test_instagram_refusing_is_502(self, poster):
        poster["publish_error"] = InstagramError("bad image")
        with pytest.raises(instagram_posts.MatchStoryPostError) as e:
            await _post()
        assert e.value.status == 502
        assert instagram_posts.match_story_posted_at(501, "preview") is None

    async def test_without_redis_nothing_posts(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(instagram_posts.MatchStoryPostError) as e:
            await _post()
        assert e.value.status == 503
        assert poster["renders"] == []


class TestEndpoints:
    def _call(self, monkeypatch, user, method, *, mode="preview", match=MATCH, error=None, posted_at=None):
        from app import app
        from auth import get_current_user_required

        calls = {}

        async def fake_post(match_id, m, token, now_iso):
            calls.update(match_id=match_id, mode=m, token=token)
            if error:
                raise error
            return "media-1"

        monkeypatch.setattr(instagram_posts, "post_match_story", fake_post)
        monkeypatch.setattr(instagram_posts, "match_story_posted_at", lambda mid, m: posted_at)
        monkeypatch.setattr("app._visible_tournament_or_404", lambda tid, user: {"id": tid})
        app.dependency_overrides[get_current_user_required] = lambda: user
        try:
            with patch("app.match_dao") as mdao:
                mdao.get_match_by_id.return_value = match
                client = TestClient(app)
                url = "/api/matches/501/instagram-story"
                headers = {"Authorization": "Bearer user-token"}
                if method == "GET":
                    r = client.get(url, params={"mode": mode}, headers=headers)
                else:
                    r = client.post(url, json={"mode": mode}, headers=headers)
        finally:
            app.dependency_overrides.clear()
        return r, calls

    def test_an_admin_sees_the_preview_button_on_any_fest_match(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET")
        assert r.status_code == 200
        assert r.json() == {"available": True, "posted_at": None}

    def test_says_when_it_last_posted(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", posted_at=NOW)
        assert r.json() == {"available": True, "posted_at": NOW}

    def test_no_result_button_without_a_score(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", mode="result")
        assert r.status_code == 200
        assert r.json()["available"] is False

    def test_a_result_button_once_scored(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", mode="result", match=SCORED)
        assert r.json()["available"] is True

    def test_anyone_else_sees_no_button(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, MANAGER, "GET")
        assert r.json() == {"available": False, "posted_at": None}

    def test_no_button_while_instagram_is_off(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        r, _ = self._call(monkeypatch, ADMIN, "GET")
        assert r.json()["available"] is False

    def test_no_button_on_a_match_that_is_not_fest(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", match={**MATCH, "tournament_name": "GA Cup"})
        assert r.json()["available"] is False

    def test_no_button_on_a_test_match(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", match={**MATCH, "is_test": True})
        assert r.json()["available"] is False

    def test_an_unknown_mode_is_422(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", mode="final")
        assert r.status_code == 422

    def test_an_admin_posts_the_result(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST", mode="result", match=SCORED)
        assert r.status_code == 200
        assert r.json()["media_id"] == "media-1"
        assert r.json()["posted_at"]
        assert calls == {"match_id": 501, "mode": "result", "token": "user-token"}

    def test_anyone_else_is_403(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, MANAGER, "POST")
        assert r.status_code == 403
        assert calls == {}

    def test_a_result_with_no_score_is_404(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST", mode="result")
        assert r.status_code == 404
        assert calls == {}

    def test_not_fest_is_404(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST", match={**MATCH, "tournament_name": "GA Cup"})
        assert r.status_code == 404
        assert calls == {}

    def test_the_posters_reason_comes_through(self, monkeypatch, on):  # noqa: F811
        err = instagram_posts.MatchStoryPostError(409, "This card was just posted. Try again in a few minutes.")
        r, _ = self._call(monkeypatch, ADMIN, "POST", error=err)
        assert r.status_code == 409
        assert r.json()["detail"] == "This card was just posted. Try again in a few minutes."
