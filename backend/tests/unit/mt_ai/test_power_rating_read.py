"""The MT Power Rating as served (SB-1808): views, movement, coverage, the team panel.

The default store has no run: before launch that is every age group, and it is
an answer (200, `teams` []), not an error.
"""

import json
from datetime import date

import pytest
from leaderboards_fakes import PRO_CLUB, SOUTHEAST, U15
from power_rating_fakes import (
    FakePowerRating,
    conference_world,
    delta,
    deps,
    national_world,
    rating,
    run,
    score,
)

from mt_tools.power_rating_read import (
    UNRATED_REASONS,
    TeamInfo,
    build_rankings,
    build_team,
    competition_label,
    coverage_note,
    get_power_rating,
    get_power_rating_team,
    pro_academy_rows,
    registered_division,
    unrated_matches,
    weekly_history,
)

pytestmark = [pytest.mark.unit, pytest.mark.backend]

TODAY = date(2026, 11, 27)


def ranking(store=None, **kwargs):
    return get_power_rating(deps(store), "U15", today=TODAY, **kwargs)


def by_team(result) -> dict:
    return {t.team_id: t for t in result.teams}


class TestNationalView:
    def test_ranked_by_national_rank_with_tiers(self):
        got = ranking(national_world())
        assert got.error is None
        assert got.view == "national"
        assert got.publication.national is True
        assert got.publication.reason is None
        assert [t.key for t in got.tiers] == ["elite", "contender", "above_average"]
        assert [t.min for t in got.tiers] == [1700, 1600, 1500]
        assert [t.team_id for t in got.teams] == [1, 2, 5, 6]
        top = got.teams[0]
        assert (top.rank, top.rating, top.tier, top.conference, top.conference_rank) == (
            1,
            1754,
            "elite",
            "Northeast",
            1,
        )
        assert top.comparable_nationally is True

    def test_a_team_outside_the_main_island_has_no_national_rank(self):
        six = by_team(ranking(national_world()))[6]
        assert six.rank is None
        assert six.comparable_nationally is False
        assert six.conference == "Southeast"

    def test_rows_carry_club(self):
        teams = by_team(ranking(national_world()))
        assert teams[1].club_id == 1
        assert teams[1].club_logo_url == "https://logos/club1.png"
        assert teams[2].club_logo_url is None
        assert teams[2].badges == ["provisional"]

    def test_test_teams_are_never_shown(self):
        got = ranking(national_world())
        assert 9 not in by_team(got)
        assert got.coverage.teams_in_pool == 5  # 6 shown and unranked, less pro academy 8

    def test_conference_view_of_a_national_run_has_no_tiers(self):
        got = ranking(national_world(), view="conference")
        assert got.view == "conference"
        assert got.tiers == []
        assert all(t.tier is None and t.rank is None for t in got.teams)
        assert got.publication.national is True


class TestConferenceView:
    def test_national_asked_on_a_conference_run_gets_conference_lists_and_the_reason(self):
        got = ranking(conference_world(), view="national")
        assert got.view == "conference"
        assert got.publication.national is False
        assert "90%" in got.publication.reason
        assert got.tiers == []

    def test_grouped_by_conference_then_conference_rank(self):
        got = ranking(conference_world())
        assert [(t.conference, t.conference_rank, t.team_id) for t in got.teams] == [
            ("Northeast", 1, 1),
            ("Northeast", 2, 3),
            ("Southeast", 1, 5),
        ]
        assert all(t.rank is None and t.tier is None and not t.comparable_nationally for t in got.teams)
        assert got.conferences == ["Northeast", "Southeast"]

    def test_a_conference_filter(self):
        got = ranking(conference_world(), conference="southeast")
        assert got.conference == "Southeast"
        assert [t.team_id for t in got.teams] == [5]
        assert got.unranked == []
        # The denominator is still the whole run's.
        assert got.coverage.teams_in_pool == 4

    def test_an_unknown_conference_is_invalid_args(self):
        got = ranking(conference_world(), conference="Atlantis")
        assert got.error.kind == "invalid_args"
        assert "Northeast, Southeast" in got.error.message


