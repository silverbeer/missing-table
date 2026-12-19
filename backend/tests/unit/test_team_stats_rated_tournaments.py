"""SB-2200: the Golden Boot can total the MLS NEXT events, alone or with League + Flex."""

import inspect
from unittest.mock import MagicMock

import pytest

from dao.player_stats_dao import PlayerStatsDAO, match_in_competitions

LEAGUE, TOURNAMENT, FRIENDLY, FLEX = 1, 2, 3, 5

FEST = {"match_type_id": TOURNAMENT, "tournament": {"id": 9, "counts_for_power_rating": True}}
SHOWCASE = {"match_type_id": TOURNAMENT, "tournament": {"id": 8, "counts_for_power_rating": False}}
LEAGUE_MATCH = {"match_type_id": LEAGUE, "tournament": None}
FLEX_MATCH = {"match_type_id": FLEX, "tournament": None}
FRIENDLY_MATCH = {"match_type_id": FRIENDLY}
EVERY = [FEST, SHOWCASE, LEAGUE_MATCH, FLEX_MATCH, FRIENDLY_MATCH]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("match_type_id", "rated", "expected"),
    [
        (None, False, EVERY),
        (None, True, [FEST]),
        ([LEAGUE, FLEX], False, [LEAGUE_MATCH, FLEX_MATCH]),
        ([LEAGUE, FLEX], True, [FEST, LEAGUE_MATCH, FLEX_MATCH]),
        (LEAGUE, True, [FEST, LEAGUE_MATCH]),
        # A match that is both a wanted type and a rated event is one match.
        (TOURNAMENT, True, [FEST, SHOWCASE]),
    ],
)
def test_the_two_selectors_are_a_union(match_type_id, rated, expected):
    assert [m for m in EVERY if match_in_competitions(m, match_type_id, rated)] == expected


@pytest.mark.unit
def test_player_totals_include_fest_but_not_the_showcase():
    rows = [
        {"played": True, "goals": goals, "match": {**match, "match_status": "completed"}}
        for goals, match in ((1, LEAGUE_MATCH), (2, FEST), (4, SHOWCASE))
    ]
    client = MagicMock()
    chain = client.table.return_value.select.return_value.eq.return_value.eq.return_value
    chain.execute.return_value = MagicMock(data=rows)
    dao = PlayerStatsDAO.__new__(PlayerStatsDAO)
    dao.client = client

    stats = dao.get_player_season_stats(1, 7, match_type_id=[LEAGUE, FLEX], rated_tournaments=True)

    assert (stats["games_played"], stats["total_goals"]) == (2, 3)


@pytest.mark.unit
@pytest.mark.parametrize("method", ["get_player_season_stats", "get_team_stats"])
def test_the_cache_key_names_the_flag(method):
    """Or a League + Flex board is served to someone who asked for the events too."""
    source = inspect.getsource(PlayerStatsDAO).split(f"def {method}(")[0]
    assert ":rt{rated_tournaments}" in source[source.rindex("@dao_cache") :]
