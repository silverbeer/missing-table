"""Unit tests for notification formatters — pure functions, no I/O."""

from __future__ import annotations

from zoneinfo import ZoneInfo

import pytest

from notifications.formatters import (
    format_card,
    format_event,
    format_fulltime,
    format_goal,
    format_halftime,
    format_kickoff,
    format_lineup,
)

pytestmark = [pytest.mark.unit]

ET = ZoneInfo("America/New_York")

MATCH = {
    "home_team_id": 10,
    "away_team_id": 20,
    "home_team_name": "IFA",
    "away_team_name": "NEFC",
    "home_score": 2,
    "away_score": 1,
    "age_group_name": "U14",
    "division_name": "MLS Next Northeast",
    "scheduled_kickoff": "2026-04-22T19:30:00+00:00",
}


class TestFormatKickoff:
    def test_includes_matchup_emoji_and_tag(self):
        text = format_kickoff(MATCH, ET)
        assert "KICK-OFF" in text
        assert "IFA vs NEFC" in text
        assert "⏱" in text
        assert "U14" in text
        assert "MLS Next Northeast" in text

    def test_renders_kickoff_time_in_club_local_time(self):
        # 19:30 UTC → 15:30 ET (standard) or 14:30 EDT. Either way, hour is 2 or 3 PM.
        text = format_kickoff(MATCH, ET)
        assert ("3:30 PM" in text) or ("2:30 PM" in text)


class TestFormatGoal:
    def test_home_goal(self):
        event = {"team_id": 10, "player_name": "Smith", "match_minute": 34, "extra_time": 0}
        text = format_goal(event, MATCH, ET)
        assert "⚽" in text
        assert "Smith" in text
        assert "IFA" in text  # scoring team in the parens
        assert "34'" in text
        # Score is in the headline (first line = push title)
        assert text.splitlines()[0] == "⚽ IFA 2-1 NEFC (34')"

    def test_away_goal_uses_away_team_name(self):
        event = {"team_id": 20, "player_name": "Jones", "match_minute": 78, "extra_time": 0}
        text = format_goal(event, MATCH, ET)
        assert "Jones" in text
        assert "NEFC" in text

    def test_extra_time_minute_format(self):
        event = {"team_id": 10, "player_name": "Kim", "match_minute": 90, "extra_time": 3}
        text = format_goal(event, MATCH, ET)
        assert "90+3'" in text

    def test_missing_minute_omits_tick(self):
        event = {"team_id": 10, "player_name": "Alvarez"}
        text = format_goal(event, MATCH, ET)
        assert "Alvarez" in text
        # No stray minute-prime character, and no empty () suffix
        assert "'" not in text
        assert "()" not in text
        assert text.splitlines()[0] == "⚽ IFA 2-1 NEFC"

    def test_unknown_team_id_falls_back(self):
        event = {"team_id": 999, "player_name": "Ghost", "match_minute": 50}
        text = format_goal(event, MATCH, ET)
        assert "Unknown" in text
        assert "Ghost" in text


class TestFormatCard:
    def test_yellow_card(self):
        event = {"card_type": "yellow_card", "team_id": 10, "player_name": "Lee", "match_minute": 45}
        text = format_card(event, MATCH, ET)
        assert "🟨" in text
        assert "Yellow card" in text
        assert "Lee" in text
        assert "IFA" in text
        assert "45'" in text

    def test_red_card(self):
        event = {"card_type": "red_card", "team_id": 20, "player_name": "Patel", "match_minute": 89}
        text = format_card(event, MATCH, ET)
        assert "🟥" in text
        assert "Red card" in text
        assert "Patel" in text
        assert "NEFC" in text


class TestFormatHalftimeAndFulltime:
    def test_halftime_shows_current_score(self):
        text = format_halftime(MATCH, ET)
        assert "⏸" in text
        # Score in the headline (push title)
        assert text.splitlines()[0] == "⏸ HT · IFA 2-1 NEFC"

    def test_fulltime_shows_final_score_and_tag(self):
        text = format_fulltime(MATCH, ET)
        assert "🏁" in text
        assert text.splitlines()[0] == "🏁 FT · IFA 2-1 NEFC"
        assert "U14" in text


