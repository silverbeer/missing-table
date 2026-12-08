"""A tournament's knockout bracket posted to the Instagram Story by hand
(SB-2088): the poster over fakes, the anchor pick, and the two endpoints."""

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
GROUP = "GA Cup Qualifier Bracket C"
R16 = {"id": 601, "tournament_round": "round_of_16", "age_group": {"id": 4, "name": "U16"}}
GROUP_STAGE = {"id": 600, "tournament_round": "group_stage", "age_group": {"id": 4, "name": "U16"}}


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
    return await instagram_posts.post_bracket_story(
        tournament_id=9, age_group_id=4, group=GROUP, match_id=601, user_token="user-token", now_iso=NOW
    )


class TestAnchor:
    def test_a_bracket_match_keys_the_card(self):
        assert instagram_posts.bracket_anchor([GROUP_STAGE, R16]) == R16

    def test_a_test_match_is_never_the_anchor(self):
        assert instagram_posts.bracket_anchor([{**R16, "is_test": True}]) is None

    def test_no_bracket_round_no_anchor(self):
        assert instagram_posts.bracket_anchor([GROUP_STAGE]) is None
        assert instagram_posts.bracket_anchor([]) is None

    def test_subject_uses_the_age_group_when_known(self):
        assert instagram_posts.bracket_subject("U16", GROUP) == "U16 · GA Cup Qualifier Bracket C"
        assert instagram_posts.bracket_subject("Unknown", GROUP) == GROUP
        assert instagram_posts.bracket_subject(None, GROUP) == GROUP


class TestPostBracketStory:
    async def test_draws_the_bracket_card_as_the_admin_and_posts_a_story(self, poster):
        assert await _post() == "media-1"
        assert poster["renders"] == [
            {"match_id": 601, "template": "bracket-story", "side": "home", "token": "user-token"}
        ]
        (_url, caption, kind, reserve) = poster["published"][0]
        assert caption is None
        assert kind == "story"
        assert reserve == instagram_posts.STORY_QUOTA_RESERVE

    async def test_records_when_it_posted(self, poster):
        assert instagram_posts.last_bracket_post(9, 4, GROUP) is None
        await _post()
        assert instagram_posts.last_bracket_post(9, 4, GROUP) == NOW

    async def test_the_same_tap_twice_is_409(self, poster):
        await _post()
        with pytest.raises(instagram_posts.BracketPostError) as e:
            await _post()
        assert e.value.status == 409
        assert len(poster["published"]) == 1

    async def test_another_bracket_is_not_blocked(self, poster):
        await _post()
        other = await instagram_posts.post_bracket_story(
            tournament_id=9,
            age_group_id=4,
            group="GA Cup Qualifier Bracket D",
            match_id=701,
            user_token="user-token",
            now_iso=NOW,
        )
        assert other == "media-1"

    async def test_a_render_failure_releases_the_claim(self, poster):
        poster["refuse"] = 504
        with pytest.raises(instagram_posts.BracketPostError) as e:
            await _post()
        assert e.value.status == 502
        poster["refuse"] = None
        assert await _post() == "media-1"

    async def test_near_the_daily_limit_is_429_and_can_be_retried(self, poster):
        poster["publish_error"] = QuotaExhausted("reserve")
        with pytest.raises(instagram_posts.BracketPostError) as e:
            await _post()
        assert e.value.status == 429
        assert instagram_posts.last_bracket_post(9, 4, GROUP) is None
        poster["publish_error"] = None
        assert await _post() == "media-1"

    async def test_instagram_refusing_is_502(self, poster):
        poster["publish_error"] = InstagramError("bad image")
        with pytest.raises(instagram_posts.BracketPostError) as e:
            await _post()
        assert e.value.status == 502

    async def test_without_redis_nothing_posts(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(instagram_posts.BracketPostError) as e:
            await _post()
        assert e.value.status == 503
        assert poster["renders"] == []


class TestEndpoints:
    def _call(self, monkeypatch, user, method, *, matches=(R16,), error=None, posted_at=None, query=None):
        from app import app
        from auth import get_current_user_required

        calls = {}

        async def fake_post(**kwargs):
            calls.update(kwargs)
            if error:
                raise error
            return "media-1"

        monkeypatch.setattr(instagram_posts, "post_bracket_story", fake_post)
        monkeypatch.setattr(instagram_posts, "last_bracket_post", lambda tid, aid, g: posted_at)
        monkeypatch.setattr("app._visible_tournament_or_404", lambda tid, user: {"id": tid})
        app.dependency_overrides[get_current_user_required] = lambda: user
        try:
            with patch("app.tournament_dao") as tdao:
                tdao.get_tournament_matches.return_value = {"matches": list(matches)}
                client = TestClient(app)
                url = "/api/tournaments/9/instagram-bracket"
                headers = {"Authorization": "Bearer user-token"}
                if method == "GET":
                    params = query if query is not None else {"age_group_id": "4", "group": GROUP}
                    r = client.get(url, headers=headers, params=params)
                else:
                    r = client.post(url, headers=headers, json={"age_group_id": 4, "group": GROUP})
                calls["dao"] = tdao.get_tournament_matches.call_args
        finally:
            app.dependency_overrides.clear()
        return r, calls

    def test_an_admin_sees_the_button(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "GET")
        assert r.status_code == 200
        assert r.json() == {
            "available": True,
            "subject": "U16 · GA Cup Qualifier Bracket C",
            "last_posted_at": None,
            "anchor": {"match_id": 601, "side": "home"},
        }
        # Test matches never reach the public account.
        assert calls["dao"].kwargs["include_test"] is False
        assert calls["dao"].kwargs["group"] == GROUP
        assert calls["dao"].kwargs["age_group_id"] == 4

    def test_says_when_it_last_posted(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", posted_at=NOW)
        assert r.json()["last_posted_at"] == NOW

    def test_anyone_else_sees_no_button(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, MANAGER, "GET")
        assert r.status_code == 200
        assert r.json()["available"] is False

    def test_no_button_while_instagram_is_off(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        r, _ = self._call(monkeypatch, ADMIN, "GET")
        assert r.json()["available"] is False

    def test_no_button_for_a_bracket_without_matches(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", matches=())
        assert r.json()["available"] is False

    @pytest.mark.parametrize(
        "query", [{}, {"age_group_id": "4"}, {"group": GROUP}, {"age_group_id": "x", "group": GROUP}]
    )
    def test_needs_age_group_and_group(self, monkeypatch, on, query):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", query=query)
        assert r.status_code == 400

    def test_an_admin_posts_it(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST")
        assert r.status_code == 200
        assert r.json()["media_id"] == "media-1"
        assert r.json()["posted_at"]
        # Drawn as the caller, from a match of this bracket.
        assert calls["match_id"] == 601 and calls["user_token"] == "user-token"
        assert calls["group"] == GROUP and calls["age_group_id"] == 4

    def test_anyone_else_is_403(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, MANAGER, "POST")
        assert r.status_code == 403
        assert "match_id" not in calls

    def test_a_bracket_without_matches_is_404(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST", matches=(GROUP_STAGE,))
        assert r.status_code == 404
        assert "match_id" not in calls

    def test_the_posters_reason_comes_through(self, monkeypatch, on):  # noqa: F811
        err = instagram_posts.BracketPostError(409, "This bracket was just posted. Try again in a few minutes.")
        r, _ = self._call(monkeypatch, ADMIN, "POST", error=err)
        assert r.status_code == 409
        assert r.json()["detail"] == "This bracket was just posted. Try again in a few minutes."