class TestMovement:
    def test_compared_with_the_run_a_week_before_the_latest(self):
        got = ranking(national_world())
        assert got.movement_since.run_id == 10  # Nov 20, not the Nov 25 run
        one, two = (by_team(got)[i] for i in (1, 2))
        assert (one.rank_change_7d, one.rating_change_7d) == (2, 12)
        assert (two.rank_change_7d, two.rating_change_7d) == (-1, -9)  # 1651 - 1660, the shown numbers

    def test_a_team_not_in_last_weeks_run_has_null_movement_not_zero(self):
        five = by_team(ranking(national_world()))[5]
        assert five.rank_change_7d is None
        assert five.rating_change_7d is None

    def test_no_run_a_week_earlier_is_null_movement(self):
        got = ranking(conference_world())
        assert got.movement_since is None
        assert all(t.rank_change_7d is None and t.rating_change_7d is None for t in got.teams)

    def test_a_run_under_a_week_old_is_not_the_comparison(self):
        store = FakePowerRating(
            runs=[run(1, "2026-11-24"), run(2, "2026-11-27")],
            ratings={1: [rating(1, 1500.0, 8, conference_rank=2)], 2: [rating(1, 1600.0, 8, conference_rank=1)]},
        )
        got = ranking(store)
        assert got.movement_since is None
        assert got.teams[0].rank_change_7d is None

    def test_conference_view_moves_in_conference_places(self):
        store = FakePowerRating(
            runs=[run(1, "2026-11-13"), run(2, "2026-11-27")],
            ratings={
                1: [rating(1, 1500.0, 8, conference_rank=3), rating(5, 1500.0, 8, conference_rank=1)],
                2: [
                    rating(1, 1600.0, 8, conference_rank=1),
                    rating(5, 1510.0, 8, conf=SOUTHEAST, conference_rank=1),
                ],
            },
        )
        teams = by_team(ranking(store))
        assert (teams[1].rank_change_7d, teams[1].rating_change_7d) == (2, 100)
        # Changed conference: its places are not comparable; its points still are.
        assert (teams[5].rank_change_7d, teams[5].rating_change_7d) == (None, 10)


class TestUnrankedAndCoverage:
    def test_unranked_teams_are_listed_with_what_they_need_never_placed(self):
        got = ranking(national_world())
        assert [u.team_id for u in got.unranked] == [7]
        seven = got.unranked[0]
        assert (seven.mp, seven.needed, seven.conference) == (4, 6, None)
        assert 7 not in by_team(got)

    def test_unranked_most_matches_first(self):
        store = FakePowerRating(
            runs=[run(1, "2026-11-27")],
            ratings={1: [rating(1, 1500.0, 2), rating(2, 1510.0, 5), rating(3, 1490.0, 0)]},
        )
        got = ranking(store)
        assert got.teams == []
        assert [(u.team_id, u.mp) for u in got.unranked] == [(2, 5), (1, 2), (3, 0)]
        assert got.coverage.ranked == 0
        assert got.coverage.unranked_count == 3

    def test_coverage_states_its_denominator(self):
        cov = ranking(national_world()).coverage
        # Counts are of listed teams; the pro academy (team 8) is counted apart.
        assert (cov.teams_in_pool, cov.ranked, cov.unranked_count, cov.matches_counted) == (5, 4, 1, 40)
        assert cov.not_listed == 1
        assert cov.matches_excluded["out_of_pool_opponent"] == 2
        assert cov.min_matches == 6
        assert cov.note == (
            "MT Power Rating from 5 Homegrown U15 teams in MT, rated on 40 matches; 4 with 6 or more matches "
            "are ranked. Conferences meet only at Flex and national events. "
            "1 pro academy team rated but not listed."
        )

    def test_conference_note_says_not_comparable(self):
        assert ranking(conference_world()).coverage.note.endswith(
            "Shown as conference lists: not yet comparable nationally."
        )

    def test_note_singulars(self):
        note = coverage_note(1, 1, 1, "Homegrown", "U17", national_view=True)
        assert note.startswith("MT Power Rating from 1 Homegrown U17 team in MT, rated on 1 match; 1 with 6")
        assert "1 with 6 or more matches is ranked" in note

    def test_matches_never_games(self):
        for result in (ranking(national_world()), ranking(conference_world()), ranking()):
            assert "game" not in json.dumps(result.model_dump(mode="json")).lower()


