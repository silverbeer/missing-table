"""A club's or team's Fest day posted to Instagram Stories by hand (SB-2019):
who may post, which match keys the cards, the poster over fakes, and the two
endpoints."""

from __future__ import annotations

import io
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from api import share_cards
from notifications import instagram_posts
from services.instagram import InstagramClient, InstagramError, QuotaExhausted

pytestmark = [pytest.mark.unit, pytest.mark.backend]

TOKEN = "EAA-secret-token"
ADMIN = {"user_id": "tom", "id": "tom", "username": "tom", "role": "admin"}
MANAGER = {"user_id": "ann", "id": "ann", "username": "ann", "role": "club_manager"}
# Two of IFA's matches on a Fest day, as /api/tournaments/{id}/matches lists them.
DAY = [
    {
        "id": 501,
        "home_team_id": 11,
        "away_team_id": 22,
        "home_team": {"id": 11, "name": "IFA"},
        "away_team": {"id": 22},
        "home_team_club": {"id": 7, "name": "IFA"},
        "away_team_club": {"id": 8},
        "age_group": {"name": "U19"},
        "home_team_league": "Homegrown",
    },
    {
        "id": 502,
        "home_team_id": 33,
        "away_team_id": 12,
        "home_team": {"id": 33},
        "away_team": {"id": 12},
        "home_team_club": {"id": 9},
        "away_team_club": {"id": 7},
    },
]


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (4, 4), (10, 20, 30, 128)).save(buf, "PNG")
    return buf.getvalue()


class FakeCache:
    def __init__(self):
        self.data: dict[str, bytes] = {}

    def get(self, key):
        return self.data.get(key)

    def setex(self, key, ttl, value):
        self.data[key] = value

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.data:
            return None
        self.data[key] = value
        return True

    def delete(self, key):
        self.data.pop(key, None)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
    monkeypatch.setenv("INSTAGRAM_POSTER_USER_IDS", "tom")


# ── who, and which match ───────────────────────────────────────────────────


