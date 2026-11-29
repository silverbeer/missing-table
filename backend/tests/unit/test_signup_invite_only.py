"""Signup is invite-only and never touches an existing account (SB-1864).

Two holes, both live in prod until this change:

1. Signing up with a username that was already taken, plus any pending
   invite, rewrote that account's role/team/club from the invite and redeemed
   it - no password asked. One fan invite was enough to demote the sole admin.
   Supabase's "User already registered" error took the same path.
2. A password signup with no invite_code created a working account, on a site
   that is invite-only.

Existing users now accept an invite signed in (POST /api/invites/accept,
tests/unit/test_invite_accept.py).
"""

import itertools
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from models.auth import UserSignup

pytestmark = [pytest.mark.unit, pytest.mark.backend]

# Signup is rate limited per IP for the life of the process; every call in this
# module gets an address of its own (see test_forgot_password_takeover.py).
_ips = itertools.count(1)

PASSWORD = "Tq8!vLm2#pRz9wXk"  # pragma: allowlist secret

FAN_INVITE = {
    "valid": True,
    "id": "inv-1",
    "invite_type": "team_fan",
    "team_id": 5,
    "team_name": "IFA",
    "age_group_id": 3,
    "club_id": None,
    "club_name": None,
    "email": None,
}


def make_request():
    n = next(_ips)
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/signup",
            "headers": [(b"host", b"testserver")],
            "query_string": b"",
            "client": (f"198.18.{n // 254}.{n % 254 + 1}", 1234),
            "app": __import__("app").app,
        }
    )


@pytest.fixture
def signup():
    """Run the signup endpoint with every collaborator stubbed; return what it touched."""
    import app as app_module

    async def _signup(
        *,
        invite_code="ABCDEFGHJKLM",
        invite=FAN_INVITE,
        username_available=True,
        sign_up_raises=None,
        redeemed=True,
    ):
        invites = MagicMock()
        invites.validate_invite_code.return_value = invite
        invites.redeem_invitation.return_value = redeemed

        ops_client = MagicMock()
        if sign_up_raises:
            ops_client.auth.sign_up.side_effect = sign_up_raises
        else:
            ops_client.auth.sign_up.return_value = SimpleNamespace(user=SimpleNamespace(id="new-user"))

        service_client = MagicMock()
        player_dao = MagicMock()
        touched = SimpleNamespace(
            invites=invites, ops_client=ops_client, service_client=service_client, player_dao=player_dao
        )

        body = UserSignup(username="victim", password=PASSWORD, email="pat@example.com", invite_code=invite_code)
        with (
            patch.object(app_module, "InviteService", return_value=invites),
            patch.object(app_module, "auth_ops_client", ops_client),
            patch.object(app_module, "auth_service_client", service_client),
            patch.object(app_module, "player_dao", player_dao),
            patch("auth.check_username_available", AsyncMock(return_value=username_available)),
        ):
            try:
                touched.result = await app_module.signup(make_request(), body)
                touched.error = None
            except HTTPException as e:
                touched.result = None
                touched.error = e
        return touched

    return _signup


def assert_no_account_writes(t):
    t.player_dao.update_user_profile.assert_not_called()
    t.player_dao.create_or_update_user_profile.assert_not_called()
    t.invites.redeem_invitation.assert_not_called()
    t.service_client.auth.admin.list_users.assert_not_called()


class TestInviteRequired:
    async def test_no_invite_code_is_refused_like_a_bad_one(self, signup):
        t = await signup(invite_code=None)

        assert t.error.status_code == 400
        assert t.error.detail == "Invalid or expired invite code"
        t.invites.validate_invite_code.assert_not_called()
        t.ops_client.auth.sign_up.assert_not_called()
        assert_no_account_writes(t)

    async def test_an_invalid_invite_is_refused(self, signup):
        t = await signup(invite=None)

        assert t.error.status_code == 400
        assert t.error.detail == "Invalid or expired invite code"
        t.ops_client.auth.sign_up.assert_not_called()
        assert_no_account_writes(t)

    async def test_the_endpoint_still_accepts_a_body_without_the_field(self):
        """Optional in the model on purpose: a missing code is a 400 from the
        endpoint, not a 422 from validation."""
        assert UserSignup(username="pat", password=PASSWORD, email="pat@example.com").invite_code is None


class TestTakenUsername:
    async def test_a_taken_username_with_a_valid_invite_changes_nothing(self, signup):
        """The admin-demotion regression: the invite stays pending, and the
        account that owns the username is not touched."""
        t = await signup(username_available=False)

        assert t.error.status_code == 400
        assert t.error.detail == "Username is already taken"
        t.ops_client.auth.sign_up.assert_not_called()
        assert_no_account_writes(t)

    async def test_the_refusal_does_not_echo_the_username(self, signup):
        t = await signup(username_available=False)
        assert "victim" not in t.error.detail

    async def test_already_registered_writes_nothing(self, signup):
        t = await signup(sign_up_raises=Exception("User already registered"))

        assert t.error.status_code == 400
        assert t.error.detail == "Username is already taken"
        assert_no_account_writes(t)

    async def test_other_errors_are_not_echoed(self, signup):
        t = await signup(sign_up_raises=Exception("connection to db-internal-7:5432 refused"))

        assert t.error.status_code == 400
        assert "db-internal" not in t.error.detail
        assert_no_account_writes(t)

    def test_the_role_rewrite_helper_is_gone(self):
        import app as app_module

        assert not hasattr(app_module, "_update_existing_user_role")


class TestNewAccount:
    async def test_a_valid_invite_creates_the_account_with_the_invites_role(self, signup):
        t = await signup()

        assert t.error is None
        assert t.result["user_id"] == "new-user"
        profile = t.player_dao.create_or_update_user_profile.call_args.args[0]
        assert profile["role"] == "team-fan"
        assert profile["team_id"] == 5
        assert profile["assigned_age_group_id"] == 3
        t.invites.redeem_invitation.assert_called_once_with("ABCDEFGHJKLM", "new-user")

    async def test_losing_the_redeem_race_removes_the_new_account(self, signup):
        """Two signups on one code both pass validation; the one whose redeem
        updates nothing must not keep an account holding the invite's role."""
        t = await signup(redeemed=False)

        assert t.error.status_code == 400
        assert t.error.detail == "Invalid or expired invite code"
        t.service_client.auth.admin.delete_user.assert_called_once_with("new-user")
        t.service_client.table.assert_called_with("user_profiles")
