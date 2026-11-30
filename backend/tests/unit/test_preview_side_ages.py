"""Match preview: each team's form at its own season age (SB-1908).

A pro academy's U15 side plays its league at U16, so a Fest U15 preview that
filtered both teams to U15 showed the New England Revolution one friendly.
These record which age group each team's recent-form and common-opponent
queries are filtered to.
"""

from unittest.mock import MagicMock

import pytest

U15, U16 = 3, 4
REVS, NASHVILLE = 29, 482


class _Query:
    """A chainable query that records its filters and returns no rows."""

    def __init__(self, log: list):
        self.filters: dict = {}
        log.append(self)

    def select(self, *_a, **_k):
        return self

    def or_(self, expr):
        self.filters["or"] = expr
        return self

    def in_(self, col, vals):
        self.filters[f"in:{col}"] = vals
        return self

    def eq(self, col, val):
        self.filters[col] = val
        return self

    def order(self, *_a, **_k):
        return self

    def limit(self, *_a, **_k):
        return self

    def execute(self):
        resp = MagicMock()
        resp.data = []
        return resp


def _dao():
    from dao.match_dao import MatchDAO

    dao = object.__new__(MatchDAO)
    dao.connection_holder = MagicMock()
    log: list[_Query] = []
    dao.client = MagicMock()
    dao.client.table.side_effect = lambda _name: _Query(log)
    return dao, log


def _ages_by_team(log: list[_Query]) -> dict[int, set]:
    """The age_group_id filter of each team's form and common-opponent queries.

    Those are the first four team queries; the fifth is head-to-head, which
    keeps the match's cohort and is read unfiltered by age on purpose.
    """
    team_queries = [q for q in log if q.filters.get("or", "").startswith("home_team_id.eq.")][:4]
    out: dict[int, set] = {}
    for q in team_queries:
        expr = q.filters["or"]
        team = int(expr.split(",")[0].split(".")[-1])
        out.setdefault(team, set()).add(q.filters.get("age_group_id"))
    return out


@pytest.mark.unit
class TestPreviewSideAges:
    def test_each_team_is_read_at_its_own_age(self):
        dao, log = _dao()
        dao.get_match_preview(
            home_team_id=REVS,
            away_team_id=NASHVILLE,
            season_id=None,
            age_group_id=U15,
            home_age_group_id=U16,
        )
        ages = _ages_by_team(log)
        assert ages[REVS] == {U16}
        assert ages[NASHVILLE] == {U15}

    def test_without_side_ages_both_teams_use_the_match_age(self):
        dao, log = _dao()
        dao.get_match_preview(home_team_id=REVS, away_team_id=NASHVILLE, season_id=None, age_group_id=U15)
        ages = _ages_by_team(log)
        assert ages[REVS] == {U15}
        assert ages[NASHVILLE] == {U15}

    def test_no_age_at_all_means_no_age_filter(self):
        dao, log = _dao()
        dao.get_match_preview(home_team_id=REVS, away_team_id=NASHVILLE)
        ages = _ages_by_team(log)
        assert ages[REVS] == {None}
        assert ages[NASHVILLE] == {None}