class TestWhoMayPost:
    def test_admins_only_to_start(self, on):
        assert instagram_posts.can_post_club_day(ADMIN, 7)
        assert not instagram_posts.can_post_club_day(MANAGER, 7)
        assert not instagram_posts.can_post_club_day(None, 7)

    def test_nobody_while_instagram_is_off(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        assert not instagram_posts.can_post_club_day(ADMIN, 7)


class TestAnchor:
    def test_a_clubs_day_is_keyed_by_one_of_its_matches_and_its_side(self):
        assert instagram_posts.pick_anchor(DAY, "club", 7) == (501, "home")

    def test_a_team_by_its_own_side(self):
        assert instagram_posts.pick_anchor(DAY, "team", 12) == (502, "away")

    def test_nothing_to_post(self):
        assert instagram_posts.pick_anchor(DAY, "club", 99) is None
        assert instagram_posts.pick_anchor([], "team", 12) is None

    def test_what_each_pick_posts(self):
        assert [s["template"] for s in instagram_posts.day_stories("club")] == ["club-day-story"]
        assert [s["template"] for s in instagram_posts.day_stories("team")] == [
            "fest-schedule-story",
            "fest-conference-story",
        ]


class TestChoice:
    def test_no_choice_posts_everything_as_before(self):
        assert instagram_posts.choose_day_stories("team", None) == ["fest-schedule-story", "fest-conference-story"]

    def test_a_choice_keeps_posting_order(self):
        assert instagram_posts.choose_day_stories("team", ["fest-conference-story", "fest-schedule-story"]) == [
            "fest-schedule-story",
            "fest-conference-story",
        ]
        assert instagram_posts.choose_day_stories("team", ["fest-schedule-story"]) == ["fest-schedule-story"]

    @pytest.mark.parametrize("templates", [[], ["club-day-story"], ["nope"]])
    def test_nothing_or_a_story_the_pick_does_not_post_is_400(self, templates):
        with pytest.raises(instagram_posts.DayPostError) as e:
            instagram_posts.choose_day_stories("team", templates)
        assert e.value.status == 400


class TestSubject:
    def test_a_team_by_name_age_and_league_badge(self):
        assert instagram_posts.day_subject(DAY[0], "team", "home", None) == "IFA U19 · HG"

    def test_an_academy_team(self):
        m = {**DAY[0], "home_team": {"name": "IFA Academy"}, "home_team_league": "Academy"}
        assert instagram_posts.day_subject(m, "team", "home", None) == "IFA Academy U19 · AD"

    def test_a_team_with_no_league_or_age(self):
        m = {"home_team": {"name": "IFA"}}
        assert instagram_posts.day_subject(m, "team", "home", None) == "IFA"

    def test_a_clubs_day(self):
        assert instagram_posts.day_subject(DAY[0], "club", "home", "2026-12-05") == "IFA · Sat Dec 5"

    def test_unnamed_is_none(self):
        assert instagram_posts.day_subject(DAY[1], "team", "away", None) is None
        assert instagram_posts.day_subject(None, "club", "home", "2026-12-05") is None


# ── the poster ─────────────────────────────────────────────────────────────


@pytest.fixture
def poster(monkeypatch, on):
    state = {"cache": FakeCache(), "renders": [], "refuse": {}, "published": [], "publish_errors": {}}
    monkeypatch.setenv("CARD_RENDERER_URL", "http://renderer:8090")
    monkeypatch.setattr(share_cards, "get_cache", lambda: state["cache"])

    async def fake_render(base, payload):
        state["renders"].append(payload)
        status = state["refuse"].get(payload["template"])
        if status:
            raise HTTPException(status, "no card")
        return _png()

    monkeypatch.setattr(share_cards, "render_png", fake_render)

    async def fake_publish(self, image_url, caption=None, kind="feed", *, reserve=0):
        n = len(state["published"])
        err = state["publish_errors"].get(n)
        if err:
            raise err
        state["published"].append((image_url, kind, reserve))
        return f"media-{n}"

    monkeypatch.setattr(InstagramClient, "publish_image", fake_publish)
    return state


async def _post(scope="team", subject_id=12, day="2026-12-05:-", templates=None):
    return await instagram_posts.post_day(
        templates=templates,
        tournament_id=9,
        scope=scope,
        subject_id=subject_id,
        day=day,
        anchor=(502, "away"),
        user_token="user-token",
        now_iso="2026-12-05T14:41:00+00:00",
    )


class TestPostDay:
    async def test_a_team_posts_its_schedule_then_its_conference_table(self, poster):
        result = await _post()
        assert [r["template"] for r in poster["renders"]] == ["fest-schedule-story", "fest-conference-story"]
        assert all(
            r["match_id"] == 502 and r["side"] == "away" and r["token"] == "user-token" for r in poster["renders"]
        )
        assert [p[1] for p in poster["published"]] == ["story", "story"]
        assert all(p[2] == instagram_posts.STORY_QUOTA_RESERVE for p in poster["published"])
        assert result == {
            "posted": [
                {"template": "fest-schedule-story", "media_id": "media-0"},
                {"template": "fest-conference-story", "media_id": "media-1"},
            ],
            "incomplete": False,
        }
        assert instagram_posts.last_day_post(9, "team", 12, "2026-12-05:-") == "2026-12-05T14:41:00+00:00"

    async def test_a_club_posts_its_day_alone(self, poster):
        result = await _post(scope="club", subject_id=7)
        assert [r["template"] for r in poster["renders"]] == ["club-day-story"]
        assert len(result["posted"]) == 1

    async def test_a_team_in_no_conference_posts_just_its_schedule(self, poster):
        poster["refuse"] = {"fest-conference-story": 422}
        result = await _post()
        assert [p["template"] for p in result["posted"]] == ["fest-schedule-story"]
        assert result["incomplete"] is False

    async def test_a_double_tap_is_refused(self, poster):
        await _post()
        with pytest.raises(instagram_posts.DayPostError) as e:
            await _post()
        assert e.value.status == 409
        assert len(poster["published"]) == 2

    async def test_a_first_card_that_cannot_be_drawn_posts_nothing_and_frees_the_day(self, poster):
        poster["refuse"] = {"fest-schedule-story": 503}
        with pytest.raises(instagram_posts.DayPostError) as e:
            await _post()
        assert e.value.status == 502
        assert not poster["published"]
        poster["refuse"] = {}
        assert len((await _post())["posted"]) == 2

    async def test_a_later_failure_keeps_what_posted(self, poster):
        poster["publish_errors"] = {1: InstagramError("HTTP 400")}
        result = await _post()
        assert [p["template"] for p in result["posted"]] == ["fest-schedule-story"]
        assert result["incomplete"] is True

    async def test_the_reserve_is_a_plain_429(self, poster):
        poster["publish_errors"] = {0: QuotaExhausted("cap")}
        with pytest.raises(instagram_posts.DayPostError) as e:
            await _post()
        assert e.value.status == 429
        assert "cap" not in e.value.message

    async def test_the_schedule_alone(self, poster):
        result = await _post(templates=["fest-schedule-story"])
        assert [r["template"] for r in poster["renders"]] == ["fest-schedule-story"]
        assert [p["template"] for p in result["posted"]] == ["fest-schedule-story"]

    async def test_a_different_choice_is_not_a_double_tap(self, poster):
        await _post(templates=["fest-schedule-story"])
        await _post(templates=["fest-conference-story"])
        with pytest.raises(instagram_posts.DayPostError) as e:
            await _post(templates=["fest-schedule-story"])
        assert e.value.status == 409
        assert len(poster["published"]) == 2

    async def test_the_table_alone_for_a_team_with_none_is_404_and_frees_the_day(self, poster):
        poster["refuse"] = {"fest-conference-story": 422}
        with pytest.raises(instagram_posts.DayPostError) as e:
            await _post(templates=["fest-conference-story"])
        assert e.value.status == 404
        assert not poster["published"]
        poster["refuse"] = {}
        assert len((await _post(templates=["fest-conference-story"]))["posted"]) == 1

    async def test_no_cache_is_503(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(instagram_posts.DayPostError) as e:
            await _post()
        assert e.value.status == 503


# ── the endpoints ──────────────────────────────────────────────────────────


class TestEndpoints:
    def _call(self, monkeypatch, user, method, params=None, json=None, matches=None, result=None, error=None):
        from app import app
        from auth import get_current_user_required

        calls = {}

        async def fake_post_day(**kwargs):
            calls.update(kwargs)
            if error:
                raise error
            return result or {"posted": [], "incomplete": False}

        monkeypatch.setattr(instagram_posts, "post_day", fake_post_day)
        monkeypatch.setattr(instagram_posts, "last_day_post", lambda *a: None)
        monkeypatch.setattr("app._visible_tournament_or_404", lambda tid, user: {"id": tid})
        app.dependency_overrides[get_current_user_required] = lambda: user
        try:
            with patch("app.tournament_dao") as dao:
                dao.get_tournament_matches.return_value = {"matches": DAY if matches is None else matches}
                client = TestClient(app)
                url = "/api/tournaments/9/instagram-day"
                headers = {"Authorization": "Bearer user-token"}
                r = (
                    client.get(url, params=params, headers=headers)
                    if method == "GET"
                    else client.post(url, json=json, headers=headers)
                )
                calls["dao"] = dao.get_tournament_matches.call_args
        finally:
            app.dependency_overrides.clear()
        return r, calls

    def test_an_admin_sees_what_a_clubs_day_would_post(self, monkeypatch, on):
        r, calls = self._call(monkeypatch, ADMIN, "GET", {"club_id": "7", "date": "2026-12-05"})
        assert r.status_code == 200
        assert r.json() == {
            "available": True,
            "subject": "IFA · Sat Dec 5",
            "stories": [{"template": "club-day-story", "label": "Club day"}],
            "last_posted_at": None,
            # SB-2039: what the sheet previews each Story from.
            "anchor": {"match_id": 501, "side": "home"},
        }
        kwargs = calls["dao"].kwargs
        assert kwargs["club_id"] == 7 and kwargs["on_date"] == "2026-12-05"
        assert kwargs["include_test"] is False

    def test_anyone_else_sees_no_button(self, monkeypatch, on):
        r, _ = self._call(monkeypatch, MANAGER, "GET", {"club_id": "7", "date": "2026-12-05"})
        assert r.json()["available"] is False

    def test_a_day_with_nothing_to_post_shows_no_button(self, monkeypatch, on):
        r, _ = self._call(monkeypatch, ADMIN, "GET", {"team_id": "12"}, matches=[])
        assert r.json()["available"] is False
        assert r.json()["anchor"] is None

    def test_anyone_else_gets_no_anchor_to_preview(self, monkeypatch, on):
        r, _ = self._call(monkeypatch, MANAGER, "GET", {"club_id": "7", "date": "2026-12-05"})
        assert r.json()["anchor"] is None

    @pytest.mark.parametrize(
        "params",
        [{}, {"club_id": "7", "team_id": "12"}, {"club_id": "7"}, {"team_id": "12", "date": "Dec 5"}],
    )
    def test_a_bad_request_is_400(self, monkeypatch, on, params):
        r, _ = self._call(monkeypatch, ADMIN, "GET", params)
        assert r.status_code == 400

    def test_an_admin_posts_a_teams_day_as_themselves(self, monkeypatch, on):
        r, calls = self._call(
            monkeypatch,
            ADMIN,
            "POST",
            json={"team_id": 12, "age_group_id": 4},
            result={"posted": [{"template": "fest-schedule-story", "media_id": "m1"}], "incomplete": False},
        )
        assert r.status_code == 200 and r.json()["posted"][0]["media_id"] == "m1"
        assert calls["anchor"] == (502, "away")
        assert calls["user_token"] == "user-token"
        assert calls["day"] == "all:4"
        assert calls["dao"].kwargs["age_group_id"] == 4
        assert calls["templates"] is None

    def test_an_admin_posts_the_schedule_alone(self, monkeypatch, on):
        r, calls = self._call(monkeypatch, ADMIN, "POST", json={"team_id": 12, "templates": ["fest-schedule-story"]})
        assert r.status_code == 200
        assert calls["templates"] == ["fest-schedule-story"]

    @pytest.mark.parametrize("templates", [[], ["club-day-story"]])
    def test_a_bad_choice_is_400_before_anything_posts(self, monkeypatch, on, templates):
        r, calls = self._call(monkeypatch, ADMIN, "POST", json={"team_id": 12, "templates": templates})
        assert r.status_code == 400
        assert "anchor" not in calls

    def test_anyone_else_is_403(self, monkeypatch, on):
        r, calls = self._call(monkeypatch, MANAGER, "POST", json={"club_id": 7, "date": "2026-12-05"})
        assert r.status_code == 403
        assert "anchor" not in calls

    def test_nothing_to_post_is_404(self, monkeypatch, on):
        r, _ = self._call(monkeypatch, ADMIN, "POST", json={"club_id": 7, "date": "2026-12-05"}, matches=[])
        assert r.status_code == 404

    def test_a_refusal_keeps_its_status_and_plain_message(self, monkeypatch, on):
        r, _ = self._call(
            monkeypatch,
            ADMIN,
            "POST",
            json={"club_id": 7, "date": "2026-12-05"},
            error=instagram_posts.DayPostError(409, "This day was just posted. Try again in a few minutes."),
        )
        assert r.status_code == 409
        assert "just posted" in r.json()["detail"]
