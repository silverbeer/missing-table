"""get_match_result and get_match_preview (SB-2185): one match, before and after.

The default world is the scraper's: a scored match with no live-scored goals,
no logged kicks and no lineup. Populated is the special case.
"""

from dataclasses import replace

import pytest
from mt_ai_fakes import FakeMatches, match_row
from mt_mcp_harness import served

from mt_ai.tools.schemas import Viewer
from mt_tools.match_report import get_match_preview, get_match_result

pytestmark = [pytest.mark.unit, pytest.mark.backend]

VIEWER = Viewer(include_test=False)
HOME, AWAY = 102, 100
ROSTER = {
    9: {"jersey_number": 9, "first_name": "Samuel", "last_name": "Kowalczyk"},
    1: {"jersey_number": 1, "first_name": "Oliver", "last_name": "Pemberton"},
    4: {"jersey_number": 4, "first_name": "Liam", "last_name": "Fitzgerald"},
}
SURNAMES = ("Kowalczyk", "Pemberton", "Fitzgerald", "Hargreaves")


class FakeEvents:
    def __init__(self, events=None, kicks=None, fail_events=False, fail_kicks=False):
        self.events, self.kicks = events or [], kicks or []
        self.fail_events, self.fail_kicks = fail_events, fail_kicks

    def get_key_events(self, match_id):
        return None if self.fail_events else list(self.events)

    def get_goal_events_for_matches(self, match_ids):
        return {}

    def get_shootout_kicks(self, match_id):
        return None if self.fail_kicks else list(self.kicks)


class FakeRoster:
    def get_player_by_id(self, player_id):
        return ROSTER.get(player_id)


class FakePreview:
    def __init__(self, data=None, fail=False):
        self.data, self.fail, self.calls = data, fail, []

    def get_match_preview(self, home_team_id, away_team_id, *, raise_on_error=False, **kw):
        self.calls.append({"home_team_id": home_team_id, "away_team_id": away_team_id, **kw})
        if self.fail:
            raise RuntimeError("PostgREST down")
        return self.data or {"home_team_recent": [], "away_team_recent": [], "common_opponents": [], "head_to_head": []}


class FakeLineups:
    def __init__(self, by_team=None, fail=False):
        self.by_team, self.fail = by_team or {}, fail

    def get_lineup(self, match_id, team_id, *, raise_on_error=False):
        if self.fail:
            raise RuntimeError("PostgREST down")
        return self.by_team.get(team_id)


def goal(minute, team_id, player_id=None, name=None, assist=None):
    return {
        "event_type": "goal",
        "match_minute": minute,
        "team_id": team_id,
        "player_id": player_id,
        "player_name": name,
        "assist_player_id": assist,
    }


def kick(team_id, scored, player_id=None, name=None, saved_by=None, saved_by_name=None):
    return {
        "event_type": "penalty_kick",
        "team_id": team_id,
        "player_id": player_id,
        "player_name": name,
        "penalty_scored": scored,
        "saved_by_player_id": saved_by,
        "saved_by_player_name": saved_by_name,
    }


def deps_with(make_deps, row=None, **kw):
    row = row or match_row(7, "2026-11-07", match_status="completed", home_score=1, away_score=1)
    base = replace(make_deps(matches=FakeMatches([row])), roster=FakeRoster())
    defaults = {"events": FakeEvents(), "preview": FakePreview(), "lineups": FakeLineups()}
    return replace(base, **{**defaults, **kw})


def leaks(data) -> bool:
    return any(s in str(data) for s in SURNAMES)


class TestResultScrapedOnly:
    """The default: a scraped score, nothing live-scored."""

    def test_score_stands_goals_and_shootout_are_absent_not_zero(self, make_deps):
        r = get_match_result(deps_with(make_deps), 7, viewer=VIEWER)
        assert r.error is None
        assert (r.home_score, r.away_score) == (1, 1)
        assert r.decided_by == "draw" and r.winner is None
        assert r.goals is None and r.goals_unattributed is None
        assert r.shootout is None
        assert "not recorded" in r.meta.coverage

    def test_a_fixture_has_no_score(self, make_deps):
        row = match_row(7, "2026-12-20", home_score=0, away_score=0)
        r = get_match_result(deps_with(make_deps, row), 7, viewer=VIEWER)
        assert (r.home_score, r.away_score, r.decided_by) == (None, None, None)
        assert r.meta.coverage is None  # nothing to apologise for before kick-off

    def test_totals_without_a_kick_log_never_invent_kicks(self, make_deps):
        row = match_row(
            7, "2026-11-07", match_status="completed", home_score=2, away_score=2,
            home_penalty_score=4, away_penalty_score=3,
        )  # fmt: skip
        r = get_match_result(deps_with(make_deps, row), 7, viewer=VIEWER)
        assert (r.home_penalties, r.away_penalties) == (4, 3)
        assert r.decided_by == "shootout" and r.winner == "home"
        assert r.shootout is None
        assert "never invent" in r.meta.coverage


