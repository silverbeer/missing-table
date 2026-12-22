"""Team stats read each player's season at once, in squad order (SB-2286)."""

import threading
import time
from unittest.mock import MagicMock, patch

import pytest

from dao.player_stats_dao import PlayerStatsDAO

PLAYERS = [{"id": i, "jersey_number": i, "first_name": f"P{i}", "last_name": "X"} for i in range(1, 13)]


def _dao():
    dao = object.__new__(PlayerStatsDAO)
    dao.connection_holder = MagicMock()
    dao.client = MagicMock()
    q = dao.client.table.return_value.select.return_value
    q.eq.return_value = q
    q.execute.return_value = MagicMock(data=PLAYERS)
    return dao


def _stats(goals):
    return {
        "games_played": 1,
        "games_started": 1,
        "total_minutes": 90,
        "total_goals": goals,
        "total_assists": 0,
        "total_yellow_cards": 0,
        "total_red_cards": 0,
    }


@pytest.mark.unit
class TestConcurrentTeamStats:
    def test_players_are_read_at_once_not_one_after_another(self):
        dao = _dao()
        in_flight, peak, lock = 0, 0, threading.Lock()

        def slow(player_id, *args, **kwargs):
            nonlocal in_flight, peak
            with lock:
                in_flight += 1
                peak = max(peak, in_flight)
            time.sleep(0.05)
            with lock:
                in_flight -= 1
            return _stats(player_id)

        with (
            patch.object(dao, "get_player_season_stats", side_effect=slow),
            patch("dao.base_dao.cache_get", return_value=None),
        ):
            started = time.perf_counter()
            rows = dao.get_team_stats(5, 7)
            elapsed = time.perf_counter() - started

        assert peak > 1
        assert elapsed < 0.05 * len(PLAYERS) / 2
        assert len(rows) == len(PLAYERS)

    def test_each_player_keeps_their_own_stats_and_players_without_stats_drop_out(self):
        dao = _dao()

        def by_player(player_id, *args, **kwargs):
            return None if player_id == 3 else _stats(player_id * 10)

        with (
            patch.object(dao, "get_player_season_stats", side_effect=by_player),
            patch("dao.base_dao.cache_get", return_value=None),
        ):
            rows = dao.get_team_stats(5, 7)

        assert all(r["total_goals"] == r["player_id"] * 10 for r in rows)
        assert 3 not in [r["player_id"] for r in rows]
        assert [r["total_goals"] for r in rows] == sorted((r["total_goals"] for r in rows), reverse=True)

    def test_the_filters_reach_every_player(self):
        dao = _dao()
        with (
            patch.object(dao, "get_player_season_stats", return_value=_stats(1)) as season,
            patch("dao.base_dao.cache_get", return_value=None),
        ):
            dao.get_team_stats(5, 7, include_test=True, match_type_id=[1, 5], rated_tournaments=True)
        assert season.call_count == len(PLAYERS)
        assert all(
            c.kwargs == {"include_test": True, "match_type_id": [1, 5], "rated_tournaments": True}
            for c in season.call_args_list
        )
