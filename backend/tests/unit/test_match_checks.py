"""Kick-off and full-time checks for the live scorer (SB-2204).

The case that prompted them, MLS NEXT Fest 2026: IFA U15's lineup against AC
River was saved with 10 players and no keeper, so the keeper, who played the
whole match, got no appearance.
"""

from unittest.mock import patch

import pytest

import match_checks as mc
from match_minutes import minutes_lost_to_reds

pytestmark = [pytest.mark.unit, pytest.mark.backend]

IFA, RIVER = 19, 700
COLE, DECLAN, BENCH = 1, 11, 12
CODES = ["GK", "LB", "LCB", "RCB", "RB", "LCM", "CDM", "RCM", "LW", "ST", "RW"]
XI = [{"position": c, "player_id": i} for i, c in enumerate(CODES, start=1)]
SQUAD = [{"id": i, "jersey_number": i, "display_name": f"Player {i}"} for i in range(1, 13)]
RISK = {
    "previous_match": {"opponent": "ALBION"},
    "players": [{"player_id": DECLAN, "player_name": "Declan M", "jersey_number": 32}],
}


def kickoff(**kw):
    return mc.KickoffFacts(**{"team_id": IFA, "team_name": "IFA", "size": 11, "has_squad": True, "lineup": XI, **kw})


def full_time(**kw):
    base = {"team_id": IFA, "team_name": "IFA", "size": 11, "match_minutes": 60, "squad": SQUAD[:11]}
    return mc.FullTimeFacts(**{**base, "minutes": dict.fromkeys(range(1, 12), 60), **kw})


def codes(rules, facts):
    return [w["code"] for w in mc.run(rules, [facts])]


class TestKickoffRules:
    def test_a_full_lineup_is_quiet(self):
        assert codes(mc.KICKOFF_RULES, kickoff()) == []

    def test_ten_players_and_no_keeper(self):
        warnings = mc.run(mc.KICKOFF_RULES, [kickoff(lineup=XI[1:])])
        assert [w["code"] for w in warnings] == ["short_lineup", "no_keeper"]
        assert warnings[0]["message"] == "Only 10 of 11 players in the lineup."
        assert warnings[0]["team_id"] == IFA

    def test_an_empty_slot_is_not_a_player(self):
        lineup = [{"position": "GK", "player_id": None}, *XI[1:]]
        assert codes(mc.KICKOFF_RULES, kickoff(lineup=lineup)) == ["short_lineup", "no_keeper"]

    @pytest.mark.parametrize("lineup", [None, []])
    def test_no_lineup_warns_once(self, lineup):
        assert codes(mc.KICKOFF_RULES, kickoff(lineup=lineup)) == ["no_lineup"]

    def test_a_team_with_no_squad_is_never_warned(self):
        assert codes(mc.KICKOFF_RULES, kickoff(has_squad=False, lineup=None)) == []

    def test_futsal_is_five_a_side(self):
        assert mc.team_size("futsal") == 5
        assert mc.team_size("soccer") == mc.team_size(None) == 11
        assert codes(mc.KICKOFF_RULES, kickoff(size=5, lineup=XI[:5])) == []

    def test_a_starter_sent_off_last_match(self):
        (w,) = mc.run(mc.KICKOFF_RULES, [kickoff(suspension_risk=RISK)])
        assert w["code"] == "sent_off_last_match"
        assert "vs ALBION" in w["message"]
        assert w["players"] == [{"player_id": DECLAN, "jersey_number": 32, "name": "Declan M"}]

    def test_sent_off_last_match_but_not_starting(self):
        lineup = [p if p["player_id"] != DECLAN else {**p, "player_id": BENCH} for p in XI]
        assert codes(mc.KICKOFF_RULES, kickoff(lineup=lineup, suspension_risk=RISK)) == []


class TestFullTimeRules:
    def test_a_complete_match_is_quiet(self):
        assert codes(mc.FULL_TIME_RULES, full_time()) == []

    def test_a_missing_keeper(self):
        warnings = mc.run(mc.FULL_TIME_RULES, [full_time(minutes=dict.fromkeys(range(2, 12), 60))])
        assert [w["code"] for w in warnings] == ["no_minutes", "minutes_total"]
        assert [p["player_id"] for p in warnings[0]["players"]] == [COLE]
        assert warnings[1]["message"] == "Minutes don't add up: 600 recorded, 660 expected (60 missing)."

    def test_an_unused_sub_is_listed_though_the_total_is_right(self):
        assert codes(mc.FULL_TIME_RULES, full_time(squad=SQUAD)) == ["no_minutes"]

    def test_a_red_lowers_the_expected_total(self):
        minutes = {**dict.fromkeys(range(1, 12), 60), DECLAN: 30}
        assert codes(mc.FULL_TIME_RULES, full_time(minutes=minutes, lost_to_reds=30)) == []
        assert codes(mc.FULL_TIME_RULES, full_time(minutes=minutes)) == ["minutes_total"]

    def test_too_many_minutes(self):
        (w,) = mc.run(mc.FULL_TIME_RULES, [full_time(lost_to_reds=30)])
        assert "(30 too many)" in w["message"]

    @pytest.mark.parametrize("minutes", [{}, dict.fromkeys(range(1, 12), 0)])
    def test_nothing_recorded_is_not_a_gap(self, minutes):
        assert codes(mc.FULL_TIME_RULES, full_time(minutes=minutes)) == []