class TestResultPopulated:
    def test_scorers_and_shootout_in_kick_order_capped(self, make_deps):
        row = match_row(
            7, "2026-11-07", match_status="completed", home_score=1, away_score=1,
            home_penalty_score=1, away_penalty_score=0,
        )  # fmt: skip
        events = FakeEvents(
            events=[goal(30, AWAY, name="X"), goal(12, HOME, 9, assist=4), {"event_type": "yellow_card"}],
            kicks=[
                kick(HOME, True, 9),
                kick(AWAY, False, name="Ethan Hargreaves", saved_by=1),
                kick(HOME, False, 4),
            ],
        )
        r = get_match_result(deps_with(make_deps, row, events=events), 7, viewer=VIEWER)

        assert [(g.minute, g.side, g.scorer, g.assist) for g in r.goals] == [
            (12, "home", "#9 Samuel K.", "#4 Liam F."),
            (30, "away", None, None),
        ]
        assert r.goals_unattributed == 1
        assert [(k.order, k.side, k.taker, k.outcome, k.saved_by) for k in r.shootout] == [
            (1, "home", "#9 Samuel K.", "scored", None),
            (2, "away", "Ethan H.", "missed", "#1 Oliver P."),
            (3, "home", "#4 Liam F.", "missed", None),
        ]
        assert not leaks(r.model_dump())

    def test_a_failed_kick_read_says_so_and_keeps_the_rest(self, make_deps):
        events = FakeEvents(events=[goal(12, HOME, 9)], fail_kicks=True)
        r = get_match_result(deps_with(make_deps, events=events), 7, viewer=VIEWER)
        assert r.error.kind == "unavailable" and "shootout" in r.error.message
        assert r.shootout is None and r.goals[0].scorer == "#9 Samuel K."


class TestResultErrors:
    def test_unknown_match(self, make_deps):
        assert get_match_result(deps_with(make_deps), 999, viewer=VIEWER).error.kind == "not_found"

    def test_failed_match_read_is_unavailable_not_unknown(self, make_deps):
        deps = replace(deps_with(make_deps), matches=FakeMatches(fail=True))
        assert get_match_result(deps, 7, viewer=VIEWER).error.kind == "unavailable"

    def test_a_test_match_is_hidden_from_a_real_viewer(self, make_deps):
        row = match_row(7, "2026-11-07", is_test=True)
        assert get_match_result(deps_with(make_deps, row), 7, viewer=VIEWER).error.kind == "not_found"


def past(match_id, home, away, hs, as_, **kw):
    return {
        "id": match_id, "match_date": "2026-10-01", "home_team_id": home, "away_team_id": away,
        "home_team_name": f"T{home}", "away_team_name": f"T{away}", "home_score": hs, "away_score": as_,
        "season_name": "2026-2027", "age_group_name": "U15", "match_type_name": "League", **kw,
    }  # fmt: skip


