"""Live penalty shootouts, kick by kick (SB-2127)."""

from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from dao.live_shootout import shootout_eligible, shootout_tally, shootout_winner, start_shootout_refusal
from notifications.formatters import format_fulltime
from tests.unit.test_live_scoring_idempotency import _live_match, _override_auth

HOME, AWAY = 1, 2


def kick(team_id: int, scored: bool, **extra) -> dict:
    return {"event_type": "penalty_kick", "team_id": team_id, "penalty_scored": scored, "is_deleted": False, **extra}


@pytest.mark.unit
class TestShootoutEligible:
    def test_league_match_never_goes_to_pens(self):
        assert not shootout_eligible({"match_type": {"name": "League", "shootout_points": False}})

    def test_flex_goes_to_pens(self):
        assert shootout_eligible({"match_type": {"name": "Flex", "shootout_points": True}})

    def test_fest_tournament_flag_goes_to_pens(self):
        match = {"match_type": {"name": "Tournament"}, "tournament": {"shootout_points": True}, "tournament_id": 9}
        assert shootout_eligible(match)

    def test_knockout_round_goes_to_pens(self):
        match = {"match_type": {"name": "Tournament"}, "tournament_id": 4, "tournament_round": "semifinal"}
        assert shootout_eligible(match)

    def test_group_stage_without_flag_does_not(self):
        match = {"match_type": {"name": "Tournament"}, "tournament_id": 4, "tournament_round": "group_stage"}
        assert not shootout_eligible(match)

    def test_tournament_without_round_or_flag_does_not(self):
        assert not shootout_eligible({"match_type": {"name": "Tournament"}, "tournament_id": 4})

    def test_round_without_tournament_does_not(self):
        assert not shootout_eligible({"tournament_round": "final"})


@pytest.mark.unit
class TestShootoutTally:
    def test_counts_scored_kicks_per_side(self):
        kicks = [kick(HOME, True), kick(AWAY, False), kick(HOME, True), kick(AWAY, True)]
        assert shootout_tally(kicks, HOME, AWAY) == (2, 1)

    def test_undone_kicks_do_not_count(self):
        kicks = [kick(HOME, True, is_deleted=True), kick(AWAY, True)]
        assert shootout_tally(kicks, HOME, AWAY) == (0, 1)

    def test_other_event_types_and_teams_are_ignored(self):
        kicks = [{"event_type": "goal", "team_id": HOME, "is_deleted": False}, kick(99, True)]
        assert shootout_tally(kicks, HOME, AWAY) == (0, 0)

    def test_no_kicks_is_nil_nil(self):
        assert shootout_tally([], HOME, AWAY) == (0, 0)


@pytest.mark.unit
class TestShootoutWinner:
    """Best of N, then sudden death. U15 at Fest was best of 3, U16 best of 5."""

    def test_best_of_3_won_3_1_after_five_kicks(self):
        # IFA ✓✓✓, NEFC ✓✕: NEFC has one kick left and cannot reach 3.
        kicks = [kick(HOME, True), kick(AWAY, True), kick(HOME, True), kick(AWAY, False), kick(HOME, True)]
        assert shootout_winner(kicks, HOME, AWAY, 3) == "home"

    def test_one_nil_after_one_kick_each_is_not_decided(self):
        assert shootout_winner([kick(HOME, True), kick(AWAY, False)], HOME, AWAY, 3) is None

    def test_same_kicks_are_decided_earlier_in_best_of_3_than_best_of_5(self):
        kicks = [kick(HOME, True), kick(AWAY, False), kick(HOME, True), kick(AWAY, False)]
        assert shootout_winner(kicks, HOME, AWAY, 3) == "home"
        assert shootout_winner(kicks, HOME, AWAY, 5) is None

    def test_level_after_regulation_kicks_goes_to_sudden_death(self):
        kicks = [kick(HOME, True), kick(AWAY, True)] * 3
        assert shootout_winner(kicks, HOME, AWAY, 3) is None

    def test_sudden_death_needs_both_sides_to_kick(self):
        kicks = [kick(HOME, True), kick(AWAY, True)] * 3 + [kick(HOME, True)]
        assert shootout_winner(kicks, HOME, AWAY, 3) is None
        assert shootout_winner([*kicks, kick(AWAY, False)], HOME, AWAY, 3) == "home"

    def test_no_best_of_means_five(self):
        kicks = [kick(HOME, True), kick(AWAY, False)] * 2
        assert shootout_winner(kicks, HOME, AWAY, None) is None
        assert shootout_winner(kicks, HOME, AWAY, 3) == "home"

    def test_undone_kicks_do_not_count(self):
        kicks = [kick(HOME, True), kick(AWAY, False)] * 2 + [kick(HOME, True, is_deleted=True)]
        assert shootout_winner(kicks, HOME, AWAY, 3) == "home"
        assert shootout_winner(kicks[:3], HOME, AWAY, 3) is None