class TestNoRun:
    def test_no_run_yet_is_an_answer(self):
        got = ranking()
        assert got.error is None
        assert got.teams == []
        assert got.unranked == []
        assert got.run is None
        assert got.reason == "No Power Rating has been computed for Homegrown U15 in 2026-2027 yet."
        assert got.publication.national is False

    def test_a_run_with_nothing_rated(self):
        got = ranking(FakePowerRating(runs=[run(1, "2026-11-27", matches_counted=0)], ratings={1: []}))
        assert got.teams == []
        assert got.coverage.teams_in_pool == 0
        assert got.reason == "No rated matches at U15 Homegrown in 2026-2027 yet."


class TestArgsAndFailures:
    def test_unknown_age_group_is_invalid_args(self):
        got = get_power_rating(deps(national_world()), "U99", today=TODAY)
        assert got.error.kind == "invalid_args"

    def test_a_child_league_is_invalid_args(self):
        got = get_power_rating(deps(national_world()), "U15", "Flex", today=TODAY)
        assert got.error.kind == "invalid_args"

    def test_an_unknown_view_is_invalid_args(self):
        assert ranking(national_world(), view="global").error.kind == "invalid_args"

    def test_a_failed_read_is_unavailable_without_details(self):
        got = ranking(FakePowerRating(fail=True))
        assert got.error.kind == "unavailable"
        assert got.teams is None
        assert "PostgREST" not in got.error.message

    def test_without_a_store_it_is_unavailable(self):
        from dataclasses import replace

        from leaderboards_fakes import deps as league_deps

        got = get_power_rating(replace(league_deps(), power_rating=None), "U15", today=TODAY)
        assert got.error.kind == "unavailable"

    def test_the_payload_is_read_by_run_id(self):
        store = national_world()
        ranking(store)
        assert store.payload_reads == [12, 10]


# --- the team panel ----------------------------------------------------------------


def team_world() -> FakePowerRating:
    """Team 1 across three runs: two in one week (Nov 23, Nov 27), one the week before."""
    latest = [
        rating(1, 1642.0, 6, rank=2, conference_rank=1, sos=1538.0),
        rating(2, 1700.0, 6, rank=1, conference_rank=2, sos=1490.0),
        rating(5, 1500.0, 6, conf=SOUTHEAST, rank=3, conference_rank=1, sos=1560.0),
        rating(3, 1480.0, 4),
    ]
    return FakePowerRating(
        runs=[
            run(1, "2026-11-16", national=True),
            run(2, "2026-11-23", national=True),
            run(3, "2026-11-27", national=True),
        ],
        ratings={1: [rating(1, 1550.0, 2, rank=4)], 2: [rating(1, 1600.0, 4, rank=3)], 3: latest},
        deltas={
            3: [
                delta(101, 1, 2, 24.0, 1.0, 0.41),
                delta(102, 1, 5, -21.0, 0.0, 0.70),
                delta(103, 1, 3, 3.0, 0.5),
                delta(104, 1, 4, 13.0, 1.0),
                delta(105, 1, 2, -30.4, 0.5),
                delta(106, 1, 6, 1.0, 1.0),
            ]
        },
        matches=[
            score(101, "2026-11-01", 1, 2, 3, 0),
            score(102, "2026-11-08", 5, 1, 1, 0),
            score(103, "2026-11-15", 3, 1, 1, 1),
            score(104, "2026-11-02", 1, 4, 2, 0),
            score(105, "2026-11-22", 2, 1, 2, 2, hp=3, ap=4),
            # 106 is gone: its date and score are absent, not 0-0.
        ],
    )


def team(team_id=1, store=None, age="U15"):
    return get_power_rating_team(deps(store if store is not None else team_world()), team_id, age, today=TODAY)