class TestFormatEventDispatcher:
    def test_goal_dispatches_to_format_goal(self):
        extra = {"team_id": 10, "player_name": "Smith", "match_minute": 34, "extra_time": 0}
        text = format_event("goal", MATCH, extra, ET)
        assert "⚽" in text
        assert "Smith" in text
        assert "IFA 2-1 NEFC" in text

    @pytest.mark.parametrize("card_type", ["yellow_card", "red_card"])
    def test_card_dispatches_with_type(self, card_type):
        extra = {"team_id": 10, "player_name": "Lee", "match_minute": 45}
        text = format_event(card_type, MATCH, extra, ET)
        label = "Red card" if card_type == "red_card" else "Yellow card"
        assert label in text

    @pytest.mark.parametrize("event_type", ["kickoff", "halftime", "fulltime"])
    def test_clock_events_dispatch(self, event_type):
        text = format_event(event_type, MATCH, None, ET)
        assert text is not None
        assert "IFA" in text

    def test_unknown_event_returns_none(self):
        assert format_event("substitution", MATCH, None, ET) is None


class TestScoreEdgeCases:
    def test_zero_zero_score(self):
        match = {**MATCH, "home_score": 0, "away_score": 0}
        text = format_halftime(match, ET)
        assert "IFA 0-0 NEFC" in text

    def test_none_scores_render_as_zero(self):
        match = {**MATCH, "home_score": None, "away_score": None}
        text = format_halftime(match, ET)
        assert "IFA 0-0 NEFC" in text


class TestFormatLineup:
    """SB-1610: the post says the lineup is up; names stay in Missing Table."""

    def test_names_the_team_formation_and_count(self):
        text = format_lineup({"team_id": 20, "formation": "4-3-3", "player_count": 11}, MATCH, ET)
        assert text.startswith("📋 LINEUP — IFA vs NEFC")
        assert "NEFC lineup is up in Missing Table: 11 players, 4-3-3" in text
        assert "Kick-off" in text

    def test_routed_through_format_event(self):
        assert format_event("lineup", MATCH, {"team_id": 10, "player_count": 1}, ET).count("1 player") == 1

    @pytest.mark.parametrize(
        "event", [{"team_id": 10, "player_count": 0}, {"team_id": 10}, {"team_id": 99, "player_count": 11}]
    )
    def test_nothing_to_post(self, event):
        assert format_lineup(event, MATCH, ET) is None


def _in_league(league: str | None, match_type: str = "League", **overrides) -> dict:
    division = {"id": 1, "name": "Northeast", "leagues": {"id": 1, "name": league}} if league else None
    return {**MATCH, "division_name": "Northeast", "division": division, "match_type_name": match_type, **overrides}


class TestCompetitionTag:
    """SB-1731: the tag names the competition — division names alone are ambiguous."""

    @pytest.mark.parametrize(
        ("league", "match_type", "expected"),
        [
            ("Homegrown", "League", "Homegrown League · U14 · Northeast"),
            ("Flex", "Flex", "Homegrown Flex · U14 · Northeast"),
            ("Academy", "League", "Academy · U14 · Northeast"),
            ("Homegrown", "Playoff", "Homegrown League Play-off · U14 · Northeast"),
            ("Homegrown", "Friendly", "Friendly · U14 · Northeast"),
        ],
    )
    def test_fulltime_names_the_competition(self, league, match_type, expected):
        assert format_fulltime(_in_league(league, match_type), ET).splitlines()[1] == expected

    def test_flex_match_type_wins_over_a_homegrown_division(self):
        assert format_fulltime(_in_league("Homegrown", "Flex"), ET).splitlines()[1].startswith("Homegrown Flex")

    def test_falls_back_to_home_team_league_without_a_division(self):
        match = _in_league(None, home_team_league_name="Academy", division_name="Unknown")
        assert format_fulltime(match, ET).splitlines()[1] == "Academy · U14"

    def test_tournament_is_named_by_tournament(self):
        match = _in_league("Homegrown", "Tournament", tournament_name="NAC 2026")
        assert format_fulltime(match, ET).splitlines()[1].startswith("NAC 2026 · ")

    def test_no_league_known_keeps_the_old_tag(self):
        assert format_fulltime(MATCH, ET).splitlines()[1] == "U14 · MLS Next Northeast"

    def test_every_tagged_post_carries_it(self):
        match = _in_league("Flex", "Flex")
        for text in (format_kickoff(match, ET), format_halftime(match, ET)):
            assert "Homegrown Flex · U14 · Northeast" in text
