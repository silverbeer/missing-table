"""Conference-vs-conference standings (SB-1971): the pure rules, no database."""

import pytest

pytestmark = [pytest.mark.unit, pytest.mark.backend]

from dao.conference_standings import (
    build_conference_standings,
    conference_league,
    is_qualifier,
    main_event_start,
    parse_conference_league,
    pathway_conferences,
    result_days,
    rows_through,
    side_conferences,
    team_conference_id,
    tournament_day,
)

U15, U17 = 15, 17

NE = {"id": 1, "name": "Northeast", "league": "Homegrown"}
FL = {"id": 2, "name": "Florida", "league": "Homegrown"}
SW = {"id": 3, "name": "Southwest", "league": "Homegrown"}
NE_PPP = {"id": 4, "name": "Northeast (Pro Player Pathway)", "league": "Homegrown"}
CEN_PPP = {"id": 5, "name": "Central (Pro Player Pathway)", "league": "Homegrown"}
NEW_ENGLAND = {"id": 6, "name": "New England", "league": "Academy"}
GARDEN = {"id": 7, "name": "Garden State", "league": "Academy"}
CONFERENCES = [NE, FL, SW, NE_PPP, CEN_PPP, NEW_ENGLAND, GARDEN]


def place(team_id, division, age=U15):
    return {"team_id": team_id, "age_group_id": age, "division_id": division["id"]}


def match(home, away, hs=None, as_=None, *, status="completed", age=U15, group=None, mid=None, day="2026-12-05"):
    return {
        "id": mid or (home * 1000 + away),
        "match_date": day,
        "age_group_id": age,
        "home_team_id": home,
        "away_team_id": away,
        "home_age_group_id": None,
        "away_age_group_id": None,
        "home_score": hs,
        "away_score": as_,
        "match_status": status,
        "tournament_group": group,
    }


# Teams: 10, 11 Northeast HG; 20 Florida HG; 30 Southwest HG; 60 New England Academy;
# 70 Garden State Academy; 99 in no conference.
PLACEMENTS = [
    place(10, NE),
    place(11, NE),
    place(20, FL),
    place(30, SW),
    place(60, NEW_ENGLAND),
    place(70, GARDEN),
]


def standings(rows, league="homegrown", placements=PLACEMENTS):
    return build_conference_standings(rows, CONFERENCES, placements, league)


def row_of(result, conf):
    return next(r for r in result["conferences"] if r["id"] == conf["id"])


class TestParsing:
    @pytest.mark.parametrize("value,expected", [("homegrown", "homegrown"), ("Academy", "academy"), (" PPP ", "ppp")])
    def test_known_leagues_parse_without_case(self, value, expected):
        assert parse_conference_league(value) == expected

    @pytest.mark.parametrize("value", [None, "", "Flex", "pro"])
    def test_anything_else_is_none(self, value):
        assert parse_conference_league(value) is None

    def test_ppp_conference_is_its_own_league(self):
        assert conference_league(NE_PPP) == "ppp"
        assert conference_league(NE) == "homegrown"
        assert conference_league(NEW_ENGLAND) == "academy"
        assert conference_league({"id": 9, "name": "Empire", "league": "Flex"}) is None

    def test_qualifier_by_group_prefix(self):
        assert is_qualifier({"tournament_group": "GA Cup Qualifier · Group C"})
        assert is_qualifier({"tournament_group": "GA Cup Qualifier"})
        assert not is_qualifier({"tournament_group": "HD · A"})
        assert not is_qualifier({"tournament_group": None})


class TestNoData:
    def test_no_matches_is_an_empty_table_not_zeros(self):
        result = standings([])
        assert result["conferences"] == []
        assert result["coverage"]["total"] == 0
        assert result["label"] == "Homegrown"

    def test_ppp_at_u15_is_empty_when_no_pathway_teams_play(self):
        rows = [match(10, 20, 1, 0)]
        result = standings(rows, league="ppp")
        assert result["conferences"] == []
        assert result["coverage"]["total"] == 0

    def test_conference_that_has_only_played_itself_has_no_ppg(self):
        result = standings([match(10, 11, 2, 2)])
        ne = row_of(result, NE)
        assert ne["mp"] == 0
        assert ne["ppg"] is None  # absent, not zero
        assert result["coverage"]["same_conference"] == 1