class TestTeam:
    def test_rating_ranks_and_record(self):
        got = team()
        assert got.error is None
        assert got.in_run is True
        assert (got.rating, got.rank, got.conference, got.conference_rank) == (1642, 2, "Northeast", 1)
        assert got.ranked is True
        assert got.needed is None
        assert got.run.id == 3
        assert got.club_logo_url == "https://logos/club1.png"

    def test_the_three_biggest_movers(self):
        movers = team().biggest_movers
        assert [(m.match_id, m.delta) for m in movers] == [(105, -30.4), (101, 24.0), (102, -21.0)]
        drew, beat, lost = movers
        assert (beat.opponent, beat.result, beat.goals_for, beat.goals_against, beat.expected) == (
            "Team 2",
            "W",
            3,
            0,
            0.41,
        )
        # Away side: the score is from the team's side.
        assert (lost.goals_for, lost.goals_against, lost.result) == (0, 1, "L")
        # A shoot-out is a draw, with the penalties alongside.
        assert (drew.result, drew.goals_for, drew.penalties_for, drew.penalties_against) == ("D", 2, 4, 3)
        assert drew.match_date == date(2026, 11, 22)

    def test_every_delta_oldest_first_and_a_missing_match_is_absent(self):
        deltas = team().deltas
        assert [d.match_id for d in deltas] == [101, 104, 102, 103, 105, 106]
        gone = deltas[-1]
        assert gone.match_date is None
        assert gone.goals_for is None and gone.goals_against is None

    def test_history_is_one_point_per_week(self):
        history = team().history
        assert [(h.run_id, h.rating, h.rank) for h in history] == [(1, 1550, 4), (3, 1642, 2)]

    def test_sos_ranked_toughest_first_nationally(self):
        sos = team().sos
        assert (sos.rating, sos.rank, sos.of, sos.scope) == (1538, 2, 3, "national")

    def test_sos_within_the_conference_without_a_national_list(self):
        store = FakePowerRating(
            runs=[run(1, "2026-11-27")],
            ratings={
                1: [
                    rating(1, 1600.0, 8, conference_rank=1, sos=1480.0),
                    rating(2, 1550.0, 8, conference_rank=2, sos=1520.0),
                    rating(5, 1500.0, 8, conf=SOUTHEAST, conference_rank=1, sos=1700.0),
                ]
            },
        )
        sos = team(store=store).sos
        assert (sos.rank, sos.of, sos.scope) == (2, 2, "conference")

    def test_an_unranked_team_needs_more_matches(self):
        got = team(3)
        assert got.ranked is False
        assert got.needed == 2
        assert got.rank is None
        assert (got.sos.rating, got.sos.rank) == (1500, None)

    def test_a_team_not_in_the_run_is_an_answer(self):
        got = team(6)
        assert got.error is None
        assert got.in_run is False
        assert got.rating is None
        assert got.history is None and got.biggest_movers is None
        assert got.reason == "Team 6 has no rated match at U15 Homegrown in 2026-2027."

    def test_no_run_yet_is_an_answer(self):
        got = team(store=FakePowerRating())
        assert got.in_run is False
        assert got.run is None
        assert "No Power Rating has been computed" in got.reason

    def test_an_unknown_or_test_team_is_invalid_args(self):
        assert team(9999).error.kind == "invalid_args"
        assert team(9).error.kind == "invalid_args"

    def test_a_failed_read_is_unavailable(self):
        got = team(store=FakePowerRating(fail=True))
        assert got.error.kind == "unavailable"
        assert "PostgREST" not in got.error.message

    def test_matches_never_games(self):
        assert "game" not in json.dumps(team().model_dump(mode="json")).lower()


def test_weekly_history_skips_runs_without_the_team():
    runs = [
        {"id": 1, "computed_at": "2026-11-10T10:00:00+00:00"},
        {"id": 2, "computed_at": "2026-11-17T10:00:00+00:00"},
    ]
    points = weekly_history(runs, [{"run_id": 2, "rating": 1510.4, "rank": None, "conference_rank": 3}])
    assert [(p.run_id, p.rating, p.conference_rank) for p in points] == [(2, 1510, 3)]


