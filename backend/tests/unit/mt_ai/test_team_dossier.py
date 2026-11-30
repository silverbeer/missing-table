"""Team dossier (SB-1780): a team inside its own conference tables, at one age group.

The default fixture is MT's normal team: scraped results and nothing else.
"""

import pytest
from dossier_fakes import (
    HG_ONLY,
    MIXED,
    OTHER_ONLY,
    PRO_A,
    PRO_B,
    REAL,
    SHOWCASE,
    STRONG_A,
    STRONG_B,
    TEST_TEAM,
    TESTER,
    UNPLAYED,
    dossier_deps,
    dossier_matches,
    off_table,
    ordering_matches,
)
from motw_fakes import EMPIRE, NORTHEAST, NOW, TURNPIKE, U15, U16, match, played

import mt_tools.team_dossier as dossier_module
from mt_tools.team_dossier import detect_playing_up, get_team_dossier, is_top_third, keep_bracket_age

pytestmark = [pytest.mark.unit, pytest.mark.backend]

CONFERENCE_LABELS = ("Homegrown Northeast", "Flex Turnpike", "Flex Empire", "Flex New England")


def dossier(team_id, age_group_id=U15, *, deps=None, viewer=REAL, **kw):
    return get_team_dossier(deps or dossier_deps(), team_id, age_group_id, viewer=viewer, now=NOW, **kw)


def line(result, division_id):
    return next(c for c in result.conferences if c.division.id == division_id)


class TestConferences:
    def test_homegrown_and_flex_are_separate_lines(self):
        r = dossier(1)
        assert r.error is None
        assert [(c.kind, c.competition, c.division.name) for c in r.conferences] == [
            ("league", "League", "Northeast"),
            ("flex", "Flex", "Turnpike"),
        ]
        hg, flex = line(r, NORTHEAST), line(r, TURNPIKE)
        assert (hg.position, hg.table_size, hg.played) == (1, 6, 3)
        assert (hg.wins, hg.draws, hg.losses, hg.gf, hg.ga, hg.gd) == (2, 1, 0, 6, 2, 4)
        assert hg.ppg == 2.33 and hg.gf_per_game == 2.0 and hg.ga_per_game == 0.67
        assert hg.clean_sheets == 2
        assert (flex.position, flex.table_size, flex.played) == (1, 4, 3)
        assert flex.strength_percentile == 100

    def test_positions_come_from_get_standings(self):
        d = dossier_deps()
        dossier(1, deps=d)
        assert (NORTHEAST, U15, "League") in d.matches.standings_calls
        assert (TURNPIKE, U15, "Flex") in d.matches.standings_calls

    def test_homegrown_only(self):
        r = dossier(HG_ONLY)
        assert [c.kind for c in r.conferences] == ["league"]
        assert "no_conference" not in r.flags

    def test_a_registered_team_with_no_games_is_an_answer_of_nulls(self):
        r = dossier(UNPLAYED)
        assert r.error is None
        assert r.flags == ["no_results"]
        assert r.totals is None
        assert r.key_wins == [] and r.form == []
        (c,) = r.conferences
        assert c.no_results
        for field in ("position", "wins", "draws", "losses", "gf", "ga", "gd", "ppg", "clean_sheets"):
            assert getattr(c, field) is None, field
        assert c.strength_percentile is None
        assert [f.id for f in r.facts] == [f"t{UNPLAYED}:a{U15}:flex:204:no_results"]

    def test_one_empty_table_does_not_blank_the_other(self):
        r = dossier(4)
        assert line(r, NORTHEAST).no_results and line(r, NORTHEAST).position is None
        assert line(r, TURNPIKE).position == 4
        assert line(r, TURNPIKE).clean_sheets == 0  # played and conceded every time: a real 0
        assert r.totals.played == 3

    def test_low_sample_at_two_games(self):
        r = dossier(HG_ONLY)
        c = line(r, NORTHEAST)
        assert c.played == 2 and c.low_sample
        assert "low_sample" in r.flags
        assert "small sample" in next(f.text for f in r.facts if f.id.endswith(":pos"))

    def test_a_registration_outside_homegrown_academy_flex_is_skipped(self):
        d = dossier_deps()
        r = dossier(MIXED, deps=d)
        assert [c.division.id for c in r.conferences] == [NORTHEAST]
        assert all(call[0] != SHOWCASE for call in d.matches.standings_calls)
        assert "no_conference" in dossier(OTHER_ONLY).flags

    def test_no_registration_at_the_age_is_no_conference(self):
        r = dossier(3, U16)
        assert r.error is None
        assert r.conferences == []
        assert set(r.flags) == {"no_conference", "no_results"}


