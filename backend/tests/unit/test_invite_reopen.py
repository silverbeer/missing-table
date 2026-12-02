"""SB-1962: invites that died early, and getting them back.

The nightly journey suite's cleanup cancelled every pending invite the real
admin held, and a cancel was recorded as "expired". These pin the three fixes:
the cleanup only takes fixtures, a cancel says "cancelled", and Resend reopens
an expired or cancelled invite for 30 days.
"""

import inspect
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from services.invite_service import (
    INVITE_EXPIRES_IN_DAYS,
    STATUS_CANCELLED,
    InviteService,
    resend_update,
)
from tests.fixtures.tsc import is_journey_invite

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
INVITE = {"id": "inv-1", "email": "pat@gmail.com", "status": "pending", "invite_code": "ABCDEFGHJKLM"}


class TestResendUpdate:
    def test_pending_is_sent_as_it_is(self):
        assert resend_update(INVITE, NOW) == {}

    @pytest.mark.parametrize("status", ["expired", "cancelled"])
    def test_a_dead_invite_is_reopened_for_30_days(self, status):
        update = resend_update({**INVITE, "status": status}, NOW)
        assert update["status"] == "pending"
        assert datetime.fromisoformat(update["expires_at"]) == NOW + timedelta(days=30)

    def test_a_used_invite_cannot_be_resent(self):
        with pytest.raises(ValueError, match="used"):
            resend_update({**INVITE, "status": "used"}, NOW)

    def test_no_email_no_resend(self):
        with pytest.raises(ValueError, match="email"):
            resend_update({**INVITE, "email": None, "status": "expired"}, NOW)


def _service(row):
    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[row])
    return InviteService(client), client


class TestResendEmailReopens:
    def test_reopens_then_emails_the_new_expiry(self):
        service, client = _service({**INVITE, "status": "cancelled", "expires_at": "2026-12-04T00:00:00+00:00"})
        with patch("services.email_service.EmailService") as email:
            email.return_value.send_invitation.return_value = True
            email.return_value.last_email_id = None
            assert service.resend_email("inv-1") is True

        written = client.table.return_value.update.call_args_list[0].args[0]
        assert written["status"] == "pending"
        sent_expiry = email.return_value.send_invitation.call_args.kwargs["expires_at"]
        assert sent_expiry == written["expires_at"]
        assert datetime.fromisoformat(sent_expiry) > datetime.now(UTC) + timedelta(days=29)

    def test_pending_writes_nothing_before_sending(self):
        service, client = _service(INVITE)
        with patch("services.email_service.EmailService") as email:
            email.return_value.send_invitation.return_value = True
            email.return_value.last_email_id = None
            service.resend_email("inv-1")
        client.table.return_value.update.assert_not_called()


class TestCancelIsRecordedAsCancelled:
    def test_cancel_writes_cancelled_not_expired(self):
        client = MagicMock()
        client.table.return_value.select.return_value.eq.return_value.single.return_value.execute.return_value.data = {
            "invited_by_user_id": "u1",
            "status": "pending",
        }
        client.table.return_value.update.return_value.eq.return_value.execute.return_value.data = [{"id": 1}]

        assert InviteService(client).cancel_invitation("inv-1", "u1") is True
        client.table.return_value.update.assert_called_once_with({"status": STATUS_CANCELLED})


def test_invites_last_30_days_by_default():
    assert INVITE_EXPIRES_IN_DAYS == 30
    default = inspect.signature(InviteService.create_invitation).parameters["expires_in_days"].default
    assert default == 30


class TestJourneyCleanupOnlyTakesFixtures:
    """The cleanup logs in as the real admin; only fixtures may be cancelled."""

    @pytest.mark.parametrize(
        "invite",
        [
            {"email": "tsc_ci_club_fan@example.com"},
            {"email": None, "clubs": {"name": "tsc_ci_club"}},
            {"email": None, "teams": {"name": "tsc_ci_team_u14"}},
        ],
    )
    def test_fixtures_are_taken(self, invite):
        assert is_journey_invite(invite, "tsc_ci_") is True

    @pytest.mark.parametrize(
        "invite",
        [
            # The three real invites cancelled on 2026-11-28 looked like these.
            {"email": "parent@icloud.com", "clubs": {"name": "New England FC"}},
            {"email": "player@gmail.com", "teams": {"name": "IFA U15"}},
            {"email": None, "clubs": None, "teams": None},
        ],
    )
    def test_real_invites_are_left_alone(self, invite):
        assert is_journey_invite(invite, "tsc_ci_") is False
