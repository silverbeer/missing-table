"""The DAO reads behind mt-mcp's tournament tools (SB-2181): every match row of a
tournament with each side's league, and a page's goal events in one read. No database."""

from unittest.mock import MagicMock, patch

import pytest
from postgrest.exceptions import APIError

from tests.unit.test_tournament_league_stage_team import CONFERENCES, PLACEMENTS, U15

pytestmark = [pytest.mark.unit, pytest.mark.backend]


@pytest.fixture
def dao():
    from dao.tournament_dao import TournamentDAO

    d = TournamentDAO.__new__(TournamentDAO)
    d.connection_holder = MagicMock()
    d.client = MagicMock()
    with patch("dao.base_dao.cache_get", return_value=None), patch("dao.base_dao.cache_set"):
        yield d


def _stored(match_id, home, away, group="Showcase · Group 1", round_key="group_stage"):
    return {
        "id": match_id,
        "tournament_round": round_key,
        "tournament_group": group,
        "age_group": {"id": U15, "name": "U15"},
        "home_team": {"id": home, "name": f"T{home}", "club": {"id": home, "name": f"C{home}"}},
        "away_team": {"id": away, "name": f"T{away}", "club": None},
        "tournament": {"shootout_points": True},
        "location": None,
    }


class TestAllRows:
    def test_rows_are_flattened_and_read_past_the_cap(self, dao):
        with patch.object(type(dao), "_read_all", return_value=[_stored(1, 1, 2)]) as read_all:
            rows = dao._tournament_all_rows(9, U15, False)
        assert read_all.call_count == 1
        [row] = rows
        assert row["stage_key"] == "showcase" and row["stage_group"] == "Group 1"
        assert row["home_team_club"] == {"id": 1, "name": "C1"} and "club" not in row["home_team"]
        assert row["tournament_shootout_points"] is True

    def test_the_query_scopes_tournament_age_and_test_content(self, dao):
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        dao.client.table.return_value = query

        def read_all(make_query):
            make_query()
            return []

        with patch.object(type(dao), "_read_all", side_effect=read_all):
            dao._tournament_all_rows(9, U15, False)
        assert [c.args for c in query.eq.call_args_list] == [
            ("tournament_id", 9),
            ("is_test", False),
            ("age_group_id", U15),
        ]

    def test_a_database_without_location_still_reads(self, dao):
        missing = APIError({"code": "42703", "message": "column matches.location does not exist"})
        row = _stored(1, 1, 2)
        del row["location"]
        with patch.object(type(dao), "_read_all", side_effect=[missing, [row]]):
            [out] = dao._tournament_all_rows(9, None, False)
        assert out["location"] is None

    def test_each_side_gets_its_league_without_touching_the_cache(self, dao):
        cached = dao._flatten_clubs([_stored(1, 1, 2), _stored(2, 1, 3)])
        with (
            patch.object(type(dao), "_tournament_all_rows", return_value=cached),
            patch.object(type(dao), "_conferences", return_value=CONFERENCES),
            patch.object(type(dao), "_conference_placements", return_value=PLACEMENTS),
        ):
            rows = dao.get_tournament_match_rows(9, age_group_id=U15)
        assert [(r["home_team_league"], r["away_team_league"]) for r in rows] == [
            ("Homegrown", "Academy"),
            ("Homegrown", None),
        ]
        assert "home_team_league" not in cached[0]

    def test_a_failed_placement_read_leaves_leagues_unknown(self, dao):
        with (
            patch.object(type(dao), "_tournament_all_rows", return_value=dao._flatten_clubs([_stored(1, 1, 2)])),
            patch.object(type(dao), "_conferences", side_effect=RuntimeError("down")),
        ):
            [row] = dao.get_tournament_match_rows(9, age_group_id=U15)
        assert row["home_team_league"] is None and row["away_team_league"] is None


@pytest.fixture
def events():
    from dao.match_event_dao import MatchEventDAO

    d = MatchEventDAO.__new__(MatchEventDAO)
    d.client = MagicMock()
    return d


def _chain(client, pages):
    query = MagicMock()
    for name in ("select", "in_", "eq", "order"):
        getattr(query, name).return_value = query
    query.execute.side_effect = [MagicMock(data=p) for p in pages]
    client.table.return_value = query
    return query


class TestGoalEvents:
    def test_grouped_by_match_in_chunks(self, events):
        query = _chain(
            events.client, [[{"match_id": 1, "team_id": 7}, {"match_id": 1, "team_id": 8}], [{"match_id": 300}]]
        )
        out = events.get_goal_events_for_matches(list(range(1, 251)))
        assert set(out) == {1, 300} and len(out[1]) == 2
        chunks = [c.args[1] for c in query.in_.call_args_list]
        assert [len(c) for c in chunks] == [200, 50]
        assert ("event_type", "goal") in [c.args for c in query.eq.call_args_list]
        assert ("is_deleted", False) in [c.args for c in query.eq.call_args_list]

    def test_nothing_asked_reads_nothing(self, events):
        assert events.get_goal_events_for_matches([]) == {}
        events.client.table.assert_not_called()

    def test_a_failed_read_is_none_not_no_goals(self, events):
        events.client.table.side_effect = RuntimeError("down")
        assert events.get_goal_events_for_matches([1, 2]) is None