class TestKeyWins:
    def test_top_third_wins_strongest_first(self):
        r = dossier(4, deps=dossier_deps(ordering_matches()))
        assert [(w.match_id, w.opponent.id, w.kind) for w in r.key_wins] == [
            (701, STRONG_A, "top_third"),  # the leader, though the older win
            (702, STRONG_B, "top_third"),
        ]
        assert r.key_wins[0].opponent_position == 1 and r.key_wins[0].opponent_table_size == 6
        assert r.key_wins[0].score == "1-0"

    def test_a_win_outside_the_top_third_is_not_key(self):
        r = dossier(1)
        assert [w.opponent.id for w in r.key_wins] == [6]  # 2nd of 6; Team 5 is 4th

    def test_a_friendly_or_tournament_win_is_never_key(self):
        # Team 6 is top third of Northeast: the same win in League would count (SB-1887).
        extra = [
            off_table(1, 6, "2026-10-29", hs=4, as_=0, mtype="Friendly", mid=650),
            off_table(1, 6, "2026-10-30", hs=4, as_=0, mtype="Tournament", mid=651),
        ]
        r = dossier(1, deps=dossier_deps([*dossier_matches(), *extra]))
        assert [w.opponent.id for w in r.key_wins] == [6]  # the League win only
        assert {650, 651}.isdisjoint(w.match_id for w in r.key_wins)
        assert all(w.competition in ("League", "Flex") for w in r.key_wins)

    def test_a_win_over_a_pro_academy_is_not_key_by_itself(self):
        # PRO_A is bottom of Empire: beating it in Flex is no headline (SB-1887).
        flex = off_table(HG_ONLY, PRO_A, "2026-10-29", hs=5, as_=1, mtype="Flex", mid=660)
        r = dossier(HG_ONLY, deps=dossier_deps([*dossier_matches(), flex]))
        assert r.key_wins == []
        assert not any(":win:" in f.id for f in r.facts)

    def test_a_top_third_pro_academy_is_a_key_win_like_any_other(self):
        # Team 5 plays in Empire too, so the table has three: PRO_B tops it.
        extra = [
            played(PRO_B, 5, "2026-10-20", EMPIRE, 1, 0),
            off_table(HG_ONLY, PRO_B, "2026-10-29", hs=2, as_=1, mtype="Flex", mid=661),
        ]
        r = dossier(HG_ONLY, deps=dossier_deps([*dossier_matches(), *extra]))
        (w,) = r.key_wins
        assert (w.match_id, w.kind, w.top_third, w.opponent_pro_academy) == (661, "top_third", True, True)
        assert "pro academy" not in next(f.text for f in r.facts if f.id == w.fact_id)

    def test_an_opponent_with_no_table_is_not_a_top_third_win(self):
        d = dossier_deps([*dossier_matches(), off_table(1, OTHER_ONLY, "2026-10-30", hs=5, as_=0, mid=620)])
        r = dossier(1, deps=d)
        assert 620 not in [w.match_id for w in r.key_wins]
        assert all(call[0] != SHOWCASE for call in d.matches.standings_calls)

    def test_forfeits_are_never_key_wins_but_count_in_form(self):
        extra = [
            off_table(HG_ONLY, PRO_B, "2026-10-28", hs=3, as_=0, mid=630, match_status="forfeit"),
            played(HG_ONLY, 6, "2026-10-29", NORTHEAST, 3, 0, status="forfeit", mid=631),
        ]
        r = dossier(HG_ONLY, deps=dossier_deps([*dossier_matches(), *extra]))
        assert r.key_wins == []  # 631 beat top-third Team 6 in League, but by forfeit
        newest = r.form[0]
        assert (newest.match_id, newest.result, newest.forfeit) == (631, "W", True)
        assert not r.form[1].forfeit
        assert "(forfeit)" in next(f.text for f in r.facts if ":form:last" in f.id)

    def test_top_third_needs_three_teams(self):
        assert not is_top_third(dossier_module.OpponentTable("x", None, 6, None))

    def test_opponent_tables_are_capped(self, monkeypatch):
        monkeypatch.setattr(dossier_module, "MAX_OPPONENT_TABLES", 0)
        flex = off_table(HG_ONLY, PRO_B, "2026-10-29", hs=2, as_=1, mtype="Flex", mid=661)
        r = dossier(HG_ONLY, deps=dossier_deps([*dossier_matches(), flex]))
        assert r.coverage.opponent_tables_skipped == 1
        assert r.key_wins == []  # no table read, so no top-third claim

    def test_skipped_tables_are_counted_once_each(self, monkeypatch):
        monkeypatch.setattr(dossier_module, "MAX_OPPONENT_TABLES", 0)
        rematches = [
            off_table(HG_ONLY, PRO_A, "2026-10-29", hs=1, as_=0, mtype="Flex", mid=640),
            off_table(HG_ONLY, PRO_A, "2026-10-30", hs=1, as_=0, mtype="Flex", mid=641),
        ]
        r = dossier(HG_ONLY, deps=dossier_deps([*dossier_matches(), *rematches]))
        assert r.key_wins == []
        assert r.coverage.opponent_tables_skipped == 1


