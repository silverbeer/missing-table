"""Signup is invite-only and never touches an existing account (SB-1864).

Two holes, both live in prod until this change:

1. Signing up with a username that was already taken, plus any pending
   invite, rewrote that account's role/team/club from the invite and redeemed
   it - no password asked. One fan invite was enough to demote the sole admin.
   Supabase's "User already registered" error took the same path.
2. A password signup with no invite_code created a working account, on a site
   that is invite-only.

Changing an existing account's role or team is an admin's job.
"""

import itertools
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from models.auth import UserSignup
from services.invite_service import RedeemResult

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
        redeemed=RedeemResult.REDEEMED,
        email="pat@example.com",
        email_in_use=False,
        profile_written=True,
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
        player_dao.get_user_profile_by_email.return_value = {"id": "someone-else"} if email_in_use else None
        player_dao.create_or_update_user_profile.return_value = {"id": "new-user"} if profile_written else None
        touched = SimpleNamespace(
            invites=invites, ops_client=ops_client, service_client=service_client, player_dao=player_dao
        )

        body = UserSignup(username="victim", password=PASSWORD, email=email, invite_code=invite_code)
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
        t = await signup(redeemed=RedeemResult.UNAVAILABLE)

        assert t.error.status_code == 400
        assert t.error.detail == "Invalid or expired invite code"
        t.service_client.auth.admin.delete_user.assert_called_once_with("new-user")
        t.service_client.table.assert_called_with("user_profiles")
        t.service_client.table.return_value.delete.return_value.eq.assert_called_once_with("id", "new-user")

    async def test_the_profile_is_removed_even_when_the_auth_delete_fails(self, signup):
        """Auth user first, then profile, each on its own (the admin delete's order)."""
        import app as app_module

        service_client = MagicMock()
        service_client.auth.admin.delete_user.side_effect = Exception("auth down")
        with patch.object(app_module, "auth_service_client", service_client):
            app_module._discard_unredeemed_signup("new-user")

        service_client.table.return_value.delete.return_value.eq.assert_called_once_with("id", "new-user")

    async def test_a_redeem_error_is_not_a_lost_race(self, signup):
        """A database error leaves the invite pending: the account is not
        deleted, and nothing internal reaches the client."""
        t = await signup(redeemed=RedeemResult.ERROR)

        assert t.error.status_code == 500
        assert "Invalid or expired" not in t.error.detail
        t.service_client.auth.admin.delete_user.assert_not_called()
        t.service_client.table.return_value.delete.assert_not_called()


class TestProfileWrite:
    async def test_no_profile_means_no_account_and_no_redeem(self, signup):
        """The upsert returns None (e.g. the unique lower(email) index): the
        auth user goes and the invite is never redeemed."""
        t = await signup(profile_written=False)

        assert t.error.status_code == 400
        assert t.error.detail == "Could not create the account. If you already have one, sign in instead."
        t.invites.redeem_invitation.assert_not_called()
        t.service_client.auth.admin.delete_user.assert_called_once_with("new-user")

    async def test_an_email_in_use_is_refused_before_the_auth_user_exists(self, signup):
        t = await signup(email_in_use=True)

        assert t.error.status_code == 400
        assert t.error.detail == "Could not create the account. If you already have one, sign in instead."
        assert "pat@example.com" not in t.error.detail
        t.ops_client.auth.sign_up.assert_not_called()
        assert_no_account_writes(t)

    async def test_the_email_check_uses_the_normalised_address(self, signup):
        t = await signup(email=" Pat@Example.com ")

        assert t.error is None
        t.player_dao.get_user_profile_by_email.assert_called_once_with("pat@example.com")


class TestInviteEmail:
    async def test_case_and_spaces_do_not_make_a_different_address(self, signup):
        t = await signup(invite={**FAN_INVITE, "email": " Pat@Example.COM "})

        assert t.error is None
        t.invites.redeem_invitation.assert_called_once()

    async def test_a_different_address_is_refused_without_naming_it(self, signup):
        t = await signup(invite={**FAN_INVITE, "email": "someone@example.org"})

        assert t.error.status_code == 400
        assert t.error.detail == "This invite was sent to a different email address"
        assert "someone@example.org" not in t.error.detail
        t.ops_client.auth.sign_up.assert_not_called()
        assert_no_account_writes(t)


STUB = {
    "id": "oauth-user",
    "username": None,
    "display_name": None,
    "email": None,
    "role": "team-fan",
    "team_id": None,
    "club_id": None,
    "assigned_age_group_id": None,
    "profile_photo_url": None,
    "auth_provider": "password",
    "updated_at": "2026-11-28T00:00:00",
}


@pytest.fixture
def oauth_signup():
    """Run the OAuth callback's signup flow with Supabase and the invite stubbed."""
    import app as app_module

    async def _oauth(*, redeemed=RedeemResult.REDEEMED, stub=STUB):
        temp_client = MagicMock()
        temp_client.auth.get_user.return_value = SimpleNamespace(
            user=SimpleNamespace(id="oauth-user", email="pat@example.com", user_metadata={"full_name": "Pat"})
        )

        db = MagicMock()

        def by_column(column, _value):
            rows = [stub] if (column == "id" and stub) else []
            return SimpleNamespace(execute=lambda: SimpleNamespace(data=rows))

        db.table.return_value.select.return_value.eq.side_effect = by_column

        invites = MagicMock()
        invites.validate_invite_code.return_value = FAN_INVITE
        invites.redeem_invitation.return_value = redeemed

        body = app_module.OAuthCallbackData(access_token="tok", invite_code="ABCDEFGHJKLM")
        t = SimpleNamespace(db=db, invites=invites, temp_client=temp_client)
        with (
            patch("supabase.create_client", return_value=temp_client),
            patch("services.invite_service.InviteService", return_value=invites),
            patch.object(app_module.db_conn_holder_obj, "client", db),
            patch("auth.check_username_available", AsyncMock(return_value=True)),
        ):
            try:
                t.result = await app_module.oauth_callback(body, make_request())
                t.error = None
            except HTTPException as e:
                t.result = None
                t.error = e
        return t

    return _oauth


class TestOAuthSignup:
    async def test_a_redeemed_invite_keeps_the_role(self, oauth_signup):
        t = await oauth_signup()

        assert t.error is None
        assert t.result["user"]["role"] == "team-fan"

    async def test_losing_the_race_restores_the_stub(self, oauth_signup):
        """The stub had the invite's role written to it; a lost claim puts the
        stub back, so no role from someone else's invite survives."""
        t = await oauth_signup(redeemed=RedeemResult.UNAVAILABLE)

        assert t.error.status_code == 400
        assert t.error.detail == "Invalid or expired invite code"
        writes = [c.args[0] for c in t.db.table.return_value.update.call_args_list]
        assert writes[0]["team_id"] == 5  # the invite's write ...
        assert writes[-1]["team_id"] is None  # ... undone
        assert writes[-1]["username"] is None
        assert writes[-1]["role"] == STUB["role"]

    async def test_losing_the_race_deletes_an_inserted_profile(self, oauth_signup):
        t = await oauth_signup(redeemed=RedeemResult.UNAVAILABLE, stub=None)

        assert t.error.status_code == 400
        t.db.table.return_value.insert.assert_called_once()
        t.db.table.return_value.delete.return_value.eq.assert_called_once_with("id", "oauth-user")

    async def test_a_redeem_error_is_not_reported_as_a_lost_race(self, oauth_signup):
        t = await oauth_signup(redeemed=RedeemResult.ERROR)

        assert t.error.status_code == 500
        t.db.table.return_value.delete.assert_not_called()