class TestCounting:
    def test_inter_conference_match_counts_for_both_sides(self):
        result = standings([match(10, 20, 3, 1)])
        ne, fl = row_of(result, NE), row_of(result, FL)
        assert (ne["w"], ne["gf"], ne["ga"], ne["pts"], ne["gd"]) == (1, 3, 1, 3, 2)
        assert (fl["l"], fl["gf"], fl["ga"], fl["pts"]) == (1, 1, 3, 0)
        assert result["coverage"]["counted"] == 1

    def test_draw_is_a_point_each(self):
        result = standings([match(10, 20, 1, 1)])
        assert row_of(result, NE)["pts"] == 1 and row_of(result, FL)["pts"] == 1

    def test_sorted_by_points_per_game_not_total_points(self):
        rows = [
            # Northeast: 3 matches, 2 wins -> 6 pts, 2.0 ppg
            match(10, 20, 1, 0, mid=1),
            match(11, 30, 1, 0, mid=2),
            match(10, 30, 0, 1, mid=3),
            # Florida beats Southwest once more: Florida 1W 1L = 1.5 ppg
            match(20, 30, 2, 0, mid=4),
        ]
        result = standings(rows)
        names = [r["name"] for r in result["conferences"]]
        assert names[0] == "Northeast"
        assert row_of(result, NE)["ppg"] == 2.0
        assert row_of(result, FL)["ppg"] == 1.5

    def test_forfeit_counts_with_its_recorded_score(self):
        result = standings([match(10, 20, 3, 0, status="forfeit")])
        assert row_of(result, NE)["w"] == 1

    def test_live_and_scheduled_do_not_count_but_are_to_play(self):
        rows = [match(10, 20, 1, 0, status="live", mid=1), match(10, 30, status="scheduled", mid=2)]
        result = standings(rows)
        assert row_of(result, NE)["mp"] == 0
        assert result["coverage"]["to_play"] == 2
        assert result["coverage"]["total"] == 0

    def test_completed_without_a_score_is_not_a_result(self):
        result = standings([match(10, 20, None, None)])
        assert result["coverage"]["counted"] == 0
        assert row_of(result, NE)["mp"] == 0

    def test_playing_up_uses_the_sides_own_age_group(self):
        row = match(10, 40, 2, 0, age=U15)
        row["away_age_group_id"] = U17
        placements = [*PLACEMENTS, place(40, SW, age=U17)]
        result = standings([row], placements=placements)
        assert row_of(result, SW)["l"] == 1


class TestExclusions:
    def test_other_league_opponent_is_left_out_and_counted(self):
        result = standings([match(10, 60, 2, 0)])
        assert row_of(result, NE)["mp"] == 0
        assert result["coverage"] == {**result["coverage"], "total": 1, "other_league": 1, "counted": 0}

    def test_other_league_match_shows_in_the_other_tables_coverage_too(self):
        result = standings([match(10, 60, 2, 0)], league="academy")
        assert result["coverage"]["other_league"] == 1

    def test_unplaced_opponent_is_left_out_and_counted(self):
        result = standings([match(10, 99, 5, 0)])
        assert row_of(result, NE)["mp"] == 0
        assert result["coverage"]["unplaced"] == 1

    def test_matches_with_no_side_in_the_league_are_not_in_its_coverage(self):
        result = standings([match(60, 70, 1, 0)])
        assert result["coverage"]["total"] == 0
        assert result["conferences"] == []

    def test_academy_table_counts_academy_conferences(self):
        result = standings([match(60, 70, 1, 0)], league="academy")
        assert row_of(result, NEW_ENGLAND)["w"] == 1
        assert result["label"] == "Academy"


