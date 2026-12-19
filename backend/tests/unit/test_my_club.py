"""My Club's team picker and squad (SB-2222)."""

from contextlib import contextmanager
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import my_club

LEAGUES = [
    {"id": 1, "name": "Homegrown", "parent_league_id": None, "display_order": 1, "is_active": True},
    {"id": 2, "name": "Academy", "parent_league_id": None, "display_order": 3, "is_active": True},
    {"id": 290, "name": "Flex", "parent_league_id": 1, "display_order": 2, "is_active": True},
    {"id": 34, "name": "Kick Futsal", "parent_league_id": None, "display_order": None, "is_active": False},
]
AGES = [{"id": 5, "name": "U19"}, {"id": 2, "name": "U15"}, {"id": 1, "name": "U13"}]


def _mapping(age, league, division, division_id=1):
    return {"age_group_id": age, "divisions": {"id": division_id, "name": division, "league_id": league}}


def _team(team_id, name, league_id=None, mappings=()):
    return {"id": team_id, "name": name, "league_id": league_id, "team_mappings": list(mappings)}


def _options(teams, matches=(), squad_rows=()):
    return my_club.team_options(teams, LEAGUES, AGES, list(matches), list(squad_rows))


@pytest.mark.unit
class TestTeamOptions:
    def test_a_club_in_both_leagues_lists_homegrown_first(self):
        options = _options(
            [
                _team(123, "IFA Academy", 2, [_mapping(2, 2, "New England")]),
                _team(19, "IFA", 1, [_mapping(2, 1, "Northeast")]),
            ]
        )
        assert [(o["name"], o["league"], o["homegrown"]) for o in options] == [
            ("IFA", "Homegrown", True),
            ("IFA Academy", "Academy", False),
        ]

    def test_flex_is_homegrown_and_its_conference_is_not_the_headers(self):
        # 31 teams carry Flex as their own league.
        [option] = _options([_team(1, "A", 290, [_mapping(2, 290, "Flex East"), _mapping(2, 1, "Southeast")])])
        assert option["league"] == "Homegrown"
        assert option["age_groups"][0]["conferences"] == ["Southeast"]

    def test_flex_alone_still_reads_as_homegrown(self):
        [option] = _options([_team(1, "A", 290, [_mapping(2, 290, "Flex East")])])
        assert (option["league"], option["homegrown"]) == ("Homegrown", True)

    def test_conference_follows_the_age_group(self):
        [option] = _options([_team(1, "A", 1, [_mapping(1, 1, "Southeast"), _mapping(2, 1, "Frontier")])])
        assert [(a["name"], a["conferences"]) for a in option["age_groups"]] == [
            ("U13", ["Southeast"]),
            ("U15", ["Frontier"]),
        ]

    def test_an_unregistered_team_gets_its_age_groups_from_matches(self):
        # 19 Academy teams played tournaments with no registration.
        match = {"home_team_id": 9, "away_team_id": 1, "age_group_id": 5}
        [option] = _options([_team(1, "A", 2)], [match])
        assert option["league"] == "Academy"
        assert [(a["name"], a["conferences"]) for a in option["age_groups"]] == [("U19", [])]

    def test_playing_up_counts_for_the_age_group_the_side_fielded(self):
        match = {"home_team_id": 1, "away_team_id": 9, "age_group_id": 5, "home_age_group_id": 2}
        [option] = _options([_team(1, "A", 2)], [match])
        assert [a["name"] for a in option["age_groups"]] == ["U15"]

    def test_ended_leagues_and_teams_with_no_age_group_are_left_out(self):
        options = _options(
            [
                _team(19, "IFA", 1, [_mapping(2, 1, "Northeast")]),
                _team(184, "IFA Futsal", 34, [_mapping(2, 34, "Bracket B")]),
                _team(705, "IFA U12", 2),
            ]
        )
        assert [o["name"] for o in options] == ["IFA"]

    def test_a_club_with_nothing_else_keeps_its_only_team(self):
        options = _options([_team(184, "Futsal Only", 34, [_mapping(2, 34, "Bracket B")])])
        assert [o["name"] for o in options] == ["Futsal Only"]

    def test_squad_size_is_per_age_group(self):
        rows = [{"team_id": 1, "age_group_id": 2}] * 3 + [{"team_id": 1, "age_group_id": None}]
        [option] = _options([_team(1, "A", 1, [_mapping(1, 1, "X"), _mapping(2, 1, "X")])], squad_rows=rows)
        assert [a["squad_size"] for a in option["age_groups"]] == [0, 3]

    def test_a_registration_without_a_conference_still_names_the_age_group(self):
        [option] = _options([_team(1, "A", 1, [{"age_group_id": 2, "divisions": None}])])
        assert option["age_groups"][0]["conferences"] == []