@pytest.mark.unit
class TestStartShootoutRefusal:
    def _state(self, **overrides):
        state = _live_match(home_score=1, away_score=1, second_half_start="2026-07-19T15:00:00+00:00")
        state["shootout_eligible"] = True
        state.update(overrides)
        return state

    def test_level_eligible_match_may_go_to_pens(self):
        assert start_shootout_refusal(self._state()) is None

    def test_nil_nil_counts_as_level(self):
        assert start_shootout_refusal(self._state(home_score=None, away_score=0)) is None

    def test_not_level(self):
        assert "level" in start_shootout_refusal(self._state(home_score=2))

    def test_not_eligible(self):
        assert "does not settle draws" in start_shootout_refusal(self._state(shootout_eligible=False))

    def test_ended(self):
        assert "Reopen" in start_shootout_refusal(self._state(match_end_time="2026-07-19T16:00:00+00:00"))

    def test_not_kicked_off(self):
        assert "kicked off" in start_shootout_refusal(self._state(kickoff_time=None))


@pytest.mark.unit
class TestFulltimePush:
    TZ = ZoneInfo("America/New_York")

    def _match(self, **overrides):
        match = {"home_team_name": "IFA", "away_team_name": "NEFC", "home_score": 1, "away_score": 1}
        match.update(overrides)
        return match

    def test_shootout_result_rides_on_the_headline(self):
        text = format_fulltime(self._match(home_penalty_score=5, away_penalty_score=4), self.TZ)
        assert text.splitlines()[0] == "🏁 FT · IFA 1-1 NEFC (5-4 pens)"

    def test_no_shootout_no_suffix(self):
        assert "PK" not in format_fulltime(self._match(), self.TZ)

    def test_pens_on_a_decided_match_are_ignored(self):
        text = format_fulltime(self._match(home_score=2, home_penalty_score=5, away_penalty_score=4), self.TZ)
        assert "PK" not in text


def _post_clock(
    action: str,
    match: dict,
    live_state: dict | None = None,
    kicks: list[dict] | None = None,
    body: dict | None = None,
):
    from fastapi.testclient import TestClient

    from app import app

    _override_auth(app)
    with (
        patch("app.match_dao") as mock_match_dao,
        patch("app.match_event_dao") as mock_event_dao,
        patch("app.auth_manager") as mock_auth,
        patch("app.notify_event_task"),
        patch("app.player_stats_dao"),
        patch("app.compute_minutes_played", return_value={}),
    ):
        mock_match_dao.get_match_by_id.return_value = match
        mock_match_dao.update_match_clock.return_value = {"match_id": 123, "match_status": "live"}
        mock_match_dao.get_live_match_state.return_value = live_state or {"match_id": 123}
        mock_match_dao.update_penalty_scores.return_value = True
        mock_event_dao.get_shootout_kicks.return_value = kicks or []
        mock_event_dao.get_events.return_value = []
        mock_auth.can_edit_match.return_value = True
        try:
            response = TestClient(app).post("/api/matches/123/live/clock", json={"action": action, **(body or {})})
        finally:
            app.dependency_overrides.clear()
        return response, mock_match_dao, mock_event_dao


LEVEL = {"home_score": 1, "away_score": 1, "second_half_start": "2026-07-19T15:00:00+00:00"}
IN_SHOOTOUT = {**LEVEL, "shootout_start": "2026-07-19T15:50:00+00:00", "shootout_best_of": 3}


