"""A penalty shootout recorded after the match (SB-2129)."""

from unittest.mock import patch

import pytest
import typer

from dao.live_shootout import recorded_shootout_refusal
from tests.unit.test_live_scoring_idempotency import _override_auth

HOME, AWAY = 1, 2

# Achilles 2-2 IFA at Fest (#12853): IFA away, kicked first, won 3-1, best of 3.
FEST_KICKS = [(AWAY, True), (HOME, True), (AWAY, True), (HOME, False), (AWAY, True)]


def state(**overrides) -> dict:
    base = {
        "match_id": 123,
        "match_status": "completed",
        "match_end_time": None,
        "home_score": 2,
        "away_score": 2,
        "home_penalty_score": None,
        "away_penalty_score": None,
        "shootout_start": None,
        "shootout_eligible": True,
        "home_team_id": HOME,
        "away_team_id": AWAY,
        "home_team_name": "Achilles FC",
        "away_team_name": "IFA",
    }
    return {**base, **overrides}


def kicks(pairs) -> list[dict]:
    return [{"team_id": t, "penalty_scored": s} for t, s in pairs]


@pytest.mark.unit
class TestRecordedShootoutRefusal:
    def test_fest_shootout_is_accepted(self):
        assert recorded_shootout_refusal(state(), kicks(FEST_KICKS), 3) is None

    def test_matching_recorded_pens_are_accepted(self):
        match = state(home_penalty_score=1, away_penalty_score=3)
        assert recorded_shootout_refusal(match, kicks(FEST_KICKS), 3) is None

    def test_pens_that_disagree_with_the_kicks_are_refused(self):
        match = state(home_penalty_score=3, away_penalty_score=1)
        refusal = recorded_shootout_refusal(match, kicks(FEST_KICKS), 3)
        assert "1-3" in refusal and "3-1" in refusal

    def test_unfinished_match_is_refused(self):
        refusal = recorded_shootout_refusal(state(match_status="live"), kicks(FEST_KICKS), 3)
        assert "not finished" in refusal

    def test_ended_by_clock_counts_as_finished(self):
        match = state(match_status="live", match_end_time="2026-12-12T16:00:00+00:00")
        assert recorded_shootout_refusal(match, kicks(FEST_KICKS), 3) is None

    def test_not_level_is_refused(self):
        assert "level" in recorded_shootout_refusal(state(home_score=3), kicks(FEST_KICKS), 3)

    def test_no_score_is_refused(self):
        assert "level" in recorded_shootout_refusal(state(home_score=None, away_score=None), kicks(FEST_KICKS), 3)

    def test_league_match_is_refused(self):
        assert "penalties" in recorded_shootout_refusal(state(shootout_eligible=False), kicks(FEST_KICKS), 3)

    def test_undecided_kicks_are_refused(self):
        assert "do not decide" in recorded_shootout_refusal(state(), kicks(FEST_KICKS[:4]), 3)

    def test_kick_after_the_decision_is_refused(self):
        refusal = recorded_shootout_refusal(state(), kicks([*FEST_KICKS, (HOME, True)]), 3)
        assert refusal.startswith("Kick 6")

    def test_same_kicks_undecided_in_best_of_5(self):
        assert "do not decide" in recorded_shootout_refusal(state(), kicks(FEST_KICKS), 5)

    def test_foreign_team_is_refused(self):
        assert recorded_shootout_refusal(state(), kicks([(99, True)]), 3).startswith("Kick 1")

    def test_no_kicks_is_refused(self):
        assert recorded_shootout_refusal(state(), [], 3) == "No kicks given."


def _put(body: dict, live: dict, dry_run: bool = False, existing: list | None = None, players: dict | None = None):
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
        mock_match_dao.get_live_match_state.return_value = live
        mock_match_dao.record_shootout.return_value = True
        mock_event_dao.get_shootout_kicks.return_value = existing or []
        mock_event_dao.create_event.return_value = {"id": 1}
        mock_event_dao.soft_delete_event.return_value = True
        mock_roster.get_player_by_id.side_effect = lambda pid: (players or {}).get(pid)
        mock_auth.can_edit_match.return_value = True
        try:
            url = "/api/matches/123/shootout" + ("?dry_run=true" if dry_run else "")
            response = TestClient(app).put(url, json=body)
        finally:
            app.dependency_overrides.clear()
        return response, mock_match_dao, mock_event_dao, mock_stats


