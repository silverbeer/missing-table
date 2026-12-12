"""matches.location reaches the row and the reads (SB-1874).

MLS NEXT Fest messages carry where a match is played ("Arizona Athletic
Grounds - Field 20"). The worker trims and caps it; these cover the DAO side:
create_match writes it, the ingest lookups say whether the column exists, and
the tournament match list and match detail return it.

The default fixture is a scraped match with no location: most have none.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from postgrest.exceptions import APIError

from dao.match_dao import MatchDAO

pytestmark = [pytest.mark.unit, pytest.mark.backend, pytest.mark.dao]

FIELD_20 = "Arizona Athletic Grounds - Field 20"


@pytest.fixture(autouse=True)
def _no_redis():
    """No cache: a developer's local Redis must neither answer nor keep these fake rows."""
    with patch("dao.base_dao.get_redis_client", return_value=None):
        yield


def _make_dao() -> MatchDAO:
    client = MagicMock()
    dao = MatchDAO.__new__(MatchDAO)
    dao.connection_holder = MagicMock()
    dao.client = client
    client.table.return_value.insert.return_value.execute.return_value = MagicMock(data=[{"id": 1}])
    return dao


def _create(dao: MatchDAO, **kwargs):
    return dao.create_match(home_team_id=1, away_team_id=2, match_date="2026-12-04", season_id=3, **kwargs)


def _inserted(dao: MatchDAO) -> list[dict]:
    return [c.args[0] for c in dao.client.table.return_value.insert.call_args_list]


def _raw_row(**overrides) -> dict:
    """A matches row as `select *` returns it, with its embeds."""
    return {
        "id": 900,
        "match_date": "2026-12-04",
        "home_team_id": 1,
        "away_team_id": 2,
        "home_team": {"id": 1, "name": "Home", "club": None},
        "away_team": {"id": 2, "name": "Away", "club": None},
        "home_score": None,
        "away_score": None,
        "season_id": 3,
        "season": {"id": 3, "name": "2026-2027", "start_date": "2026-08-01"},
        "age_group_id": 5,
        "age_group": {"id": 5, "name": "U15"},
        "match_type_id": 2,
        "match_type": {"id": 2, "name": "Tournament"},
        "created_at": "2026-11-29T00:00:00Z",
        "updated_at": "2026-11-29T00:00:00Z",
        **overrides,
    }


class TestCreateMatchWritesTheLocation:
    def test_written_when_given(self):
        dao = _make_dao()
        assert _create(dao, location=FIELD_20) == 1
        assert _inserted(dao)[0]["location"] == FIELD_20

    def test_not_sent_when_absent(self):
        dao = _make_dao()
        _create(dao)
        assert "location" not in _inserted(dao)[0]

    def test_an_unmigrated_database_still_gets_the_match(self):
        # Code deploys on merge, the migration is applied afterwards: in
        # between, the match must not be lost over its location.
        dao = _make_dao()
        execute = dao.client.table.return_value.insert.return_value.execute
        execute.side_effect = [
            APIError(
                {"code": "PGRST204", "message": "Could not find the 'location' column of 'matches' in the schema cache"}
            ),
            MagicMock(data=[{"id": 7}]),
        ]

        # The payload is copied as sent: the retry reuses the same dict.
        sent = []
        insert = dao.client.table.return_value.insert
        insert.side_effect = lambda data: sent.append(dict(data)) or insert.return_value

        assert _create(dao, location=FIELD_20) == 7
        first, second = sent
        assert first["location"] == FIELD_20
        assert "location" not in second

    def test_any_other_error_is_not_retried(self):
        dao = _make_dao()
        execute = dao.client.table.return_value.insert.return_value.execute
        execute.side_effect = APIError({"code": "23505", "message": "duplicate key value"})

        assert _create(dao, location=FIELD_20) is None
        assert len(_inserted(dao)) == 1