@pytest.mark.unit
class TestShootoutClock:
    def test_start_shootout_on_a_level_eligible_match(self):
        match = _live_match(**LEVEL)
        response, dao, events = _post_clock("start_shootout", match, {**match, "shootout_eligible": True})
        assert response.status_code == 200
        dao.update_match_clock.assert_called_once()
        assert dao.update_match_clock.call_args.args[1] == "start_shootout"
        assert dao.update_match_clock.call_args.kwargs["best_of"] is None  # DAO default: 5
        assert events.create_event.call_args.kwargs["message"] == "Penalty shootout"

    def test_start_shootout_best_of_3(self):
        match = _live_match(**LEVEL)
        response, dao, _ = _post_clock(
            "start_shootout", match, {**match, "shootout_eligible": True}, body={"best_of": 3}
        )
        assert response.status_code == 200
        assert dao.update_match_clock.call_args.kwargs["best_of"] == 3

    def test_best_of_out_of_range_is_refused(self):
        match = _live_match(**LEVEL)
        response, dao, _ = _post_clock(
            "start_shootout", match, {**match, "shootout_eligible": True}, body={"best_of": 11}
        )
        assert response.status_code == 422
        dao.update_match_clock.assert_not_called()

    def test_league_match_cannot_go_to_pens(self):
        match = _live_match(**LEVEL)
        response, dao, _ = _post_clock("start_shootout", match, {**match, "shootout_eligible": False})
        assert response.status_code == 409
        dao.update_match_clock.assert_not_called()

    def test_match_not_level_cannot_go_to_pens(self):
        match = _live_match(**{**LEVEL, "home_score": 2})
        response, dao, _ = _post_clock("start_shootout", match, {**match, "shootout_eligible": True})
        assert response.status_code == 409
        dao.update_match_clock.assert_not_called()

    def test_start_shootout_replay_is_a_no_op(self):
        response, dao, _ = _post_clock("start_shootout", _live_match(**IN_SHOOTOUT))
        assert response.status_code == 200
        dao.update_match_clock.assert_not_called()

    def test_level_shootout_cannot_end(self):
        kicks = [kick(HOME, True), kick(AWAY, True)]
        response, dao, _ = _post_clock("end_match", _live_match(**IN_SHOOTOUT), kicks=kicks)
        assert response.status_code == 409
        assert "1-1" in response.json()["detail"]
        dao.update_match_clock.assert_not_called()

    def test_undecided_shootout_cannot_end(self):
        # Best of 3, 1-0 after one kick each: the other side can still catch up.
        kicks = [kick(HOME, True), kick(AWAY, False)]
        response, dao, _ = _post_clock("end_match", _live_match(**IN_SHOOTOUT), kicks=kicks)
        assert response.status_code == 409
        assert "not decided" in response.json()["detail"]
        dao.update_match_clock.assert_not_called()

    def test_decided_shootout_ends_the_match_with_its_result(self):
        # Yesterday's U15 game: best of 3, won 3-1.
        kicks = [kick(HOME, True), kick(AWAY, True), kick(HOME, True), kick(AWAY, False), kick(HOME, True)]
        response, dao, _ = _post_clock("end_match", _live_match(**IN_SHOOTOUT), kicks=kicks)
        assert response.status_code == 200
        dao.update_penalty_scores.assert_called_once_with(123, 3, 1, updated_by="test-user-id")
        assert dao.update_match_clock.call_args.args[1] == "end_match"
        # The score is never touched by a shootout.
        dao.update_match_score.assert_not_called()

    def test_end_match_without_shootout_does_not_write_pens(self):
        response, dao, events = _post_clock("end_match", _live_match(**LEVEL))
        assert response.status_code == 200
        dao.update_penalty_scores.assert_not_called()
        events.get_shootout_kicks.assert_not_called()

    def test_cancel_shootout_before_any_kick(self):
        response, dao, _ = _post_clock("cancel_shootout", _live_match(**IN_SHOOTOUT))
        assert response.status_code == 200
        assert dao.update_match_clock.call_args.args[1] == "cancel_shootout"

    def test_cancel_shootout_refused_once_kicks_exist(self):
        response, dao, _ = _post_clock("cancel_shootout", _live_match(**IN_SHOOTOUT), kicks=[kick(HOME, False)])
        assert response.status_code == 409
        dao.update_match_clock.assert_not_called()


def _post_kick(body: dict, match: dict, kicks_after: list[dict] | None = None, player: dict | None = None):
    from fastapi.testclient import TestClient

    from app import app

    _override_auth(app)
    with (
        patch("app.match_dao") as mock_match_dao,
        patch("app.match_event_dao") as mock_event_dao,
        patch("app.auth_manager") as mock_auth,
        patch("app.roster_dao") as mock_roster,
        patch("app.player_stats_dao") as mock_stats,
    ):
        mock_match_dao.get_match_by_id.return_value = match
        mock_match_dao.get_live_match_state.return_value = {"match_id": 123, "shootout_start": match.get("shootout_start")}
        mock_event_dao.get_event_by_client_id.return_value = None
        mock_event_dao.create_event.return_value = {"id": 1}
        mock_event_dao.get_shootout_kicks.return_value = kicks_after or []
        mock_roster.get_player_by_id.return_value = player
        mock_auth.can_edit_match.return_value = True
        try:
            response = TestClient(app).post("/api/matches/123/live/penalty", json=body)
        finally:
            app.dependency_overrides.clear()
        return response, mock_match_dao, mock_event_dao, mock_stats