class TestProAcademy:
    """SB-2137: MLS club academies are rated (results against them count) but never listed."""

    def test_a_pro_academy_is_on_neither_list(self):
        got = ranking(national_world())
        assert 8 not in by_team(got)
        assert 8 not in {u.team_id for u in got.unranked}
        assert all(not t.pro_academy for t in got.teams)

    def test_an_unranked_pro_academy_is_not_listed_either(self):
        store = FakePowerRating(runs=[run(1, "2026-11-27")], ratings={1: [rating(8, 1500.0, 2, conf=SOUTHEAST)]})
        got = ranking(store)
        assert (got.teams, got.unranked) == ([], [])
        assert got.coverage.not_listed == 1
        assert got.reason is None  # rated matches exist: not "no rated matches yet"

    def test_a_place_stored_before_the_rule_is_not_served(self):
        # A run written before SB-2137 may hold a rank for a pro academy.
        store = FakePowerRating(
            runs=[run(1, "2026-11-27", national=True)],
            ratings={1: [rating(8, 1700.0, 9, conf=SOUTHEAST, rank=1, conference_rank=1, tier="elite"),
                         rating(1, 1600.0, 9, rank=2, conference_rank=1)]},
        )  # fmt: skip
        assert [t.team_id for t in ranking(store).teams] == [1]
        team = get_power_rating_team(deps(store), 8, "U15", today=TODAY)
        assert (team.rank, team.conference_rank, team.tier) == (None, None, None)

    def test_its_own_panel_answers_with_its_rating_and_why_it_is_not_listed(self):
        team = get_power_rating_team(deps(national_world()), 8, "U15", today=TODAY)
        assert team.error is None
        assert (team.pro_academy, team.listed, team.in_run, team.rating) == (True, False, True, 1540)
        assert (team.rank, team.conference_rank, team.tier) == (None, None, None)
        # U15 has no pro academy list (SB-2139).
        assert (
            team.reason
            == "Pro academies are rated, so results against them count; their own list is at U16, U17 and U19."
        )
        assert team.club_id == PRO_CLUB

    def test_any_other_team_is_listed(self):
        team = get_power_rating_team(deps(national_world()), 1, "U15", today=TODAY)
        assert (team.listed, team.reason) == (True, None)


# --- the pro academy list (SB-2139) ----------------------------------------------------

HG_A, HG_B = 101, 102  # conference ids: two Homegrown conferences
PPP = 103  # a Pro Player Pathway conference: pro academies only
PRO_IDS = {50, 51, 52, 53}
CONFS = {str(HG_A): "Northeast", str(HG_B): "Southeast", str(PPP): "Northeast (Pro Player Pathway)"}


def pro_teams() -> dict[int, TeamInfo]:
    return {t: TeamInfo(name=f"Team {t}", club_id=t, pro_academy=t in PRO_IDS) for t in (1, 2, 3, 50, 51, 52, 53)}


def pro_payload(*, national=True, ratings=None, run_id=12) -> dict:
    return {
        "run": run(run_id, "2026-11-27", national=national),
        "conferences": CONFS,
        "ratings": ratings
        if ratings is not None
        else [
            rating(1, 1720.0, 12, conf=HG_A, rank=1, conference_rank=1, tier="elite"),
            rating(2, 1560.0, 12, conf=HG_B, rank=2, conference_rank=1, tier="above_average"),
            rating(3, 1400.0, 12, conf=HG_A, rank=3, conference_rank=2),
            rating(50, 1650.0, 14, conf=PPP),
            rating(51, 1690.0, 14, conf=HG_B),
            rating(52, 1610.0, 9, conf=PPP, island=2),  # not connected to the national group
            rating(53, 1800.0, 4, conf=PPP),  # under 6 matches
        ],
    }


def pro_list(payload=None, previous=None, **kwargs):
    return build_rankings(
        payload or pro_payload(), previous, pro_teams(), league="Homegrown", age_group="U17", season="2026-2027",
        listing="pro_academy", **kwargs,
    )  # fmt: skip


