"""POST /api/invites/accept: an existing account accepts an invite (SB-1864).

The replacement for signup's "re-signup with an invite" path. It acts only on
the signed-in caller, checks an addressed invite belongs to them, and never
lowers a role.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

pytestmark = [pytest.mark.unit, pytest.mark.backend]

CODE = "ABCDEFGHJKLM"


def invite(invite_type="team_fan", email=None, **extra):
    return {
        "valid": True,
        "id": "inv-1",
        "invite_type": invite_type,
        "team_id": 5,
        "team_name": "IFA",
        "age_group_id": 3,
        "club_id": None,
        "club_name": None,
        "email": email,
        **extra,
    }


def profile(role, email="pat@example.com", **extra):
    return {
        "id": "u-1",
        "username": "pat",
        "email": email,
        "role": role,
        "team_id": None,
        "club_id": None,
        "assigned_age_group_id": None,
        **extra,
    }


class FakeDb:
    """service_client: one MagicMock per table, so each table's calls are separable."""

    def __init__(self, profile_row):
        self.tables: dict[str, MagicMock] = {}
        self.table("user_profiles").select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[profile_row] if profile_row else []
        )

    def table(self, name):
        return self.tables.setdefault(name, MagicMock())

    @property
    def profile_updates(self):
        return [c.args[0] for c in self.table("user_profiles").update.call_args_list]

    @property
    def audit_rows(self):
        return [c.args[0] for c in self.table("admin_user_audit_log").insert.call_args_list]


@pytest.fixture
def accept(monkeypatch):
    from api import invites
    from auth import get_current_user_required

    def _accept(*, me=None, invite_row=None, profile_row=None, redeemed=True, authenticated=True):
        app = FastAPI()
        app.include_router(invites.router)
        if authenticated:
            app.dependency_overrides[get_current_user_required] = lambda: me or {
                "user_id": "u-1",
                "username": "pat",
                "role": (profile_row or {}).get("role", "team-fan"),
            }

        service = MagicMock()
        service.validate_invite_code.return_value = invite_row
        service.redeem_invitation.return_value = redeemed
        monkeypatch.setattr(invites, "InviteService", lambda _client: service)
        db = FakeDb(profile_row)
        monkeypatch.setattr(invites, "service_client", db)

        response = TestClient(app).post("/api/invites/accept", json={"invite_code": CODE})
        return SimpleNamespace(response=response, service=service, db=db)

    return _accept


class TestWhoMayAccept:
    def test_anonymous_is_refused(self, accept):
        t = accept(authenticated=False, invite_row=invite(), profile_row=profile("team-fan"))

        assert t.response.status_code == 401
        t.service.redeem_invitation.assert_not_called()

    def test_a_service_account_is_refused(self, accept):
        t = accept(
            me={"service_name": "scraper", "role": "service_account"},
            invite_row=invite(),
            profile_row=profile("team-fan"),
        )

        assert t.response.status_code == 403
        t.service.redeem_invitation.assert_not_called()

    def test_an_invite_for_another_address_is_refused(self, accept):
        t = accept(invite_row=invite(email="someone@else.com"), profile_row=profile("team-fan"))

        assert t.response.status_code == 403
        assert "someone@else.com" not in t.response.text
        assert "pat@example.com" not in t.response.text
        t.service.redeem_invitation.assert_not_called()
        assert t.db.profile_updates == []

    def test_the_address_match_ignores_case(self, accept):
        t = accept(invite_row=invite(email="Pat@Example.com"), profile_row=profile("team-fan"))

        assert t.response.status_code == 200


class TestInvalidInvites:
    def test_an_invalid_or_used_invite_is_refused(self, accept):
        t = accept(invite_row=None, profile_row=profile("team-fan"))

        assert t.response.status_code == 400
        assert t.response.json()["detail"] == "Invalid or expired invite code"
        t.service.redeem_invitation.assert_not_called()

    def test_an_unclaimable_roster_invite_is_refused(self, accept):
        t = accept(
            invite_row=invite("team_player", claimable=False, claim_reason="Spot already claimed."),
            profile_row=profile("team-fan"),
        )

        assert t.response.status_code == 400
        t.service.redeem_invitation.assert_not_called()

    def test_losing_a_concurrent_redeem_changes_nothing(self, accept):
        """Redeem is the atomic claim and runs first: if another redemption
        won, the profile is not touched."""
        t = accept(invite_row=invite("team_manager"), profile_row=profile("team-fan"), redeemed=False)

        assert t.response.status_code == 400
        assert t.db.profile_updates == []
        assert t.db.audit_rows == []


