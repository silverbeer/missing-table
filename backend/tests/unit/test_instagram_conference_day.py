"""A conference's Fest day posted to the Instagram Story by hand (SB-2102):
the pure helpers, the poster over fakes, and the two endpoints."""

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
U15 = 3
NORTHEAST = {"id": 11, "name": "Northeast", "league": "Homegrown"}
# The default fixture: scraped matches, no scores yet. Team 1 is Northeast's;
# teams 2 and 5 are other conferences'.
M1 = {
    "id": 701,
    "age_group_id": U15,
    "age_group_name": "U15",
    "home_team_id": 2,
    "away_team_id": 1,
    "tournament_round": "showcase",
    "stage_label": "Showcase",
    "match_date": "2026-12-05",
    "home_score": None,
    "away_score": None,
}
M_OTHER = {**M1, "id": 702, "home_team_id": 2, "away_team_id": 5}
PLACED = [{"team_id": 1, "age_group_id": U15}]
QUERY = {
    "age_group_id": "3",
    "stage": "showcase",
    "conference_id": "11",
    "date": "2026-12-05",
    "mode": "schedule",
}


class TestPure:
    def test_the_anchor_is_the_side_in_the_conference(self):
        placed = {(1, U15)}
        assert instagram_posts.conference_day_anchor([M_OTHER, M1], placed) == (M1, "away")

    def test_a_tournament_page_row_carries_its_age_group_as_an_object(self):
        """SB-2114: get_tournament_matches rows have age_group {id, name} and no
        age_group_id; reading only age_group_id found no anchor, ever."""
        row = {k: v for k, v in M1.items() if k not in ("age_group_id", "age_group_name")}
        row["age_group"] = {"id": U15, "name": "U15"}
        assert instagram_posts.conference_day_anchor([row], {(1, U15)}) == (row, "away")
        assert instagram_posts.conference_day_subject(NORTHEAST, row, "2026-12-05").startswith("U15 · ")

    def test_a_team_placed_at_another_age_does_not_count(self):
        assert instagram_posts.conference_day_anchor([M1], {(1, 99)}) is None

    def test_a_test_match_is_never_the_anchor(self):
        assert instagram_posts.conference_day_anchor([{**M1, "is_test": True}], {(1, U15)}) is None

    def test_results_need_a_score_not_a_zero(self):
        assert not instagram_posts.has_any_score([M1])
        assert instagram_posts.has_any_score([M1, {**M_OTHER, "home_score": 0, "away_score": 0}])

    def test_the_subject_names_age_stage_conference_and_day(self):
        assert instagram_posts.conference_day_subject(NORTHEAST, M1, "2026-12-05") == (
            "U15 · Showcase · Northeast HG · Sat Dec 5"
        )

    def test_the_subject_humanizes_a_round_with_no_label(self):
        m = {**M1, "stage_label": None, "tournament_round": "group_stage", "age_group_name": "Unknown"}
        assert instagram_posts.conference_day_subject(NORTHEAST, m, None) == "Group Stage · Northeast HG"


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


SUBJECT = instagram_posts.conference_day_key(U15, "showcase", 11, "2026-12-05")


async def _post(mode="schedule"):
    return await instagram_posts.post_conference_day(
        tournament_id=9, subject=SUBJECT, mode=mode, anchor=(701, "away"), user_token="user-token", now_iso=NOW
    )


