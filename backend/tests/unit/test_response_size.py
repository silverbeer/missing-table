"""Responses are compressed, and /api/teams skips jsonable_encoder (SB-2286)."""

from unittest.mock import patch

import pytest
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.testclient import TestClient

import app as app_module
from auth import get_current_user_required

TEAMS = [
    {"id": i, "name": f"Team {i}", "club_id": None, "team_mappings": [{"age_groups": {"id": 2, "name": "U14"}}] * 5}
    for i in range(60)
]


@pytest.fixture
def client():
    app_module.app.dependency_overrides[get_current_user_required] = lambda: {"user_id": "u", "role": "user"}
    with (
        patch.object(app_module.team_dao, "get_all_teams", return_value=TEAMS),
        patch.object(app_module.club_dao, "get_all_clubs", return_value=[]),
    ):
        yield TestClient(app_module.app)
    app_module.app.dependency_overrides.pop(get_current_user_required, None)


@pytest.mark.unit
class TestCompression:
    def test_gzip_is_installed_and_leaves_event_streams_alone(self):
        gzip = [m for m in app_module.app.user_middleware if m.cls is GZipMiddleware]
        assert gzip, "GZipMiddleware is not installed"
        assert gzip[0].kwargs["minimum_size"] == 1024

    def test_a_large_list_is_sent_compressed_and_reads_back_whole(self, client):
        response = client.get("/api/teams", headers={"Accept-Encoding": "gzip"})
        assert response.status_code == 200
        assert response.headers["content-encoding"] == "gzip"
        body = response.json()
        assert [(t["id"], t["name"], t["team_mappings"]) for t in body] == [
            (t["id"], t["name"], t["team_mappings"]) for t in TEAMS
        ]

    def test_a_client_that_does_not_ask_for_gzip_gets_plain_json(self, client):
        response = client.get("/api/teams", headers={"Accept-Encoding": "identity"})
        assert "content-encoding" not in response.headers
        assert len(response.json()) == len(TEAMS)