class TestForm:
    def test_last_five_league_flex_newest_first(self):
        r = dossier(1)
        assert len(r.form) == 5
        dates = [f.date.isoformat() for f in r.form]
        assert dates == sorted(dates, reverse=True)
        assert {f.competition for f in r.form} <= {"League", "Flex"}
        assert "2026-11-01" not in dates  # the friendly
        assert "2026-09-05" not in dates  # the sixth, oldest result
        assert (r.form[0].result, r.form[0].score) == ("W", "4-0")

    def test_other_age_groups_stay_out(self):
        """Team 1 loses every U16 game; its U15 form never sees them."""
        assert all(f.result != "L" for f in dossier(1).form)
        assert all(f.result == "L" for f in dossier(1, U16).form)

    def test_streak(self):
        r = dossier(1)
        streak = next(f for f in r.facts if f.id == r.streak_fact_id)
        assert r.streak_fact_id == f"t1:a{U15}:form:streak"
        assert streak.text == "Team 1 are unbeaten in 6 League/Flex matches."

    def test_no_streak_is_no_fact(self):
        assert dossier(HG_ONLY).streak_fact_id is None


class TestPlayingUp:
    def test_explicit_side_age(self):
        r = dossier(5, None, for_match_id=601)
        assert r.error is None
        assert r.age_group.id == U15
        assert r.context.bracket_age_group.id == U16
        assert r.context.playing_up and not r.context.playing_up_inferred
        assert "playing_up" in r.flags and "playing_up_inferred" not in r.flags
        assert line(r, NORTHEAST).position is not None  # described at its own age

    def test_inferred_from_registrations(self):
        r = dossier(3, None, for_match_id=602)
        assert r.age_group.id == U15
        assert r.context.playing_up and r.context.playing_up_inferred
        assert {"playing_up", "playing_up_inferred"} <= set(r.flags)
        assert "inferred" in next(f.text for f in r.facts if "playing_up" in f.id)

    def test_an_older_side_is_playing_down_not_up(self):
        down = {**match(1, 3, "2026-11-14", NORTHEAST, age=U15, mid=650), "home_age_group_id": U16}
        r = dossier(1, None, deps=dossier_deps([*dossier_matches(), down]), for_match_id=650)
        assert r.error is None
        assert r.age_group.id == U16
        assert not r.context.playing_up and r.context.playing_down
        assert "playing_down" in r.flags and "playing_up" not in r.flags
        assert not any("playing_up" in f.id for f in r.facts)

    def _academy_world(self, *, pro: bool, u15_flex: bool = False, u16_played: bool = True, u15_played: bool = False):
        """Team 40 plays its league at U16, and meets team 1 in a scraped U15 bracket.

        `u15_flex` adds a U15 registration, as most academies carry for their
        younger squad's Flex games. `u16_played=False` leaves its U16 table
        empty; `u15_played` gives it counted results at U15 (SB-1924).
        """
        from dossier_fakes import DOSSIER_CLUBS, DOSSIER_TEAMS, club
        from motw_fakes import deps, reg
        from motw_fakes import team as motw_team

        regs = [reg(U16, NORTHEAST), *([reg(U15, EMPIRE)] if u15_flex else [])]
        teams = [*DOSSIER_TEAMS, motw_team(40, *regs)]
        clubs = [*DOSSIER_CLUBS, club(40, pro=pro)]
        matches = [
            *dossier_matches(),
            *(
                [
                    played(40, 6, "2026-10-03", NORTHEAST, 2, 0, age=U16),
                    played(7, 40, "2026-10-10", NORTHEAST, 1, 1, age=U16),
                ]
                if u16_played
                else []
            ),
            *([played(40, 2, "2026-10-04", EMPIRE, 3, 1, age=U15)] if u15_played else []),
            off_table(40, 1, "2026-12-09", age=U15, mid=660),  # the Fest match, no side ages
        ]
        return deps(matches, teams=teams, clubs=clubs)

    def test_a_pro_academy_plays_its_league_a_year_up(self):
        """SB-1900: no U15 registration, so its U15 side's tables are at U16."""
        r = dossier(40, None, deps=self._academy_world(pro=True), for_match_id=660)
        assert r.error is None
        assert r.age_group.id == U16
        assert [c.division.id for c in r.conferences] == [NORTHEAST]
        assert r.conferences[0].played == 2
        assert r.context.league_age_up
        assert not r.context.playing_down and not r.context.playing_up
        assert "league_age_up" in r.flags and "playing_down" not in r.flags
        assert "no_results" not in r.flags and "no_conference" not in r.flags
        assert "plays its league at U16" in next(f.text for f in r.facts if f.id.endswith(":league_age_up"))

    def test_a_club_that_is_not_an_academy_is_not_moved_up(self):
        r = dossier(40, None, deps=self._academy_world(pro=False), for_match_id=660)
        assert r.age_group.id == U15
        assert not r.context.league_age_up
        assert {"no_conference", "no_results"} <= set(r.flags)

    def test_an_academy_registered_at_u15_still_plays_its_league_at_u16(self):
        """SB-1901: a U15 registration (Flex, the younger squad) does not keep it at U15."""
        r = dossier(40, None, deps=self._academy_world(pro=True, u15_flex=True), for_match_id=660)
        assert r.error is None
        assert r.age_group.id == U16
        assert [c.division.id for c in r.conferences] == [NORTHEAST]
        assert r.context.league_age_up and not r.context.playing_down
        assert "league_age_up" in r.flags

    def test_an_academy_whose_u16_table_is_empty_reads_its_u15_results(self):
        """SB-1924: Real Salt Lake's U15 side plays Homegrown Frontier; its U16 Pathway table is empty."""
        world = self._academy_world(pro=True, u15_flex=True, u16_played=False, u15_played=True)
        r = dossier(40, None, deps=world, for_match_id=660)
        assert r.error is None
        assert r.age_group.id == U15
        assert [c.division.id for c in r.conferences] == [EMPIRE]
        assert r.conferences[0].played == 1
        assert not r.context.league_age_up and not r.context.playing_down
        assert "no_results" not in r.flags and "league_age_up" not in r.flags

    def test_an_academy_with_results_at_both_ages_still_reads_u16(self):
        """SB-1901 holds when the U16 table has results: U15 results there are the younger squad's."""
        world = self._academy_world(pro=True, u15_flex=True, u15_played=True)
        r = dossier(40, None, deps=world, for_match_id=660)
        assert r.age_group.id == U16
        assert r.context.league_age_up

    def test_an_academy_with_no_results_anywhere_still_reads_u16(self):
        """Nothing at U15 either: the move up stands, and the empty table says no_results."""
        world = self._academy_world(pro=True, u15_flex=True, u16_played=False)
        r = dossier(40, None, deps=world, for_match_id=660)
        assert r.age_group.id == U16
        assert "no_results" in r.flags

    def test_keep_bracket_age(self):
        counts = {15: 4, 16: 0}
        assert keep_bracket_age(16, 15, counts.get)
        assert not keep_bracket_age(16, 15, {15: 4, 16: 2}.get)
        assert not keep_bracket_age(16, 15, {15: 0, 16: 0}.get)
        assert not keep_bracket_age(15, 15, counts.get)

    def test_a_club_registered_at_u15_and_u16_that_is_not_an_academy_stays_at_u15(self):
        r = dossier(40, None, deps=self._academy_world(pro=False, u15_flex=True), for_match_id=660)
        assert r.age_group.id == U15
        assert not r.context.league_age_up

    def test_an_academy_with_nothing_older_stays_at_the_bracket(self):
        r = dossier(PRO_A, None, for_match_id=610)
        assert r.age_group.id == U15
        assert not r.context.league_age_up

    def test_a_given_age_that_contradicts_the_recorded_side_is_invalid(self):
        assert dossier(5, U16, for_match_id=601).error.kind == "invalid_args"

    def test_a_given_age_that_agrees_with_the_recorded_side(self):
        r = dossier(5, U15, for_match_id=601)
        assert r.context.playing_up and not r.context.playing_up_inferred

    def test_a_given_age_with_nothing_recorded_is_inferred(self):
        r = dossier(3, U15, for_match_id=602)
        assert r.context.playing_up and r.context.playing_up_inferred
        text = next(f.text for f in r.facts if "playing_up" in f.id)
        assert "inferred" in text and "registration" not in text

    def test_a_match_from_another_season_is_invalid(self):
        old = {**match(1, 2, "2025-11-14", NORTHEAST, mid=660), "season_id": 6}
        r = dossier(1, None, deps=dossier_deps([*dossier_matches(), old]), for_match_id=660)
        assert r.error.kind == "invalid_args"
        assert "current season" in r.error.message

    def test_a_team_registered_at_the_bracket_is_not_playing_up(self):
        r = dossier(8, None, for_match_id=602)
        assert r.age_group.id == U16
        assert not r.context.playing_up
        assert "playing_up" not in r.flags

    def test_detect_playing_up_is_ambiguous_with_two_lower_ages(self):
        mappings = [{"age_groups": {"id": 13, "name": "U13"}}, {"age_groups": {"id": 14, "name": "U14"}}]
        m = {"age_group_id": 15, "age_group_name": "U15", "home_team_id": 1, "away_team_id": 2}
        assert detect_playing_up(m, 1, mappings) == (15, 15, False)
        assert detect_playing_up(m, 1, mappings[:1]) == (13, 15, False)