class TestIngestLookupsCarryTheLocation:
    @pytest.fixture
    def dao(self):
        return _make_dao()

    def _by_external_id(self, dao, row):
        dao.client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = (
            MagicMock(data=[row])
        )
        return dao.get_match_by_external_id("fest-101")

    def test_a_stored_location_is_returned(self, dao):
        assert self._by_external_id(dao, _raw_row(location=FIELD_20))["location"] == FIELD_20

    def test_none_is_returned_as_none_not_blank(self, dao):
        match = self._by_external_id(dao, _raw_row(location=None))
        assert "location" in match and match["location"] is None

    def test_no_column_means_no_key(self, dao):
        # The worker reads the missing key as "not migrated here".
        assert "location" not in self._by_external_id(dao, _raw_row())

    def test_the_fallback_lookup_does_the_same(self, dao):
        select = dao.client.table.return_value.select.return_value
        select.eq.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = MagicMock(
            data=[_raw_row(location=FIELD_20)]
        )
        match = dao.get_match_by_teams_and_date(1, 2, "2026-12-04")
        assert match["location"] == FIELD_20


class TestReadsReturnTheLocation:
    def test_the_tournament_match_list_selects_it(self):
        from dao.tournament_dao import TOURNAMENT_MATCH_SELECT

        columns = {c.strip() for c in TOURNAMENT_MATCH_SELECT.split(",")}
        assert "location" in columns

    def test_match_detail_returns_it(self):
        dao = _make_dao()
        select = dao.client.table.return_value.select.return_value
        select.eq.return_value.execute.return_value = MagicMock(data=[_raw_row(location=FIELD_20)])

        match = dao.get_match_by_id(900, include_test=True)

        assert match["location"] == FIELD_20

    def test_match_detail_without_one_is_none(self):
        dao = _make_dao()
        select = dao.client.table.return_value.select.return_value
        select.eq.return_value.execute.return_value = MagicMock(data=[_raw_row()])

        assert dao.get_match_by_id(900, include_test=True)["location"] is None

    def test_match_detail_carries_the_tournament_location(self):
        # The Fest share card shows kickoff in venue time, read off it (SB-1883).
        dao = _make_dao()
        select = dao.client.table.return_value.select.return_value
        tournament = {"id": 9, "name": "2026 MLS NEXT Fest", "logo_url": None, "location": "Mesa, Arizona"}
        select.eq.return_value.execute.return_value = MagicMock(data=[_raw_row(tournament=tournament)])

        assert dao.get_match_by_id(900, include_test=True)["tournament_location"] == "Mesa, Arizona"
        # Named columns, the shootout flag among them (SB-2122): never the whole row.
        joined = dao.client.table.return_value.select.call_args.args[0].split("tournaments(")[1].split(")")[0]
        assert "location" in joined and "shootout_points" in joined and "*" not in joined

    def test_match_detail_carries_the_tournaments_shootout_flag(self):
        # A level Fest match with a shootout is a PK win / loss on the cards (SB-2122).
        dao = _make_dao()
        select = dao.client.table.return_value.select.return_value
        fest = {"id": 9, "name": "2026 MLS NEXT Fest", "location": "Mesa, Arizona", "shootout_points": True}
        select.eq.return_value.execute.return_value = MagicMock(data=[_raw_row(tournament=fest)])
        assert dao.get_match_by_id(900, include_test=True)["tournament_shootout_points"] is True

        select.eq.return_value.execute.return_value = MagicMock(data=[_raw_row()])
        assert dao.get_match_by_id(901, include_test=True)["tournament_shootout_points"] is False

    def test_match_detail_outside_a_tournament_has_no_tournament_location(self):
        dao = _make_dao()
        select = dao.client.table.return_value.select.return_value
        select.eq.return_value.execute.return_value = MagicMock(data=[_raw_row()])

        assert dao.get_match_by_id(900, include_test=True)["tournament_location"] is None


# ── tournament reads before the migration (SB-1874) ──────────────────

_NO_LOCATION_COLUMN = {"code": "42703", "message": "column matches_with_test.location does not exist"}