class TestRoles:
    def test_an_admin_accepting_a_fan_invite_is_not_demoted(self, accept):
        t = accept(invite_row=invite("team_fan"), profile_row=profile("admin"))

        assert t.response.status_code == 200
        body = t.response.json()
        assert body["role"] == "admin"
        assert body["role_changed"] is False
        assert t.db.profile_updates == []
        t.service.redeem_invitation.assert_called_once_with(CODE, "u-1")

    def test_a_fan_accepting_a_team_manager_invite_is_promoted(self, accept):
        t = accept(invite_row=invite("team_manager"), profile_row=profile("team-fan"))

        assert t.response.status_code == 200
        assert t.response.json() == {
            "success": True,
            "role": "team-manager",
            "role_changed": True,
            "team_name": "IFA",
            "club_name": None,
        }
        assert t.db.profile_updates == [
            {"role": "team-manager", "team_id": 5, "club_id": None, "assigned_age_group_id": None}
        ]
        # The team manager assignment row is redeem_invitation's side effect.
        t.service.redeem_invitation.assert_called_once_with(CODE, "u-1")

    def test_same_rank_keeps_the_team(self, accept):
        """A fan of one team opening another team's fan invite: role unchanged,
        so team/club stay as they were."""
        t = accept(invite_row=invite("team_fan"), profile_row=profile("team-fan", team_id=9))

        assert t.response.status_code == 200
        assert t.response.json()["role_changed"] is False
        assert t.db.profile_updates == []

    @pytest.mark.parametrize(
        "current,invite_type,promoted",
        [
            ("team-fan", "team_player", True),
            ("team-player", "team_fan", False),
            ("team-manager", "team_player", False),
            ("team_manager", "club_manager", True),
            ("club_manager", "team_manager", False),
            ("admin", "club_manager", False),
            ("club-fan", "team_fan", False),
            ("mystery-role", "club_manager", False),
        ],
    )
    def test_rank_order(self, current, invite_type, promoted):
        from api.invites import is_promotion
        from auth import role_for_invite_type

        assert is_promotion(current, role_for_invite_type(invite_type)) is promoted


class TestAudit:
    def test_a_promotion_is_audited_with_before_and_after(self, accept):
        t = accept(invite_row=invite("team_manager"), profile_row=profile("team-fan"))

        (row,) = t.db.audit_rows
        assert row["actor_id"] == row["target_id"] == "u-1"
        assert row["changes"]["role"] == {"from": "team-fan", "to": "team-manager"}
        assert row["changes"]["team_id"] == {"from": None, "to": 5}
        assert row["changes"]["invite_accepted"]["to"] == {"invite_id": "inv-1", "invite_type": "team_manager"}

    def test_an_acceptance_without_a_role_change_is_still_recorded(self, accept):
        t = accept(invite_row=invite("team_fan"), profile_row=profile("admin"))

        (row,) = t.db.audit_rows
        assert set(row["changes"]) == {"invite_accepted"}

    def test_a_failed_audit_write_does_not_fail_the_acceptance(self, accept, monkeypatch):
        from api import invites

        db = FakeDb(profile("team-fan"))
        db.table("admin_user_audit_log").insert.side_effect = Exception("db down")
        service = MagicMock()
        service.validate_invite_code.return_value = invite("team_manager")
        service.redeem_invitation.return_value = True
        monkeypatch.setattr(invites, "InviteService", lambda _client: service)
        monkeypatch.setattr(invites, "service_client", db)
        from auth import get_current_user_required

        app = FastAPI()
        app.include_router(invites.router)
        app.dependency_overrides[get_current_user_required] = lambda: {"user_id": "u-1", "role": "team-fan"}

        response = TestClient(app).post("/api/invites/accept", json={"invite_code": CODE})

        assert response.status_code == 200
