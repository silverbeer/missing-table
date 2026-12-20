"""Emptying a field on a tournament match clears it (SB-2273).

The admin editor sends every field; one emptied arrives as null. Before, the
DAO skipped every None, so a score, group, round or kick-off once set could
never be removed. A field left out of the request is still not touched, which
is how the mt CLI and API client call it.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from dao.tournament_dao import CLEARABLE_MATCH_FIELDS, TournamentDAO, fields_to_clear


@pytest.fixture
def dao():
    d = TournamentDAO.__new__(TournamentDAO)
    d.connection_holder = MagicMock()
    d.client = MagicMock()
    return d


def _capture(dao):
    captured = {}
    table = MagicMock()

    def update(updates):
        captured["updates"] = updates
        chain = MagicMock()
        chain.eq.return_value.execute.return_value.data = [{"id": 1, **updates}]
        return chain

    table.update.side_effect = update
    dao.client.table.return_value = table
    return captured


class TestFieldsToClear:
    def test_a_field_sent_as_null_is_cleared(self):
        sent = {"home_score", "away_score", "tournament_group", "match_status"}
        values = {"home_score": None, "away_score": None, "tournament_group": None, "match_status": "scheduled"}
        assert fields_to_clear(sent, values) == {"home_score", "away_score", "tournament_group"}

    def test_a_field_left_out_is_not(self):
        assert fields_to_clear({"home_score"}, {"home_score": 2, "away_score": None}) == frozenset()

    def test_date_status_and_teams_are_never_cleared(self):
        sent = {"match_date", "match_status", "home_team_id", "away_team_id"}
        assert fields_to_clear(sent, dict.fromkeys(sent)) == frozenset()

    def test_what_the_editor_can_empty_is_clearable(self):
        assert {
            "home_score",
            "away_score",
            "home_penalty_score",
            "away_penalty_score",
            "tournament_group",
            "tournament_round",
            "scheduled_kickoff",
        } <= CLEARABLE_MATCH_FIELDS


class TestUpdateClears:
    def test_cleared_fields_are_written_as_null(self, dao):
        captured = _capture(dao)
        dao.update_tournament_match(
            match_id=1,
            clear=frozenset({"home_score", "away_score", "scheduled_kickoff"}),
            match_status="scheduled",
        )
        assert captured["updates"] == {
            "home_score": None,
            "away_score": None,
            "scheduled_kickoff": None,
            "match_status": "scheduled",
        }

    def test_nothing_cleared_by_default(self, dao):
        captured = _capture(dao)
        dao.update_tournament_match(match_id=1, home_score=None, match_status="completed")
        assert captured["updates"] == {"match_status": "completed"}

    def test_a_value_wins_over_a_clear_of_the_same_field(self, dao):
        captured = _capture(dao)
        dao.update_tournament_match(match_id=1, clear=frozenset({"home_score"}), home_score=3)
        assert captured["updates"] == {"home_score": 3}

    def test_refuses_to_clear_what_a_match_must_have(self, dao):
        _capture(dao)
        with pytest.raises(ValueError, match="match_date"):
            dao.update_tournament_match(match_id=1, clear=frozenset({"match_date"}))


class TestEndpointPassesClears:
    """The PUT turns nulls in the body into clears, and only those."""

    @pytest.fixture
    def client(self, monkeypatch):
        from fastapi.testclient import TestClient

        import app as app_module
        from auth import require_admin

        seen = {}

        def update(**kwargs):
            seen.update(kwargs)
            return {"id": kwargs["match_id"], "home_score": None, "away_score": None}

        monkeypatch.setattr(app_module.tournament_dao, "update_tournament_match", update)
        monkeypatch.setattr(app_module.match_dao, "get_match_by_id", lambda *a, **k: {"id": 7})
        app_module.app.dependency_overrides[require_admin] = lambda: {"role": "admin", "user_id": "u1"}
        yield TestClient(app_module.app), seen
        app_module.app.dependency_overrides.pop(require_admin, None)

    def test_nulls_from_the_editor_clear(self, client):
        c, seen = client
        r = c.put(
            "/api/admin/tournaments/3/matches/7",
            json={"home_score": None, "away_score": None, "tournament_round": None, "match_status": "scheduled"},
        )
        assert r.status_code == 200, r.text
        assert seen["clear"] == {"home_score", "away_score", "tournament_round"}

    def test_a_partial_update_clears_nothing(self, client):
        c, seen = client
        r = c.put("/api/admin/tournaments/3/matches/7", json={"home_score": 2, "away_score": 1})
        assert r.status_code == 200, r.text
        assert seen["clear"] == frozenset()