class TestFacts:
    def test_fact_ids_do_not_depend_on_the_match(self):
        d = dossier_deps()
        plain = dossier(1, deps=d)
        for_match = dossier(1, None, deps=d, for_match_id=501)
        assert [f.id for f in plain.facts] == [f.id for f in for_match.facts]
        assert all(f.id.startswith(f"t1:a{U15}:") for f in plain.facts)
        assert line(plain, NORTHEAST).fact_ids == [
            f"t1:a{U15}:league:{NORTHEAST}:{slug}" for slug in ("pos", "rate", "strength", "clean_sheets")
        ]
        assert plain.key_wins[0].fact_id == f"t1:a{U15}:win:{plain.key_wins[0].match_id}"

    @pytest.mark.parametrize("team_id", [1, 3, 4, 5, HG_ONLY, PRO_B, UNPLAYED])
    def test_no_fact_names_two_conferences(self, team_id):
        for fact in dossier(team_id).facts:
            named = [label for label in CONFERENCE_LABELS if label in fact.text]
            assert len(named) <= 1, fact.text
            assert "better than" not in fact.text

    def test_every_fact_is_about_the_team(self):
        assert {f.team_id for f in dossier(1).facts} == {1}

    def test_coverage(self):
        r = dossier(1)
        assert r.coverage.results_counted == 6
        assert r.coverage.tables_loaded == 2
        assert r.coverage.source == "scraper"
        assert "never compared" in r.coverage.note

    def test_team_carries_club_and_logo(self):
        t = dossier(HG_ONLY).team
        assert (t.club_id, t.club_name, t.logo_url) == (
            HG_ONLY,
            f"Club {HG_ONLY}",
            f"https://cdn.example/{HG_ONLY}.png",
        )