class TestProAcademyList:
    def test_places_among_pro_academies_only(self):
        rows = {r["team_id"]: r for r in pro_academy_rows(pro_payload()["ratings"], PRO_IDS, national=True)}
        assert set(rows) == PRO_IDS
        assert (rows[51]["rank"], rows[51]["tier"]) == (1, "contender")
        assert (rows[50]["rank"], rows[50]["tier"]) == (2, "contender")
        assert (rows[52]["rank"], rows[52]["tier"]) == (None, None)  # outside the main island
        assert (rows[53]["rank"], rows[53]["conference_rank"], rows[53]["tier"]) == (None, None, None)
        # Conference places among ranked pro academies of the conference.
        assert (rows[50]["conference_rank"], rows[52]["conference_rank"], rows[51]["conference_rank"]) == (1, 2, 1)

    def test_the_list_is_pro_academies_on_the_same_scale(self):
        got = pro_list()
        assert got.listing == "pro_academy"
        assert got.view == "national"
        assert [(t.team_id, t.rank, t.rating) for t in got.teams] == [(51, 1, 1690), (50, 2, 1650), (52, None, 1610)]
        assert [u.team_id for u in got.unranked] == [53]
        assert got.conferences == ["Northeast (Pro Player Pathway)", "Southeast"]
        assert got.coverage.not_listed == 0
        assert got.coverage.note.startswith("MT Power Rating from 4 U17 pro academy teams in MT")
        assert "Homegrown U17" not in got.coverage.note

    def test_the_homegrown_list_has_no_pathway_conference_tab(self):
        got = build_rankings(pro_payload(), None, pro_teams(), league="Homegrown", age_group="U17", season="2026-2027")
        assert got.listing == "homegrown"
        assert [t.team_id for t in got.teams] == [1, 2, 3]
        assert got.conferences == ["Northeast", "Southeast"]
        with pytest.raises(Exception, match="conference must be one of"):
            build_rankings(
                pro_payload(), None, pro_teams(), league="Homegrown", age_group="U17", season="2026-2027",
                conference="Northeast (Pro Player Pathway)",
            )  # fmt: skip

    def test_no_pro_academy_in_the_national_group_is_conference_lists(self):
        ratings = [r for r in pro_payload()["ratings"] if r["team_id"] != 51 and r["team_id"] != 50]
        got = pro_list(pro_payload(ratings=ratings))
        assert got.view == "conference"
        assert got.publication.national is False
        assert got.publication.reason == "No pro academy is in the connected group of a national list."
        assert got.tiers == []

    def test_a_conference_run_gives_conference_places_only(self):
        got = pro_list(pro_payload(national=False))
        assert got.view == "conference"
        assert all(t.rank is None and t.tier is None for t in got.teams)
        assert {t.team_id: t.conference_rank for t in got.teams} == {50: 1, 52: 2, 51: 1}

    def test_movement_is_in_pro_academy_places(self):
        before = pro_payload(run_id=10, ratings=[
            rating(1, 1700.0, 10, conf=HG_A, rank=1),
            rating(50, 1700.0, 12, conf=PPP),
            rating(51, 1640.0, 12, conf=HG_B),
        ])  # fmt: skip
        teams = {t.team_id: t for t in pro_list(previous=before).teams}
        assert (teams[51].rank_change_7d, teams[51].rating_change_7d) == (1, 50)
        assert (teams[50].rank_change_7d, teams[50].rating_change_7d) == (-1, -50)
        assert (teams[52].rank_change_7d, teams[52].rating_change_7d) == (None, None)  # absent, not 0

    def test_u15_has_no_pro_academy_list(self):
        got = ranking(national_world(), listing="pro_academy")
        assert got.error is None
        assert (got.listing, got.teams, got.unranked) == ("pro_academy", [], [])
        assert got.reason == "The pro academy list is at U16, U17, U19; U15 has none."

    def test_an_unknown_listing_is_invalid_args(self):
        assert ranking(national_world(), listing="academy").error.kind == "invalid_args"

    def test_the_team_panel_shows_its_pro_academy_place(self):
        team = build_team(
            51, pro_payload(), [], [], [], [], pro_teams(), league="Homegrown", age_group="U17", season="2026-2027"
        )
        assert (team.listed, team.listing, team.reason) == (True, "pro_academy", None)
        assert (team.rank, team.conference_rank, team.tier) == (1, 1, "contender")
        assert team.sos.scope == "national"
        assert team.sos.of == 2  # ranked among the pro academies in the national group

    def test_a_homegrown_team_panel_is_unchanged(self):
        team = build_team(
            2, pro_payload(), [], [], [], [], pro_teams(), league="Homegrown", age_group="U17", season="2026-2027"
        )
        assert (team.listed, team.listing, team.rank, team.tier) == (True, "homegrown", 2, "above_average")


# --- every match behind the rating (SB-2145) ---------------------------------

FEST = 9
COPA = 8