class TestProPlayerPathway:
    PLACEMENTS = [
        place(80, NE_PPP, U17),
        place(81, CEN_PPP, U17),
        # Placed in both an ordinary Homegrown and a Pathway conference.
        place(82, FL, U17),
        place(82, NE_PPP, U17),
        place(83, SW, U17),
    ]

    def test_ppp_conferences_get_their_own_table(self):
        result = standings([match(80, 81, 2, 1, age=U17)], league="ppp", placements=self.PLACEMENTS)
        assert row_of(result, NE_PPP)["w"] == 1
        assert result["label"] == "Pro Player Pathway"

    def test_ppp_is_not_in_the_homegrown_table(self):
        result = standings([match(80, 81, 2, 1, age=U17)], placements=self.PLACEMENTS)
        assert result["conferences"] == []

    def test_dual_placement_plays_for_the_pathway(self):
        plays_for = side_conferences(CONFERENCES, self.PLACEMENTS)
        assert plays_for[(82, U17)] == NE_PPP["id"]

    def test_pathway_vs_homegrown_is_other_league(self):
        result = standings([match(82, 83, 1, 0, age=U17)], placements=self.PLACEMENTS)
        assert result["coverage"]["other_league"] == 1
        assert row_of(result, SW)["mp"] == 0

    def test_two_ordinary_conferences_is_ambiguous_not_guessed(self):
        placements = [place(90, NE), place(90, FL), place(20, FL)]
        assert side_conferences(CONFERENCES, placements)[(90, U15)] is None
        result = standings([match(90, 20, 1, 0)], placements=placements)
        assert result["coverage"]["unplaced"] == 1


class TestHighlight:
    def test_team_conference_at_its_age(self):
        assert team_conference_id(CONFERENCES, PLACEMENTS, 10, U15) == NE["id"]

    def test_unknown_without_age_or_placement(self):
        assert team_conference_id(CONFERENCES, PLACEMENTS, 10, None) is None
        assert team_conference_id(CONFERENCES, PLACEMENTS, 99, U15) is None


# ── DAO, with its reads stubbed ─────────────────────────────────────────────


DAY1, DAY2 = "2026-12-05", "2026-12-06"


class TestThrough:
    """The table as it stood after a day (SB-2112)."""

    def test_none_keeps_every_match(self):
        rows = [match(10, 20, 1, 0, day=DAY1), match(10, 30, 0, 2, day=DAY2)]
        assert rows_through(rows, None) == rows

    def test_a_day_keeps_that_day_and_before(self):
        d1 = match(10, 20, 1, 0, day=DAY1)
        d2 = match(10, 30, 0, 2, day=DAY2)
        assert rows_through([d1, d2], DAY1) == [d1]
        assert rows_through([d1, d2], DAY2) == [d1, d2]

    def test_an_undated_match_cannot_be_placed_on_a_day(self):
        undated = match(10, 20, 1, 0, day=None)
        assert rows_through([undated], DAY1) == []

    def test_a_timestamp_compares_by_its_day(self):
        late = match(10, 20, 1, 0, day="2026-12-05T23:30:00")
        assert rows_through([late], DAY1) == [late]

    def test_the_table_after_day_one_leaves_day_two_out_of_the_coverage_too(self):
        rows = [
            match(10, 20, 1, 0, day=DAY1),
            match(10, 30, 0, 2, day=DAY2),
            match(11, 20, status="scheduled", day=DAY2),
        ]
        out = standings(rows_through(rows, DAY1))
        assert row_of(out, NE)["mp"] == 1
        assert row_of(out, NE)["ppg"] == 3.0
        assert all(r["mp"] == 0 for r in out["conferences"] if r["id"] == SW["id"])
        assert out["coverage"]["counted"] == 1
        assert out["coverage"]["to_play"] == 0

    def test_result_days_are_the_days_with_a_counted_score(self):
        rows = [
            match(10, 20, 1, 0, day=DAY2),
            match(10, 30, 0, 2, day=DAY1),
            match(11, 20, 2, 2, day=DAY1),
            match(11, 30, status="scheduled", day="2026-12-07"),
            match(20, 30, 1, 1, status="live", day="2026-12-07"),
            match(20, 30, status="completed", day="2026-12-08"),
        ]
        assert [d["date"] for d in result_days(rows)] == [DAY1, DAY2]

    def test_result_days_carry_the_tournaments_day_number(self):
        rows = [match(10, 20, 1, 0, day=DAY1), match(10, 30, 0, 2, day=DAY2)]
        assert result_days(rows, DAY1) == [{"date": DAY1, "day": 1}, {"date": DAY2, "day": 2}]
        assert result_days(rows, None) == [{"date": DAY1, "day": None}, {"date": DAY2, "day": None}]


