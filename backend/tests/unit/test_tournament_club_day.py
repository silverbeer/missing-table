"""The club filter on a tournament's matches (SB-1953): one club, every age and stage.

Pure helpers in ``dao/tournament_filters.py``; the DAO with a recorded query
chain; the endpoint with the DAO mocked. No database.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from dao.tournament_filters import club_match_filter, page_order_ids, resolve_match_filters, side_leagues
from tests.unit.test_tournament_league_stage_team import (  # noqa: F401 (fixtures)
    CONFERENCES,
    PLACEMENTS,
    U15,
    _row,
    _wire,
    client,
    dao,
)

pytestmark = [pytest.mark.unit, pytest.mark.backend]


class TestPure:
    def test_club_filter_is_either_side_in_its_teams(self):
        assert club_match_filter([7, 3, 7]) == "home_team_id.in.(3,7),away_team_id.in.(3,7)"

    def test_a_club_with_no_teams_has_no_filter(self):
        # Never an empty filter: that would select every match.
        assert club_match_filter([]) is None

    def test_page_order_is_day_kickoff_id_nulls_last(self):
        rows = [
            _row(3, 1, 2, day="2026-12-03", kickoff="2026-12-03T17:00:00"),
            _row(2, 1, 2, day="2026-12-02", kickoff=None),
            _row(1, 1, 2, day="2026-12-02", kickoff="2026-12-02T15:00:00"),
        ]
        assert page_order_ids(rows) == [1, 2, 3]

    @pytest.mark.parametrize("value", ["ifa", "0", "-1", "2147483648"])
    def test_a_club_id_that_is_not_an_id_cannot_match(self, value):
        f = resolve_match_filters(None, None, None, set(), club_id=value)
        assert f.satisfiable is False

    def test_a_club_id_is_read(self):
        f = resolve_match_filters(None, None, None, set(), club_id="44", on_date="2026-12-02")
        assert (f.club_id, f.on_date, f.satisfiable) == (44, "2026-12-02", True)


class TestSideLeagues:
    """SB-1968: which league each side plays in, so a club's teams are told apart."""

    def _m(self, home, away, age=U15):
        return {"age_group": {"id": age}, "home_team": {"id": home}, "away_team": {"id": away}}

    def test_each_side_gets_its_league_at_the_match_age(self):
        assert side_leagues(self._m(1, 2), CONFERENCES, PLACEMENTS) == {
            "home_team_league": "Homegrown",
            "away_team_league": "Academy",
            # SB-2102: and the conferences each side plays in at that age.
            "home_team_conference_ids": [11],
            "away_team_conference_ids": [21],
        }

    def test_unplaced_or_other_age_is_none(self):
        out = side_leagues(self._m(1, 3, age=999), CONFERENCES, PLACEMENTS)
        assert out == {
            "home_team_league": None,
            "away_team_league": None,
            "home_team_conference_ids": [],
            "away_team_conference_ids": [],
        }

    def test_a_row_with_no_teams_is_none(self):
        out = side_leagues({"age_group": {"id": U15}}, CONFERENCES, PLACEMENTS)
        assert out == {
            "home_team_league": None,
            "away_team_league": None,
            "home_team_conference_ids": [],
            "away_team_conference_ids": [],
        }


def _page_rows(*ids):
    return [{"id": i, "home_team": {}, "away_team": {}} for i in ids]


@pytest.fixture
def no_placements(dao):
    with (
        patch.object(type(dao), "_conferences", return_value=CONFERENCES),
        patch.object(type(dao), "_conference_placements", return_value=PLACEMENTS),
    ):
        yield


