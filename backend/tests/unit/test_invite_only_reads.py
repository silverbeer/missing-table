"""Reads of club, team, player and match data need a login (SB-1768).

MT is invite-only. These routes used to resolve the viewer optionally and
served logged-out callers; now a missing token is 401, and a hidden tournament
or league is 404 to a viewer who cannot see it — the same as one that does not
exist, so an id reveals nothing the list does not.

The real app, with the DAOs mocked: no database.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from dao.tournament_dao import tournament_visible

FAN = {"user_id": "fan-1", "username": "fan", "role": "team-fan", "is_test": False}
TEST_USER = {"user_id": "tester", "username": "tester", "role": "team-fan", "is_test": True}
ADMIN = {"user_id": "admin-1", "username": "admin", "role": "admin", "is_test": False}

ROUTES = [
    ("/api/divisions/available", {"league_id": 1}),
    ("/api/leagues", {}),
    ("/api/leagues/available", {}),
    ("/api/leagues/1", {}),
    ("/api/roster/1/stats", {"season_id": 1}),
    ("/api/teams/1/stats", {"season_id": 1}),
    ("/api/tournaments", {}),
    ("/api/tournaments/1", {}),
    ("/api/tournaments/1/matches", {}),
    ("/api/tournaments/1/filters", {}),
    ("/api/tournaments/1/motd", {}),
    ("/api/tournaments/1/teams", {"q": "ifa"}),
    ("/api/tournaments/1/conference-standings", {"league": "homegrown"}),
    ("/api/tournaments/1/brackets", {}),
    ("/api/qop-rankings", {"division_id": 1, "age_group_id": 1}),
]

MOCKED_DAOS = (
    "league_dao",
    "match_dao",
    "match_type_dao",
    "roster_dao",
    "player_stats_dao",
    "team_dao",
    "tournament_dao",
    "motw_dao",
    "motd_dao",
)


@pytest.fixture
def app_module():
    import app as app_module

    app_module.app.dependency_overrides.clear()
    patches = [patch.object(app_module, name, MagicMock()) for name in MOCKED_DAOS]
    # Routes that cache outside a DAO (qop) must not write to a developer's Redis.
    patches.append(patch("dao.base_dao.get_redis_client", return_value=None))
    for p in patches:
        p.start()
    yield app_module
    for p in patches:
        p.stop()
    app_module.app.dependency_overrides.clear()


def _sign_in(app_module, user):
    from auth import get_current_user_required

    app_module.app.dependency_overrides[get_current_user_required] = lambda: user


@pytest.mark.unit
class TestLoginRequired:
    @pytest.mark.parametrize(("path", "params"), ROUTES)
    def test_anonymous_is_401(self, app_module, path, params):
        r = TestClient(app_module.app).get(path, params=params)
        assert r.status_code == 401
        assert r.json() == {"detail": "Not authenticated"}

    @pytest.mark.parametrize(("path", "params"), ROUTES)
    def test_a_bad_token_is_401(self, app_module, path, params):
        r = TestClient(app_module.app).get(path, params=params, headers={"Authorization": "Bearer not-a-token"})
        assert r.status_code == 401

    @pytest.mark.parametrize(("path", "params"), ROUTES)
    def test_logged_in_is_not_401(self, app_module, path, params):
        _sign_in(app_module, FAN)
        # Mocked DAOs may not serialise; all this pins is that auth let it through.
        r = TestClient(app_module.app, raise_server_exceptions=False).get(path, params=params)
        assert r.status_code != 401


@pytest.mark.unit
class TestTournamentVisibleRule:
    @pytest.mark.parametrize(
        ("row", "include_test", "is_admin", "visible"),
        [
            # A real user: only active, real tournaments.
            ({"is_active": True, "is_test": False}, False, False, True),
            ({"is_active": False, "is_test": False}, False, False, False),
            ({"is_active": True, "is_test": True}, False, False, False),
            ({"is_active": False, "is_test": True}, False, False, False),
            # A test user: include_test waives only the is_test check.
            ({"is_active": True, "is_test": True}, True, False, True),
            ({"is_active": False, "is_test": False}, True, False, False),
            ({"is_active": False, "is_test": True}, True, False, False),
            # An admin: every tournament, inactive drafts included.
            ({"is_active": False, "is_test": False}, True, True, True),
            ({"is_active": False, "is_test": True}, True, True, True),
            (None, False, False, False),
            (None, True, False, False),
            (None, True, True, False),
        ],
    )
    def test_rule(self, row, include_test, is_admin, visible):
        assert tournament_visible(row, include_test, is_admin=is_admin) is visible


INACTIVE_TOURNAMENT = {"id": 1, "is_active": False, "is_test": False}
ACTIVE_TEST_TOURNAMENT = {"id": 1, "is_active": True, "is_test": True}
HIDDEN_TOURNAMENTS = [
    pytest.param(INACTIVE_TOURNAMENT, id="inactive"),
    pytest.param(ACTIVE_TEST_TOURNAMENT, id="test"),
]
TOURNAMENT_ROUTES = [
    "/api/tournaments/1",
    "/api/tournaments/1/matches",
    "/api/tournaments/1/filters",
    "/api/tournaments/1/motd",
    "/api/tournaments/1/teams",
    "/api/tournaments/1/conference-standings?league=homegrown",
    "/api/tournaments/1/brackets",
]


def _hidden_tournament(app_module, row):
    dao = app_module.tournament_dao
    dao.get_tournament_visibility.return_value = row
    dao.get_tournament_by_id.return_value = {"id": 1, "name": "Cup", "age_groups": [], "matches": []}
    dao.get_tournament_matches.return_value = {"matches": [], "total": 0, "limit": 200, "offset": 0}
    dao.get_tournament_filters.return_value = {"facets_available": True, "age_groups": [], "groups": []}
    dao.search_tournament_teams.return_value = []
    dao.get_tournament_brackets.return_value = []
    dao.get_conference_standings.return_value = {"league": "homegrown", "conferences": [], "coverage": {}}
    app_module.motd_dao.list_for_tournament.return_value = []


@pytest.mark.unit
class TestHiddenTournament:
    @pytest.mark.parametrize("row", HIDDEN_TOURNAMENTS)
    @pytest.mark.parametrize("path", TOURNAMENT_ROUTES)
    def test_is_404_for_a_real_user(self, app_module, path, row):
        _hidden_tournament(app_module, row)
        _sign_in(app_module, FAN)
        r = TestClient(app_module.app).get(path)
        assert r.status_code == 404
        assert r.json() == {"detail": "Tournament not found"}

    @pytest.mark.parametrize("row", HIDDEN_TOURNAMENTS)
    @pytest.mark.parametrize("path", TOURNAMENT_ROUTES)
    def test_is_200_for_admins(self, app_module, path, row):
        _hidden_tournament(app_module, row)
        _sign_in(app_module, ADMIN)
        assert TestClient(app_module.app).get(path).status_code == 200

    @pytest.mark.parametrize("path", TOURNAMENT_ROUTES)
    def test_an_active_test_tournament_is_200_for_a_test_user(self, app_module, path):
        _hidden_tournament(app_module, ACTIVE_TEST_TOURNAMENT)
        _sign_in(app_module, TEST_USER)
        assert TestClient(app_module.app).get(path).status_code == 200

    @pytest.mark.parametrize("path", TOURNAMENT_ROUTES)
    def test_an_inactive_tournament_is_404_for_a_test_user(self, app_module, path):
        # A test user sees the TSC test world, not an admin's unpublished drafts.
        _hidden_tournament(app_module, INACTIVE_TOURNAMENT)
        _sign_in(app_module, TEST_USER)
        r = TestClient(app_module.app).get(path)
        assert r.status_code == 404
        assert r.json() == {"detail": "Tournament not found"}

    @pytest.mark.parametrize("tournament_id", [0, -1, 2_147_483_648, 99_999_999_999])
    @pytest.mark.parametrize("suffix", ["", "/matches", "/filters", "/motd", "/teams"])
    def test_an_id_outside_int4_is_404_without_a_query(self, app_module, suffix, tournament_id):
        _hidden_tournament(app_module, None)
        _sign_in(app_module, ADMIN)
        r = TestClient(app_module.app).get(f"/api/tournaments/{tournament_id}{suffix}")
        assert r.status_code == 404
        assert r.json() == {"detail": "Tournament not found"}
        app_module.tournament_dao.get_tournament_visibility.assert_not_called()

    @pytest.mark.parametrize("path", TOURNAMENT_ROUTES)
    def test_unknown_is_the_same_404(self, app_module, path):
        _hidden_tournament(app_module, None)
        _sign_in(app_module, ADMIN)
        r = TestClient(app_module.app).get(path)
        assert r.status_code == 404
        assert r.json() == {"detail": "Tournament not found"}

    @pytest.mark.parametrize("path", TOURNAMENT_ROUTES)
    def test_a_lookup_failure_is_500_with_a_generic_message(self, app_module, path):
        _hidden_tournament(app_module, None)
        app_module.tournament_dao.get_tournament_visibility.side_effect = RuntimeError("db-host.internal refused")
        _sign_in(app_module, FAN)
        r = TestClient(app_module.app).get(path)
        assert r.status_code == 500
        assert "db-host" not in r.text


@pytest.mark.unit
class TestTestLeague:
    LEAGUE = {"id": 1, "name": "ZZ Test League", "is_active": True, "is_test": True}

    def test_is_404_for_a_real_user(self, app_module):
        app_module.league_dao.get_league_by_id.return_value = self.LEAGUE
        _sign_in(app_module, FAN)
        r = TestClient(app_module.app).get("/api/leagues/1")
        assert r.status_code == 404
        assert r.json() == {"detail": "League not found"}

    @pytest.mark.parametrize("viewer", [ADMIN, TEST_USER], ids=["admin", "test-user"])
    def test_is_200_for_admins_and_test_users(self, app_module, viewer):
        app_module.league_dao.get_league_by_id.return_value = self.LEAGUE
        _sign_in(app_module, viewer)
        r = TestClient(app_module.app).get("/api/leagues/1")
        assert r.status_code == 200
        assert r.json()["id"] == 1

    def test_a_real_league_is_200_for_a_real_user(self, app_module):
        app_module.league_dao.get_league_by_id.return_value = {**self.LEAGUE, "is_test": False}
        _sign_in(app_module, FAN)
        assert TestClient(app_module.app).get("/api/leagues/1").status_code == 200

    def test_a_lookup_failure_is_500_not_404(self, app_module):
        app_module.league_dao.get_league_by_id.side_effect = RuntimeError("db-host.internal refused")
        _sign_in(app_module, FAN)
        r = TestClient(app_module.app).get("/api/leagues/1")
        assert r.status_code == 500
        assert "db-host" not in r.text

    @pytest.mark.parametrize("league_id", [0, 2_147_483_648])
    def test_an_id_outside_int4_is_404_without_a_query(self, app_module, league_id):
        _sign_in(app_module, FAN)
        r = TestClient(app_module.app).get(f"/api/leagues/{league_id}")
        assert r.status_code == 404
        app_module.league_dao.get_league_by_id.assert_not_called()
