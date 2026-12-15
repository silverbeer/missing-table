"""The tournament tools (SB-2181): list, structure, matches, standings.

The default world is a Fest with scraped scores and no goal events, the state
of almost every tournament match. LIVE_SCORED adds the exception.
"""

import pytest
from tournament_fakes import (
    ACHILLES,
    ALBION,
    IFA,
    IFA_AD,
    LIVE_SCORED,
    RIVER,
    FakeEvents,
    FakeTournaments,
    deps,
)

from mt_ai.tools import Viewer
from mt_tools import tournaments as t

pytestmark = [pytest.mark.unit, pytest.mark.backend]

REAL = Viewer(include_test=False)
TESTER = Viewer(include_test=True)


def _all_matches(result):
    return [m for c in result.competitions for g in c.groups for m in g.matches]


# ── list_tournaments ───────────────────────────────────────────────────────


class TestListTournaments:
    def test_lists_with_season_and_age_groups(self):
        r = t.list_tournaments(deps(), viewer=REAL)
        assert r.error is None
        fest = r.tournaments[0]
        assert (fest.id, fest.name, fest.season) == (9, "2026 MLS NEXT Fest", "2026-2027")
        assert [a.name for a in fest.age_groups] == ["U15", "U16"]
        assert fest.match_count == 14
        assert [x.id for x in r.tournaments] == [9, 1]

    def test_test_content_only_for_a_test_viewer(self):
        assert 10 not in [x.id for x in t.list_tournaments(deps(), viewer=REAL).tournaments]
        assert 10 in [x.id for x in t.list_tournaments(deps(), viewer=TESTER).tournaments]

    def test_one_season(self):
        r = t.list_tournaments(deps(), "2025-2026", viewer=REAL)
        assert [x.id for x in r.tournaments] == [1]

    def test_unknown_season_names_the_real_ones(self):
        r = t.list_tournaments(deps(), "1999", viewer=REAL)
        assert r.error.kind == "invalid_args" and "2026-2027" in r.error.message
        assert r.tournaments is None

    def test_a_failed_read_is_unavailable_not_empty(self):
        r = t.list_tournaments(deps(FakeTournaments(fail=True)), viewer=REAL)
        assert r.error.kind == "unavailable"
        assert r.tournaments is None


# ── get_tournament ─────────────────────────────────────────────────────────


