"""Tournament Match of the Day endpoints (SB-1559), one pick per age group (SB-1750) and stage (SB-1927).

The real app with auth overridden and motd_dao mocked: these pin the status
codes — 200 with null for an unpicked slot, 400 for a pick that cannot be true,
404 for an unknown match — without a database.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

ADMIN = {"user_id": "admin-1", "username": "admin", "role": "admin"}
# Reads need a login (SB-1768); a real fan never sees the test partition.
FAN = {"user_id": "fan-1", "username": "fan", "role": "team-fan", "is_test": False}
VISIBLE = {"id": 12, "is_active": True, "is_test": False}
PICK = {"tournament_id": 12, "match_date": "2026-12-04", "age_group_id": 3, "match": {"id": 501}, "reasons": None}
U16_PICK = {**PICK, "age_group_id": 4, "match": {"id": 502}}
# SB-1927: one age group, two stages on the same day.
U16_SHOWCASE = {**U16_PICK, "stage": "showcase", "match": {"id": 503}}
U16_AD_CUP = {**U16_PICK, "stage": "ad_cup", "match": {"id": 504}}
AGENT = {"user_id": None, "role": "service_account", "service_name": "motd-agent", "permissions": ["manage_motd"]}


@pytest.fixture
def client():
    import app as app_module
    from auth import get_current_user_required, require_admin, require_motd_editor

    dao = MagicMock()
    app_module.app.dependency_overrides[require_admin] = lambda: ADMIN
    app_module.app.dependency_overrides[require_motd_editor] = lambda: ADMIN
    app_module.app.dependency_overrides[get_current_user_required] = lambda: FAN
    with (
        patch.object(app_module, "motd_dao", dao),
        patch.object(app_module.tournament_dao, "get_tournament_visibility", return_value=VISIBLE),
    ):
        yield TestClient(app_module.app), dao
    app_module.app.dependency_overrides.clear()


@pytest.mark.unit
class TestRead:
    def test_an_unpicked_day_is_200_with_null(self, client):
        http, dao = client
        dao.list_for_day.return_value = []
        r = http.get("/api/tournaments/12/motd", params={"date": "2026-12-04"})
        assert r.status_code == 200
        assert r.json() == {"tournament_id": 12, "match_date": "2026-12-04", "motd": None, "picks": []}

    def test_a_single_age_tournament_reads_its_day_without_an_age_group(self, client):
        # The legacy call: one pick that day, and `motd` is it.
        http, dao = client
        dao.list_for_day.return_value = [PICK]
        r = http.get("/api/tournaments/12/motd", params={"date": "2026-12-04"})
        assert r.status_code == 200
        assert r.json()["motd"] == PICK
        assert r.json()["picks"] == [PICK]

    def test_an_age_group_gets_its_own_pick(self, client):
        http, dao = client
        dao.list_for_day.return_value = [PICK, U16_PICK]
        r = http.get("/api/tournaments/12/motd", params={"date": "2026-12-04", "age_group_id": 4})
        assert r.json()["motd"] == U16_PICK
        assert r.json()["picks"] == [PICK, U16_PICK]

    def test_an_age_group_with_no_pick_is_200_with_null_not_another_ages_pick(self, client):
        http, dao = client
        dao.list_for_day.return_value = [PICK]
        r = http.get("/api/tournaments/12/motd", params={"date": "2026-12-04", "age_group_id": 4})
        assert r.status_code == 200
        assert r.json()["motd"] is None

    def test_without_a_date_lists_every_pick(self, client):
        http, dao = client
        dao.list_for_tournament.return_value = [PICK, U16_PICK]
        r = http.get("/api/tournaments/12/motd")
        assert r.status_code == 200
        assert r.json()["picks"] == [PICK, U16_PICK]

    def test_without_a_date_an_age_group_narrows_the_list(self, client):
        http, dao = client
        dao.list_for_tournament.return_value = [PICK, U16_PICK]
        r = http.get("/api/tournaments/12/motd", params={"age_group_id": 4})
        assert r.json()["picks"] == [U16_PICK]

    def test_a_stage_gets_its_own_pick_within_the_age_group(self, client):
        http, dao = client
        dao.list_for_day.return_value = [U16_SHOWCASE, U16_AD_CUP]
        r = http.get("/api/tournaments/12/motd", params={"date": "2026-12-04", "age_group_id": 4, "stage": "ad_cup"})
        assert r.json()["motd"] == U16_AD_CUP
        assert r.json()["picks"] == [U16_SHOWCASE, U16_AD_CUP]

    def test_a_stage_with_no_pick_is_200_with_null_not_another_stages_pick(self, client):
        http, dao = client
        dao.list_for_day.return_value = [U16_SHOWCASE]
        r = http.get("/api/tournaments/12/motd", params={"date": "2026-12-04", "age_group_id": 4, "stage": "ad_cup"})
        assert r.status_code == 200
        assert r.json()["motd"] is None

    def test_without_a_date_a_stage_narrows_the_list(self, client):
        http, dao = client
        dao.list_for_tournament.return_value = [PICK, U16_SHOWCASE, U16_AD_CUP]
        r = http.get("/api/tournaments/12/motd", params={"stage": "showcase"})
        assert r.json()["picks"] == [U16_SHOWCASE]

    def test_a_bad_date_is_400(self, client):
        http, _ = client
        assert http.get("/api/tournaments/12/motd", params={"date": "Dec 4"}).status_code == 400

    def test_real_viewers_never_see_test_matches(self, client):
        http, dao = client
        dao.list_for_day.return_value = []
        http.get("/api/tournaments/12/motd", params={"date": "2026-12-04"})
        assert dao.list_for_day.call_args.kwargs["include_test"] is False


@pytest.mark.unit
class TestSet:
    def test_sets_the_pick_with_reasons_and_provenance(self, client):
        http, dao = client
        dao.set_for_match.return_value = PICK
        body = {"match_id": 501, "blurb": "Big one", "reasons": [{"text": "1st vs 2nd", "kind": "table"}]}
        r = http.post("/api/admin/tournaments/12/motd", json=body)
        assert r.status_code == 200
        kwargs = dao.set_for_match.call_args.kwargs
        assert kwargs["reasons"] == [{"text": "1st vs 2nd", "kind": "table"}]
        assert kwargs["selected_by"] == "admin-1"

    def test_omitted_reasons_stay_none_and_empty_stays_empty(self, client):
        http, dao = client
        dao.set_for_match.return_value = PICK
        http.post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert dao.set_for_match.call_args.kwargs["reasons"] is None
        http.post("/api/admin/tournaments/12/motd", json={"match_id": 501, "reasons": []})
        assert dao.set_for_match.call_args.kwargs["reasons"] == []

    def test_without_an_age_group_the_pick_is_made_unguarded(self, client):
        # Existing callers send no age group; the slot comes from the match.
        http, dao = client
        dao.set_for_match.return_value = PICK
        r = http.post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert r.status_code == 200
        assert r.json()["age_group_id"] == 3
        assert dao.set_for_match.call_args.kwargs["age_group_id"] is None

    def test_a_given_age_group_is_passed_as_the_guard(self, client):
        http, dao = client
        dao.set_for_match.return_value = PICK
        http.post("/api/admin/tournaments/12/motd", json={"match_id": 501, "age_group_id": 3})
        assert dao.set_for_match.call_args.kwargs["age_group_id"] == 3

    def test_a_given_stage_is_passed_as_the_guard(self, client):
        http, dao = client
        dao.set_for_match.return_value = U16_AD_CUP
        http.post("/api/admin/tournaments/12/motd", json={"match_id": 504, "stage": "ad_cup"})
        assert dao.set_for_match.call_args.kwargs["stage"] == "ad_cup"

    def test_an_admin_pick_records_no_service(self, client):
        http, dao = client
        dao.set_for_match.return_value = PICK
        http.post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert dao.set_for_match.call_args.kwargs["selected_by_service"] is None

    def test_a_mismatched_age_group_is_400(self, client):
        from dao.motd_dao import MotdPickError

        http, dao = client
        dao.set_for_match.side_effect = MotdPickError("Match 501 is in age group 3, not 4")
        r = http.post("/api/admin/tournaments/12/motd", json={"match_id": 501, "age_group_id": 4})
        assert r.status_code == 400
        assert "age group" in r.json()["detail"]

    def test_a_match_without_an_age_group_is_400(self, client):
        from dao.motd_dao import MotdPickError

        http, dao = client
        dao.set_for_match.side_effect = MotdPickError("Match 501 has no age group, so it cannot be Match of the Day")
        r = http.post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert r.status_code == 400
        assert "no age group" in r.json()["detail"]

    def test_a_failed_write_is_500_with_a_generic_message(self, client):
        from dao.motd_dao import MotdWriteError

        http, dao = client
        dao.set_for_match.side_effect = MotdWriteError("Could not store match of the day")
        r = http.post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert r.status_code == 500
        assert r.json()["detail"] == "Could not set match of the day"

    def test_an_unknown_match_is_404(self, client):
        http, dao = client
        dao.set_for_match.return_value = None
        assert http.post("/api/admin/tournaments/12/motd", json={"match_id": 999}).status_code == 404

    def test_a_match_from_another_tournament_is_400(self, client):
        from dao.motd_dao import MotdPickError

        http, dao = client
        dao.set_for_match.side_effect = MotdPickError("Match 501 is not in tournament 12")
        r = http.post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert r.status_code == 400
        assert "not in tournament" in r.json()["detail"]

    def test_too_many_reasons_is_rejected(self, client):
        http, _ = client
        reasons = [{"text": f"r{i}"} for i in range(7)]
        assert (
            http.post("/api/admin/tournaments/12/motd", json={"match_id": 501, "reasons": reasons}).status_code == 422
        )


@pytest.mark.unit
class TestClear:
    def test_clear_is_idempotent(self, client):
        http, dao = client
        dao.clear_day.return_value = 0
        r = http.delete("/api/admin/tournaments/12/motd/2026-12-04")
        assert r.status_code == 200
        assert r.json() == {
            "tournament_id": 12,
            "match_date": "2026-12-04",
            "age_group_id": None,
            "stage": None,
            "cleared": 0,
        }

    def test_without_an_age_group_the_whole_day_is_cleared(self, client):
        http, dao = client
        dao.clear_day.return_value = 2
        r = http.delete("/api/admin/tournaments/12/motd/2026-12-04")
        assert r.json()["cleared"] == 2
        assert dao.clear_day.call_args.kwargs["age_group_id"] is None

    def test_with_an_age_group_only_that_slot_is_cleared(self, client):
        http, dao = client
        dao.clear_day.return_value = 1
        r = http.delete("/api/admin/tournaments/12/motd/2026-12-04", params={"age_group_id": 4})
        assert r.status_code == 200
        assert r.json() == {
            "tournament_id": 12,
            "match_date": "2026-12-04",
            "age_group_id": 4,
            "stage": None,
            "cleared": 1,
        }
        dao.clear_day.assert_called_once_with(12, "2026-12-04", age_group_id=4, stage=None)

    def test_with_a_stage_only_that_stage_is_cleared(self, client):
        http, dao = client
        dao.clear_day.return_value = 1
        r = http.delete("/api/admin/tournaments/12/motd/2026-12-04", params={"age_group_id": 4, "stage": "ad_cup"})
        assert r.json()["stage"] == "ad_cup"
        dao.clear_day.assert_called_once_with(12, "2026-12-04", age_group_id=4, stage="ad_cup")

    def test_a_failed_delete_is_500_with_a_generic_message_not_cleared_zero(self, client):
        from dao.motd_dao import MotdWriteError

        http, dao = client
        dao.clear_day.side_effect = MotdWriteError("Could not clear match of the day")
        r = http.delete("/api/admin/tournaments/12/motd/2026-12-04", params={"age_group_id": 4})
        assert r.status_code == 500
        assert r.json() == {"detail": "Could not clear match of the day"}


@pytest.fixture
def as_user():
    """The real auth dependencies, with only the logged-in user swapped (SB-1925)."""
    import app as app_module
    from auth import get_current_user_required

    dao = MagicMock()
    dao.set_for_match.return_value = PICK
    dao.clear_day.return_value = 1

    def login(user):
        app_module.app.dependency_overrides[get_current_user_required] = lambda: user
        return TestClient(app_module.app)

    with patch.object(app_module, "motd_dao", dao):
        yield login, dao
    app_module.app.dependency_overrides.clear()


@pytest.mark.unit
class TestServiceAccount:
    """The motd-agent writes picks with `manage_motd` and nothing else (SB-1925)."""

    def test_manage_motd_may_pick_and_is_recorded_as_the_service(self, as_user):
        login, dao = as_user
        r = login(AGENT).post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert r.status_code == 200
        kwargs = dao.set_for_match.call_args.kwargs
        assert kwargs["selected_by_service"] == "motd-agent"
        assert kwargs["selected_by"] is None

    def test_manage_motw_alone_may_not_pick(self, as_user):
        login, dao = as_user
        motw_agent = {**AGENT, "service_name": "motw-agent", "permissions": ["manage_motw"]}
        r = login(motw_agent).post("/api/admin/tournaments/12/motd", json={"match_id": 501})
        assert r.status_code == 403
        dao.set_for_match.assert_not_called()

    def test_a_fan_may_not_pick(self, as_user):
        login, dao = as_user
        assert login(FAN).post("/api/admin/tournaments/12/motd", json={"match_id": 501}).status_code == 403
        dao.set_for_match.assert_not_called()

    def test_the_agent_may_not_clear(self, as_user):
        login, dao = as_user
        assert login(AGENT).delete("/api/admin/tournaments/12/motd/2026-12-04").status_code == 403
        dao.clear_day.assert_not_called()

    def test_an_admin_may_still_pick(self, as_user):
        login, _ = as_user
        assert login(ADMIN).post("/api/admin/tournaments/12/motd", json={"match_id": 501}).status_code == 200