class TestErrors:
    def test_no_age_and_no_match(self):
        assert dossier(1, None).error.kind == "invalid_args"

    def test_unknown_age_group(self):
        assert dossier(1, 99).error.kind == "invalid_args"

    def test_unknown_team(self):
        assert dossier(9999).error.kind == "invalid_args"

    def test_unknown_match(self):
        r = dossier(1, None, for_match_id=9999)
        assert r.error.kind == "invalid_args"

    def test_a_match_the_team_is_not_in(self):
        assert dossier(1, None, for_match_id=503).error.kind == "invalid_args"

    def test_standings_read_failure_is_unavailable(self):
        r = dossier(1, deps=dossier_deps(standings_fail=True))
        assert r.error.kind == "unavailable"
        assert "PostgREST" not in r.error.message
        assert r.conferences is None

    def test_match_read_failure_is_unavailable_not_unknown(self):
        r = dossier(1, None, deps=dossier_deps(match_fail=True), for_match_id=501)
        assert r.error.kind == "unavailable"

    def test_matches_read_failure_is_unavailable(self):
        assert dossier(1, deps=dossier_deps(fail=True)).error.kind == "unavailable"

    def test_test_team_is_hidden_from_a_real_viewer(self):
        assert dossier(TEST_TEAM).error.kind == "invalid_args"
        assert dossier(TEST_TEAM, viewer=TESTER).error is None


def test_empire_is_a_flex_line_for_a_pro_academy():
    assert line(dossier(PRO_A), EMPIRE).kind == "flex"