class TestStructure:
    def test_competitions_stay_apart_with_their_formats(self):
        r = t.get_tournament(deps(), 9, "U15", viewer=REAL)
        assert r.error is None
        [u15] = r.age_groups
        comps = {c.key: c for c in u15.competitions}
        assert list(comps) == ["ga_cup_qualifier", "showcase", "ad_cup", "showcase_consolation"]
        assert comps["showcase"].format == "groups" and comps["showcase"].has_table
        assert comps["ad_cup"].format == "knockout" and not comps["ad_cup"].has_table
        assert comps["ga_cup_qualifier"].format == "groups_and_knockout"
        assert comps["showcase_consolation"].format == "fixtures"
        assert [x.key for x in comps["ad_cup"].rounds] == ["semifinal", "final"]
        assert comps["ad_cup"].rounds[0].label == "Semi-final"

    def test_groups_carry_their_league_kind_and_counts(self):
        [u15] = t.get_tournament(deps(), 9, "U15", viewer=REAL).age_groups
        showcase = next(c for c in u15.competitions if c.key == "showcase")
        g1, g2 = showcase.groups
        assert (g1.key, g1.label, g1.kind, g1.league) == ("Showcase · Group 1", "Group 1", "group", "Homegrown")
        assert (g1.teams, g1.matches, g1.played) == (4, 6, 5)
        assert g2.league == "Academy"
        assert showcase.leagues == {"Academy": 1, "Homegrown": 6}
        bracket = next(c for c in u15.competitions if c.key == "ad_cup").groups[0]
        assert (bracket.label, bracket.kind) == ("Bracket A", "bracket")

    def test_without_an_age_group_groups_are_counted_not_listed(self):
        r = t.get_tournament(deps(), 9, viewer=REAL)
        assert [a.age_group.name for a in r.age_groups] == ["U15", "U16"]
        showcase = next(c for c in r.age_groups[0].competitions if c.key == "showcase")
        assert showcase.groups is None and showcase.group_count == 2

    def test_one_competition_by_label(self):
        [u15] = t.get_tournament(deps(), 9, "u15", "AD Cup", viewer=REAL).age_groups
        assert [c.key for c in u15.competitions] == ["ad_cup"]

    def test_unknown_tournament_is_not_found(self):
        r = t.get_tournament(deps(), 404, viewer=REAL)
        assert r.error.kind == "not_found" and "list_tournaments" in r.error.message

    def test_a_test_tournament_is_not_found_for_a_real_viewer(self):
        assert t.get_tournament(deps(), 10, viewer=REAL).error.kind == "not_found"

    def test_unknown_age_group_lists_the_real_ones(self):
        r = t.get_tournament(deps(), 9, "U19", viewer=REAL)
        assert r.error.kind == "invalid_args" and "U15, U16" in r.error.message
        assert r.tournament.id == 9

    def test_unknown_competition_lists_the_real_ones(self):
        r = t.get_tournament(deps(), 9, "U15", "homegrown cup", viewer=REAL)
        assert r.error.kind == "invalid_args" and "ad_cup (AD Cup)" in r.error.message

    def test_a_tournament_without_matches_is_empty_not_an_error(self):
        r = t.get_tournament(deps(), 1, viewer=REAL)
        assert r.error is None and r.age_groups == []

    def test_the_viewer_reaches_the_read(self):
        fake = FakeTournaments()
        t.get_tournament(deps(fake), 9, "U15", viewer=TESTER)
        assert fake.calls == [(9, 3, True)]


# ── get_tournament_matches ─────────────────────────────────────────────────