class TestMainEventStart:
    """SB-2115: an age group's Day 1 is its first day outside the GA Cup qualifier."""

    def test_qualifier_days_come_before_day_one(self):
        rows = [
            match(10, 20, 1, 0, day="2026-12-08", group="GA Cup Qualifier · Group A"),
            match(10, 30, 0, 2, day="2026-12-09", group="GA Cup Qualifier · Group A"),
            match(11, 20, status="scheduled", day="2026-12-10", group="Showcase · Group 3"),
            match(11, 30, status="scheduled", day="2026-12-11"),
        ]
        start = main_event_start(rows)
        assert start == "2026-12-10"
        assert tournament_day(start, "2026-12-10") == 1
        assert tournament_day(start, "2026-12-11") == 2
        assert tournament_day(start, "2026-12-08") is None

    def test_only_a_qualifier_is_no_day_one(self):
        rows = [match(10, 20, 1, 0, day="2026-12-08", group="GA Cup Qualifier · Group A")]
        assert main_event_start(rows) is None
        assert main_event_start([]) is None


class TestTournamentDay:
    def test_the_start_date_is_day_one(self):
        assert tournament_day("2026-12-05", "2026-12-05") == 1
        assert tournament_day("2026-12-05", "2026-12-06") == 2
        assert tournament_day("2026-12-05", "2026-12-08T10:00:00") == 4

    @pytest.mark.parametrize(
        ("start", "day"),
        [(None, "2026-12-05"), ("2026-12-05", None), ("soon", "2026-12-05"), ("2026-12-06", "2026-12-05")],
    )
    def test_no_number_rather_than_a_wrong_one(self, start, day):
        assert tournament_day(start, day) is None


class TestDao:
    def test_through_cuts_the_table_but_not_the_days_to_pick_from(self):
        from unittest.mock import MagicMock

        from dao.tournament_dao import TournamentDAO

        dao = TournamentDAO.__new__(TournamentDAO)
        dao._tournament_result_rows = MagicMock(
            return_value=[match(10, 20, 1, 0, day=DAY1), match(10, 30, 0, 2, day=DAY2)]
        )
        dao._conferences = MagicMock(return_value=CONFERENCES)
        dao._ppp_placements = MagicMock(return_value=[])
        dao.tournament_shootout_points = MagicMock(return_value=False)
        dao._conference_placements = MagicMock(
            side_effect=lambda age: [p for p in PLACEMENTS if p["age_group_id"] == age]
        )

        out = dao.get_conference_standings(9, league="homegrown", age_group_id=U15, through=DAY1)

        assert row_of(out, NE)["mp"] == 1
        assert out["through"] == DAY1
        assert out["through_day"] == 1
        assert out["result_days"] == [{"date": DAY1, "day": 1}, {"date": DAY2, "day": 2}]

        # Every age group at once: their calendars differ, so dates only.
        every = dao.get_conference_standings(9, league="homegrown", age_group_id=None, through=DAY1)
        assert every["through_day"] is None
        assert every["result_days"] == [{"date": DAY1, "day": None}, {"date": DAY2, "day": None}]

    def test_reads_placements_for_every_side_age_and_names_the_team_conference(self):
        from unittest.mock import MagicMock

        from dao.tournament_dao import TournamentDAO

        dao = TournamentDAO.__new__(TournamentDAO)
        dao._tournament_result_rows = MagicMock(return_value=[match(10, 20, 1, 0)])
        dao._conferences = MagicMock(return_value=CONFERENCES)
        dao._ppp_placements = MagicMock(return_value=[])
        dao.tournament_shootout_points = MagicMock(return_value=False)
        dao._conference_placements = MagicMock(
            side_effect=lambda age: [p for p in PLACEMENTS if p["age_group_id"] == age]
        )

        out = dao.get_conference_standings(9, league="homegrown", age_group_id=U15, team_id=10)

        dao._tournament_result_rows.assert_called_once_with(9, U15, False)
        dao._conference_placements.assert_called_once_with(U15)
        assert out["team_conference_id"] == NE["id"]
        assert row_of(out, NE)["w"] == 1


# ── Endpoint, with the DAO mocked ───────────────────────────────────────────

REAL_FAN = {"id": "u0", "role": "team-fan", "is_test": False}
PATH = "/api/tournaments/9/conference-standings"


@pytest.fixture
def client():
    from unittest.mock import MagicMock, patch

    from fastapi.testclient import TestClient

    import app as app_module
    from auth import get_current_user_required

    mock = MagicMock()
    mock.get_tournament_visibility.return_value = {"id": 9, "is_active": True, "is_test": False}
    mock.get_conference_standings.return_value = {"league": "ppp", "conferences": [], "coverage": {}}
    app_module.app.dependency_overrides[get_current_user_required] = lambda: REAL_FAN
    with patch.object(app_module, "tournament_dao", mock):
        yield TestClient(app_module.app), mock
    app_module.app.dependency_overrides.clear()


