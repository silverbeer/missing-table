"""Match counts grouped in the database (SB-2286).

The leagues/divisions/competitions-present filters paged a whole season,
15,700 matches in 16 sequential reads, only to count it. The match_counts RPC
returns the counts; count_matches is the same rule in Python for the paged
fallback, used until the migration reaches an environment.
"""

from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest

from dao.match_dao import MatchDAO, count_matches


def _match(division_id, status="scheduled", type_id=1, age_group_id=2, match_date="2026-10-01"):
    return {
        "division_id": division_id,
        "age_group_id": age_group_id,
        "match_type_id": type_id,
        "match_status": status,
        "match_date": match_date,
    }


@pytest.mark.unit
class TestCountMatches:
    def test_groups_by_division_age_group_and_competition(self):
        rows = count_matches([_match(1), _match(1, "completed"), _match(1, type_id=4), _match(2, "forfeit")])
        by_key = {(r["division_id"], r["match_type_id"]): (r["matches"], r["played"]) for r in rows}
        assert by_key == {(1, 1): (2, 1), (1, 4): (1, 0), (2, 1): (1, 1)}

    def test_played_is_the_standings_rule(self):
        past = (date.today() - timedelta(days=1)).isoformat()
        future = (date.today() + timedelta(days=1)).isoformat()
        rows = count_matches(
            [
                _match(1, "live"),
                _match(1, "postponed"),
                _match(1, None, match_date=past),
                _match(1, None, match_date=future),
            ]
        )
        assert rows[0]["matches"] == 4
        assert rows[0]["played"] == 1  # only the past match with no status

    def test_an_embedded_match_type_is_read_with_its_name(self):
        row = count_matches([{"division_id": 1, "match_type": {"id": 9, "name": "Flex"}, "match_status": "completed"}])[
            0
        ]
        assert (row["match_type_id"], row["match_type_name"], row["played"]) == (9, "Flex", 1)

    def test_nothing_counts_as_nothing(self):
        assert count_matches([]) == []


def _dao():
    dao = object.__new__(MatchDAO)
    dao.connection_holder = MagicMock()
    dao.client = MagicMock()
    return dao


@pytest.mark.unit
class TestMatchCountsRpc:
    def test_asks_the_database_with_every_filter(self):
        dao = _dao()
        dao.client.rpc.return_value.execute.return_value = MagicMock(
            data=[{"division_id": 1, "age_group_id": 2, "match_type_id": 1, "matches": "190", "played": "40"}]
        )
        rows = dao._match_counts(season_id=184, age_group_id=2, include_test=False)
        dao.client.rpc.assert_called_once_with(
            "match_counts", {"p_season_id": 184, "p_age_group_id": 2, "p_include_test": False}
        )
        # bigint can arrive as a string; callers add them up.
        assert rows == [{"division_id": 1, "age_group_id": 2, "match_type_id": 1, "matches": 190, "played": 40}]
        dao.client.table.assert_not_called()

    def test_without_the_rpc_the_same_counts_come_from_a_paged_read(self):
        dao = _dao()
        dao.client.rpc.side_effect = RuntimeError("Could not find the function public.match_counts")
        chain = MagicMock()
        for method in ("select", "eq", "order"):
            getattr(chain, method).return_value = chain
        pages = [MagicMock(data=[_match(1), _match(1, "completed")]), MagicMock(data=[])]
        chain.range.return_value.execute.side_effect = pages
        dao.client.table.return_value = chain

        rows = dao._match_counts(season_id=184, include_test=False)

        assert [(r["division_id"], r["matches"], r["played"]) for r in rows] == [(1, 2, 1)]
        assert ("is_test", False) in [c.args for c in chain.eq.call_args_list]