IFA_PLAYERS = {
    48: {"id": 48, "team_id": AWAY, "display_name": "Kicker 48", "jersey_number": 48},
    46: {"id": 46, "team_id": AWAY, "display_name": None, "jersey_number": 46},
    40: {"id": 40, "team_id": AWAY, "display_name": "Kicker 40", "jersey_number": 40},
}

FEST_BODY = {
    "best_of": 3,
    "kicks": [
        {"team_id": AWAY, "scored": True, "player_id": 48},
        {"team_id": HOME, "scored": True},
        {"team_id": AWAY, "scored": True, "player_id": 46},
        {"team_id": HOME, "scored": False},
        {"team_id": AWAY, "scored": True, "player_id": 40},
    ],
}


@pytest.mark.unit
class TestPutRecordedShootout:
    def test_records_every_kick_in_order_and_the_pens(self):
        live = state(home_penalty_score=1, away_penalty_score=3, match_end_time="2026-12-12T16:00:00+00:00")
        response, match_dao, event_dao, stats = _put(FEST_BODY, live, players=IFA_PLAYERS)

        assert response.status_code == 200, response.text
        body = response.json()
        assert (body["home_penalty_score"], body["away_penalty_score"]) == (1, 3)
        calls = event_dao.create_event.call_args_list
        assert [c.kwargs["event_type"] for c in calls] == ["penalty_kick"] * 5
        assert [c.kwargs["penalty_scored"] for c in calls] == [True, True, True, False, True]
        assert [c.kwargs["player_name"] for c in calls] == ["Kicker 48", None, "#46", None, "Kicker 40"]
        assert calls[1].kwargs["message"] == "Pen: Achilles FC scored ✅"
        assert calls[3].kwargs["message"] == "Pen: Achilles FC missed ❌"
        match_dao.record_shootout.assert_called_once()
        args = match_dao.record_shootout.call_args.args
        assert args == (123, 3, "2026-12-12T16:00:00+00:00", 1, 3)
        # Never a goal, never the score.
        match_dao.update_match_score.assert_not_called()
        stats.assert_not_called()
        assert not stats.method_calls

    def test_sends_no_notification(self):
        with patch("app.notify_event_task") as notify, patch("app.instagram_posts") as instagram:
            response, *_ = _put(FEST_BODY, state(), players=IFA_PLAYERS)
        assert response.status_code == 200
        assert not notify.method_calls
        notify.assert_not_called()
        assert not instagram.method_calls

    def test_dry_run_writes_nothing(self):
        response, match_dao, event_dao, _ = _put(FEST_BODY, state(), dry_run=True, players=IFA_PLAYERS)
        assert response.status_code == 200
        assert response.json()["dry_run"] is True
        event_dao.create_event.assert_not_called()
        event_dao.soft_delete_event.assert_not_called()
        match_dao.record_shootout.assert_not_called()

    def test_replaces_kicks_already_recorded(self):
        existing = [{"id": 70}, {"id": 71}]
        response, _, event_dao, _ = _put(FEST_BODY, state(), existing=existing, players=IFA_PLAYERS)
        assert response.status_code == 200
        assert response.json()["replaces"] == 2
        assert [c.args[0] for c in event_dao.soft_delete_event.call_args_list] == [70, 71]

    def test_refusal_is_409_and_writes_nothing(self):
        response, match_dao, event_dao, _ = _put(FEST_BODY, state(home_score=3), players=IFA_PLAYERS)
        assert response.status_code == 409
        event_dao.create_event.assert_not_called()
        match_dao.record_shootout.assert_not_called()

    def test_player_on_the_wrong_team_writes_nothing(self):
        players = {**IFA_PLAYERS, 48: {**IFA_PLAYERS[48], "team_id": HOME}}
        response, _match_dao, event_dao, _ = _put(FEST_BODY, state(), players=players)
        assert response.status_code == 400
        assert "Kick 1" in response.json()["detail"]
        event_dao.create_event.assert_not_called()
        event_dao.soft_delete_event.assert_not_called()

    def test_missing_match_is_404(self):
        response, *_ = _put(FEST_BODY, None)
        assert response.status_code == 404

    def test_no_permission_is_403(self):
        from fastapi.testclient import TestClient

        from app import app

        _override_auth(app)
        with patch("app.match_dao") as mdao, patch("app.auth_manager") as auth, patch("app.match_event_dao") as edao:
            mdao.get_live_match_state.return_value = state()
            auth.can_edit_match.return_value = False
            try:
                response = TestClient(app).put("/api/matches/123/shootout", json=FEST_BODY)
            finally:
                app.dependency_overrides.clear()
        assert response.status_code == 403
        edao.create_event.assert_not_called()

    def test_records_the_keeper_who_saved_a_kick(self):
        players = {**IFA_PLAYERS, 31: {"id": 31, "team_id": AWAY, "display_name": "Cole R", "jersey_number": 31}}
        body = {**FEST_BODY, "kicks": [dict(k) for k in FEST_BODY["kicks"]]}
        body["kicks"][3]["saved_by_player_id"] = 31
        response, _, event_dao, _ = _put(body, state(), players=players)

        assert response.status_code == 200, response.text
        saved = event_dao.create_event.call_args_list[3].kwargs
        assert saved["saved_by_player_id"] == 31
        assert saved["saved_by_player_name"] == "Cole R"
        assert saved["message"] == "Pen: Achilles FC missed ❌ (saved by Cole R)"
        assert response.json()["kicks"][3]["saved_by_player_name"] == "Cole R"
        others = [c.kwargs["saved_by_player_id"] for i, c in enumerate(event_dao.create_event.call_args_list) if i != 3]
        assert others == [None, None, None, None]

    def test_keeper_from_the_kicking_side_is_refused(self):
        players = {**IFA_PLAYERS, 31: {"id": 31, "team_id": HOME, "display_name": "Own GK", "jersey_number": 31}}
        body = {**FEST_BODY, "kicks": [dict(k) for k in FEST_BODY["kicks"]]}
        body["kicks"][3]["saved_by_player_id"] = 31
        response, _, event_dao, _ = _put(body, state(), players=players)
        assert response.status_code == 400
        assert "Kick 4" in response.json()["detail"]
        event_dao.create_event.assert_not_called()

    def test_a_scored_kick_cannot_have_a_save(self):
        body = {**FEST_BODY, "kicks": [dict(k) for k in FEST_BODY["kicks"]]}
        body["kicks"][0]["saved_by_player_name"] = "Somebody"
        response, _, event_dao, _ = _put(body, state(), players=IFA_PLAYERS)
        assert response.status_code == 400
        assert "Kick 1" in response.json()["detail"]
        event_dao.create_event.assert_not_called()

    def test_free_text_keeper_is_kept(self):
        body = {**FEST_BODY, "kicks": [dict(k) for k in FEST_BODY["kicks"]]}
        body["kicks"][3]["saved_by_player_name"] = "#1"
        response, _, event_dao, _ = _put(body, state(), players=IFA_PLAYERS)
        assert response.status_code == 200
        saved = event_dao.create_event.call_args_list[3].kwargs
        assert (saved["saved_by_player_id"], saved["saved_by_player_name"]) == (None, "#1")

    def test_best_of_is_bounded(self):
        response, *_ = _put({**FEST_BODY, "best_of": 11}, state())
        assert response.status_code == 422


@pytest.mark.unit
class TestParseKick:
    def test_parses_team_kicker_result(self):
        from mt_cli import _parse_kick

        assert _parse_kick("IFA:48:scored") == ("IFA", "48", True, None)
        assert _parse_kick("Achilles:-:missed") == ("Achilles", None, False, None)
        assert _parse_kick("away:Sebby:saved") == ("away", "Sebby", False, None)
        assert _parse_kick("Achilles:-:saved:31") == ("Achilles", None, False, "31")
        assert _parse_kick("Achilles:-:saved:-") == ("Achilles", None, False, None)

    @pytest.mark.parametrize("spec", ["IFA:48", "IFA:48:maybe", ":48:scored", "IFA:48:scored:31", "a:b:saved:1:2"])
    def test_rejects_bad_specs(self, spec):
        from mt_cli import _parse_kick

        with pytest.raises(typer.BadParameter):
            _parse_kick(spec)