class TestMatches:
    def test_nested_competition_then_group_then_match(self):
        r = t.get_tournament_matches(deps(), 9, "U15", viewer=REAL)
        assert r.error is None and r.total == 12
        assert [c.key for c in r.competitions] == ["ga_cup_qualifier", "showcase", "ad_cup", "showcase_consolation"]
        showcase = r.competitions[1]
        assert [g.label for g in showcase.groups] == ["Group 1", "Group 2"]
        assert [m.match_id for m in showcase.groups[0].matches] == [101, 102, 103, 104, 105, 106]
        consolation = r.competitions[3].groups[0]
        assert consolation.key is None and consolation.kind is None

    def test_a_match_home_side_first(self):
        r = t.get_tournament_matches(deps(), 9, "U15", group="Group 1", viewer=REAL)
        m = _all_matches(r)[0]
        assert (m.home.name, m.home_score, m.away_score, m.away.name) == ("IFA", 1, 0, "AC River")
        assert m.home.league == "Homegrown" and m.home.club == "IFA"
        assert (m.decided_by, m.winner) == ("regulation", "home")
        assert str(m.match_date) == "2026-12-10" and m.kickoff.hour == 15
        assert m.round_label == "Group Stage"

    def test_an_unplayed_fixture_has_no_score(self):
        r = t.get_tournament_matches(deps(), 9, "U15", group="Group 1", viewer=REAL)
        m = next(m for m in _all_matches(r) if m.match_id == 106)
        assert m.home_score is None and m.away_score is None and m.decided_by is None

    def test_a_shootout(self):
        r = t.get_tournament_matches(deps(), 9, "U15", group="Group 1", viewer=REAL)
        m = next(m for m in _all_matches(r) if m.match_id == 105)
        assert (m.home_score, m.away_score, m.home_penalties, m.away_penalties) == (2, 2, 3, 4)
        assert (m.decided_by, m.winner) == ("shootout", "away")

    def test_scorers_not_recorded_are_null_never_empty(self):
        r = t.get_tournament_matches(deps(), 9, "U15", viewer=REAL)
        for m in _all_matches(r):
            assert m.goals is None and m.goals_unattributed is None
        assert "not recorded" in r.meta.coverage

    def test_live_scored_goals_with_minors_names_shortened(self):
        d = deps(events=FakeEvents(LIVE_SCORED))
        r = t.get_tournament_matches(d, 9, "U15", group="Group 1", viewer=REAL)
        m = next(m for m in _all_matches(r) if m.match_id == 105)
        assert [(g.minute, g.side, g.scorer) for g in m.goals] == [
            (6, "away", "#10 Tomoya M."),
            (24, "home", None),  # Achilles' goal typed as "X": no scorer, not a player called X
            (42, "away", "#7 Ethan G."),
            (59, "home", None),
        ]
        assert m.goals[2].assist == "#10 Tomoya M."
        assert m.goals[0].team == "IFA"
        assert m.goals_unattributed == 2
        assert "Matsuda" not in r.model_dump_json()

    def test_goals_the_score_has_but_nobody_entered_are_unattributed(self):
        d = deps(events=FakeEvents(LIVE_SCORED))
        r = t.get_tournament_matches(d, 9, "U15", competition="showcase_consolation", viewer=REAL)
        [m] = _all_matches(r)
        assert [g.scorer for g in m.goals] == ["Eddie L."]
        assert m.goals_unattributed == 5  # 4-2: six goals, one named

    def test_goals_are_read_once_for_the_page(self):
        events = FakeEvents(LIVE_SCORED)
        t.get_tournament_matches(deps(events=events), 9, "U15", limit=3, viewer=REAL)
        assert len(events.asked) == 1 and len(events.asked[0]) == 3

    def test_a_failed_goal_read_keeps_the_results(self):
        r = t.get_tournament_matches(deps(events=FakeEvents(fail=True)), 9, "U15", viewer=REAL)
        assert r.error.kind == "unavailable" and r.total == 12
        assert _all_matches(r)[0].home_score is not None

    def test_filters(self):
        def ids(**kw):
            return [m.match_id for m in _all_matches(t.get_tournament_matches(deps(), 9, "U15", viewer=REAL, **kw))]

        assert ids(team_id=IFA) == [101, 103, 105, 130]
        assert ids(competition="ad_cup", round="final") == [121]
        assert ids(group="Showcase · Group 2") == [110]
        assert ids(on_date="2026-12-11") == [141, 103, 104, 121]
        assert ids(team_id=IFA_AD, competition="AD Cup") == [120, 121]

    def test_a_bad_date_is_invalid_args(self):
        r = t.get_tournament_matches(deps(), 9, "U15", on_date="Friday", viewer=REAL)
        assert r.error.kind == "invalid_args" and r.competitions is None

    def test_paging_keeps_the_nesting(self):
        first = t.get_tournament_matches(deps(), 9, "U15", limit=4, viewer=REAL)
        assert first.next_offset == 4 and first.meta.truncated
        second = t.get_tournament_matches(deps(), 9, "U15", limit=4, offset=4, viewer=REAL)
        assert [c.key for c in second.competitions] == ["showcase"]
        assert [m.match_id for m in _all_matches(second)] == [103, 104, 105, 106]
        last = t.get_tournament_matches(deps(), 9, "U15", limit=50, offset=8, viewer=REAL)
        assert last.next_offset is None and not last.meta.truncated

    def test_nothing_matching_is_empty_not_an_error(self):
        r = t.get_tournament_matches(deps(), 9, "U15", team_id=12345, viewer=REAL)
        assert r.error is None and r.total == 0 and r.competitions == []


# ── get_tournament_standings ───────────────────────────────────────────────


