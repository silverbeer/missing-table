"""Unit tests for dao/tournament_filters.py (SB-1749, SB-1753, SB-1865).

Pure functions: reading the paging/filter query values and shaping facet rows.
Two rules are pinned throughout — a filter that cannot match is not "no
filter", and unknown is None rather than zero or an empty list.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from dao.tournament_dao import VALID_ROUNDS
from dao.tournament_filters import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MAX_OFFSET,
    MatchFilters,
    build_age_group_options,
    build_conference_options,
    build_day_options,
    build_filters_payload,
    build_group_options,
    build_schedule_facets,
    build_unplaced,
    clamp_limit,
    clamp_offset,
    conference_divisions,
    conference_match_filter,
    empty_page,
    match_sides,
    parse_age_group_id,
    parse_on_date,
    resolve_match_filters,
    unavailable_filters_payload,
    venue_today,
)

pytestmark = [pytest.mark.unit, pytest.mark.backend]


def _age(age_group_id, name, matches, on_date=0):
    return {
        "facet": "age_group",
        "age_group_id": age_group_id,
        "age_group_name": name,
        "tournament_group": None,
        "matches": matches,
        "matches_on_date": on_date,
    }


def _group(key, matches):
    return {
        "facet": "group",
        "age_group_id": None,
        "age_group_name": None,
        "tournament_group": key,
        "matches": matches,
        "matches_on_date": None,
    }


class TestClamp:
    @pytest.mark.parametrize(
        ("given", "expected"),
        [
            (None, DEFAULT_LIMIT),
            (1, 1),
            (200, 200),
            (MAX_LIMIT, MAX_LIMIT),
            (MAX_LIMIT + 1, MAX_LIMIT),
            (0, 1),
            (-5, 1),
        ],
    )
    def test_limit(self, given, expected):
        assert clamp_limit(given) == expected

    @pytest.mark.parametrize(
        ("given", "expected"),
        [(None, 0), (0, 0), (400, 400), (-1, 0), (MAX_OFFSET + 1, MAX_OFFSET), (10**30, MAX_OFFSET)],
    )
    def test_offset(self, given, expected):
        assert clamp_offset(given) == expected

    def test_default_limit_is_within_the_cap(self):
        assert 1 <= DEFAULT_LIMIT <= MAX_LIMIT


class TestParseAgeGroupId:
    @pytest.mark.parametrize("value", [None, "", "   "])
    def test_absent_is_no_filter(self, value):
        assert parse_age_group_id(value) == (None, True)

    @pytest.mark.parametrize(("value", "expected"), [("7", 7), (" 7 ", 7), (7, 7)])
    def test_an_id(self, value, expected):
        assert parse_age_group_id(value) == (expected, True)

    @pytest.mark.parametrize("value", ["abc", "7.5", "-1", "0", "1e3", "\u0667", str(2**31), "7;drop"])
    def test_not_an_id_is_invalid_not_absent(self, value):
        assert parse_age_group_id(value) == (None, False)


class TestResolveMatchFilters:
    def test_nothing_given_filters_nothing(self):
        assert resolve_match_filters(None, None, None, VALID_ROUNDS) == MatchFilters()

    def test_all_three(self):
        out = resolve_match_filters("3", "HD · A", "group_stage", VALID_ROUNDS)
        assert out == MatchFilters(age_group_id=3, group="HD · A", round="group_stage", satisfiable=True)

    def test_blank_values_are_not_given(self):
        assert resolve_match_filters("", " ", "", VALID_ROUNDS) == MatchFilters()

    def test_group_is_passed_through_untouched(self):
        # Compared with the stored value exactly; trimming here would make a
        # stored " A" unreachable.
        assert resolve_match_filters(None, " Bracket A", None, VALID_ROUNDS).group == " Bracket A"

    def test_a_bad_age_group_cannot_match(self):
        out = resolve_match_filters("abc", None, None, VALID_ROUNDS)
        assert out.satisfiable is False
        assert out.age_group_id is None

    def test_an_unknown_round_cannot_match(self):
        out = resolve_match_filters("3", None, "quarter-final", VALID_ROUNDS)
        assert out.satisfiable is False

    @pytest.mark.parametrize("round_key", ["showcase", "consolation", "placement_final"])
    def test_the_fest_rounds_are_filterable(self, round_key):
        out = resolve_match_filters(None, None, round_key, VALID_ROUNDS)
        assert out.satisfiable is True
        assert out.round == round_key


class TestParseOnDate:
    def test_a_day(self):
        assert parse_on_date("2026-12-04") == "2026-12-04"

    @pytest.mark.parametrize("value", [None, "", "Dec 4", "2026-13-01", "2026-02-30", "20261204", "2026-12-04T10:00"])
    def test_anything_else_is_none(self, value):
        assert parse_on_date(value) is None


class TestAgeGroupOptions:
    def test_shape_and_natural_order(self):
        rows = [_age(5, "U13", 400), _age(9, "U9", 12), _age(6, "U14", 410)]
        out = build_age_group_options(rows)
        assert [o["name"] for o in out] == ["U9", "U13", "U14"]
        assert out[1] == {"id": 5, "name": "U13", "matches": 400, "matches_on_date": None}

    def test_on_date_count_only_when_a_day_was_asked_for(self):
        rows = [_age(5, "U13", 400, on_date=0), _age(6, "U14", 410, on_date=32)]
        with_day = build_age_group_options(rows, on_date="2026-12-04")
        assert [o["matches_on_date"] for o in with_day] == [0, 32]
        # No day asked: nobody counted, so None — not the function's 0.
        assert [o["matches_on_date"] for o in build_age_group_options(rows)] == [None, None]

    def test_group_rows_and_rows_without_an_age_group_are_ignored(self):
        rows = [_group("HD · A", 6), _age(None, None, 3), _age(5, "U13", 1)]
        assert [o["id"] for o in build_age_group_options(rows)] == [5]


class TestGroupOptions:
    def test_namespaced_groups_split_and_stay_apart(self):
        out = build_group_options([_group("HD · A", 6), _group("AD · A", 5)])
        assert out == [
            {
                "key": "AD · A",
                "division": "AD",
                "label": "A",
                "stage": "group_stage",
                "round": "group_stage",
                "matches": 5,
            },
            {
                "key": "HD · A",
                "division": "HD",
                "label": "A",
                "stage": "group_stage",
                "round": "group_stage",
                "matches": 6,
            },
        ]

    def test_ordered_by_division_then_label_naturally(self):
        keys = ["HD · B", "AD · 10", "HD · A", "AD · 2", "Bracket A"]
        out = build_group_options([_group(k, 1) for k in keys])
        assert [o["key"] for o in out] == ["AD · 2", "AD · 10", "HD · A", "HD · B", "Bracket A"]

    def test_a_legacy_group_has_no_division(self):
        assert build_group_options([_group("Bracket A", 3)]) == [
            {
                "key": "Bracket A",
                "division": None,
                "label": "Bracket A",
                "stage": "group_stage",
                "round": "group_stage",
                "matches": 3,
            }
        ]

    def test_an_un_namespaced_group_stage_group_is_a_pool(self):
        # SB-1875 review: whatever its shape, it is a group of the group stage.
        (opt,) = build_group_options([_group("MLS Next", 19)])
        assert (opt["key"], opt["stage"], opt["label"]) == ("MLS Next", "group_stage", "MLS Next")

    def test_a_competition_group_is_in_its_competition_stage(self):
        # SB-1873: the Showcase groups are offered under the showcase stage,
        # in natural order, and labelled without the competition.
        keys = ["Showcase · Group 10", "Showcase · Group 2", "GA Cup Qualifier · Group A"]
        out = build_group_options([_group(k, 4) for k in keys])
        assert [(o["key"], o["stage"], o["label"]) for o in out] == [
            ("GA Cup Qualifier · Group A", "ga_cup_qualifier", "Group A"),
            ("Showcase · Group 2", "showcase", "Group 2"),
            ("Showcase · Group 10", "showcase", "Group 10"),
        ]

    def test_key_is_the_stored_value_exactly(self):
        # The matches endpoint filters on key with eq, so it must not be tidied.
        assert build_group_options([_group("HD ·  A", 2)])[0]["key"] == "HD ·  A"

    def test_blank_groups_and_age_rows_are_ignored(self):
        assert build_group_options([_group("", 4), _group("  ", 4), _group(None, 4), _age(5, "U13", 9)]) == []


class TestPayloads:
    def test_showcase_only_age_group_has_an_empty_group_list(self):
        # U15-U19: showcase and knockout only. The function returns no 'group'
        # rows, and that is a measured "none" — [], not None.
        out = build_filters_payload([_age(7, "U15", 380)])
        assert out == {
            "facets_available": True,
            "age_groups": [{"id": 7, "name": "U15", "matches": 380, "matches_on_date": None}],
            "groups": [],
        }

    def test_tournament_with_no_matches_is_empty_lists(self):
        assert build_filters_payload([]) == {"facets_available": True, "age_groups": [], "groups": []}

    def test_unavailable_is_none_not_zero_or_empty(self):
        out = unavailable_filters_payload([{"id": 6, "name": "U14"}, {"id": 5, "name": "U13"}])
        assert out["facets_available"] is False
        assert out["groups"] is None
        assert out["age_groups"] == [
            {"id": 5, "name": "U13", "matches": None, "matches_on_date": None},
            {"id": 6, "name": "U14", "matches": None, "matches_on_date": None},
        ]

    @pytest.mark.parametrize("age_groups", [None, [], [None]])
    def test_unavailable_with_no_age_groups(self, age_groups):
        assert unavailable_filters_payload(age_groups) == {
            "facets_available": False,
            "age_groups": [],
            "groups": None,
        }

    def test_empty_page(self):
        assert empty_page(200, 400) == {"matches": [], "total": 0, "limit": 200, "offset": 400}


# ── Day and conference facets (SB-1753, SB-1865) ─────────────────────────────


def _match(home, away, day="2026-12-04", age=5, home_age=None, away_age=None):
    """A scraped fixture's facet row: teams and a date, nothing a manager entered."""
    return {
        "match_date": day,
        "age_group_id": age,
        "home_team_id": home,
        "away_team_id": away,
        "home_age_group_id": home_age,
        "away_age_group_id": away_age,
    }


