"""Prod test-partition visibility (SB-85, Phase 1).

Verifies the is_test partition on the list endpoints and their by-id reads:
  GET /api/tournaments, /api/tournaments/{id}
  GET /api/leagues, /api/leagues/{id}

A test-flagged league / tournament must be hidden from real (non-test,
non-admin) viewers, and visible to test users + admins. Anonymous callers get
401 from all of them (SB-1768: MT is invite-only); an inactive or test
tournament, and a test league, is 404 by id for a real viewer.

The viewer is controlled by overriding get_current_user_required (the same
dependency the endpoints depend on) — no real tokens needed. The DB rows are
real (seeded with is_test) so the DAO's WHERE filter is exercised for real.

Requires local Supabase. Skips cleanly if unreachable.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app import app
from auth import get_current_user_required
from dao.base_dao import clear_cache

pytestmark = [pytest.mark.integration, pytest.mark.backend, pytest.mark.database]


def _admin_client():
    from supabase import create_client

    url = os.getenv("SUPABASE_URL", "http://127.0.0.1:55321")
    if not ("127.0.0.1" in url or "localhost" in url):
        pytest.skip(f"Refusing to run destructive test against non-local Supabase: {url}")
    key = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not key:
        pytest.skip("SUPABASE_SERVICE_KEY not set — cannot run test-partition test")
    return create_client(url, key)


def _unique(label: str) -> str:
    return f"{label}-{uuid.uuid4().hex[:8]}"


@pytest.fixture
def world():
    """Seed a test-flagged league + tournament and a real (control) pair."""
    admin = _admin_client()
    try:
        admin.table("leagues").select("id").limit(1).execute()
    except Exception:  # pragma: no cover - infra guard
        pytest.skip("Local Supabase not reachable")

    test_league = admin.table("leagues").insert(
        {"name": _unique("ZZ Test League"), "is_active": True, "is_test": True}
    ).execute().data[0]
    real_league = admin.table("leagues").insert(
        {"name": _unique("ZZ Real League"), "is_active": True, "is_test": False}
    ).execute().data[0]

    today = datetime.now(UTC).date().isoformat()
    # tournaments.season_id became NOT NULL in 20260709000000_add_tournament_season.sql,
    # which landed after this fixture was written — the inserts below failed until it
    # was supplied.
    season_rows = admin.table("seasons").select("id").order("id").limit(1).execute().data
    if not season_rows:
        pytest.skip("No seasons in the local DB; seed it first")
    season_id = season_rows[0]["id"]

    test_tourney = admin.table("tournaments").insert(
        {"name": _unique("ZZ Test Cup"), "start_date": today, "season_id": season_id,
         "is_active": True, "is_test": True}
    ).execute().data[0]
    real_tourney = admin.table("tournaments").insert(
        {"name": _unique("ZZ Real Cup"), "start_date": today, "season_id": season_id,
         "is_active": True, "is_test": False}
    ).execute().data[0]
    inactive_tourney = admin.table("tournaments").insert(
        {"name": _unique("ZZ Inactive Cup"), "start_date": today, "season_id": season_id,
         "is_active": False, "is_test": False}
    ).execute().data[0]

    # Raw inserts above bypass the DAO's invalidates_cache, so stale cached
    # lists could hide the just-seeded rows. Bust both.
    clear_cache("mt:dao:leagues:*")
    clear_cache("mt:dao:tournaments:*")

    yield {
        "test_league": test_league,
        "real_league": real_league,
        "test_tourney": test_tourney,
        "real_tourney": real_tourney,
        "inactive_tourney": inactive_tourney,
    }

    def _safe(fn):
        try:
            fn()
        except Exception:  # pragma: no cover
            pass

    _safe(lambda: admin.table("tournaments").delete().eq("id", test_tourney["id"]).execute())
    _safe(lambda: admin.table("tournaments").delete().eq("id", real_tourney["id"]).execute())
    _safe(lambda: admin.table("tournaments").delete().eq("id", inactive_tourney["id"]).execute())
    _safe(lambda: admin.table("leagues").delete().eq("id", test_league["id"]).execute())
    _safe(lambda: admin.table("leagues").delete().eq("id", real_league["id"]).execute())


# Viewer fixtures injected via dependency override.
_REAL_FAN = {"user_id": "real", "role": "team-fan", "is_test": False}
_TEST_USER = {"user_id": "tester", "role": "team-fan", "is_test": True}
_ADMIN = {"user_id": "admin", "role": "admin", "is_test": False}


def _as(viewer):
    """Context: run the TestClient with get_current_user_required → viewer."""
    app.dependency_overrides[get_current_user_required] = lambda: viewer
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _ids(rows):
    return {r["id"] for r in rows}


class TestAnonymous:
    @pytest.mark.parametrize("path", ["/api/tournaments", "/api/leagues"])
    def test_anonymous_is_401(self, world, path):
        app.dependency_overrides.clear()
        assert TestClient(app).get(path).status_code == 401

    def test_anonymous_is_401_by_id(self, world):
        app.dependency_overrides.clear()
        with TestClient(app) as client:
            assert client.get(f"/api/tournaments/{world['real_tourney']['id']}").status_code == 401
            assert client.get(f"/api/leagues/{world['real_league']['id']}").status_code == 401


class TestTournamentPartition:
    def test_real_users_dont_see_test_tournament(self, world):
        with _as(_REAL_FAN) as client:
            ids = _ids(client.get("/api/tournaments").json())
        assert world["real_tourney"]["id"] in ids
        assert world["test_tourney"]["id"] not in ids

    def test_test_user_and_admin_see_test_tournament(self, world):
        for viewer in (_TEST_USER, _ADMIN):
            with _as(viewer) as client:
                ids = _ids(client.get("/api/tournaments").json())
            assert world["real_tourney"]["id"] in ids
            assert world["test_tourney"]["id"] in ids, f"viewer={viewer}"

    @pytest.mark.parametrize("key", ["test_tourney", "inactive_tourney"])
    def test_hidden_tournament_by_id_is_404_for_a_real_user(self, world, key):
        with _as(_REAL_FAN) as client:
            resp = client.get(f"/api/tournaments/{world[key]['id']}")
        assert resp.status_code == 404
        assert resp.json() == {"detail": "Tournament not found"}

    @pytest.mark.parametrize("key", ["test_tourney", "inactive_tourney"])
    def test_hidden_tournament_by_id_is_200_for_admin(self, world, key):
        with _as(_ADMIN) as client:
            resp = client.get(f"/api/tournaments/{world[key]['id']}")
        assert resp.status_code == 200
        assert resp.json()["id"] == world[key]["id"]

    def test_real_tournament_by_id_is_200_for_a_real_user(self, world):
        with _as(_REAL_FAN) as client:
            assert client.get(f"/api/tournaments/{world['real_tourney']['id']}").status_code == 200


class TestLeaguePartition:
    def test_real_users_dont_see_test_league(self, world):
        with _as(_REAL_FAN) as client:
            ids = _ids(client.get("/api/leagues").json())
        assert world["real_league"]["id"] in ids
        assert world["test_league"]["id"] not in ids

    def test_test_league_by_id_is_404_for_a_real_user(self, world):
        with _as(_REAL_FAN) as client:
            assert client.get(f"/api/leagues/{world['test_league']['id']}").status_code == 404

    def test_test_league_by_id_is_200_for_admin(self, world):
        with _as(_ADMIN) as client:
            assert client.get(f"/api/leagues/{world['test_league']['id']}").status_code == 200

    def test_test_user_and_admin_see_test_league(self, world):
        for viewer in (_TEST_USER, _ADMIN):
            with _as(viewer) as client:
                ids = _ids(client.get("/api/leagues").json())
            assert world["real_league"]["id"] in ids
            assert world["test_league"]["id"] in ids, f"viewer={viewer}"