class TestPreview:
    def test_scraped_only_blocks_are_empty_and_lineups_absent(self, make_deps):
        row = match_row(7, "2026-12-20", scheduled_kickoff="2026-12-20T15:00:00+00:00", location="Pitch 3")
        r = get_match_preview(deps_with(make_deps, row), 7, viewer=VIEWER)
        assert r.error is None
        assert r.match.kickoff.startswith("2026-12-20T15") and r.match.location == "Pitch 3"
        assert r.match.competition == "League"
        assert r.recent_form.home == [] and r.head_to_head == [] and r.common_opponents == []
        assert r.lineups.home is None and r.lineups.away is None

    def test_reads_each_side_at_its_own_age(self, make_deps):
        row = match_row(7, "2026-12-20", season_id=5, match_type_id=1, home_age_group_id=16)
        preview = FakePreview()
        get_match_preview(deps_with(make_deps, row, preview=preview), 7, viewer=VIEWER)
        call = preview.calls[0]
        assert (call["home_team_id"], call["away_team_id"], call["season_id"]) == (HOME, AWAY, 5)
        assert call["home_age_group_id"] == 16 and call["match_type_id"] == 1

    def test_populated_blocks(self, make_deps):
        data = {
            "home_team_recent": [past(1, HOME, 50, 3, 1), past(7, HOME, AWAY, 0, 0)],
            "away_team_recent": [past(2, 50, AWAY, 2, 2)],
            "common_opponents": [
                {"opponent_id": 50, "opponent_name": "T50",
                 "home_team_matches": [past(1, HOME, 50, 3, 1)], "away_team_matches": [past(2, 50, AWAY, 2, 2)]},
            ],
            "head_to_head": [past(3, AWAY, HOME, 2, 1, home_penalty_score=None)],
        }  # fmt: skip
        lineups = FakeLineups(
            {
                HOME: {
                    "formation_name": "4-3-3",
                    "positions": [
                        {"player_id": 9, "position": "ST", "jersey_number": 9, "first_name": "Samuel",
                         "last_name": "Kowalczyk", "display_name": "Samuel Kowalczyk"},
                        {"position": "GK"},  # an empty slot is nobody
                    ],
                },
                AWAY: {"formation_name": "4-4-2", "positions": []},  # a formation with nobody in it
            }
        )  # fmt: skip
        deps = deps_with(make_deps, preview=FakePreview(data), lineups=lineups)
        r = get_match_preview(deps, 7, viewer=VIEWER)

        assert [(m.match_id, m.result) for m in r.recent_form.home] == [(1, "W")]  # never the match itself
        assert r.recent_form.away[0].result == "D"
        assert r.common_opponents[0].opponent == "T50"
        assert r.head_to_head[0].result is None and r.head_to_head[0].home_team == f"T{AWAY}"
        assert r.lineups.home.formation == "4-3-3"
        assert [(p.position, p.player) for p in r.lineups.home.players] == [("ST", "#9 Samuel K.")]
        assert r.lineups.away is None
        assert not leaks(r.model_dump())

    def test_a_failed_preview_read_is_null_not_empty(self, make_deps):
        deps = deps_with(make_deps, preview=FakePreview(fail=True), lineups=FakeLineups(fail=True))
        r = get_match_preview(deps, 7, viewer=VIEWER)
        assert r.recent_form is None and r.head_to_head is None and r.common_opponents is None
        assert r.lineups is None
        assert r.error.kind == "unavailable" and "lineups" in r.error.message
        assert r.match is not None  # the header still stands

    def test_unknown_match(self, make_deps):
        assert get_match_preview(deps_with(make_deps), 999, viewer=VIEWER).error.kind == "not_found"


class TestOverMcp:
    async def test_a_fan_can_call_both(self, make_deps):
        events = FakeEvents(events=[goal(12, HOME, 9)], kicks=[kick(HOME, True, 9)])
        async with served(deps_with(make_deps, events=events)) as s, s.session("fan") as session:
            tools = {t.name: t for t in (await session.list_tools()).tools}
            result = (await session.call_tool("get_match_result", {"match_id": 7})).structured_content
            preview = (await session.call_tool("get_match_preview", {"match_id": 7})).structured_content
        assert tools["get_match_result"].input_schema["required"] == ["match_id"]
        assert tools["get_match_preview"].input_schema["required"] == ["match_id"]
        assert result["shootout"][0]["taker"] == "#9 Samuel K."
        assert preview["match"]["home"]["name"] == "IFA"
        assert not leaks(result)

    async def test_a_crash_is_a_generic_message(self, make_deps, monkeypatch):
        import mt_tools.match_report as mod

        def boom(*_a, **_k):
            raise RuntimeError("secret detail")

        monkeypatch.setattr(mod, "_header", boom)
        async with served(deps_with(make_deps)) as s, s.session("fan") as session:
            result = await session.call_tool("get_match_result", {"match_id": 7})
        assert result.is_error and "secret" not in str(result.content)