class TestMinutesLostToReds:
    @staticmethod
    def red(minute, player):
        return {"event_type": "red_card", "match_minute": minute, "player_id": player}

    def test_two_reds_add_up(self):
        assert minutes_lost_to_reds([1, 2, 3], [self.red(30, 1), self.red(50, 2)], 30) == 40

    def test_a_red_to_the_bench_costs_nothing(self):
        assert minutes_lost_to_reds([1, 2], [self.red(30, 9)], 30) == 0

    def test_a_player_already_off_costs_nothing(self):
        sub = {"event_type": "substitution", "match_minute": 20, "player_id": 9, "player_out_id": 1}
        assert minutes_lost_to_reds([1, 2], [sub, self.red(30, 1)], 30) == 0


@pytest.mark.parametrize(
    ("match", "expected"),
    [
        ({"match_status": "scheduled"}, mc.KICKOFF),
        ({"match_status": "live", "kickoff_time": "t"}, None),
        ({"match_status": "completed", "kickoff_time": "t"}, mc.FULL_TIME),
        ({"match_status": "completed"}, None),
        ({"match_status": "forfeit"}, None),
    ],
)
def test_stage(match, expected):
    assert mc.stage(match) == expected


MATCH = {
    "id": 12495,
    "home_team_id": IFA,
    "away_team_id": RIVER,
    "home_team_name": "IFA",
    "away_team_name": "AC River",
    "season_id": 184,
    "age_group_id": 3,
    "match_date": "2026-12-10",
    "match_status": "scheduled",
    "kickoff_time": None,
    "half_duration": 30,
    "sport_type": "soccer",
}
DONE = {**MATCH, "match_status": "completed", "kickoff_time": "2026-12-10T15:00:00Z"}


@pytest.fixture
def api():
    from fastapi.testclient import TestClient

    from app import app
    from auth import get_current_user_required

    user = {"user_id": "u1", "username": "tom", "role": "admin"}
    app.dependency_overrides[get_current_user_required] = lambda: user
    with (
        patch("app.match_dao") as match_dao,
        patch("app.match_event_dao") as events,
        patch("app.player_stats_dao") as stats,
        patch("app.roster_dao") as roster,
        patch("app.lineup_dao") as lineups,
        patch("app.auth_manager") as auth,
    ):
        match_dao.get_match_by_id.return_value = MATCH
        match_dao.get_team_matches_through.return_value = []
        auth.can_edit_match.return_value = True
        roster.get_team_roster.side_effect = lambda team, season, age: SQUAD if team == IFA else []
        lineups.get_lineup.side_effect = lambda m, team, **kw: {"positions": XI[1:]} if team == IFA else None
        events.get_events.return_value = []
        try:
            yield {
                "get": lambda: TestClient(app).get("/api/matches/12495/checks"),
                "user": user,
                "match_dao": match_dao,
                "events": events,
                "stats": stats,
                "lineups": lineups,
                "auth": auth,
            }
        finally:
            app.dependency_overrides.clear()


class TestEndpoint:
    def test_kickoff(self, api):
        body = api["get"]().json()
        assert body["stage"] == "kickoff"
        assert [(w["team_id"], w["code"]) for w in body["warnings"]] == [(IFA, "short_lineup"), (IFA, "no_keeper")]

    def test_full_time_counts_the_red(self, api):
        api["match_dao"].get_match_by_id.return_value = DONE
        rows = [{"player_id": i, "started": True, "minutes_played": 60} for i in range(1, 11)]
        rows += [
            {"player_id": DECLAN, "started": True, "minutes_played": 20},
            {"player_id": BENCH, "started": False, "minutes_played": 0},
        ]
        api["stats"].get_team_match_stats.side_effect = lambda m, team: rows if team == IFA else []
        api["events"].get_events.return_value = [
            {"event_type": "red_card", "team_id": IFA, "player_id": DECLAN, "match_minute": 20}
        ]
        body = api["get"]().json()
        assert body["stage"] == "full_time"
        assert [w["code"] for w in body["warnings"]] == ["no_minutes"]
        assert [p["player_id"] for p in body["warnings"][0]["players"]] == [BENCH]

    def test_a_team_manager_sees_only_their_team(self, api):
        api["user"].update(role="team-manager", team_id=RIVER)
        assert api["get"]().json() == {"stage": "kickoff", "warnings": []}

    def test_someone_elses_match_is_403(self, api):
        api["auth"].can_edit_match.return_value = False
        assert api["get"]().status_code == 403

    def test_a_failed_read_is_an_error_not_all_clear(self, api):
        api["lineups"].get_lineup.side_effect = RuntimeError("db down")
        r = api["get"]()
        assert r.status_code == 500
        assert "db down" not in r.text

    def test_unreadable_stats_are_an_error_not_all_clear(self, api):
        api["match_dao"].get_match_by_id.return_value = DONE
        api["stats"].get_team_match_stats.side_effect = None
        api["stats"].get_team_match_stats.return_value = []
        assert api["get"]().status_code == 500
