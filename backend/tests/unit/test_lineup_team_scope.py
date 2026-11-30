"""Saving a lineup is scoped to the teams the caller manages (SB-1915).

`require_match_management_permission` checks the role only, so any club or
team manager could overwrite any team's lineup. The SB-1802 matrix applies.
"""

from contextlib import contextmanager
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

OWN_TEAM, OTHER_TEAM = 1, 2
OWN_CLUB, OTHER_CLUB = 10, 20
TEAM_CLUBS = {OWN_TEAM: OWN_CLUB, OTHER_TEAM: OTHER_CLUB}
MATCH = 501

USERS = {
    "admin": {"role": "admin", "id": "u-admin", "user_id": "u-admin", "username": "admin"},
    "team manager": {"role": "team-manager", "team_id": OWN_TEAM, "id": "u-tm", "user_id": "u-tm", "username": "tm"},
    "club manager": {"role": "club_manager", "club_id": OWN_CLUB, "id": "u-cm", "user_id": "u-cm", "username": "cm"},
}

MATRIX = [
    ("admin", OWN_TEAM, True),
    ("admin", OTHER_TEAM, True),
    ("team manager", OWN_TEAM, True),
    ("team manager", OTHER_TEAM, False),
    ("club manager", OWN_TEAM, True),
    ("club manager", OTHER_TEAM, False),
]

BODY = {"formation_name": "4-3-3", "positions": [{"player_id": 7, "position": "GK"}]}


@contextmanager
def _client(user: dict):
    from app import app
    from auth import get_current_user_required

    app.dependency_overrides[get_current_user_required] = lambda: user
    with (
        patch("app.auth_manager._get_team_club_id", side_effect=TEAM_CLUBS.get),
        patch("app.lineup_dao") as lineup_dao,
        patch("app.match_dao") as match_dao,
    ):
        lineup_dao.save_lineup.return_value = {"id": 1, "formation_name": "4-3-3", "positions": []}
        match_dao.get_match_by_id.return_value = None
        try:
            yield TestClient(app), lineup_dao
        finally:
            app.dependency_overrides.clear()


@pytest.mark.unit
@pytest.mark.parametrize(("who", "team", "allowed"), MATRIX)
def test_lineup_save_is_scoped_to_managed_teams(who, team, allowed):
    with _client(USERS[who]) as (client, lineup_dao):
        resp = client.put(f"/api/matches/{MATCH}/lineup/{team}", json=BODY)
    if allowed:
        assert resp.status_code == 200, resp.text
        lineup_dao.save_lineup.assert_called_once()
    else:
        assert resp.status_code == 403
        lineup_dao.save_lineup.assert_not_called()


@pytest.mark.unit
def test_a_fan_cannot_save_a_lineup():
    fan = {"role": "team-fan", "id": "u-fan", "user_id": "u-fan", "username": "fan"}
    with _client(fan) as (client, lineup_dao):
        resp = client.put(f"/api/matches/{MATCH}/lineup/{OWN_TEAM}", json=BODY)
    assert resp.status_code == 403
    lineup_dao.save_lineup.assert_not_called()
