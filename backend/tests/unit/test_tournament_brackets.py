"""A tournament's knockout brackets (SB-1986): the pure listing, the DAO and the endpoint."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from dao.tournament_brackets import build_bracket_options

pytestmark = [pytest.mark.unit, pytest.mark.backend]

U16, U17 = 4, 5


def row(mid, home, away, round_key, group, age=U17, **over):
    return {
        "id": mid,
        "match_date": "2026-12-03",
        "age_group_id": age,
        "home_team_id": home,
        "away_team_id": away,
        "home_age_group_id": None,
        "away_age_group_id": None,
        "tournament_round": round_key,
        "tournament_group": group,
        **over,
    }


AD_A = "AD · Cup Bracket A"
AD_B = "AD · Cup Bracket B"
GA_C = "GA Cup Qualifier Bracket C"


class TestBuildBracketOptions:
    def test_no_matches_is_no_brackets(self):
        assert build_bracket_options([]) == []

    def test_a_showcase_or_group_stage_is_not_a_bracket(self):
        rows = [row(1, 1, 2, "showcase", "AD · Cup Showcase"), row(2, 1, 3, "group_stage", "Showcase · Group A")]
        assert build_bracket_options(rows) == []

    def test_one_bracket_per_age_and_group_with_its_rounds_in_order(self):
        rows = [
            row(3, 1, 3, "final", AD_A),
            row(1, 1, 2, "round_of_16", AD_A),
            row(2, 3, 4, "semifinal", AD_A),
            row(4, 5, 6, "round_of_16", AD_B),
        ]
        out = build_bracket_options(rows)
        assert [o["group"] for o in out] == [AD_A, AD_B]
        a = out[0]
        assert a["rounds"] == ["round_of_16", "semifinal", "final"]
        assert a["first_round"] == "round_of_16"
        assert a["matches"] == 3
        assert a["team_ids"] == [1, 2, 3, 4]

    def test_the_same_group_name_at_two_ages_is_two_brackets(self):
        rows = [row(1, 1, 2, "round_of_16", AD_A, age=U16), row(2, 3, 4, "round_of_16", AD_A, age=U17)]
        assert [(o["age_group_id"], o["group"]) for o in build_bracket_options(rows)] == [(U16, AD_A), (U17, AD_A)]

    def test_a_knockout_match_with_no_group_is_left_out(self):
        assert build_bracket_options([row(1, 1, 2, "final", None), row(2, 1, 2, "final", "  ")]) == []

    def test_brackets_order_naturally(self):
        rows = [
            row(i, i, i + 100, "round_of_16", f"GA Cup Qualifier Bracket {c}", age=U16) for i, c in enumerate("DBCA")
        ]
        assert [o["group"][-1] for o in build_bracket_options(rows)] == list("ABCD")

    def test_third_place_counts_as_a_knockout_round(self):
        out = build_bracket_options([row(1, 1, 2, "third_place", GA_C, age=U16)])
        assert out[0]["rounds"] == ["third_place"]


class TestDao:
    def test_reads_the_cached_side_rows(self):
        from dao.tournament_dao import TournamentDAO

        dao = TournamentDAO.__new__(TournamentDAO)
        dao._tournament_side_rows = MagicMock(return_value=[row(1, 1, 2, "final", AD_A)])
        out = dao.get_tournament_brackets(9, age_group_id=U17)
        dao._tournament_side_rows.assert_called_once_with(9, U17, False)
        assert out[0]["group"] == AD_A


REAL_FAN = {"id": "u0", "role": "team-fan", "is_test": False}
PATH = "/api/tournaments/9/brackets"


@pytest.fixture
def client():
    import app as app_module
    from auth import get_current_user_required

    mock = MagicMock()
    mock.get_tournament_visibility.return_value = {"id": 9, "is_active": True, "is_test": False}
    mock.get_tournament_brackets.return_value = [{"group": AD_A}]
    app_module.app.dependency_overrides[get_current_user_required] = lambda: REAL_FAN
    with patch.object(app_module, "tournament_dao", mock):
        yield TestClient(app_module.app), mock
    app_module.app.dependency_overrides.clear()


class TestEndpoint:
    def test_age_group_reaches_the_dao(self, client):
        http, mock = client
        r = http.get(PATH, params={"age_group_id": "5"})
        assert r.status_code == 200
        assert r.json() == {"brackets": [{"group": AD_A}]}
        mock.get_tournament_brackets.assert_called_once_with(9, age_group_id=5, include_test=False)

    def test_an_age_group_that_is_not_an_id_is_no_brackets(self, client):
        http, mock = client
        assert http.get(PATH, params={"age_group_id": "U17"}).json() == {"brackets": []}
        mock.get_tournament_brackets.assert_not_called()

    def test_unknown_tournament_is_404(self, client):
        http, mock = client
        mock.get_tournament_visibility.return_value = None
        assert http.get(PATH).status_code == 404

    def test_a_database_error_is_a_generic_500(self, client):
        http, mock = client
        mock.get_tournament_brackets.side_effect = RuntimeError("db-host.internal refused")
        r = http.get(PATH)
        assert r.status_code == 500
        assert "db-host" not in r.text

    def test_anonymous_is_401(self):
        import app as app_module

        app_module.app.dependency_overrides.clear()
        assert TestClient(app_module.app).get(PATH).status_code == 401