def _row(player_id, number, first, last, user_id=None):
    return {
        "id": player_id,
        "jersey_number": number,
        "first_name": first,
        "last_name": last,
        "positions": ["CB"],
        "user_profile_id": user_id,
    }


@pytest.mark.unit
class TestSquad:
    def test_everyone_is_listed_not_only_accounts(self):
        account = {"id": "u1", "display_name": "Gabe 35", "photo_1_url": "p.png", "player_number": 35}
        squad = my_club.squad([_row(2, 35, "Gabe", "Drake", "u1"), _row(1, 9, "Sam", "Okafor")], [account])
        assert [(p["number"], p["name"], p["user_id"], p["photo_1_url"]) for p in squad] == [
            (9, "Sam O", None, None),
            (35, "Gabe 35", "u1", "p.png"),
        ]

    def test_a_last_name_never_leaves_as_more_than_an_initial(self):
        account = {"id": "u1", "display_name": None, "last_name": "Drake", "email": "x@y.z", "hometown": "Boston"}
        squad = my_club.squad([_row(1, 9, "Gabe", "Drake", "u1")], [account])
        assert squad[0]["name"] == "Gabe D"
        assert "Drake" not in str(squad)
        assert "Boston" not in str(squad)
        assert "x@y.z" not in str(squad)

    def test_an_account_with_no_squad_row_still_belongs(self):
        squad = my_club.squad([], [{"id": "u1", "display_name": "New", "player_number": "7"}])
        assert [(p["player_id"], p["number"], p["name"]) for p in squad] == [(None, 7, "New")]

    def test_missing_name_and_number_stay_missing(self):
        squad = my_club.squad([_row(1, None, None, None), _row(2, 4, "A", None)], [])
        assert [(p["number"], p["name"]) for p in squad] == [(4, "A"), (None, None)]


def _lineup(date, slots, formation="4-3-3"):
    return {
        "formation_name": formation,
        "positions": [{"position": p, "player_id": i} for p, i in slots],
        "match": {"match_date": date},
    }


@pytest.mark.unit
class TestUsualLineup:
    def test_the_player_with_the_most_starts_in_each_position(self):
        lineup = my_club.usual_lineup(
            [
                _lineup("2026-09-01", [("GK", 1), ("ST", 9)]),
                _lineup("2026-09-08", [("GK", 1), ("ST", 10)]),
                _lineup("2026-09-15", [("GK", 2), ("ST", 10)]),
            ],
            {1, 2, 9, 10},
        )
        assert (lineup["formation"], lineup["matches"]) == ("4-3-3", 3)
        assert {p["position"]: (p["player_id"], p["starts"]) for p in lineup["positions"]} == {
            "GK": (1, 2),
            "ST": (10, 2),
        }

    def test_a_player_is_placed_once_where_they_start_most(self):
        rows = [_lineup(f"2026-09-0{d}", [("LB", 5), ("CB", 6)]) for d in (1, 2, 3)]
        rows += [_lineup(f"2026-09-1{d}", [("LB", 7), ("CB", 5)]) for d in (1, 2, 3, 4)]
        lineup = my_club.usual_lineup(rows, {5, 6, 7})
        assert {p["position"]: p["player_id"] for p in lineup["positions"]} == {"CB": 5, "LB": 7}

    def test_level_goes_to_the_latest_start(self):
        rows = [_lineup("2026-09-08", [("GK", 2)]), _lineup("2026-09-01", [("GK", 1)])]
        assert my_club.usual_lineup(rows, {1, 2})["positions"][0]["player_id"] == 2

    def test_only_the_usual_formation_counts(self):
        rows = [
            _lineup("2026-09-01", [("GK", 1)]),
            _lineup("2026-09-02", [("GK", 1)]),
            _lineup("2026-09-03", [("GK", 2)], "4-4-2"),
        ]
        lineup = my_club.usual_lineup(rows, {1, 2})
        assert (lineup["formation"], lineup["matches"]) == ("4-3-3", 2)
        assert [p["player_id"] for p in lineup["positions"]] == [1]

    def test_a_player_who_left_is_skipped(self):
        rows = [
            _lineup("2026-09-01", [("GK", 99)]),
            _lineup("2026-09-02", [("GK", 99)]),
            _lineup("2026-09-03", [("GK", 1)]),
        ]
        assert my_club.usual_lineup(rows, {1})["positions"] == [{"position": "GK", "player_id": 1, "starts": 1}]

    @pytest.mark.parametrize("rows", [[], [_lineup("2026-09-01", [])]])
    def test_nothing_saved_is_none(self, rows):
        assert my_club.usual_lineup(rows, {1}) is None


