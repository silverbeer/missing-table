"""The club on each team from GET /api/teams, for the team pickers (SB-2230)."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from dao.team_dao import with_club

CLUBS = [{"id": 1, "name": "IFA", "logo_url": "https://x/ifa.png", "city": "Boston"}]


@pytest.mark.unit
class TestWithClub:
    def test_adds_the_name_and_crest(self):
        [team] = with_club([{"id": 19, "name": "IFA Red", "club_id": 1}], CLUBS)
        assert team["club"] == {"id": 1, "name": "IFA", "logo_url": "https://x/ifa.png"}

    @pytest.mark.parametrize("team", [{"id": 2}, {"id": 2, "club_id": None}, {"id": 2, "club_id": 99}])
    def test_no_club_is_none(self, team):
        assert with_club([team], CLUBS)[0]["club"] is None

    def test_leaves_the_cached_rows_alone(self):
        cached = [{"id": 19, "club_id": 1}]
        with_club(cached, CLUBS)
        assert cached == [{"id": 19, "club_id": 1}]


@pytest.mark.unit
def test_the_endpoint_sends_the_club():
    from app import app, get_current_user_required

    app.dependency_overrides[get_current_user_required] = lambda: {"user_id": "u", "role": "admin"}
    try:
        with (
            patch("app.team_dao", autospec=True) as team_dao,
            patch("app.club_dao", autospec=True) as club_dao,
        ):
            team_dao.get_all_teams.return_value = [{"id": 19, "name": "IFA Red", "club_id": 1}]
            club_dao.get_all_clubs.return_value = CLUBS
            response = TestClient(app).get("/api/teams")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()[0]["club"]["name"] == "IFA"