def _division(division_id, name, league, is_test=False):
    return {"id": division_id, "name": name, "league": {"name": league, "is_test": is_test}}


def _placed(team, division, age=5):
    return {"team_id": team, "age_group_id": age, "division_id": division}


NORTHEAST = {"id": 1, "name": "Northeast", "league": "Homegrown"}
AD_NORTHEAST = {"id": 420, "name": "Northeast", "league": "Academy"}
CONFERENCES = [NORTHEAST, AD_NORTHEAST]


class TestResolveDayAndConference:
    def test_a_day_and_a_conference(self):
        out = resolve_match_filters("5", None, None, VALID_ROUNDS, on_date="2026-12-04", conference_id="420")
        assert out == MatchFilters(age_group_id=5, on_date="2026-12-04", conference_id=420)

    def test_blank_is_not_given(self):
        assert resolve_match_filters(None, None, None, VALID_ROUNDS, on_date=" ", conference_id="") == MatchFilters()

    @pytest.mark.parametrize("on_date", ["Dec 4", "2026-02-30", "20261204"])
    def test_a_date_that_is_not_a_day_cannot_match(self, on_date):
        assert resolve_match_filters(None, None, None, VALID_ROUNDS, on_date=on_date).satisfiable is False

    @pytest.mark.parametrize("conference_id", ["abc", "-1", "0", "1.5"])
    def test_a_conference_that_is_not_an_id_cannot_match(self, conference_id):
        out = resolve_match_filters(None, None, None, VALID_ROUNDS, conference_id=conference_id)
        assert out.satisfiable is False
        assert out.conference_id is None