def _tournament_match(match_id: int, **overrides) -> dict:
    return {
        "id": match_id,
        "match_date": "2026-12-04",
        "home_team": {"id": 1, "name": "Home", "club": None},
        "away_team": {"id": 2, "name": "Away", "club": None},
        **overrides,
    }


class _Query:
    """A PostgREST chain that records its select and answers, or raises, once."""

    def __init__(self, result):
        self.selected = None
        self._result = result

    def select(self, columns, **kwargs):
        self.selected = columns
        return self

    def __getattr__(self, name):
        # eq / in_ / order / range / limit / or_: chainable, nothing to check.
        return lambda *args, **kwargs: self

    def execute(self):
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


@pytest.fixture
def tournament_dao():
    from dao.tournament_dao import TournamentDAO

    d = TournamentDAO.__new__(TournamentDAO)
    d.connection_holder = MagicMock()
    d.client = MagicMock()
    return d


def _wire(dao, results):
    queries = [_Query(r) for r in results]
    dao.client.table.side_effect = queries
    return queries


class TestTournamentReadsDegradeWithoutTheColumn:
    def test_the_fallback_select_is_the_same_but_for_location(self):
        from dao.tournament_dao import TOURNAMENT_MATCH_SELECT, TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION

        def columns(select):
            return {c.strip() for c in select.split(",")}

        assert columns(TOURNAMENT_MATCH_SELECT) - columns(TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION) == {"location"}
        assert columns(TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION) <= columns(TOURNAMENT_MATCH_SELECT)

    def test_the_paged_list_retries_without_location(self, tournament_dao):
        from dao.tournament_dao import TOURNAMENT_MATCH_SELECT, TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION

        queries = _wire(
            tournament_dao,
            [APIError(_NO_LOCATION_COLUMN), MagicMock(data=[_tournament_match(1)], count=1)],
        )

        page = tournament_dao.get_tournament_matches(6)

        assert [q.selected for q in queries] == [TOURNAMENT_MATCH_SELECT, TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION]
        assert page["total"] == 1
        assert page["matches"][0]["location"] is None

    def test_the_detail_read_retries_without_location(self, tournament_dao):
        tournament_dao._attach_age_groups = lambda rows: rows
        _wire(
            tournament_dao,
            [
                MagicMock(data=[{"id": 6, "name": "Fest"}]),
                APIError(_NO_LOCATION_COLUMN),
                MagicMock(data=[_tournament_match(1), _tournament_match(2)]),
            ],
        )

        tournament = tournament_dao.get_tournament_by_id(6)

        assert [m["location"] for m in tournament["matches"]] == [None, None]

    def test_the_league_page_retries_without_location(self, tournament_dao):
        from dao.tournament_dao import TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION

        queries = _wire(tournament_dao, [APIError(_NO_LOCATION_COLUMN), MagicMock(data=[_tournament_match(3)])])

        page = tournament_dao._league_page([3], limit=50, offset=0, tournament_id=6)

        assert queries[1].selected == TOURNAMENT_MATCH_SELECT_WITHOUT_LOCATION
        assert page["matches"][0]["id"] == 3 and page["matches"][0]["location"] is None

    def test_a_migrated_database_reads_once_and_keeps_the_location(self, tournament_dao):
        queries = _wire(tournament_dao, [MagicMock(data=[_tournament_match(1, location=FIELD_20)], count=1)])

        page = tournament_dao.get_tournament_matches(6)

        assert len(queries) == 1
        assert page["matches"][0]["location"] == FIELD_20

    @pytest.mark.parametrize(
        "error",
        [
            {"code": "42703", "message": "column matches_with_test.scoring_mode does not exist"},
            {"code": "57014", "message": "canceling statement due to statement timeout"},
        ],
    )
    def test_any_other_error_is_raised_not_retried(self, tournament_dao, error):
        queries = _wire(tournament_dao, [APIError(error), MagicMock(data=[])])

        with pytest.raises(APIError):
            tournament_dao.get_tournament_matches(6)
        assert queries[1].selected is None