class TestEndpoint:
    def test_params_reach_the_dao(self, client):
        http, mock = client
        r = http.get(PATH, params={"league": "PPP", "age_group_id": "17", "team_id": "42"})
        assert r.status_code == 200
        args, kwargs = mock.get_conference_standings.call_args
        assert args == (9,)
        assert kwargs == {
            "league": "ppp",
            "age_group_id": 17,
            "include_test": False,
            "team_id": 42,
            "through": None,
        }

    def test_through_reaches_the_dao_as_a_day(self, client):
        http, mock = client
        r = http.get(PATH, params={"league": "homegrown", "through": "2026-12-05"})
        assert r.status_code == 200
        assert mock.get_conference_standings.call_args.kwargs["through"] == "2026-12-05"

    @pytest.mark.parametrize("through", ["Saturday", "2026-13-01", "12/05/2026"])
    def test_a_through_that_is_not_a_day_is_400(self, client, through):
        http, mock = client
        assert http.get(PATH, params={"league": "homegrown", "through": through}).status_code == 400
        mock.get_conference_standings.assert_not_called()

    @pytest.mark.parametrize("league", ["Flex", "pro", ""])
    def test_an_unknown_league_is_400(self, client, league):
        http, mock = client
        assert http.get(PATH, params={"league": league}).status_code == 400
        mock.get_conference_standings.assert_not_called()

    def test_league_is_required(self, client):
        http, _ = client
        assert http.get(PATH).status_code == 422

    def test_an_age_group_that_is_not_an_id_is_an_empty_table(self, client):
        http, mock = client
        r = http.get(PATH, params={"league": "homegrown", "age_group_id": "U15"})
        assert r.status_code == 200
        assert r.json()["conferences"] == []
        assert r.json()["coverage"]["total"] == 0
        mock.get_conference_standings.assert_not_called()

    def test_a_team_that_is_not_an_id_is_ignored(self, client):
        http, mock = client
        http.get(PATH, params={"league": "homegrown", "team_id": "ifa"})
        assert mock.get_conference_standings.call_args.kwargs["team_id"] is None

    def test_unknown_tournament_is_404(self, client):
        http, mock = client
        mock.get_tournament_visibility.return_value = None
        assert http.get(PATH, params={"league": "homegrown"}).status_code == 404

    def test_a_database_error_is_a_generic_500(self, client):
        http, mock = client
        mock.get_conference_standings.side_effect = RuntimeError("db-host.internal refused")
        r = http.get(PATH, params={"league": "homegrown"})
        assert r.status_code == 500
        assert "db-host" not in r.text

    def test_anonymous_is_401(self):
        from fastapi.testclient import TestClient

        import app as app_module

        app_module.app.dependency_overrides.clear()
        assert TestClient(app_module.app).get(PATH, params={"league": "homegrown"}).status_code == 401


class TestGaCupQualifier:
    """SB-1988: qualifier matches count; U15 pro academies play for their Pathway conference."""

    GROUP = "GA Cup Qualifier · Group C"
    # Pro academies 50 (Northeast PPP at U17) and 51 (Central PPP at U17), in no
    # conference at U15; 52 a pro academy placed in Northeast Homegrown at U15
    # as well (NYCFC's case); 53 an MLS NEXT Pro club, Homegrown only.
    PPP = [place(50, NE_PPP, U17), place(51, CEN_PPP, U17), place(52, NE_PPP, U17)]
    PLACEMENTS = [*PLACEMENTS, place(52, NE), place(53, FL)]

    def table(self, rows, league):
        return build_conference_standings(rows, CONFERENCES, self.PLACEMENTS, league, ppp_placements=self.PPP)

    def test_u15_pro_academies_count_for_their_pathway_conference(self):
        result = self.table([match(50, 51, 2, 1, group=self.GROUP)], "ppp")
        assert row_of(result, NE_PPP)["w"] == 1
        assert row_of(result, CEN_PPP)["l"] == 1
        assert result["coverage"]["counted"] == 1

    def test_the_pathway_beats_a_homegrown_placement_in_a_qualifier(self):
        result = self.table([match(52, 51, 0, 0, group=self.GROUP)], "ppp")
        assert row_of(result, NE_PPP)["d"] == 1
        assert self.table([match(52, 51, 0, 0, group=self.GROUP)], "homegrown")["coverage"]["total"] == 0

    def test_outside_a_qualifier_the_same_team_plays_for_its_own_conference(self):
        result = self.table([match(52, 20, 1, 0)], "homegrown")
        assert row_of(result, NE)["w"] == 1

    def test_a_club_with_no_pathway_keeps_its_conference(self):
        result = self.table([match(53, 50, 0, 3, group=self.GROUP)], "homegrown")
        assert result["coverage"]["other_league"] == 1
        assert row_of(result, FL)["mp"] == 0

    def test_u16_qualifier_counts_by_conference(self):
        result = self.table([match(10, 20, 2, 0, group="GA Cup Qualifier Bracket C")], "homegrown")
        assert row_of(result, NE)["w"] == 1
        assert "qualifier" not in result["coverage"]

    def test_two_pathway_conferences_is_not_guessed(self):
        ppp = [place(60, NE_PPP, U17), place(60, CEN_PPP, 19)]
        assert pathway_conferences(CONFERENCES, ppp) == {}


