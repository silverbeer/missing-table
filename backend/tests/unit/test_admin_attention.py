"""Unit tests for the admin-attention badge API.

Covers the aggregator endpoint + DAO summation. DAOs are mocked so we
exercise the wiring + the `total` math without touching the DB.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def admin_client():
    """Minimal FastAPI app with the admin_attention router and
    require_admin overridden to a stub admin user."""
    from api import admin_attention
    from auth import require_admin

    app = FastAPI()
    app.include_router(admin_attention.router)
    app.dependency_overrides[require_admin] = lambda: {
        "id": "admin-user-1", "role": "admin", "username": "admin"
    }
    return TestClient(app), admin_attention


class TestAttentionCountsEndpoint:
    def test_returns_per_queue_counts_and_total(self, admin_client):
        client, module = admin_client
        with patch.object(
            module._dao, "get_counts",
            return_value={
                "invite_requests": 3,
                "channel_requests": 1,
                "support_inbox": 2,
                "content_reports": 4,
                "app_access_requests": 0,
                "total": 10,
            },
        ):
            resp = client.get("/api/admin/attention/counts")

        assert resp.status_code == 200
        assert resp.json() == {
            "invite_requests": 3,
            "channel_requests": 1,
            "support_inbox": 2,
            "content_reports": 4,
            "app_access_requests": 0,
            "total": 10,
        }

    def test_zero_when_no_pending_work(self, admin_client):
        client, module = admin_client
        with patch.object(
            module._dao, "get_counts",
            return_value={
                "invite_requests": 0,
                "channel_requests": 0,
                "support_inbox": 0,
                "content_reports": 0,
                "total": 0,
            },
        ):
            resp = client.get("/api/admin/attention/counts")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    def test_requires_admin(self):
        """Without an admin dep override, non-admins should be rejected."""
        from api import admin_attention
        from auth import require_admin

        app = FastAPI()
        app.include_router(admin_attention.router)

        def _non_admin():
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Admin access required")
        app.dependency_overrides[require_admin] = _non_admin

        client = TestClient(app)
        resp = client.get("/api/admin/attention/counts")
        assert resp.status_code == 403


class TestAdminAttentionDAO:
    """Direct tests on the DAO's aggregation math.

    Mocks the source DAO/client calls so we don't hit Supabase, then asserts
    the `total` is the sum and each queue's count is reported separately.
    """

    def _make_dao(self):
        from unittest.mock import MagicMock

        from dao.admin_attention_dao import AdminAttentionDAO

        # AdminAttentionDAO inherits BaseDAO and uses a SupabaseConnection.
        # Bypass the runtime isinstance check by patching __init__ to set
        # the connection_holder + client directly.
        dao = AdminAttentionDAO.__new__(AdminAttentionDAO)
        dao.connection_holder = MagicMock()
        dao.client = MagicMock()
        return dao

    def test_total_is_sum_of_queues(self):
        dao = self._make_dao()
        with (
            patch.object(dao, "_count_pending_invite_requests", return_value=3),
            patch.object(dao, "_count_pending_channel_requests", return_value=1),
            patch.object(dao, "_count_pending_content_reports", return_value=4),
            patch.object(dao, "_count_pending_app_access", return_value=0),
            patch(
                "dao.admin_attention_dao.EmailThreadsDAO"
            ) as mock_email_threads_cls,
        ):
            mock_email_threads_cls.return_value.unread_count_for_attention.return_value = 2
            result = dao.get_counts()

        assert result == {
            "invite_requests": 3,
            "channel_requests": 1,
            "support_inbox": 2,
            "content_reports": 4,
            "app_access_requests": 0,
            "total": 10,
        }

    def test_all_zero_yields_zero_total(self):
        dao = self._make_dao()
        with (
            patch.object(dao, "_count_pending_invite_requests", return_value=0),
            patch.object(dao, "_count_pending_channel_requests", return_value=0),
            patch.object(dao, "_count_pending_content_reports", return_value=0),
            patch.object(dao, "_count_pending_app_access", return_value=0),
            patch(
                "dao.admin_attention_dao.EmailThreadsDAO"
            ) as mock_email_threads_cls,
        ):
            mock_email_threads_cls.return_value.unread_count_for_attention.return_value = 0
            result = dao.get_counts()
        assert result == {
            "invite_requests": 0,
            "channel_requests": 0,
            "support_inbox": 0,
            "content_reports": 0,
            "app_access_requests": 0,
            "total": 0,
        }

    def test_channel_count_queries_channel_access_requests(self):
        # SB-1282: the table is channel_access_requests; querying
        # "channel_requests" raised 42P01 on every badge poll in prod.
        dao = self._make_dao()
        query = dao.client.table.return_value.select.return_value.or_.return_value
        query.execute.return_value.count = 4

        assert dao._count_pending_channel_requests() == 4
        dao.client.table.assert_called_once_with("channel_access_requests")


@pytest.mark.unit
class TestAdminAttentionUnknownCounts:
    def test_the_endpoint_passes_an_unknown_count_through_as_null(self, admin_client):
        client, module = admin_client
        counts = {"invite_requests": 1, "channel_requests": 0, "support_inbox": 0, "content_reports": 0}
        with patch.object(module._dao, "get_counts", return_value=counts | {"app_access_requests": None, "total": 1}):
            body = client.get("/api/admin/attention/counts").json()
        assert body["app_access_requests"] is None
        assert body["total"] == 1

    """SB-2285: an uncountable queue is unknown, never zero."""

    def _make_dao(self):
        from dao.admin_attention_dao import AdminAttentionDAO

        dao = AdminAttentionDAO.__new__(AdminAttentionDAO)
        dao.connection_holder = MagicMock()
        dao.client = MagicMock()
        return dao

    def test_app_access_that_cannot_be_counted_is_none_not_zero(self):
        dao = self._make_dao()
        dao.client.table.side_effect = RuntimeError("relation does not exist")
        assert dao._count_pending_app_access() is None

    def test_total_sums_only_the_queues_that_were_counted(self):
        dao = self._make_dao()
        with (
            patch.object(dao, "_count_pending_invite_requests", return_value=3),
            patch.object(dao, "_count_pending_channel_requests", return_value=1),
            patch.object(dao, "_count_pending_content_reports", return_value=4),
            patch.object(dao, "_count_pending_app_access", return_value=None),
            patch("dao.admin_attention_dao.EmailThreadsDAO") as mock_email_threads_cls,
        ):
            mock_email_threads_cls.return_value.unread_count_for_attention.return_value = 2
            result = dao.get_counts()

        assert result["app_access_requests"] is None
        assert result["total"] == 10

    def test_a_failing_required_count_fails_the_call(self):
        # Only app access has a soft failure; the others raise, so the badge
        # keeps its previous value instead of showing a partial total as real.
        dao = self._make_dao()
        with (
            patch.object(dao, "_count_pending_invite_requests", side_effect=RuntimeError("db down")),
            patch.object(dao, "_count_pending_channel_requests", return_value=1),
            patch.object(dao, "_count_pending_content_reports", return_value=0),
            patch.object(dao, "_count_pending_app_access", return_value=0),
            patch("dao.admin_attention_dao.EmailThreadsDAO"),
            pytest.raises(RuntimeError),
        ):
            dao.get_counts()