class TestDao:
    def test_club_day_reads_the_clubs_teams_then_its_matches_that_day(self, dao, no_placements):
        teams_q, ids_q, page_q = _wire(
            dao,
            [{"id": 3}, {"id": 7}],
            [_row(11, 3, 9, day="2026-12-02"), _row(10, 8, 7, day="2026-12-02")],
            _page_rows(10, 11),
        )
        out = dao.get_tournament_matches(9, club_id=44, on_date="2026-12-02")
        assert ("club_id", 44) in teams_q.filters
        assert ("tournament_id", 9) in ids_q.filters
        assert ("match_date", "2026-12-02") in ids_q.filters
        assert ids_q.or_args == ["home_team_id.in.(3,7),away_team_id.in.(3,7)"]
        # No age group: a club day spans every age.
        assert not any(col == "age_group_id" for col, _ in ids_q.filters)
        assert page_q.in_args == [("id", [10, 11])]
        assert out["total"] == 2

    def test_club_day_rows_carry_each_sides_league(self, dao, no_placements):
        page = [
            {"id": 1, "age_group": {"id": U15}, "home_team": {"id": 1}, "away_team": {"id": 3}},
            {"id": 2, "age_group": {"id": U15}, "home_team": {"id": 4}, "away_team": {"id": 2}},
        ]
        _wire(dao, [{"id": 1}, {"id": 2}], [_row(1, 1, 3), _row(2, 4, 2)], page)
        out = dao.get_tournament_matches(9, club_id=44)
        assert [(m["home_team_league"], m["away_team_league"]) for m in out["matches"]] == [
            ("Homegrown", None),
            (None, "Academy"),
        ]

    def test_a_placement_lookup_failure_still_shows_the_day(self, dao):
        _wire(
            dao,
            [{"id": 1}],
            [_row(1, 1, 3)],
            [{"id": 1, "age_group": {"id": U15}, "home_team": {"id": 1}, "away_team": {"id": 3}}],
        )
        with patch.object(type(dao), "_conferences", side_effect=RuntimeError("down")):
            out = dao.get_tournament_matches(9, club_id=44)
        assert out["matches"][0]["home_team_league"] is None

    def test_a_club_with_no_teams_is_an_empty_page_without_reading_matches(self, dao, no_placements):
        (_teams_q,) = _wire(dao, [])
        out = dao.get_tournament_matches(9, club_id=44)
        assert out["matches"] == [] and out["total"] == 0
        assert dao.client.table.call_count == 1

    def test_club_with_league_keeps_only_sides_placed_in_it(self, dao):
        # Team 1 is Homegrown, team 2 Academy (PLACEMENTS); the club owns both.
        rows = [_row(1, 1, 3), _row(2, 4, 2)]
        _wire(dao, [{"id": 1}, {"id": 2}], rows, _page_rows(1))
        with (
            patch.object(type(dao), "_tournament_side_rows", return_value=rows),
            patch.object(type(dao), "_conferences", return_value=CONFERENCES),
            patch.object(type(dao), "_conference_placements", return_value=PLACEMENTS),
        ):
            out = dao.get_tournament_matches(9, club_id=44, league="Homegrown")
        assert out["total"] == 1


class TestEndpoint:
    def test_club_and_day_reach_the_dao(self, client):
        http, mock = client
        r = http.get("/api/tournaments/9/matches", params={"club_id": "44", "on_date": "2026-12-02"})
        assert r.status_code == 200
        kwargs = mock.get_tournament_matches.call_args.kwargs
        assert (kwargs["club_id"], kwargs["on_date"], kwargs["age_group_id"]) == (44, "2026-12-02", None)

    def test_a_bad_club_id_is_200_and_empty(self, client):
        http, mock = client
        r = http.get("/api/tournaments/9/matches", params={"club_id": "ifa"})
        assert r.status_code == 200 and r.json()["total"] == 0
        mock.get_tournament_matches.assert_not_called()


class TestTeamPageSides:
    """SB-2054: a team's schedule says which side it plays for.

    A club can bring a Homegrown and two Academy teams of one name to Fest
    ("NEFC", "NEFC Academy", "NEFC South"); the team chip reads the side from
    the team's own side of its matches.
    """

    def _page(self):
        return {
            "matches": [{"id": 1, "age_group": {"id": U15}, "home_team": {"id": 2}, "away_team": {"id": 1}}],
            "total": 1,
        }

    def test_a_teams_page_carries_each_sides_league(self, dao, no_placements):
        with patch.object(type(dao), "_tournament_matches_page", return_value=self._page()):
            out = dao.get_tournament_matches(9, team_id=2)
        m = out["matches"][0]
        assert (m["home_team_league"], m["away_team_league"]) == ("Academy", "Homegrown")

    def test_a_conferences_page_says_which_sides_play_in_it(self, dao, no_placements):
        # SB-2102: the conference day card lights the conference's own teams.
        with (
            patch.object(type(dao), "_conference_team_ages_or_none", return_value=[{"team_id": 1}]),
            patch.object(type(dao), "_tournament_matches_page", return_value=self._page()),
        ):
            out = dao.get_tournament_matches(9, conference_id=11)
        m = out["matches"][0]
        assert (m["home_team_conference_ids"], m["away_team_conference_ids"]) == ([21], [11])

    def test_a_page_without_a_team_is_unchanged(self, dao, no_placements):
        with patch.object(type(dao), "_tournament_matches_page", return_value=self._page()):
            out = dao.get_tournament_matches(9)
        assert "home_team_league" not in out["matches"][0]

    def test_a_placement_lookup_failure_still_shows_the_team(self, dao):
        with (
            patch.object(type(dao), "_tournament_matches_page", return_value=self._page()),
            patch.object(type(dao), "_conferences", side_effect=RuntimeError("down")),
        ):
            out = dao.get_tournament_matches(9, team_id=2)
        assert out["total"] == 1
        assert out["matches"][0]["home_team_league"] is None
