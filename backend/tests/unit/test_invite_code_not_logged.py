"""An invite code never reaches the logs, the access log included (SB-1768).

A pending code is a bearer credential for signing up. The service already logs
a hashed ref; the access line used to record the raw request path, so every
GET /api/invites/validate/<code> wrote the code next to it. This drives the
real app over HTTP and inspects every record logged during the request.
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from middleware.trace_middleware import loggable_path
from services.invite_service import invite_code_ref

CODE = "AB12CD34EF56"  # pragma: allowlist secret


def _rendered(record) -> str:
    """Everything a record could put on the wire: message, raw msg and args."""
    return " ".join([record.getMessage(), repr(record.msg), repr(record.args), repr(record.__dict__)])


@pytest.fixture
def client():
    import app as app_module

    service = MagicMock()
    with patch("api.invites.InviteService", return_value=service):
        yield TestClient(app_module.app, raise_server_exceptions=False), service


@pytest.mark.unit
class TestValidateDoesNotLogTheCode:
    @pytest.mark.parametrize(
        ("validation", "status"),
        [({"valid": True, "invite_type": "team_fan"}, 200), (None, 404)],
        ids=["valid", "invalid"],
    )
    def test_no_record_contains_the_code(self, client, caplog, validation, status):
        http, service = client
        service.validate_invite_code.return_value = validation

        with caplog.at_level("DEBUG"):
            r = http.get(f"/api/invites/validate/{CODE}")

        assert r.status_code == status
        access = [rec for rec in caplog.records if rec.name == "access"]
        assert access, "expected an access log line"
        assert "/api/invites/validate/{invite_code}" in _rendered(access[0])
        # The TestClient's own httpx logger records the URL it sent; that is the
        # test's client, not the server, so it is the one record not checked.
        server_records = [rec for rec in caplog.records if not rec.name.startswith("httpx")]
        for record in server_records:
            assert CODE not in _rendered(record)


@pytest.mark.unit
class TestLoggablePath:
    def test_a_matched_route_logs_its_template(self):
        route = MagicMock(path="/api/tournaments/{tournament_id}")
        assert loggable_path({"path": "/api/tournaments/12", "route": route}) == "/api/tournaments/{tournament_id}"

    def test_an_unmatched_path_keeps_its_raw_form(self):
        assert loggable_path({"path": "/api/nope/12"}) == "/api/nope/12"

    def test_an_unmatched_invite_path_has_the_code_replaced_by_its_ref(self):
        path = loggable_path({"path": f"/api/invites/validate/{CODE}/extra"})
        assert CODE not in path
        assert path == f"/api/invites/validate/{invite_code_ref(CODE)}/extra"


@pytest.mark.unit
class TestInviteCodeRef:
    def test_a_lone_surrogate_does_not_raise(self):
        # A JSON body can carry "\ud800"; pydantic accepts it.
        ref = invite_code_ref("\ud800AB")
        assert len(ref) == 8
        assert ref == invite_code_ref("\ud800AB")

    def test_well_formed_codes_keep_their_ref(self):
        import hashlib

        assert invite_code_ref(CODE) == hashlib.sha256(CODE.encode()).hexdigest()[:8]