class TestPostConferenceDay:
    @pytest.mark.parametrize(("mode", "card_mode"), [("schedule", "preview"), ("results", "result")])
    async def test_draws_the_card_in_its_mode_as_the_admin(self, poster, mode, card_mode):
        assert await _post(mode) == "media-1"
        assert poster["renders"] == [
            {
                "match_id": 701,
                "template": "fest-conference-day-story",
                "mode": card_mode,
                "side": "away",
                "token": "user-token",
            }
        ]
        (_url, caption, kind, reserve) = poster["published"][0]
        assert caption is None
        assert kind == "story"
        assert reserve == instagram_posts.STORY_QUOTA_RESERVE

    async def test_records_when_each_mode_posted(self, poster):
        await _post("schedule")
        assert instagram_posts.last_conference_day_post(9, SUBJECT, "schedule") == NOW
        assert instagram_posts.last_conference_day_post(9, SUBJECT, "results") is None

    async def test_the_same_choice_twice_is_409_but_results_still_post(self, poster):
        await _post("schedule")
        with pytest.raises(instagram_posts.ConferenceDayPostError) as e:
            await _post("schedule")
        assert e.value.status == 409
        assert await _post("results") == "media-1"

    async def test_an_unknown_mode_is_400(self, poster):
        with pytest.raises(instagram_posts.ConferenceDayPostError) as e:
            await _post("final")
        assert e.value.status == 400

    async def test_a_render_failure_is_502_and_released(self, poster):
        poster["refuse"] = 504
        with pytest.raises(instagram_posts.ConferenceDayPostError) as e:
            await _post()
        assert e.value.status == 502
        poster["refuse"] = None
        assert await _post() == "media-1"

    async def test_near_the_daily_limit_is_429(self, poster):
        poster["publish_error"] = QuotaExhausted("reserve")
        with pytest.raises(instagram_posts.ConferenceDayPostError) as e:
            await _post()
        assert e.value.status == 429

    async def test_instagram_refusing_is_502(self, poster):
        poster["publish_error"] = InstagramError("bad")
        with pytest.raises(instagram_posts.ConferenceDayPostError) as e:
            await _post()
        assert e.value.status == 502

    async def test_without_redis_nothing_posts(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(instagram_posts.ConferenceDayPostError) as e:
            await _post()
        assert e.value.status == 503
        assert poster["renders"] == []


class TestEndpoints:
    def _call(
        self, monkeypatch, user, method, *, matches=(M1,), conference=NORTHEAST, error=None, posted_at=None, query=None
    ):
        from app import app
        from auth import get_current_user_required

        calls = {}

        async def fake_post(**kwargs):
            calls.update(kwargs)
            if error:
                raise error
            return "media-1"

        monkeypatch.setattr(instagram_posts, "post_conference_day", fake_post)
        monkeypatch.setattr(instagram_posts, "last_conference_day_post", lambda tid, subject, mode: posted_at)
        monkeypatch.setattr("app._visible_tournament_or_404", lambda tid, user: {"id": tid})
        app.dependency_overrides[get_current_user_required] = lambda: user
        q = {**QUERY, **(query or {})}
        try:
            with patch("app.tournament_dao") as tdao:
                tdao.conference.return_value = conference
                tdao.conference_team_ages.return_value = PLACED
                tdao.get_tournament_matches.return_value = {"matches": list(matches)}
                client = TestClient(app)
                url = "/api/tournaments/9/instagram-conference-day"
                headers = {"Authorization": "Bearer user-token"}
                if method == "GET":
                    r = client.get(url, headers=headers, params=q)
                else:
                    body = {
                        "age_group_id": int(q["age_group_id"]),
                        "stage": q["stage"],
                        "conference_id": int(q["conference_id"]),
                        "date": q["date"],
                        "mode": q["mode"],
                    }
                    r = client.post(url, headers=headers, json=body)
                calls["dao"] = tdao.get_tournament_matches.call_args
        finally:
            app.dependency_overrides.clear()
        return r, calls

    def test_an_admin_sees_the_schedule(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "GET")
        assert r.status_code == 200
        assert r.json() == {
            "available": True,
            "subject": "U15 · Showcase · Northeast HG · Sat Dec 5",
            "last_posted_at": None,
            "anchor": {"match_id": 701, "side": "away"},
        }
        kw = calls["dao"].kwargs
        assert (kw["age_group_id"], kw["stage"], kw["conference_id"], kw["on_date"]) == (
            U15,
            "showcase",
            11,
            "2026-12-05",
        )
        # Test matches never reach the public account.
        assert kw["include_test"] is False

    def test_no_results_before_any_score(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", query={"mode": "results"})
        assert r.json()["available"] is False

    def test_results_once_a_match_has_a_score(self, monkeypatch, on):  # noqa: F811
        scored = {**M1, "home_score": 1, "away_score": 2}
        r, _ = self._call(monkeypatch, ADMIN, "GET", matches=(scored,), query={"mode": "results"})
        assert r.json()["available"] is True

    def test_anyone_else_sees_no_button(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, MANAGER, "GET")
        assert r.json()["available"] is False

    def test_no_button_while_instagram_is_off(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        r, _ = self._call(monkeypatch, ADMIN, "GET")
        assert r.json()["available"] is False

    def test_a_day_with_no_conference_team_is_not_available(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", matches=(M_OTHER,))
        assert r.json()["available"] is False

    def test_an_unknown_conference_is_not_available(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", conference=None)
        assert r.json()["available"] is False

    def test_a_bad_date_is_400(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", query={"date": "Saturday"})
        assert r.status_code == 400

    def test_a_bad_mode_is_422(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", query={"mode": "final"})
        assert r.status_code == 422

    def test_an_admin_posts_the_schedule(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST")
        assert r.status_code == 200
        assert r.json()["media_id"] == "media-1"
        assert calls["anchor"] == (701, "away")
        assert calls["mode"] == "schedule"
        assert calls["subject"] == "3:showcase:11:2026-12-05"
        assert calls["user_token"] == "user-token"

    def test_anyone_else_is_403(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, MANAGER, "POST")
        assert r.status_code == 403
        assert "anchor" not in calls

    def test_results_before_any_score_is_404(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST", query={"mode": "results"})
        assert r.status_code == 404
        assert "anchor" not in calls

    def test_nothing_to_post_is_404(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "POST", matches=())
        assert r.status_code == 404

    def test_the_posters_reason_comes_through(self, monkeypatch, on):  # noqa: F811
        err = instagram_posts.ConferenceDayPostError(409, "This was just posted. Try again in a few minutes.")
        r, _ = self._call(monkeypatch, ADMIN, "POST", error=err)
        assert r.status_code == 409
        assert r.json()["detail"] == "This was just posted. Try again in a few minutes."