def played(match_id, day, home, away, hs, as_, *, status="completed", mtype="League", tournament=None, **extra):
    """A team_season_matches row: completed at U15 unless told otherwise."""
    return {
        **score(match_id, day, home, away, hs, as_),
        "match_status": status,
        "age_group_id": U15,
        "home_age_group_id": None,
        "away_age_group_id": None,
        "tournament_id": tournament,
        "match_type": {"name": "Tournament" if tournament else mtype},
        "tournament": {"name": {FEST: "2026 MLS NEXT Fest", COPA: "Copa Rayados"}.get(tournament)}
        if tournament
        else None,
        **extra,
    }


def ledger_world(**kwargs) -> FakePowerRating:
    store = team_world()
    store.deltas[3][0] = {**store.deltas[3][0], "rating_before": 1500.0, "opponent_before": 1612.4, "k": 60.0}
    store.matches[101] = {**store.matches[101], "match_type": {"name": "Flex"}}
    store.matches[104] = {
        **store.matches[104],
        "tournament_id": FEST,
        "tournament": {"name": "2026 MLS NEXT Fest"},
        "match_type": {"name": "Tournament"},
    }
    store.team_rows = kwargs.get("team_matches", [])
    store.rated_tournaments = [FEST]
    return store


class TestEveryMatch:
    def test_each_match_carries_where_the_number_comes_from(self):
        first = team(store=ledger_world()).deltas[0]
        assert first.match_id == 101
        assert (first.competition, first.rating_before, first.rating_after) == ("Flex", 1500, 1524)
        assert first.opponent_rating == 1612
        assert first.doubled is True

    def test_a_tournament_match_is_labelled_with_its_name(self):
        moves = {m.match_id: m for m in team(store=ledger_world()).deltas}
        assert moves[104].competition == "2026 MLS NEXT Fest"
        assert moves[102].doubled is False  # k 30: past the first matches

    def test_start_rating_is_the_first_rated_matchs_rating_before(self):
        assert team(store=ledger_world()).start_rating == 1500

    def test_no_rated_match_no_start(self):
        assert team(store=ledger_world()).start_rating is not None
        got = team(3, store=ledger_world())
        assert got.deltas == [] and got.start_rating is None

    def test_competition_label(self):
        assert competition_label({}) is None
        assert competition_label({"match_type": {"name": "League"}}) == "League"
        assert competition_label({"tournament_id": 9, "tournament": {"name": "Fest"}, "match_type": {"name": "Tournament"}}) == "Fest"  # fmt: skip


def _unrated(rows, **kw):
    args = {
        "team_id": 1,
        "age_group_id": U15,
        "rated_match_ids": [101],
        "rated_team_ids": [1, 2, 5],
        "rated_tournament_ids": [FEST],
        "through_date": "2026-11-27",
        "teams": {2: TeamInfo("Team 2"), 4: TeamInfo("AD Team")},
    }
    return unrated_matches(rows, **{**args, **kw})


