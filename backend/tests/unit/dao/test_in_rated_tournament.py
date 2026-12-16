"""A match says whether its tournament counts in the MT Power Rating (SB-2186).

The Fixtures "Power Rating" chip is League + Flex + the tournaments flagged
counts_for_power_rating (SB-2141). The flag lives on the tournament, so the
match lists embed it and flatten it to `in_rated_tournament`.
"""

from dao.match_dao import _flatten_match, _in_rated_tournament


def _row(**overrides) -> dict:
    """A scraped league fixture with no tournament: the default case."""
    row = {
        "id": 1,
        "match_date": "2026-12-05",
        "home_team_id": 10,
        "away_team_id": 11,
        "home_score": 2,
        "away_score": 1,
        "season_id": 184,
        "age_group_id": 4,
        "match_type_id": 1,
        "created_at": "2026-12-01T00:00:00Z",
        "updated_at": "2026-12-01T00:00:00Z",
        "tournament_id": None,
        "tournament": None,
    }
    row.update(overrides)
    return row


def test_a_league_match_is_not_in_a_rated_tournament():
    assert _in_rated_tournament(_row()) is False


def test_a_match_in_a_rated_tournament_is_marked():
    row = _row(tournament_id=9, tournament={"id": 9, "counts_for_power_rating": True})
    assert _in_rated_tournament(row) is True


def test_an_unrated_showcase_is_not_marked():
    row = _row(tournament_id=8, tournament={"id": 8, "counts_for_power_rating": False})
    assert _in_rated_tournament(row) is False


def test_a_select_without_the_embed_reads_as_not_rated():
    row = _row(tournament_id=9)
    del row["tournament"]
    assert _in_rated_tournament(row) is False


def test_the_flatten_carries_the_flag_and_the_tournament_id():
    flat = _flatten_match(_row(tournament_id=9, tournament={"id": 9, "counts_for_power_rating": True}))
    assert flat["tournament_id"] == 9
    assert flat["in_rated_tournament"] is True