TEAM = {"id": 19, "name": "IFA", "club_id": 1}


@contextmanager
def _client(role, club_id=None, roster=(), roster_error=None, lineups=()):
    from app import app
    from auth import get_current_user_required

    app.dependency_overrides[get_current_user_required] = lambda: {
        "user_id": "u-1",
        "role": role,
        "club_id": club_id,
        "team_id": None,
    }
    with (
        patch("app.team_dao", autospec=True) as team_dao,
        patch("app.player_dao", autospec=True) as player_dao,
        patch("app.roster_dao", autospec=True) as roster_dao,
        patch("app.season_dao", autospec=True) as season_dao,
        patch("app.lineup_dao", autospec=True) as lineup_dao,
    ):
        lineup_dao.get_played_lineups.return_value = list(lineups)
        team_dao.get_team_by_id.return_value = TEAM
        team_dao.get_my_club_rows.return_value = {
            "teams": [_team(19, "IFA", 1, [_mapping(2, 1, "Northeast")])],
            "leagues": LEAGUES,
            "age_groups": AGES,
            "matches": [],
            "squad_rows": [],
        }
        player_dao.get_all_current_player_teams.return_value = []
        player_dao.get_team_players.return_value = []
        roster_dao.get_squad_rows.return_value = list(roster)
        roster_dao.get_squad_rows.side_effect = roster_error
        season_dao.get_current_season.return_value = {"id": 7, "name": "2026-2027"}
        team_dao.get_my_club.return_value = {"id": 1, "name": "IFA"}
        try:
            yield TestClient(app)
        finally:
            app.dependency_overrides.clear()


@pytest.mark.unit
class TestMyClubRoutes:
    @pytest.mark.parametrize("path", ["/api/teams/19/squad", "/api/teams/19/usual-lineup", "/api/clubs/1/my-club"])
    @pytest.mark.parametrize(
        ("role", "club_id", "status"),
        [
            ("club-fan", 1, 200),
            ("admin", None, 200),
            ("club-fan", 99, 403),
            ("club_manager", 99, 403),
            ("team-fan", None, 403),
        ],
    )
    def test_own_club_only(self, path, role, club_id, status):
        with _client(role, club_id) as client:
            assert client.get(path).status_code == status

    def test_no_squad_is_null_with_200(self):
        with _client("club-fan", 1) as client:
            response = client.get("/api/teams/19/squad?age_group_id=2")
        assert response.status_code == 200
        assert response.json()["squad"] is None

    def test_the_usual_lineup_names_only_the_squad(self):
        rows = [_lineup("2026-09-01", [("GK", 1), ("ST", 99)])]
        with _client("club-fan", 1, roster=[_row(1, 1, "Sam", "O")], lineups=rows) as client:
            lineup = client.get("/api/teams/19/usual-lineup?age_group_id=2").json()["lineup"]
        assert lineup["positions"] == [{"position": "GK", "player_id": 1, "starts": 1}]

    def test_no_saved_lineup_is_null_with_200(self):
        with _client("club-fan", 1) as client:
            response = client.get("/api/teams/19/usual-lineup")
        assert (response.status_code, response.json()["lineup"]) == (200, None)

    def test_a_failed_read_is_an_error_not_an_empty_squad(self):
        with _client("club-fan", 1, roster_error=RuntimeError("db down")) as client:
            assert client.get("/api/teams/19/squad").status_code == 500

    def test_my_club_payload(self):
        with _client("club-fan", 1) as client:
            body = client.get("/api/clubs/1/my-club").json()
        assert body["club"]["name"] == "IFA"
        assert body["season"] == {"id": 7, "name": "2026-2027"}
        assert body["teams"][0]["age_groups"][0]["conferences"] == ["Northeast"]
