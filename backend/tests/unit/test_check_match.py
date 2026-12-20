"""Does this fixture exist already? (SB-2264)

One team row covers U13 to U19, so the same two clubs can meet twice on one
day. The check must find the match at the age group asked for, or a score goes
on the wrong one.
"""

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

import app
from dao.match_dao import find_same_match
from models.matches import EnhancedMatch


def _match(match_id, age_group_id, home=19, away=601):
    return {
        "id": match_id,
        "home_team_id": home,
        "away_team_id": away,
        "age_group_id": age_group_id,
        "season_id": 184,
        "match_type_id": 1,
        "division_id": 1,
    }


U14, U15 = _match(1, 3), _match(2, 4)


def _check(dao, **query):
    asked = {"date": "2026-12-05", "homeTeam": "19", "awayTeam": "601", "external_match_id": None}
    asked |= dict.fromkeys(("season_id", "age_group_id", "match_type_id", "division_id"))
    with patch.object(app, "match_dao", dao):
        return asyncio.run(app.check_match(current_user={"role": "admin"}, **(asked | query)))


@pytest.mark.unit
class TestFindSameMatch:
    def test_takes_the_age_group_asked_for(self):
        assert find_same_match([U14, U15], 19, 601, 4) is U15

    def test_another_age_group_is_not_the_same_match(self):
        assert find_same_match([U14], 19, 601, 4) is None

    def test_without_an_age_group_the_first_will_do(self):
        assert find_same_match([U14, U15], 19, 601) is U14

    def test_the_return_fixture_is_not_the_same_match(self):
        assert find_same_match([U14], 601, 19, 3) is None


@pytest.mark.unit
class TestCheckMatch:
    def test_reads_one_day_of_one_team(self):
        dao = MagicMock()
        dao.get_all_matches.return_value = [U14, U15]
        found = _check(dao, age_group_id=4, season_id=184)
        assert (found["exists"], found["match_id"], found["enhanced_match"]) == (True, 2, True)
        asked = dao.get_all_matches.call_args.kwargs
        assert (asked["team_id"], asked["start_date"], asked["end_date"]) == (19, "2026-12-05", "2026-12-05")

    def test_says_when_the_rest_differs(self):
        dao = MagicMock()
        dao.get_all_matches.return_value = [U15]
        found = _check(dao, age_group_id=4, match_type_id=3)
        assert (found["exists"], found["match_type"]) == (True, "basic_context")

    def test_nothing_found(self):
        dao = MagicMock()
        dao.get_all_matches.return_value = []
        assert _check(dao, age_group_id=4) == {"exists": False}

    def test_a_failed_read_is_not_no_match(self):
        dao = MagicMock()
        dao.get_all_matches.side_effect = RuntimeError("connection string")
        with pytest.raises(HTTPException) as refused:
            _check(dao)
        assert refused.value.status_code == 500
        assert "connection string" not in refused.value.detail


@pytest.mark.unit
def test_a_fixture_can_be_made_without_a_score():
    fixture = EnhancedMatch(
        match_date="2027-01-10",
        home_team_id=19,
        away_team_id=601,
        home_score=None,
        away_score=None,
        season_id=184,
        age_group_id=4,
        match_type_id=1,
    )
    assert fixture.home_score is None
