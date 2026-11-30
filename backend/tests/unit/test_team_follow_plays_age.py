"""TeamFollowDAO.team_plays_age_group (SB-1921).

A team plays an age group when it is registered there or has a match there.
The second covers tournament squads: at the Fest a pro academy's U15 side
plays at U15 though its league registration is U16, and following it was
refused with "That team doesn't play in that age group."
"""

from unittest.mock import MagicMock

import pytest

REVS, U15 = 29, 3


class _Query:
    def __init__(self, rows, log, table):
        self.rows = rows
        self.calls = {"table": table}
        log.append(self.calls)

    def select(self, *_a, **_k):
        return self

    def eq(self, col, val):
        self.calls[col] = val
        return self

    def or_(self, expr):
        self.calls["or"] = expr
        return self

    def limit(self, *_a):
        return self

    def execute(self):
        resp = MagicMock()
        resp.data = self.rows
        return resp


def _dao(mappings, matches, fail=False):
    from dao.team_follow_dao import TeamFollowDAO

    dao = object.__new__(TeamFollowDAO)
    log: list = []

    def table(name):
        if fail:
            raise RuntimeError("db down")
        return _Query(mappings if name == "team_mappings" else matches, log, name)

    dao.client = MagicMock()
    dao.client.table.side_effect = table
    return dao, log


@pytest.mark.unit
class TestTeamPlaysAgeGroup:
    def test_registered_there(self):
        dao, log = _dao([{"team_id": REVS}], [])
        assert dao.team_plays_age_group(REVS, U15) is True
        assert [c["table"] for c in log] == ["team_mappings"]

    def test_not_registered_but_has_a_match_there(self):
        dao, log = _dao([], [{"id": 12102}])
        assert dao.team_plays_age_group(REVS, U15) is True
        match_query = log[1]
        assert match_query["table"] == "matches"
        assert match_query["age_group_id"] == U15
        assert match_query["or"] == f"home_team_id.eq.{REVS},away_team_id.eq.{REVS}"

    def test_neither(self):
        dao, _ = _dao([], [])
        assert dao.team_plays_age_group(REVS, U15) is False

    def test_a_database_error_is_none(self):
        dao, _ = _dao([], [], fail=True)
        assert dao.team_plays_age_group(REVS, U15) is None