class TestVenueToday:
    def test_the_venue_date_not_utcs(self):
        # 04:30 UTC on Dec 3 is still the evening of Dec 2 in Mesa, AZ (UTC-7, no DST).
        assert venue_today(datetime(2026, 12, 3, 4, 30, tzinfo=UTC)) == "2026-12-02"
        assert venue_today(datetime(2026, 12, 3, 7, 30, tzinfo=UTC)) == "2026-12-03"


class TestDays:
    def test_one_per_day_with_matches_ascending(self):
        rows = [_match(1, 2, "2026-12-05"), _match(3, 4, "2026-12-02"), _match(1, 3, "2026-12-05")]
        assert build_day_options(rows) == [
            {"date": "2026-12-02", "count": 1},
            {"date": "2026-12-05", "count": 2},
        ]

    def test_an_undated_match_is_on_no_day(self):
        assert build_day_options([_match(1, 2, None)]) == []

    def test_days_ignore_on_date(self):
        rows = [_match(1, 2, "2026-12-02"), _match(3, 4, "2026-12-03")]
        picked = build_schedule_facets(rows, CONFERENCES, [], on_date="2026-12-03", today="2026-12-03")
        unpicked = build_schedule_facets(rows, CONFERENCES, [], today="2026-12-03")
        assert picked["days"] == unpicked["days"] == build_day_options(rows)


class TestMatchSides:
    def test_both_sides_at_the_matchs_age_group(self):
        assert match_sides([_match(1, 2)]) == {(1, 5), (2, 5)}

    def test_a_side_playing_up_is_at_its_own_age_group(self):
        assert match_sides([_match(1, 2, home_age=6)]) == {(1, 6), (2, 5)}

    def test_on_date_keeps_that_days_matches(self):
        rows = [_match(1, 2, "2026-12-02"), _match(3, 4, "2026-12-03")]
        assert match_sides(rows, on_date="2026-12-03") == {(3, 5), (4, 5)}