@pytest.mark.unit
class TestPenaltyKickEndpoint:
    def test_kick_outside_a_shootout_is_refused(self):
        response, _, events, _ = _post_kick({"team_id": HOME, "scored": True}, _live_match(**LEVEL))
        assert response.status_code == 409
        events.create_event.assert_not_called()

    def test_kick_after_full_time_is_refused(self):
        match = _live_match(**IN_SHOOTOUT, match_end_time="2026-07-19T16:00:00+00:00", match_status="completed")
        response, _, events, _ = _post_kick({"team_id": HOME, "scored": True}, match)
        assert response.status_code == 409
        events.create_event.assert_not_called()

    def test_missed_kick_records_the_keeper_who_saved_it(self):
        keeper = {"id": 31, "team_id": AWAY, "display_name": "Cole R", "jersey_number": 31}
        body = {"team_id": HOME, "scored": False, "saved_by_player_id": 31}
        response, _, events, _ = _post_kick(body, _live_match(**IN_SHOOTOUT), player=keeper)
        assert response.status_code == 200, response.text
        kw = events.create_event.call_args.kwargs
        assert (kw["saved_by_player_id"], kw["saved_by_player_name"]) == (31, "Cole R")
        assert kw["message"].endswith("missed ❌ (saved by Cole R)")

    def test_keeper_must_be_on_the_other_team(self):
        keeper = {"id": 31, "team_id": HOME, "display_name": "Own GK", "jersey_number": 31}
        body = {"team_id": HOME, "scored": False, "saved_by_player_id": 31}
        response, _, events, _ = _post_kick(body, _live_match(**IN_SHOOTOUT), player=keeper)
        assert response.status_code == 400
        events.create_event.assert_not_called()

    def test_scored_kick_with_a_save_is_refused(self):
        body = {"team_id": HOME, "scored": True, "saved_by_player_name": "GK"}
        response, _, events, _ = _post_kick(body, _live_match(**IN_SHOOTOUT))
        assert response.status_code == 400
        events.create_event.assert_not_called()

    def test_kick_from_a_team_not_in_the_match_is_refused(self):
        response, _, events, _ = _post_kick({"team_id": 99, "scored": True}, _live_match(**IN_SHOOTOUT))
        assert response.status_code == 400
        events.create_event.assert_not_called()

    def test_kick_is_recorded_and_the_running_score_rederived(self):
        after = [kick(HOME, True), kick(AWAY, False)]
        player = {"id": 7, "team_id": HOME, "display_name": "Sam R.", "jersey_number": 9}
        response, dao, events, stats = _post_kick(
            {"team_id": HOME, "scored": True, "player_id": 7}, _live_match(**IN_SHOOTOUT), after, player
        )
        assert response.status_code == 200
        created = events.create_event.call_args.kwargs
        assert created["event_type"] == "penalty_kick"
        assert created["penalty_scored"] is True
        assert created["player_name"] == "Sam R."
        assert created["message"] == "Pen: Sam R. scored ✅"
        # No minute: a shootout kick is not match time.
        assert created.get("match_minute") is None
        dao.update_penalty_scores.assert_called_once_with(123, 1, 0, updated_by="test-user-id")
        # A shootout kick is never a goal.
        dao.update_match_score.assert_not_called()
        stats.increment_goals.assert_not_called()

    def test_unknown_kicker_is_absent_not_invented(self):
        response, _, events, _ = _post_kick({"team_id": AWAY, "scored": False}, _live_match(**IN_SHOOTOUT))
        assert response.status_code == 200
        created = events.create_event.call_args.kwargs
        assert created["player_id"] is None
        assert created["player_name"] is None
        assert created["message"] == "Pen: Away FC missed ❌"

    def test_kicker_from_the_other_team_is_refused(self):
        player = {"id": 7, "team_id": AWAY, "display_name": "Sam R.", "jersey_number": 9}
        response, _, events, _ = _post_kick(
            {"team_id": HOME, "scored": True, "player_id": 7}, _live_match(**IN_SHOOTOUT), player=player
        )
        assert response.status_code == 400
        events.create_event.assert_not_called()


@pytest.mark.unit
class TestUndoKick:
    def test_deleting_a_kick_rederives_the_shootout_score(self):
        from fastapi.testclient import TestClient

        from app import app
        from auth import get_current_user_required

        user = _override_auth(app)
        app.dependency_overrides[get_current_user_required] = lambda: user
        with (
            patch("app.match_dao") as dao,
            patch("app.match_event_dao") as events,
            patch("app.auth_manager") as auth,
            patch("app.require_match_management_permission"),
        ):
            dao.get_match_by_id.return_value = _live_match(**IN_SHOOTOUT)
            events.get_event_by_id.return_value = {"id": 5, "match_id": 123, **kick(HOME, True)}
            events.soft_delete_event.return_value = True
            events.get_shootout_kicks.return_value = [kick(AWAY, True)]
            auth.can_edit_match.return_value = True
            try:
                response = TestClient(app).delete("/api/matches/123/live/events/5")
            finally:
                app.dependency_overrides.clear()
        assert response.status_code == 200
        dao.update_penalty_scores.assert_called_once_with(123, 0, 1, updated_by="test-user-id")
        dao.update_match_score.assert_not_called()
