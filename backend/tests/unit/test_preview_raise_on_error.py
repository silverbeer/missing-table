"""A failed preview or lineup read can raise instead of looking like "none" (SB-2185).

The match screen still gets the old swallow-to-empty answer; mt-mcp's
get_match_preview asks for raise_on_error so it can say "could not read"
rather than "the sides have never met".
"""

from unittest.mock import MagicMock

import pytest

pytestmark = [pytest.mark.unit, pytest.mark.backend]


def _broken(cls):
    dao = object.__new__(cls)
    dao.connection_holder = MagicMock()
    dao.client = MagicMock()
    dao.client.table.side_effect = RuntimeError("PostgREST down")
    return dao


class TestMatchPreview:
    def test_default_swallows_to_empty(self):
        from dao.match_dao import MatchDAO

        out = _broken(MatchDAO).get_match_preview(1, 2)
        assert out["head_to_head"] == [] and out["home_team_recent"] == []

    def test_raise_on_error_raises(self):
        from dao.match_dao import MatchDAO

        with pytest.raises(RuntimeError):
            _broken(MatchDAO).get_match_preview(1, 2, raise_on_error=True)


class TestLineup:
    def test_default_is_none(self):
        from dao.lineup_dao import LineupDAO

        assert _broken(LineupDAO).get_lineup(1, 2) is None

    def test_raise_on_error_raises(self):
        from dao.lineup_dao import LineupDAO

        with pytest.raises(RuntimeError):
            _broken(LineupDAO).get_lineup(1, 2, raise_on_error=True)
