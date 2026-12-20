"""League, team and stage filters, and the team search, on a tournament (SB-1870).

Pure helpers in ``dao/tournament_filters.py``; the DAO with a recorded query
chain; the endpoints with the DAO mocked. No database.

The default fixture is scraped matches with no user data — no scores, no
rosters — and teams in every placement state: Homegrown, Academy, and in no
conference at all. A team in no conference is the normal case, not an error.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from dao.tournament_filters import (
    CONFERENCE_LEAGUES,
    ROUND_SEQUENCE,
    STAGE_KEY_MAX_LENGTH,
    STAGE_KEY_PATTERN,
    STAGE_NONE,
    TEAM_SEARCH_MAX_LIMIT,
    build_league_options,
    build_schedule_facets,
    build_stage_options,
    build_team_index,
    clamp_team_search_limit,
    humanize_round,
    league_conference_ids,
    league_match_ids,
    league_team_ages,
    normalize_team_query,
    parse_league,
    parse_stage,
    resolve_match_filters,
    search_team_index,
    stage_label,
    team_league,
)

pytestmark = [pytest.mark.unit, pytest.mark.backend]

U15 = 3
HG_NORTHEAST = {"id": 11, "name": "Northeast", "league": "Homegrown"}
AD_NORTHEAST = {"id": 21, "name": "Northeast", "league": "Academy"}
CONFERENCES = [HG_NORTHEAST, AD_NORTHEAST]

# Team 1 Homegrown, team 2 Academy, teams 3 and 4 in no conference.
PLACEMENTS = [
    {"team_id": 1, "age_group_id": U15, "division_id": HG_NORTHEAST["id"]},
    {"team_id": 2, "age_group_id": U15, "division_id": AD_NORTHEAST["id"]},
]


def _row(match_id, home, away, *, day="2026-12-10", round_key="showcase", group="Fest - Showcase", kickoff=None):
    return {
        "id": match_id,
        "match_date": day,
        "scheduled_kickoff": kickoff,
        "age_group_id": U15,
        "home_team_id": home,
        "away_team_id": away,
        "home_age_group_id": None,
        "away_age_group_id": None,
        "tournament_round": round_key,
        "tournament_group": group,
    }


ROWS = [
    _row(1, 1, 3),  # Homegrown v unplaced
    _row(2, 4, 2),  # unplaced v Academy: the away side counts
    _row(3, 3, 4),  # neither team in a league
    _row(4, 1, 2, day="2026-12-11"),  # Homegrown v Academy: in both
    _row(5, 3, 1, day="2026-12-11", round_key=None, group=None),  # no stage yet
]


# ---------------------------------------------------------------------------
# Pure: reading the query values
# ---------------------------------------------------------------------------


class TestParseLeague:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [("Homegrown", "Homegrown"), ("academy", "Academy"), (" ACADEMY ", "Academy"), ("HOMEGROWN", "Homegrown")],
    )
    def test_either_league_without_case(self, value, expected):
        assert parse_league(value) == (expected, True)

    @pytest.mark.parametrize("value", [None, "", "  "])
    def test_absent_is_no_filter(self, value):
        assert parse_league(value) == (None, True)

    @pytest.mark.parametrize("value", ["Flex", "Pro Player Pathway", "home", "1"])
    def test_anything_else_cannot_match(self, value):
        assert parse_league(value) == (None, False)


class TestParseStage:
    @pytest.mark.parametrize("value", ["showcase", "group_stage", "round_of_16", "ga_cup_qualifier"])
    def test_any_round_key_shape(self, value):
        # Shape, not membership: a stage the feed grows can still be picked.
        assert parse_stage(value) == (value, True)

    def test_none_is_the_no_round_stage(self):
        assert parse_stage("none") == (STAGE_NONE, True)

    @pytest.mark.parametrize("value", [None, "", " "])
    def test_absent_is_no_filter(self, value):
        assert parse_stage(value) == (None, True)

    @pytest.mark.parametrize(
        "value", ["Showcase", "group-stage", "1st", "a__b", "_x", "x" * (STAGE_KEY_MAX_LENGTH + 1)]
    )
    def test_not_a_round_key_cannot_match(self, value):
        assert parse_stage(value) == (None, False)

    def test_mirrors_the_ingest_round_key_rule(self):
        from celery_tasks.tournament_filing import ROUND_KEY_MAX_LENGTH, ROUND_KEY_PATTERN

        assert STAGE_KEY_PATTERN.pattern == ROUND_KEY_PATTERN.pattern
        assert STAGE_KEY_MAX_LENGTH == ROUND_KEY_MAX_LENGTH


class TestResolveMatchFilters:
    def _resolve(self, **kwargs):
        return resolve_match_filters(None, None, None, frozenset(), **kwargs)

    def test_new_filters_absent(self):
        f = self._resolve()
        assert (f.league, f.team_id, f.stage, f.satisfiable) == (None, None, None, True)

    def test_new_filters_read(self):
        f = self._resolve(league="academy", team_id="42", stage="none")
        assert (f.league, f.team_id, f.stage, f.satisfiable) == ("Academy", 42, STAGE_NONE, True)

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"league": "Flex"},
            {"team_id": "ifa"},
            {"team_id": "0"},
            {"team_id": "2147483648"},
            {"stage": "Not A Key"},
        ],
    )
    def test_a_value_that_cannot_match_is_unsatisfiable(self, kwargs):
        assert self._resolve(**kwargs).satisfiable is False


# ---------------------------------------------------------------------------
# Pure: league membership and facets
# ---------------------------------------------------------------------------


class TestLeagueMembership:
    SIDES = {(1, U15), (2, U15), (3, U15), (4, U15)}

    def test_conference_ids_of_a_league(self):
        assert league_conference_ids(CONFERENCES, "Homegrown") == {11}
        assert league_conference_ids(CONFERENCES, "Academy") == {21}

    def test_team_ages_are_only_the_placed_sides(self):
        assert league_team_ages(CONFERENCES, self.SIDES, PLACEMENTS, "Homegrown") == [
            {"team_id": 1, "age_group_id": U15}
        ]

    def test_placement_is_per_age_group(self):
        # Team 1 is Homegrown at U15; playing up at U16 it is not placed there.
        assert league_team_ages(CONFERENCES, {(1, 4)}, PLACEMENTS, "Homegrown") == []

    def test_match_ids_keep_either_team_in_page_order(self):
        rows = [
            _row(9, 3, 1, kickoff="2026-12-10T18:00:00+00:00"),
            _row(8, 1, 3, kickoff="2026-12-10T15:00:00+00:00"),
            _row(7, 3, 4, kickoff="2026-12-10T14:00:00+00:00"),  # neither: dropped
            _row(6, 1, 4, kickoff=None),  # no kickoff sorts last, as Postgres does
            _row(5, 4, 1, day="2026-12-09"),
        ]
        assert league_match_ids(rows, {(1, U15)}) == [5, 8, 9, 6]

    def test_no_placed_sides_is_no_matches(self):
        assert league_match_ids(ROWS, set()) == []


class TestLeagueOptions:
    def test_either_team_counts_and_a_cross_league_match_counts_in_both(self):
        out = build_league_options(ROWS, CONFERENCES, PLACEMENTS)
        assert out == [
            {"league": "Homegrown", "match_count": 3, "team_count": 1},
            {"league": "Academy", "match_count": 2, "team_count": 1},
        ]

    def test_scoped_to_the_day(self):
        out = build_league_options(ROWS, CONFERENCES, PLACEMENTS, on_date="2026-12-10")
        assert out == [
            {"league": "Homegrown", "match_count": 1, "team_count": 1},
            {"league": "Academy", "match_count": 1, "team_count": 1},
        ]

    def test_no_placed_side_lists_no_league(self):
        # No conference teams here: no toggle, rather than two zero chips.
        assert build_league_options(ROWS, CONFERENCES, []) == []

    def test_a_league_no_side_is_placed_in_is_left_out(self):
        homegrown_only = [p for p in PLACEMENTS if p["division_id"] == HG_NORTHEAST["id"]]
        assert build_league_options(ROWS, CONFERENCES, homegrown_only) == [
            {"league": "Homegrown", "match_count": 3, "team_count": 1}
        ]

    @pytest.mark.parametrize("missing", ["rows", "conferences", "placements"])
    def test_a_failed_lookup_is_unknown_not_zero(self, missing):
        args = {"rows": ROWS, "conferences": CONFERENCES, "placements": PLACEMENTS, missing: None}
        out = build_league_options(args["rows"], args["conferences"], args["placements"])
        assert out == [{"league": name, "match_count": None, "team_count": None} for name in CONFERENCE_LEAGUES]


class TestStages:
    @pytest.mark.parametrize(
        ("key", "label"),
        [
            ("showcase", "Showcase"),
            ("group_stage", "Group Stage"),
            ("round_of_16", "Round of 16"),
            ("placement_final", "Placement Final"),
        ],
    )
    def test_humanize(self, key, label):
        assert humanize_round(key) == label

    def test_a_stage_is_named_by_its_competition(self):
        assert stage_label("ga_cup_qualifier", {"GA Cup Qualifier"}) == "GA Cup Qualifier"

    def test_competitions_differing_in_case_show_one_name(self):
        assert stage_label("showcase", {"showcase", "Showcase"}) == "Showcase"

    def test_no_competition_is_the_key_humanized(self):
        assert stage_label("group_stage", set()) == "Group Stage"
        assert stage_label("showcase", set()) == "Showcase"

    def test_stages_are_in_tournament_order_not_by_label(self):
        rows = [
            _row(1, 1, 2, round_key="final", group=None),
            _row(2, 1, 2, round_key="showcase"),
            _row(3, 1, 2, round_key="group_stage", group="HD · A"),
            _row(4, 1, 2, round_key="semifinal", group=None),
            _row(5, 1, 2, round_key="zz_new_round", group=None),  # outside the sequence: last
        ]
        stages, _ = build_stage_options(rows)
        assert [s["key"] for s in stages] == ["group_stage", "semifinal", "final", "showcase", "zz_new_round"]

    def test_round_sequence_is_every_valid_round(self):
        from dao.tournament_dao import VALID_ROUNDS

        assert len(ROUND_SEQUENCE) == len(set(ROUND_SEQUENCE))
        assert set(ROUND_SEQUENCE) == VALID_ROUNDS

    def test_stages_and_unstaged_count(self):
        stages, unstaged = build_stage_options(ROWS)
        assert stages == [{"key": "showcase", "label": "Showcase", "count": 4}]
        assert unstaged == 1

    def test_scoped_to_the_day(self):
        stages, unstaged = build_stage_options(ROWS, on_date="2026-12-10")
        assert stages == [{"key": "showcase", "label": "Showcase", "count": 3}]
        assert unstaged == 0

    def test_no_round_is_never_listed_as_a_stage(self):
        stages, unstaged = build_stage_options([_row(1, 1, 2, round_key=None)])
        assert stages == []
        assert unstaged == 1

    def test_schedule_facets_carry_leagues_and_stages(self):
        out = build_schedule_facets(ROWS, CONFERENCES, PLACEMENTS, today="2026-12-10")
        assert out["stages"] == [{"key": "showcase", "label": "Showcase", "count": 4}]
        assert out["unstaged_count"] == 1
        assert out["leagues"][0] == {"league": "Homegrown", "match_count": 3, "team_count": 1}

    def test_schedule_facets_without_rows_are_unknown(self):
        out = build_schedule_facets(None, CONFERENCES, PLACEMENTS, today="2026-12-10")
        assert out["stages"] is None
        assert out["unstaged_count"] is None
        assert all(o["match_count"] is None for o in out["leagues"])


# ---------------------------------------------------------------------------
# Pure: team search
# ---------------------------------------------------------------------------


def _team(team_id, name, club=None):
    return {"id": team_id, "name": name, "club": club}


IFA_CLUB = {"id": 100, "name": "Intercontinental Football Academy", "logo_url": "https://cdn.example/ifa.png"}
TEAM_ROWS = [
    {
        "id": 1,
        "age_group_id": U15,
        "home_age_group_id": None,
        "away_age_group_id": None,
        "home_team": _team(1, "IFA", IFA_CLUB),
        "away_team": _team(3, "Oakwood"),
    },
    {
        # IFA plays up at U16 in this one.
        "id": 2,
        "age_group_id": U15,
        "home_age_group_id": 4,
        "away_age_group_id": None,
        "home_team": _team(1, "IFA", IFA_CLUB),
        "away_team": _team(4, "100%_Club FC", {"id": 101, "name": "Bolts", "logo_url": None}),
    },
]
AGE_NAMES = {U15: "U15", 4: "U16"}


class TestTeamIndex:
    def test_one_entry_per_team_with_its_club_and_ages(self):
        index = build_team_index(TEAM_ROWS, AGE_NAMES)
        assert [t["name"] for t in index] == ["100%_Club FC", "IFA", "Oakwood"]
        ifa = index[1]
        assert ifa == {
            "team_id": 1,
            "name": "IFA",
            "club_id": 100,
            "club_name": "Intercontinental Football Academy",
            "logo_url": "https://cdn.example/ifa.png",
            # The U16 side age is not offered: /matches filters on the match's age.
            "age_groups": [{"id": U15, "name": "U15"}],
        }

    def test_a_team_playing_up_reports_the_age_its_matches_are_listed_under(self):
        u14_side_in_u15_match = {
            "id": 7,
            "age_group_id": U15,
            "home_age_group_id": 2,
            "away_age_group_id": None,
            "home_team": _team(8, "Younger FC"),
            "away_team": _team(9, "Older FC"),
        }
        index = build_team_index([u14_side_in_u15_match], {2: "U14", U15: "U15"})
        younger = next(t for t in index if t["team_id"] == 8)
        assert younger["age_groups"] == [{"id": U15, "name": "U15"}]

    def test_a_team_with_no_club_is_listed_with_nulls(self):
        oakwood = build_team_index(TEAM_ROWS, AGE_NAMES)[2]
        assert (oakwood["club_id"], oakwood["club_name"], oakwood["logo_url"]) == (None, None, None)


class TestTeamSearch:
    INDEX = build_team_index(TEAM_ROWS, AGE_NAMES)

    @pytest.mark.parametrize("q", [None, "", "i", " i ", "  "])
    def test_shorter_than_two_characters_is_no_query(self, q):
        assert normalize_team_query(q) is None

    def test_query_is_trimmed(self):
        assert normalize_team_query("  ifa ") == "ifa"

    def test_matches_team_name_without_case(self):
        assert [t["team_id"] for t in search_team_index(self.INDEX, "ifa", 20)] == [1]

    def test_matches_club_name(self):
        assert [t["team_id"] for t in search_team_index(self.INDEX, "intercontinental", 20)] == [1]
        assert [t["team_id"] for t in search_team_index(self.INDEX, "bolts", 20)] == [4]

    @pytest.mark.parametrize("q", ["%_", "0%", "_c"])
    def test_wildcard_characters_match_themselves(self, q):
        # Only "100%_Club FC" holds these characters; as wildcards they would match every team.
        assert [t["team_id"] for t in search_team_index(self.INDEX, q, 20)] == [4]

    def test_a_percent_alone_is_not_everything(self):
        assert search_team_index(self.INDEX, "%%", 20) == []

    def test_limit(self):
        assert len(search_team_index(self.INDEX, "o", 1)) == 1

    @pytest.mark.parametrize(
        ("limit", "expected"), [(None, 20), (0, 1), (-5, 1), (10, 10), (10_000, TEAM_SEARCH_MAX_LIMIT)]
    )
    def test_clamp_limit(self, limit, expected):
        assert clamp_team_search_limit(limit) == expected


class TestTeamLeague:
    def test_one_league(self):
        assert team_league(CONFERENCES, PLACEMENTS, 1, {U15}) == "Homegrown"
        assert team_league(CONFERENCES, PLACEMENTS, 2, {U15}) == "Academy"

    def test_no_conference_is_none(self):
        assert team_league(CONFERENCES, PLACEMENTS, 3, {U15}) is None

    def test_placed_only_at_another_age_is_none(self):
        assert team_league(CONFERENCES, PLACEMENTS, 1, {4}) is None

    def test_both_leagues_is_none(self):
        both = [*PLACEMENTS, {"team_id": 1, "age_group_id": 4, "division_id": AD_NORTHEAST["id"]}]
        assert team_league(CONFERENCES, both, 1, {U15, 4}) is None


# ---------------------------------------------------------------------------
# DAO: the query chain
# ---------------------------------------------------------------------------


class _Query:
    """Records one PostgREST query chain."""

    def __init__(self, data):
        self.select_args = None
        self.filters = []
        self.or_args = []
        self.is_args = []
        self.in_args = []
        self._data = data

    def select(self, *args, **kwargs):
        self.select_args = args
        return self

    def eq(self, col, val):
        self.filters.append((col, val))
        return self

    def in_(self, col, values):
        self.in_args.append((col, list(values)))
        return self

    def or_(self, filters):
        self.or_args.append(filters)
        return self

    def is_(self, col, val):
        self.is_args.append((col, val))
        return self

    def order(self, *args, **kwargs):
        return self

    def range(self, *args):
        return self

    def execute(self):
        r = MagicMock()
        r.data = self._data
        r.count = len(self._data)
        return r


@pytest.fixture
def dao():
    from dao.tournament_dao import TournamentDAO

    d = TournamentDAO.__new__(TournamentDAO)
    d.connection_holder = MagicMock()
    d.client = MagicMock()
    with patch("dao.base_dao.cache_get", return_value=None), patch("dao.base_dao.cache_set"):
        yield d


def _wire(dao, *datas):
    queries = [_Query(d) for d in datas]
    dao.client.table.side_effect = queries
    return queries


@pytest.fixture
def placed(dao):
    with (
        patch.object(type(dao), "_tournament_side_rows", return_value=ROWS),
        patch.object(type(dao), "_conferences", return_value=CONFERENCES),
        patch.object(type(dao), "_conference_placements", return_value=PLACEMENTS),
        patch.object(
            type(dao), "_conference_team_ages", return_value=[{"team_id": 1, "age_group_id": U15}]
        ) as conf_teams,
    ):
        yield conf_teams


class TestDaoTeamAndStage:
    def test_team_id_is_either_side(self, dao):
        (q,) = _wire(dao, [{"id": 1, "home_team": {}, "away_team": {}}])
        dao.get_tournament_matches(9, team_id=42)
        assert q.or_args == ["home_team_id.eq.42,away_team_id.eq.42"]
        assert ("age_group_id", U15) not in q.filters

    def test_team_id_combines_with_age_group(self, dao):
        (q,) = _wire(dao, [{"id": 1, "home_team": {}, "away_team": {}}])
        dao.get_tournament_matches(9, team_id=42, age_group_id=U15)
        assert ("age_group_id", U15) in q.filters

    def test_a_stage_is_one_or_filter_built_from_the_stored_groups(self, dao):
        rows = [*ROWS, _row(6, 1, 2, round_key="group_stage", group="Showcase · Group 17")]
        (q,) = _wire(dao, [{"id": 1, "home_team": {}, "away_team": {}}])
        with patch.object(type(dao), "_tournament_side_rows", return_value=rows) as sides:
            dao.get_tournament_matches(9, age_group_id=U15, stage="showcase")
        sides.assert_called_once_with(9, U15, False)
        assert not any(col == "tournament_round" for col, _ in q.filters)
        assert q.is_args == []
        assert q.or_args == [
            'tournament_round.eq.showcase,and(tournament_round.eq.group_stage,tournament_group.like."Showcase · %")'
        ]

    def test_a_stage_or_is_its_own_param_beside_the_team_or(self, dao):
        rows = [_row(6, 1, 2, round_key="group_stage", group="Showcase · Group 1")]
        (q,) = _wire(dao, [{"id": 1, "home_team": {}, "away_team": {}}])
        with patch.object(type(dao), "_tournament_side_rows", return_value=rows):
            dao.get_tournament_matches(9, team_id=42, stage="group_stage")
        # Two or= params: PostgREST ANDs them.
        assert q.or_args == [
            "home_team_id.eq.42,away_team_id.eq.42",
            "and(tournament_round.eq.group_stage,or(tournament_group.is.null,"
            'tournament_group.not.like."Showcase · %"))',
        ]

    def test_the_stage_filter_is_cached_per_scope(self, dao):
        # A second page of the same stage reuses the filter: no second read.
        store = {}
        rows = [_row(6, 1, 2, round_key="group_stage", group="Showcase · Group 1")]
        with (
            patch("dao.base_dao.cache_get", side_effect=store.get),
            patch("dao.base_dao.cache_set", side_effect=lambda k, v, ttl: store.__setitem__(k, v)),
            patch.object(type(dao), "_tournament_side_rows", return_value=rows) as sides,
        ):
            _wire(dao, [{"id": 1, "home_team": {}, "away_team": {}}], [{"id": 2, "home_team": {}, "away_team": {}}])
            dao.get_tournament_matches(9, age_group_id=U15, stage="showcase")
            dao.get_tournament_matches(9, age_group_id=U15, stage="showcase", offset=200)
        assert sides.call_count == 1
        assert any(k.startswith("mt:dao:tournaments:stage_filter:9:age3:") for k in store)

    def test_the_stage_filter_is_built_once_per_request(self, dao):
        # Past the last page: the page query and the head count share one filter.
        rows = [_row(6, 1, 2, round_key="group_stage", group="Showcase · Group 17")]
        page_q, head_q = _wire(dao, [], [])
        with patch.object(type(dao), "_tournament_side_rows", return_value=rows) as sides:
            dao.get_tournament_matches(9, stage="showcase", offset=400)
        assert sides.call_count == 1
        assert page_q.or_args == head_q.or_args and len(head_q.or_args) == 1

    def test_rows_carry_their_stage(self, dao):
        _wire(
            dao,
            [
                {
                    "id": 1,
                    "home_team": {},
                    "away_team": {},
                    "tournament_round": "round_of_16",
                    "tournament_group": "GA Cup Qualifier Bracket A",
                },
            ],
        )
        page = dao.get_tournament_matches(9)
        (m,) = page["matches"]
        assert (m["stage_key"], m["stage_label"], m["stage_group"], m["stage_competition"]) == (
            "ga_cup_qualifier",
            "GA Cup Qualifier",
            "Bracket A",
            True,
        )

    def test_stage_none_is_no_round_and_reads_no_groups(self, dao):
        (q,) = _wire(dao, [{"id": 1, "home_team": {}, "away_team": {}}])
        with patch.object(type(dao), "_tournament_side_rows", side_effect=AssertionError("not needed")):
            dao.get_tournament_matches(9, stage=STAGE_NONE)
        assert q.or_args == ['tournament_round.is.null,tournament_round.match."^[[:space:]]*$"']
        assert not any(col == "tournament_round" for col, _ in q.filters)


class TestDaoLeague:
    def test_either_team_in_the_league_paged_by_id(self, dao, placed):
        ids_query, page_query = _wire(
            dao,
            ROWS,
            [{"id": 2, "home_team": {}, "away_team": {}}],
        )
        page = dao.get_tournament_matches(9, age_group_id=U15, league="Academy")
        # Matches 2 and 4 have an Academy side; only their ids are fetched.
        assert page["total"] == 2
        assert page_query.in_args == [("id", [2, 4])]
        # The league is not sent as a URL-long or= filter.
        assert ids_query.or_args == []
        assert ("age_group_id", U15) in ids_query.filters

    def test_league_combines_with_stage_and_day(self, dao, placed):
        ids_query, _ = _wire(dao, ROWS[:2], [{"id": 1, "home_team": {}, "away_team": {}}])
        dao.get_tournament_matches(9, league="Homegrown", on_date="2026-12-10", stage="showcase")
        assert ("match_date", "2026-12-10") in ids_query.filters
        (stage_or,) = ids_query.or_args
        assert "tournament_round.eq.showcase" in stage_or

    def test_a_league_no_team_plays_in_is_empty_without_a_query(self, dao, placed):
        with patch.object(type(dao), "_conference_placements", return_value=[]):
            page = dao.get_tournament_matches(9, league="Homegrown")
        assert page == {"matches": [], "total": 0, "limit": 200, "offset": 0}
        dao.client.table.assert_not_called()

    def test_a_conference_of_the_other_league_is_empty(self, dao, placed):
        page = dao.get_tournament_matches(9, league="Academy", conference_id=HG_NORTHEAST["id"])
        assert page["total"] == 0
        dao.client.table.assert_not_called()

    def test_a_conference_of_the_same_league_is_the_conference_filter(self, dao, placed):
        (q,) = _wire(dao, [{"id": 1, "home_team": {}, "away_team": {}}])
        dao.get_tournament_matches(9, league="Homegrown", conference_id=HG_NORTHEAST["id"])
        (either,) = q.or_args
        assert "home_team_id.in.(1)" in either

    def test_past_the_last_page_keeps_the_true_total(self, dao, placed):
        # One read of the ids: the empty page past the end still knows the total.
        _wire(dao, ROWS)
        page = dao.get_tournament_matches(9, league="Homegrown", offset=400)
        assert page["matches"] == []
        assert page["total"] == 3


class TestDaoLeagueIdsOnce:
    def test_the_placed_sides_and_ids_are_worked_out_once_per_request(self, dao, placed):
        _wire(dao, ROWS, [{"id": 2, "home_team": {}, "away_team": {}}])
        with patch.object(type(dao), "_league_team_ages", wraps=dao._league_team_ages) as team_ages:
            dao.get_tournament_matches(9, age_group_id=U15, league="Academy")
        assert team_ages.call_count == 1

    def test_load_more_slices_the_cached_ids(self, dao, placed):
        store = {}
        with (
            patch("dao.base_dao.cache_get", side_effect=store.get),
            patch("dao.base_dao.cache_set", side_effect=lambda k, v, ttl: store.__setitem__(k, v)),
        ):
            # The first page reads the ids and its rows; the second only its rows.
            queries = _wire(
                dao,
                ROWS,
                [{"id": 2, "home_team": {}, "away_team": {}}],
                [{"id": 4, "home_team": {}, "away_team": {}}],
            )
            first = dao.get_tournament_matches(9, age_group_id=U15, league="Academy", limit=1)
            second = dao.get_tournament_matches(9, age_group_id=U15, league="Academy", limit=1, offset=1)
        assert (first["total"], second["total"]) == (2, 2)
        assert [q.in_args for q in queries[1:]] == [[("id", [2])], [("id", [4])]]
        assert any(k.startswith("mt:dao:tournaments:league_ids:9:Academy:") for k in store)


class TestDaoFiltersFacets:
    def test_leagues_and_stages_in_the_schedule_facets(self, dao, placed):
        out = dao._schedule_facets(9, age_group_id=U15, include_test=False, on_date=None)
        assert out["leagues"][1] == {"league": "Academy", "match_count": 2, "team_count": 1}
        assert out["stages"] == [{"key": "showcase", "label": "Showcase", "count": 4}]
        assert out["unstaged_count"] == 1

    def test_a_placement_failure_leaves_stages_but_not_leagues(self, dao, placed):
        with patch.object(type(dao), "_conference_placements", side_effect=RuntimeError("timeout")):
            out = dao._schedule_facets(9, age_group_id=U15, include_test=False, on_date=None)
        assert out["leagues"][0]["match_count"] is None
        assert out["stages"] is not None


class TestDaoTeamSearch:
    INDEX = build_team_index(TEAM_ROWS, AGE_NAMES)

    def test_short_query_reads_nothing(self, dao):
        assert dao.search_tournament_teams(9, "i") == []
        dao.client.table.assert_not_called()

    def test_results_carry_their_league(self, dao, placed):
        with patch.object(type(dao), "_tournament_teams", return_value=self.INDEX):
            out = dao.search_tournament_teams(9, "ifa")
        assert [(t["team_id"], t["league"], t["league_known"]) for t in out] == [(1, "Homegrown", True)]

    def test_an_unplaced_team_has_no_league(self, dao, placed):
        with patch.object(type(dao), "_tournament_teams", return_value=self.INDEX):
            (oak,) = dao.search_tournament_teams(9, "oakwood")
        assert (oak["league"], oak["league_known"]) == (None, True)

    def test_a_placement_failure_still_returns_the_teams(self, dao, placed):
        with (
            patch.object(type(dao), "_tournament_teams", return_value=self.INDEX),
            patch.object(type(dao), "_conference_placements", side_effect=RuntimeError("timeout")),
        ):
            out = dao.search_tournament_teams(9, "ifa")
        # Unknown, which is not "in no conference".
        assert [(t["team_id"], t["league"], t["league_known"]) for t in out] == [(1, None, False)]

    def test_index_reads_the_tournaments_matches_and_age_names(self, dao):
        matches, _ages = _wire(dao, TEAM_ROWS, [{"id": U15, "name": "U15"}, {"id": 4, "name": "U16"}])
        index = dao._tournament_teams(9, False)
        assert ("tournament_id", 9) in matches.filters
        assert ("is_test", False) in matches.filters
        assert index == self.INDEX


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

REAL_FAN = {"id": "u0", "role": "team-fan", "is_test": False}


@pytest.fixture
def client():
    import app as app_module
    from auth import get_current_user_required

    mock = MagicMock()
    mock.get_tournament_visibility.return_value = {"id": 9, "is_active": True, "is_test": False}
    mock.get_tournament_matches.return_value = {"matches": [], "total": 0, "limit": 200, "offset": 0}
    mock.search_tournament_teams.return_value = []
    app_module.app.dependency_overrides[get_current_user_required] = lambda: REAL_FAN
    with patch.object(app_module, "tournament_dao", mock):
        yield TestClient(app_module.app), mock
    app_module.app.dependency_overrides.clear()


class TestMatchesEndpoint:
    def test_league_team_and_stage_reach_the_dao(self, client):
        http, mock = client
        r = http.get("/api/tournaments/9/matches", params={"league": "academy", "team_id": "42", "stage": "none"})
        assert r.status_code == 200
        kwargs = mock.get_tournament_matches.call_args.kwargs
        assert (kwargs["league"], kwargs["team_id"], kwargs["stage"]) == ("Academy", 42, STAGE_NONE)

    @pytest.mark.parametrize(
        "params", [{"league": "Flex"}, {"team_id": "ifa"}, {"team_id": "-1"}, {"stage": "Bad Stage"}]
    )
    def test_a_value_that_cannot_match_is_200_and_empty(self, client, params):
        http, mock = client
        r = http.get("/api/tournaments/9/matches", params=params)
        assert r.status_code == 200
        assert r.json()["total"] == 0
        mock.get_tournament_matches.assert_not_called()


class TestTeamsEndpoint:
    def test_query_and_limit_reach_the_dao(self, client):
        http, mock = client
        mock.search_tournament_teams.return_value = [{"team_id": 1, "name": "IFA"}]
        r = http.get("/api/tournaments/9/teams", params={"q": "ifa", "limit": 500})
        assert r.status_code == 200
        assert r.json() == [{"team_id": 1, "name": "IFA"}]
        args, kwargs = mock.search_tournament_teams.call_args
        assert args == (9, "ifa")
        assert kwargs == {"limit": TEAM_SEARCH_MAX_LIMIT, "include_test": False}

    def test_no_query_is_an_empty_list(self, client):
        http, _ = client
        r = http.get("/api/tournaments/9/teams")
        assert r.status_code == 200
        assert r.json() == []

    def test_unknown_tournament_is_404(self, client):
        http, mock = client
        mock.get_tournament_visibility.return_value = None
        assert http.get("/api/tournaments/9/teams", params={"q": "ifa"}).status_code == 404
        mock.search_tournament_teams.assert_not_called()

    def test_a_database_error_is_a_generic_500(self, client):
        http, mock = client
        mock.search_tournament_teams.side_effect = RuntimeError("db-host.internal refused")
        r = http.get("/api/tournaments/9/teams", params={"q": "ifa"})
        assert r.status_code == 500
        assert "db-host" not in r.text

    def test_anonymous_is_401(self):
        import app as app_module

        app_module.app.dependency_overrides.clear()
        r = TestClient(app_module.app).get("/api/tournaments/9/teams", params={"q": "ifa"})
        assert r.status_code == 401


class TestClient_:
    def test_search_tournament_teams(self):
        from api_client.client import MissingTableClient

        c = MissingTableClient.__new__(MissingTableClient)
        response = MagicMock()
        response.json.return_value = []
        c._request = MagicMock(return_value=response)
        assert c.search_tournament_teams(9, "ifa") == []
        c._request.assert_called_once_with("GET", "/api/tournaments/9/teams", params={"q": "ifa"})