class TestConferenceDivisions:
    def test_homegrown_then_academy_flex_and_others_excluded(self):
        rows = [
            _division(420, "Northeast", "Academy"),
            _division(304, "New England", "Flex"),
            _division(294, "Northeast (Pro Player Pathway)", "Homegrown"),
            _division(1, "Northeast", "Homegrown"),
            _division(36, "Bracket A", "Kick Futsal"),
            _division(410, "Carolinas", "Academy"),
        ]
        out = conference_divisions(rows)
        assert [(c["league"], c["name"]) for c in out] == [
            ("Homegrown", "Northeast"),
            ("Homegrown", "Northeast (Pro Player Pathway)"),
            ("Academy", "Carolinas"),
            ("Academy", "Northeast"),
        ]
        assert out[0] == {"id": 1, "name": "Northeast", "league": "Homegrown"}

    def test_a_test_leagues_divisions_are_not_conferences(self):
        assert conference_divisions([_division(9, "Northeast", "Homegrown", is_test=True)]) == []


class TestConferenceOptions:
    def test_team_count_is_the_teams_placed_there(self):
        sides = match_sides([_match(1, 2), _match(3, 4)])
        placements = [_placed(1, 1), _placed(3, 1), _placed(2, 420), _placed(9, 1)]  # 9 is not playing
        out = build_conference_options(CONFERENCES, sides, placements)
        assert [(c["id"], c["team_count"]) for c in out] == [(1, 2), (420, 1)]

    def test_a_placement_at_another_age_group_does_not_count(self):
        sides = match_sides([_match(1, 2)])
        out = build_conference_options(CONFERENCES, sides, [_placed(1, 1, age=6)])
        assert out[0]["team_count"] == 0

    def test_a_conference_with_no_teams_here_is_listed_with_zero(self):
        out = build_conference_options(CONFERENCES, match_sides([_match(1, 2)]), [_placed(1, 1)])
        assert out[1] == {**AD_NORTHEAST, "team_count": 0}

    def test_counts_unknown_when_placements_were_not_looked_up(self):
        out = build_conference_options(CONFERENCES, match_sides([_match(1, 2)]), None)
        assert [c["team_count"] for c in out] == [None, None]

    def test_no_conference_list_is_none(self):
        assert build_conference_options(None, set(), []) is None


class TestUnplaced:
    def test_a_team_with_no_conference_is_counted(self):
        sides = match_sides([_match(1, 2), _match(3, 4)])
        # 3 is only in a division that is not a conference (Flex); 4 has no mapping.
        placements = [_placed(1, 1), _placed(2, 420), _placed(3, 304)]
        assert build_unplaced(CONFERENCES, sides, placements) == {"count": 2, "total": 4}

    def test_everyone_placed_is_zero_of_total(self):
        sides = match_sides([_match(1, 2)])
        assert build_unplaced(CONFERENCES, sides, [_placed(1, 1), _placed(2, 1)]) == {"count": 0, "total": 2}

    @pytest.mark.parametrize(
        ("conferences", "sides", "placements"),
        [(None, {(1, 5)}, []), (CONFERENCES, None, []), (CONFERENCES, {(1, 5)}, None)],
    )
    def test_a_failed_lookup_is_none_never_zero(self, conferences, sides, placements):
        assert build_unplaced(conferences, sides, placements) is None


class TestScheduleFacets:
    def test_counts_follow_on_date(self):
        rows = [_match(1, 2, "2026-12-02"), _match(3, 4, "2026-12-03")]
        out = build_schedule_facets(rows, CONFERENCES, [_placed(1, 1)], on_date="2026-12-03", today="2026-12-03")
        assert out["unplaced"] == {"count": 2, "total": 2}
        assert out["conferences"][0]["team_count"] == 0
        assert out["today"] == "2026-12-03"

    def test_failed_match_lookup_leaves_every_count_unknown(self):
        out = build_schedule_facets(None, CONFERENCES, None, today="2026-12-03")
        assert out["days"] is None
        assert out["unplaced"] is None
        assert [c["team_count"] for c in out["conferences"]] == [None, None]

    def test_today_defaults_to_the_venue_date(self):
        assert build_schedule_facets([], [], [])["today"] == venue_today()


class TestConferenceMatchFilter:
    def test_no_teams_is_none_so_the_caller_returns_nothing(self):
        assert conference_match_filter([]) is None

    def test_either_side_at_its_age_group(self):
        out = conference_match_filter([{"team_id": 2, "age_group_id": 5}, {"team_id": 1, "age_group_id": 5}])
        assert out == (
            "and(home_team_id.in.(1,2),or(home_age_group_id.eq.5,and(home_age_group_id.is.null,age_group_id.eq.5))),"
            "and(away_team_id.in.(1,2),or(away_age_group_id.eq.5,and(away_age_group_id.is.null,age_group_id.eq.5)))"
        )

    def test_one_clause_pair_per_age_group(self):
        out = conference_match_filter([{"team_id": 1, "age_group_id": 5}, {"team_id": 1, "age_group_id": 6}])
        assert out.count("home_team_id.in.(1)") == 2
        assert "age_group_id.eq.6" in out