class TestShootoutPoints:
    """A tournament that scores shootouts (SB-2122, MLS NEXT Fest): 2 / 1."""

    @staticmethod
    def shootout(home, away, score, pens):
        m = match(home, away, score, score)
        m["home_penalty_score"], m["away_penalty_score"] = pens
        return m

    def test_flagged_shootout_is_two_and_one_and_still_a_draw_in_d(self):
        result = build_conference_standings(
            [self.shootout(10, 20, 1, (5, 4))], CONFERENCES, PLACEMENTS, "homegrown", shootout_points=True
        )
        ne, fl = row_of(result, NE), row_of(result, FL)
        assert (ne["d"], ne["sw"], ne["sl"], ne["pts"]) == (1, 1, 0, 2)
        assert (fl["d"], fl["sw"], fl["sl"], fl["pts"]) == (1, 0, 1, 1)
        assert result["shootout_points"] is True

    def test_flagged_draw_without_a_shootout_is_a_point_each(self):
        result = build_conference_standings(
            [match(10, 20, 0, 0)], CONFERENCES, PLACEMENTS, "homegrown", shootout_points=True
        )
        for conf in (NE, FL):
            assert (row_of(result, conf)["pts"], row_of(result, conf)["sw"], row_of(result, conf)["sl"]) == (1, 0, 0)

    def test_unflagged_shootout_is_a_draw(self):
        result = standings([self.shootout(10, 20, 1, (5, 4))])
        assert row_of(result, NE)["pts"] == 1 and row_of(result, FL)["pts"] == 1
        assert row_of(result, NE)["sw"] == 0
        assert result["shootout_points"] is False

    def test_the_dao_passes_the_tournaments_flag(self):
        from unittest.mock import MagicMock

        from dao.tournament_dao import TournamentDAO

        dao = TournamentDAO.__new__(TournamentDAO)
        dao._tournament_result_rows = MagicMock(return_value=[self.shootout(10, 20, 1, (5, 4))])
        dao._conferences = MagicMock(return_value=CONFERENCES)
        dao._ppp_placements = MagicMock(return_value=[])
        dao.tournament_shootout_points = MagicMock(return_value=True)
        dao._conference_placements = MagicMock(
            side_effect=lambda age: [p for p in PLACEMENTS if p["age_group_id"] == age]
        )

        out = dao.get_conference_standings(9, league="homegrown", age_group_id=U15)

        dao.tournament_shootout_points.assert_called_once_with(9)
        assert row_of(out, NE)["pts"] == 2 and out["shootout_points"] is True

    def test_match_rows_carry_their_tournaments_flag(self):
        from dao.tournament_dao import TournamentDAO

        def row(tournament):
            return {"home_team": {"id": 1}, "away_team": {"id": 2}, "tournament": tournament}

        rows = TournamentDAO._flatten_clubs(
            [
                row({"id": 9, "shootout_points": True}),
                row({"id": 4, "shootout_points": False}),
                row({"id": 3}),
                row(None),
            ]
        )
        assert [r["tournament_shootout_points"] for r in rows] == [True, False, False, False]
        # The join is reduced to the flag, not shipped whole.
        assert all("tournament" not in r for r in rows)