class TestStandings:
    def test_a_group_table_with_the_shootout_rule(self):
        r = t.get_tournament_standings(deps(), 9, "U15", "showcase", group="Group 1", viewer=REAL)
        assert r.applicable is True and r.error is None
        [table] = r.tables
        assert (table.label, table.league, table.played, table.scheduled) == ("Group 1", "Homegrown", 5, 6)
        got = [(x.team.id, x.played, x.won, x.drawn, x.lost, x.shootout_wins, x.points) for x in table.rows]
        # IFA and Achilles level on 5 from 3: head to head (IFA won the shootout) puts IFA first.
        assert got == [
            (IFA, 3, 1, 1, 1, 1, 5),
            (ACHILLES, 3, 1, 2, 0, 0, 5),
            (ALBION, 2, 1, 0, 1, 0, 3),
            (RIVER, 2, 0, 1, 1, 0, 1),
        ]
        assert [x.position for x in table.rows] == [1, 2, 3, 4]
        assert "2 to the shootout winner" in r.points_rule

    def test_a_team_finds_its_group(self):
        r = t.get_tournament_standings(deps(), 9, "U15", "showcase", team_id=IFA_AD, viewer=REAL)
        assert [x.label for x in r.tables] == ["Group 2"] and r.tables[0].league == "Academy"

    def test_every_group_of_the_competition(self):
        r = t.get_tournament_standings(deps(), 9, "U15", "Showcase", viewer=REAL)
        assert [x.label for x in r.tables] == ["Group 1", "Group 2"] and r.table_count == 2

    def test_a_knockout_has_no_table_and_says_so(self):
        r = t.get_tournament_standings(deps(), 9, "U15", "ad_cup", viewer=REAL)
        assert r.applicable is False and r.tables is None
        assert "knockout" in r.reason and "get_tournament_matches" in r.reason

    def test_fixtures_have_no_table(self):
        r = t.get_tournament_standings(deps(), 9, "U15", "showcase_consolation", viewer=REAL)
        assert r.applicable is False and "fixtures" in r.reason

    def test_groups_and_knockout_tables_only_the_group_stage(self):
        r = t.get_tournament_standings(deps(), 9, "U15", "ga_cup_qualifier", viewer=REAL)
        assert [x.label for x in r.tables] == ["Group A"]
        assert r.tables[0].played == 1

    def test_a_team_that_has_not_played_has_a_zero_row_last(self):
        rows = [r for r in FakeTournaments().rows if r["id"] in (101, 106)]
        r = t.get_tournament_standings(deps(FakeTournaments(rows)), 9, "U15", "showcase", viewer=REAL)
        assert [(x.team.id, x.played) for x in r.tables[0].rows] == [(IFA, 1), (RIVER, 1), (ALBION, 0)]

    def test_too_many_tables_are_capped_and_counted(self, monkeypatch):
        monkeypatch.setattr(t, "MAX_TABLES", 1)
        r = t.get_tournament_standings(deps(), 9, "U15", "showcase", viewer=REAL)
        assert len(r.tables) == 1 and r.table_count == 2 and r.meta.truncated
        assert "team_id" in r.meta.coverage

    def test_unknown_competition_is_invalid_args(self):
        r = t.get_tournament_standings(deps(), 9, "U15", "Homegrown league", viewer=REAL)
        assert r.error.kind == "invalid_args"


class TestHelpers:
    def test_natural_order(self):
        labels = ["Group 10", "Group 2", None, "Group 1"]
        assert sorted(labels, key=t.natural_key) == ["Group 1", "Group 2", "Group 10", None]

    @pytest.mark.parametrize(
        ("name", "entered"), [("X", None), ("?", None), ("opp", None), ("Eddie Lopez", "Eddie Lopez")]
    )
    def test_placeholder_scorers(self, name, entered):
        assert t._entered_name(name) == entered

    def test_mixed_and_unknown_leagues(self):
        assert t.match_league({"home_team_league": "Homegrown", "away_team_league": "Academy"}) == "mixed"
        assert t.match_league({"home_team_league": "Homegrown", "away_team_league": None}) == "unknown"
        assert t.group_league([{"home_team_league": None, "away_team_league": None}]) is None
