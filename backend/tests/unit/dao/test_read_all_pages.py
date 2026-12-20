"""Season and age-group match reads page past PostgREST's 1,000-row cap (SB-2266).

PostgREST answers at most max_rows (1000) rows a request and says nothing
when it stops. Every age group held about 1,700 matches in 2026-2027, so a
combined table, which reads a whole age group, counted 115 of 128 played
matches for U16 Northeast in production. The fake client here serves a
query the way PostgREST does: one slice per `.range()`, and never more than
the server's cap however wide the range.
"""

from unittest.mock import MagicMock

import pytest

import dao.match_dao as match_dao
from dao.match_dao import MatchDAO, read_all_pages

pytestmark = [pytest.mark.unit, pytest.mark.backend, pytest.mark.dao]


class FakeQuery:
    """A query builder over `rows`, served in slices no larger than `max_rows`."""

    def __init__(self, rows: list[dict], max_rows: int = 1000, log: list | None = None):
        self.rows = rows
        self.max_rows = max_rows
        self.log = log if log is not None else []
        self.ranged = False

    def __getattr__(self, name):
        # select / eq / or_ / gte / lte / order: filters are not modelled.
        def chain(*args, **kwargs):
            self.log.append((name, args, kwargs))
            return self

        return chain

    def range(self, start: int, end: int):
        # A builder keeps its range: one reused across pages would send two.
        assert not self.ranged, "a query builder was reused across pages"
        self.ranged = True
        self.log.append(("range", (start, end), {}))
        page = self.rows[start : min(end + 1, start + self.max_rows)]
        return MagicMock(execute=MagicMock(return_value=MagicMock(data=page)))


def rows(n: int) -> list[dict]:
    return [{"id": i} for i in range(1, n + 1)]


class TestReadAllPages:
    def test_more_than_one_page_is_read_in_full(self):
        data = rows(2500)
        assert read_all_pages(lambda: FakeQuery(data)) == data

    def test_a_server_cap_below_the_page_size_does_not_end_the_read(self):
        """A short page is not the last: only an empty one is."""
        data = rows(1200)
        assert read_all_pages(lambda: FakeQuery(data, max_rows=500)) == data

    def test_exactly_one_full_page(self):
        data = rows(1000)
        assert read_all_pages(lambda: FakeQuery(data)) == data

    def test_nothing_matched_is_an_empty_list(self):
        assert read_all_pages(lambda: FakeQuery([])) == []

    def test_each_page_gets_a_fresh_query(self):
        built: list[FakeQuery] = []

        def build():
            built.append(FakeQuery(rows(2100)))
            return built[-1]

        read_all_pages(build)
        assert len(built) == 4  # three pages and the empty one that ends the read

    def test_a_failed_page_raises(self):
        def build():
            query = FakeQuery(rows(10))
            query.range = MagicMock(side_effect=RuntimeError("PostgREST down"))
            return query

        with pytest.raises(RuntimeError):
            read_all_pages(build)


def _dao(data: list[dict], log: list | None = None) -> MatchDAO:
    dao = MatchDAO.__new__(MatchDAO)
    dao.connection_holder = MagicMock()
    client = MagicMock()
    client.table.side_effect = lambda name: FakeQuery(data, log=log)
    dao.client = client
    return dao


def raw(match_id: int) -> dict:
    """A matches_with_test row with get_all_matches' embeds."""
    return {
        "id": match_id,
        "match_date": "2026-10-01",
        "home_team_id": 1,
        "away_team_id": 2,
        "home_team": {"id": 1, "name": "IFA", "club": None},
        "away_team": {"id": 2, "name": "NEFC", "club": None},
        "home_score": 2,
        "away_score": 1,
        "season_id": 184,
        "season": {"id": 184, "name": "2026-2027", "start_date": "2026-08-01"},
        "age_group_id": 4,
        "age_group": {"id": 4, "name": "U16"},
        "match_type_id": 1,
        "match_type": {"id": 1, "name": "League"},
        "division_id": 1,
        "division": {"id": 1, "name": "Northeast", "league_id": 1, "leagues": {"id": 1, "name": "Homegrown"}},
        "match_status": "completed",
        "created_at": "2026-10-01T00:00:00Z",
        "updated_at": "2026-10-01T00:00:00Z",
    }


class TestStandingsRead:
    def test_a_whole_age_group_is_read_past_the_cap(self):
        """What a combined (League + Flex) table reads: no division filter."""
        data = rows(1750)
        assert MatchDAO._fetch_matches_for_standings(_dao(data), 184, 4, None) == data

    def test_pages_are_in_id_order(self):
        """Without a total order, rows shift between pages and repeat or vanish."""
        log: list = []
        MatchDAO._fetch_matches_for_standings(_dao(rows(5), log), 184, 4, None)
        assert ("order", ("id",), {}) in log


class TestGetAllMatches:
    def test_a_season_is_read_past_the_cap(self, monkeypatch):
        monkeypatch.setattr(match_dao, "_SEASON_PAGE", 1000)
        data = [raw(i) for i in range(1, 1201)]
        got = _dao(data).get_all_matches(season_id=184, raise_on_error=True)
        assert len(got) == 1200

    def test_a_day_is_ordered_by_id_so_pages_cannot_overlap(self):
        log: list = []
        _dao([raw(1)], log).get_all_matches(season_id=184, raise_on_error=True)
        orders = [(a, k) for name, a, k in log if name == "order"]
        # The same order on each page: the one with the row and the empty one that ends the read.
        assert orders == [(("match_date",), {"desc": True}), (("id",), {"desc": True})] * 2

    def test_a_failed_read_is_empty_by_default(self):
        dao = _dao([])
        dao.client.table.side_effect = RuntimeError("PostgREST down")
        assert dao.get_all_matches(season_id=184) == []
