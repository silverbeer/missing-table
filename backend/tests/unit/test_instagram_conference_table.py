"""A conference's cross-conference table posted to the Instagram Story by hand
(SB-2103): the pure helpers, the poster over fakes, and the two endpoints."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import share_cards
from notifications import instagram_posts
from services.instagram import InstagramClient, QuotaExhausted
from tests.unit.test_instagram_day import ADMIN, MANAGER, FakeCache, _png, on  # noqa: F401  (fixture)

pytestmark = [pytest.mark.unit, pytest.mark.backend]

NOW = "2026-12-09T15:00:00+00:00"
U15 = 3
NORTHEAST = {"id": 11, "name": "Northeast", "league": "Homegrown"}
# The shape get_tournament_matches returns: the age group as an object only,
# no age_group_id (SB-2114).
M1 = {
    "id": 701,
    "age_group": {"id": U15, "name": "U15"},
    "home_team_id": 2,
    "away_team_id": 1,
}
PLACED = [{"team_id": 1, "age_group_id": U15}]


class TestPure:
    def test_one_age_group_draws_the_team_table_card_all_ages_its_own(self):
        assert instagram_posts.conference_table_template(U15) == "fest-conference-story"
        assert instagram_posts.conference_table_template(None) == "fest-conference-all-story"

    def test_the_subject_names_the_conference_and_the_ages(self):
        assert instagram_posts.conference_table_subject(NORTHEAST, "U15") == "Northeast HG · U15"
        assert instagram_posts.conference_table_subject(NORTHEAST, None) == "Northeast HG · All ages"

    def test_one_age_and_all_ages_are_separate_posts(self):
        assert instagram_posts.conference_table_key(11, U15) != instagram_posts.conference_table_key(11, None)

    def test_each_day_a_table_stands_after_is_its_own_post(self):
        now = instagram_posts.conference_table_key(11, U15)
        day1 = instagram_posts.conference_table_key(11, U15, "2026-12-05")
        day2 = instagram_posts.conference_table_key(11, U15, "2026-12-06")
        assert len({now, day1, day2}) == 3

    def test_the_table_now_keeps_its_sb_2103_key(self):
        # A post from before SB-2112 is still found by "last posted at".
        assert instagram_posts.conference_table_key(11, U15) == "11:3"
        assert instagram_posts.conference_table_key(11, None) == "11:all"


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


SUBJECT = instagram_posts.conference_table_key(11, None)


async def _post(template="fest-conference-all-story", through=None):
    return await instagram_posts.post_conference_table(
        tournament_id=9,
        subject=SUBJECT,
        template=template,
        anchor=(701, "away"),
        user_token="tok",
        now_iso=NOW,
        through=through,
    )


class TestPostConferenceTable:
    async def test_draws_the_table_as_the_admin_and_posts_a_story(self, poster):
        assert await _post() == "media-1"
        assert poster["renders"] == [
            {"match_id": 701, "template": "fest-conference-all-story", "side": "away", "token": "tok"}
        ]
        (_url, caption, kind, reserve) = poster["published"][0]
        assert (caption, kind, reserve) == (None, "story", instagram_posts.STORY_QUOTA_RESERVE)
        assert instagram_posts.last_conference_table_post(9, SUBJECT) == NOW

    async def test_the_same_table_twice_is_409(self, poster):
        await _post()
        with pytest.raises(instagram_posts.ConferenceTablePostError) as e:
            await _post()
        assert e.value.status == 409

    async def test_another_card_is_400(self, poster):
        with pytest.raises(instagram_posts.ConferenceTablePostError) as e:
            await _post("fest")
        assert e.value.status == 400
        assert poster["renders"] == []

    async def test_a_render_failure_is_502_and_released(self, poster):
        poster["refuse"] = 422
        with pytest.raises(instagram_posts.ConferenceTablePostError) as e:
            await _post()
        assert e.value.status == 502
        poster["refuse"] = None
        assert await _post() == "media-1"

    async def test_near_the_daily_limit_is_429(self, poster):
        poster["publish_error"] = QuotaExhausted("reserve")
        with pytest.raises(instagram_posts.ConferenceTablePostError) as e:
            await _post()
        assert e.value.status == 429
        assert instagram_posts.last_conference_table_post(9, SUBJECT) is None

    async def test_without_redis_nothing_posts(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(instagram_posts.ConferenceTablePostError) as e:
            await _post()
        assert e.value.status == 503


class TestThroughRender:
    async def test_a_table_after_a_day_tells_the_renderer_the_day(self, poster):
        assert await _post(through="2026-12-05") == "media-1"
        assert poster["renders"][0]["through"] == "2026-12-05"


class TestEndpoints:
    def _call(self, monkeypatch, user, method, *, matches=(M1,), conference=NORTHEAST, error=None, params=None):
        from app import app
        from auth import get_current_user_required

        calls = {}

        async def fake_post(**kwargs):
            calls.update(kwargs)
            if error:
                raise error
            return "media-1"

        monkeypatch.setattr(instagram_posts, "post_conference_table", fake_post)
        monkeypatch.setattr(instagram_posts, "last_conference_table_post", lambda tid, subject: None)
        monkeypatch.setattr("app._visible_tournament_or_404", lambda tid, user: {"id": tid})
        app.dependency_overrides[get_current_user_required] = lambda: user
        p = params if params is not None else {"conference_id": "11", "age_group_id": "3"}
        try:
            with patch("app.tournament_dao") as tdao:
                tdao.conference.return_value = conference
                tdao.conference_team_ages.return_value = PLACED
                tdao.get_tournament_matches.return_value = {"matches": list(matches)}
                client = TestClient(app)
                url = "/api/tournaments/9/instagram-conference-table"
                headers = {"Authorization": "Bearer tok"}
                if method == "GET":
                    r = client.get(url, headers=headers, params=p)
                else:
                    body = {k: (int(v) if str(v).isdigit() else v) for k, v in p.items()}
                    r = client.post(url, headers=headers, json=body)
                calls["dao"] = tdao.get_tournament_matches.call_args
        finally:
            app.dependency_overrides.clear()
        return r, calls

    def test_an_admin_sees_one_age_groups_table(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "GET")
        assert r.status_code == 200
        assert r.json() == {
            "available": True,
            "subject": "Northeast HG · U15",
            "template": "fest-conference-story",
            "last_posted_at": None,
            "anchor": {"match_id": 701, "side": "away"},
            "through": None,
        }
        kw = calls["dao"].kwargs
        assert (kw["age_group_id"], kw["conference_id"], kw["include_test"]) == (U15, 11, False)

    def test_without_an_age_group_it_is_all_ages(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "GET", params={"conference_id": "11"})
        assert r.json()["template"] == "fest-conference-all-story"
        assert r.json()["subject"] == "Northeast HG · All ages"
        assert calls["dao"].kwargs["age_group_id"] is None

    def test_anyone_else_sees_no_button(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, MANAGER, "GET")
        assert r.json()["available"] is False

    def test_a_conference_with_no_match_here_is_not_available(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", matches=())
        assert r.json()["available"] is False

    def test_not_a_conference_is_not_available(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", conference=None)
        assert r.json()["available"] is False

    def test_an_admin_posts_it(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST")
        assert r.status_code == 200
        assert calls["template"] == "fest-conference-story"
        assert calls["anchor"] == (701, "away")
        assert calls["subject"] == "11:3"
        assert calls["through"] is None

    def test_an_admin_posts_the_table_after_a_day(self, monkeypatch, on):  # noqa: F811
        params = {"conference_id": "11", "age_group_id": "3", "through": "2026-12-05"}
        r, calls = self._call(monkeypatch, ADMIN, "POST", params=params)
        assert r.status_code == 200
        assert calls["through"] == "2026-12-05"
        assert calls["subject"] == "11:3:through-2026-12-05"

    def test_get_echoes_the_day(self, monkeypatch, on):  # noqa: F811
        params = {"conference_id": "11", "age_group_id": "3", "through": "2026-12-05"}
        r, _ = self._call(monkeypatch, ADMIN, "GET", params=params)
        assert r.json()["through"] == "2026-12-05"

    @pytest.mark.parametrize("method", ["GET", "POST"])
    def test_a_through_that_is_not_a_day_is_400(self, monkeypatch, on, method):  # noqa: F811
        params = {"conference_id": "11", "age_group_id": "3", "through": "Saturday"}
        r, calls = self._call(monkeypatch, ADMIN, method, params=params)
        assert r.status_code == 400
        assert "anchor" not in calls

    def test_anyone_else_is_403(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, MANAGER, "POST")
        assert r.status_code == 403
        assert "anchor" not in calls

    def test_nothing_to_post_is_404(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "POST", matches=())
        assert r.status_code == 404

    def test_the_posters_reason_comes_through(self, monkeypatch, on):  # noqa: F811
        err = instagram_posts.ConferenceTablePostError(409, "This table was just posted. Try again in a few minutes.")
        r, _ = self._call(monkeypatch, ADMIN, "POST", error=err)
        assert r.status_code == 409
        assert r.json()["detail"] == "This table was just posted. Try again in a few minutes."