class TestUnrated:
    def test_a_rated_match_is_not_listed(self):
        assert _unrated([played(101, "2026-11-01", 1, 2, 3, 0)]) == []

    @pytest.mark.parametrize(
        ("row", "reason"),
        [
            (played(201, "2026-11-01", 1, 2, 0, 0, status="forfeit"), "forfeit"),
            (played(202, "2026-11-01", 1, 2, None, None), "no_score"),
            (played(203, "2026-08-29", 1, 2, 1, 1, tournament=COPA), "tournament_not_rated"),
            (played(204, "2026-11-01", 1, 2, 2, 0, mtype="Friendly"), "match_type_not_rated"),
            (played(205, "2026-11-01", 1, 2, 2, 0, away_age_group_id=16), "other_age_group"),
            (played(206, "2026-11-28", 1, 2, 2, 0), "after_update"),
            (played(207, "2026-12-08", 1, 4, 5, 0, tournament=FEST), "opponent_unrated"),
            (played(208, "2026-11-01", 1, 2, 2, 0), "not_rated"),
        ],
    )
    def test_each_reason(self, row, reason):
        through = "2026-12-13" if reason == "opponent_unrated" else "2026-11-27"
        (got,) = _unrated([row], through_date=through)
        assert got.reason == reason
        assert got.reason_text

    def test_a_friendly_names_its_kind(self):
        (got,) = _unrated([played(204, "2026-11-01", 1, 2, 2, 0, mtype="Friendly")])
        assert got.reason_text == "Friendly matches are not rated"

    def test_score_from_the_teams_side_and_no_score_is_absent_not_zero(self):
        away_loss, unscored = _unrated(
            [played(209, "2026-08-29", 2, 1, 3, 1, tournament=COPA), played(210, "2026-11-01", 1, 2, None, None)]
        )
        assert (away_loss.result, away_loss.goals_for, away_loss.goals_against) == ("L", 1, 3)
        assert away_loss.opponent == "Team 2" and away_loss.competition == "Copa Rayados"
        assert (unscored.result, unscored.goals_for, unscored.goals_against) == (None, None, None)

    def test_a_match_at_another_age_group_belongs_to_that_list(self):
        assert _unrated([played(211, "2026-11-01", 1, 2, 1, 0, home_age_group_id=16)]) == []

    def test_oldest_first(self):
        rows = [played(213, "2026-11-02", 1, 2, 1, 0, mtype="Friendly"), played(212, "2026-08-29", 1, 2, 1, 0, tournament=COPA)]  # fmt: skip
        assert [u.match_id for u in _unrated(rows)] == [212, 213]

    def test_every_reason_has_words(self):
        assert all(UNRATED_REASONS.values())

    def test_the_team_panel_lists_them(self):
        store = ledger_world(team_matches=[played(203, "2026-08-29", 1, 2, 1, 1, tournament=COPA)])
        got = team(store=store)
        assert [(u.match_id, u.reason) for u in got.unrated] == [(203, "tournament_not_rated")]

    def test_unknown_is_null_not_empty(self):
        store = ledger_world()

        def boom(*a):
            raise RuntimeError("down")

        store.team_season_matches = boom
        got = team(store=store)
        assert got.error is None and got.in_run is True
        assert got.unrated is None
        assert got.deltas  # the rest of the panel still answers


# --- the registered division as a fallback (SB-2148) -------------------------


def registered_world() -> FakePowerRating:
    """Team 1 played League matches; team 5 (Southeast) and team 7 (Flex only) played none."""
    return FakePowerRating(
        runs=[run(1, "2026-11-27")],
        ratings={
            1: [
                rating(1, 1600.0, 8, conference_rank=1),
                rating(5, 1520.0, 8, conf=None),
                rating(7, 1480.0, 4, conf=None),
            ]
        },
    )


class TestRegisteredDivision:
    def test_a_team_with_a_conference_is_unchanged(self):
        row = by_team(ranking(registered_world()))[1]
        assert (row.conference, row.registered_division) == ("Northeast", None)

    def test_no_league_match_shows_the_registered_division_never_a_place(self):
        row = by_team(ranking(registered_world()))[5]
        assert row.conference is None
        assert row.registered_division == "Southeast"
        assert row.conference_rank is None

    def test_only_a_registration_in_the_runs_league_counts(self):
        # Team 7 is registered in Turnpike, a Flex division: not a Homegrown conference.
        got = ranking(registered_world())
        (unranked,) = [u for u in got.unranked if u.team_id == 7]
        assert (unranked.conference, unranked.registered_division) == (None, None)

    def test_a_registration_never_creates_a_conference_list(self):
        got = ranking(registered_world(), conference="Southeast")
        assert got.error.kind == "invalid_args"
        assert "Northeast" in got.error.message and "Southeast" not in got.error.message
        northeast = ranking(registered_world(), conference="Northeast")
        assert 5 not in {t.team_id for t in northeast.teams}

    def test_the_team_panel_shows_it(self):
        got = team(5, store=registered_world())
        assert (got.conference, got.registered_division, got.conference_rank) == (None, "Southeast", None)

    def test_the_team_panel_with_a_conference_has_none(self):
        assert team(1, store=registered_world()).registered_division is None


def test_registered_division_picks_the_runs_age_and_league_first_by_name():
    info = TeamInfo("RSL", registrations=((16, 1, "West (Pro Player Pathway)"), (16, 2, "Frontier"), (17, 1, "Alpha")))
    assert registered_division(info, 16, 1) == "West (Pro Player Pathway)"
    assert registered_division(info, 15, 1) is None
    assert registered_division(None, 16, 1) is None
    two = TeamInfo("X", registrations=((16, 1, "Southwest"), (16, 1, "West")))
    assert registered_division(two, 16, 1) == "Southwest"
