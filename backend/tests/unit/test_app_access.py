"""App access requests (SB-1957): the rules, the service over a fake table, the API.

The default user has no app access and has never asked: absent, not denied.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from services import testflight_client
from services.app_access import (
    AppAccessError,
    AppAccessService,
    access_summary,
    check_can_request,
    has_access,
    public_request,
    resolve_testflight_email,
)

pytestmark = [pytest.mark.unit, pytest.mark.backend]

USER = "u-1"
PROFILE = {"id": USER, "username": "pat", "display_name": "Pat Lee", "email": "pat@example.com", "android_user": False}


def req(platform="android", status="pending", **over):
    return {"id": f"r-{platform}-{status}", "user_id": USER, "platform": platform, "status": status, **over}


class TestRules:
    def test_nobody_has_anything_by_default(self):
        assert not has_access("android", PROFILE, [])
        assert not has_access("ios", PROFILE, [])

    def test_android_is_the_profile_flag_however_it_was_set(self):
        assert has_access("android", {**PROFILE, "android_user": True}, [])

    def test_ios_needs_an_approved_request_that_reached_testflight(self):
        assert not has_access("ios", PROFILE, [req("ios", "approved", testflight_status="failed")])
        assert has_access("ios", PROFILE, [req("ios", "approved", testflight_status="added")])

    def test_cannot_ask_twice_or_for_what_you_have(self):
        with pytest.raises(AppAccessError, match="already waiting"):
            check_can_request("android", PROFILE, [req()])
        with pytest.raises(AppAccessError, match="already have"):
            check_can_request("android", {**PROFILE, "android_user": True}, [])
        with pytest.raises(AppAccessError):
            check_can_request("windows", PROFILE, [])

    def test_a_declined_request_can_be_asked_again(self):
        check_can_request("android", PROFILE, [req(status="declined")])

    def test_summary_is_the_latest_request_per_platform(self):
        rows = [
            req("ios", "declined", created_at="2026-12-01T00:00:00Z", id="old"),
            req("ios", "pending", created_at="2026-12-02T00:00:00Z", id="new"),
        ]
        out = access_summary(PROFILE, rows)
        assert out["ios"]["request"]["id"] == "new"
        assert out["android"] == {"has_access": False, "request": None}

    def test_owner_never_sees_reviewer_or_tester_ids(self):
        row = public_request(req("ios", "approved", reviewed_by="admin-1", testflight_tester_id="t-9"))
        assert "reviewed_by" not in row and "testflight_tester_id" not in row

    def test_testflight_email_defaults_to_the_account(self):
        assert resolve_testflight_email("  apple@icloud.com ", PROFILE) == "apple@icloud.com"
        assert resolve_testflight_email(None, PROFILE) == "pat@example.com"
        assert resolve_testflight_email("", {"email": None}) is None


class FakeTable:
    """Just enough PostgREST for the service: rows per table, eq filters, insert, update."""

    def __init__(self, store, name):
        self.store, self.name = store, name
        self._filters, self._op, self._payload = [], "select", None

    def select(self, *a, **k):
        self._op = "select"
        return self

    def insert(self, row):
        self._op, self._payload = "insert", row
        return self

    def update(self, row):
        self._op, self._payload = "update", row
        return self

    def eq(self, col, val):
        self._filters.append((col, val))
        return self

    def order(self, *a, **k):
        return self

    def limit(self, *a):
        return self

    def _match(self, row):
        return all(row.get(c) == v for c, v in self._filters)

    def execute(self):
        rows = self.store.setdefault(self.name, [])
        r = MagicMock()
        if self._op == "insert":
            row = {"id": f"r{len(rows) + 1}", "created_at": f"2026-12-02T0{len(rows)}:00:00Z", **self._payload}
            rows.append(row)
            r.data = [row]
        elif self._op == "update":
            hit = [x for x in rows if self._match(x)]
            for x in hit:
                x.update(self._payload)
            r.data = hit
        else:
            r.data = [dict(x) for x in rows if self._match(x)]
        return r


@pytest.fixture
def svc():
    store = {"user_profiles": [dict(PROFILE)], "app_access_requests": []}
    client = MagicMock()
    client.table.side_effect = lambda name: FakeTable(store, name)
    return AppAccessService(client), store


class TestService:
    def test_android_request_then_approval_marks_the_user(self, svc):
        service, store = svc
        row = service.create(USER, "android", note=None, testflight_email=None)
        assert row["status"] == "pending"
        assert service.summary(USER)["android"]["request"]["status"] == "pending"
        service.approve(row["id"], "admin-1")
        assert store["user_profiles"][0]["android_user"] is True
        assert service.summary(USER)["android"]["has_access"] is True

    def test_ios_approval_adds_to_testflight_and_records_it(self, svc):
        service, store = svc
        row = service.create(USER, "ios", note="coach", testflight_email="apple@icloud.com")
        added = testflight_client.TesterResult(status=testflight_client.STATUS_ADDED, tester_id="t-1")
        with patch.object(testflight_client, "add_tester", return_value=added) as add:
            out = service.approve(row["id"], "admin-1")
        add.assert_called_once_with("apple@icloud.com", "Pat", "Lee")
        assert out["testflight_status"] == "added"
        saved = store["app_access_requests"][0]
        assert (saved["status"], saved["testflight_tester_id"]) == ("approved", "t-1")
        assert service.summary(USER)["ios"]["has_access"] is True

    def test_a_testflight_failure_does_not_fail_the_approval_and_can_be_retried(self, svc):
        service, store = svc
        row = service.create(USER, "ios", note=None, testflight_email=None)
        failed = testflight_client.TesterResult(status=testflight_client.STATUS_FAILED, error="HTTP 403")
        with patch.object(testflight_client, "add_tester", return_value=failed):
            out = service.approve(row["id"], "admin-1")
        assert (out["status"], out["testflight_status"]) == ("approved", "failed")
        assert service.summary(USER)["ios"]["has_access"] is False
        added = testflight_client.TesterResult(status=testflight_client.STATUS_ADDED, tester_id="t-2")
        with patch.object(testflight_client, "add_tester", return_value=added):
            service.retry_testflight(row["id"])
        assert store["app_access_requests"][0]["testflight_status"] == "added"
        assert service.testflight_tester_ids(USER) == ["t-2"]

    def test_ios_needs_an_email(self, svc):
        service, store = svc
        store["user_profiles"][0]["email"] = None
        with pytest.raises(AppAccessError, match="Apple Account"):
            service.create(USER, "ios", note=None, testflight_email=None)

    def test_decline_then_ask_again(self, svc):
        service, _ = svc
        row = service.create(USER, "android", note=None, testflight_email=None)
        service.decline(row["id"], "admin-1", "not yet")
        with pytest.raises(AppAccessError, match="already declined"):
            service.approve(row["id"], "admin-1")
        again = service.create(USER, "android", note=None, testflight_email=None)
        assert again["status"] == "pending"

    def test_unknown_request_is_a_lookup_error(self, svc):
        service, _ = svc
        with pytest.raises(LookupError):
            service.approve("nope", "admin-1")


# --- API -----------------------------------------------------------------------

FAN = {"user_id": USER, "username": "pat", "display_name": "Pat Lee", "role": "team-fan"}
ADMIN = {"user_id": "admin-1", "username": "tom", "role": "admin"}


@pytest.fixture
def api():
    import app as app_module
    from api import app_access
    from auth import get_current_user_required, require_admin

    service = MagicMock()
    service.summary.return_value = {"android": {"has_access": False, "request": None}}
    app_module.app.dependency_overrides[app_access.get_service] = lambda: service
    app_module.app.dependency_overrides[get_current_user_required] = lambda: FAN

    def as_admin():
        app_module.app.dependency_overrides[require_admin] = lambda: ADMIN

    with patch.object(app_access, "notify_admins") as notify:
        yield TestClient(app_module.app), service, notify, as_admin
    app_module.app.dependency_overrides.clear()


class TestApi:
    def test_a_user_asks_for_their_own_access_and_admins_are_pinged(self, api):
        http, service, notify, _ = api
        r = http.post("/api/app-access/requests", json={"platform": "android"})
        assert r.status_code == 201
        service.create.assert_called_once_with(USER, "android", note=None, testflight_email=None)
        notify.assert_called_once()
        assert "the Android app" in notify.call_args.args[0]

    def test_asking_twice_is_409_with_the_reason(self, api):
        http, service, notify, _ = api
        service.create.side_effect = AppAccessError("Your request for the Android app is already waiting for an admin.")
        r = http.post("/api/app-access/requests", json={"platform": "android"})
        assert r.status_code == 409
        assert "already waiting" in r.json()["detail"]
        notify.assert_not_called()

    def test_unknown_platform_is_422(self, api):
        http, *_ = api
        assert http.post("/api/app-access/requests", json={"platform": "windows"}).status_code == 422

    def test_me_is_the_summary(self, api):
        http, service, *_ = api
        assert http.get("/api/app-access/me").json() == service.summary.return_value
        service.summary.assert_called_with(USER)

    def test_admin_endpoints_need_an_admin(self, api):
        http, *_ = api
        r = http.get("/api/app-access/admin/requests")
        assert r.status_code in (401, 403)

    def test_admin_approves_and_declines(self, api):
        http, service, _, as_admin = api
        as_admin()
        service.approve.return_value = {"id": "r1", "status": "approved"}
        r = http.post("/api/app-access/admin/requests/r1/approve", json={"admin_notes": "ok"})
        assert r.status_code == 200
        service.approve.assert_called_once_with("r1", "admin-1", "ok")
        service.decline.side_effect = LookupError()
        assert http.post("/api/app-access/admin/requests/r2/decline").status_code == 404
