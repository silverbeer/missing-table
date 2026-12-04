"""
Invite Request API endpoints for Missing Table

Handles public invite request submissions and admin management.
"""

import os
import sys
from datetime import datetime
from typing import Literal

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field, model_validator

from dao.supabase_client import create_supabase_client

logger = structlog.get_logger(__name__)

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auth import get_current_user_required
from dao.match_dao import SupabaseConnection as DbConnectionHolder
from notifications.invite_request_alerts import notify_new_invite_request
from notifications.ops_events import emit_invite_request
from rate_limiter import RATE_LIMITS, rate_limit
from services.email_service import EmailService
from services.invite_request_profile import describe_requester, profile_error

# Initialize database connection with service role for admin operations
supabase_url = os.getenv("SUPABASE_URL", "")
service_key = os.getenv("SUPABASE_SERVICE_KEY")

# Create service role client for operations that bypass RLS
if service_key:
    service_client = create_supabase_client(supabase_url, service_key)
else:
    # Fallback to regular connection if service key not available
    db_conn_holder_obj = DbConnectionHolder()
    service_client = db_conn_holder_obj.client

router = APIRouter(prefix="/api/invite-requests", tags=["invite-requests"])

# Embedded through invite_requests.invitation_id (SB-1312)
LINKED_INVITATION_COLUMNS = "id, invite_code, invite_type, status, testflight_status, testflight_error, android_user"
# The requester's age group by name, for the admin list (SB-2001).
REQUEST_SELECT = f"*, age_group:age_groups(id, name), invitation:invitations({LINKED_INVITATION_COLUMNS})"


# Pydantic models
class InviteRequestCreate(BaseModel):
    """Model for creating a new invite request"""

    email: EmailStr = Field(..., description="Email address of the requester")
    name: str = Field(..., min_length=1, max_length=255, description="Name of the requester")
    team: str = Field(..., min_length=1, max_length=255, description="Team or club affiliation (required, SB-2001)")
    reason: str | None = Field(None, description="Reason for wanting to join")
    wants_ios_beta: bool = Field(False, description="Requester wants the iPhone beta")
    wants_android: bool = Field(False, description="Requester wants the Android app (SB-1957)")
    website: str | None = Field(None, description="Honeypot field - should be empty")
    # Who is asking (SB-2001). A player names one team exactly; a fan may
    # follow one team or a whole club. Rules: services/invite_request_profile.
    requester_role: Literal["player", "fan"] = Field(..., description="player or fan")
    age_group: str | None = Field(None, description="Age group name, e.g. U15")
    team_level: Literal["hg", "ad"] | None = Field(None, description="hg or ad")
    jersey_number: int | None = Field(None, description="Players only, 0-99")

    @model_validator(mode="after")
    def _profile(self):
        self.team = self.team.strip()
        if not self.team:
            raise ValueError("Enter your team or club.")
        error = profile_error(self.requester_role, self.age_group, self.team_level, self.jersey_number)
        if error:
            raise ValueError(error)
        return self

    @property
    def requester(self) -> str | None:
        """One line for admin alerts: "Player · U15 HG · #7"."""
        return describe_requester(self.requester_role, self.age_group, self.team_level, self.jersey_number)


class LinkedInvitation(BaseModel):
    """The invitation an admin created from a request (SB-1312)"""

    id: str
    invite_code: str
    invite_type: str
    status: str
    testflight_status: str | None = None
    testflight_error: str | None = None
    android_user: bool = False


class AgeGroupRef(BaseModel):
    id: int
    name: str


class InviteRequestResponse(BaseModel):
    """Model for invite request response"""

    id: str
    email: str
    name: str
    team: str | None
    reason: str | None
    wants_ios_beta: bool = False
    wants_android: bool = False
    # SB-2001; null on requests made before these were asked.
    requester_role: str | None = None
    age_group_id: int | None = None
    age_group: AgeGroupRef | None = None
    team_level: str | None = None
    jersey_number: int | None = None
    status: str
    created_at: datetime
    updated_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    admin_notes: str | None
    invitation_id: str | None = None
    invitation: LinkedInvitation | None = None


class InviteRequestStatusUpdate(BaseModel):
    """Model for updating invite request status.

    No "approved": a request is approved only by creating its invitation
    (SB-1392), so an approved request always has one.
    """

    status: str = Field(..., pattern="^(pending|rejected|existing_user)$")
    admin_notes: str | None = Field(None, description="Admin notes about the decision")


class TestRejectionEmail(BaseModel):
    """Request body for sending a test rejection email to an arbitrary address."""

    to_email: EmailStr = Field(..., description="Recipient address")
    name: str = Field("Test User", min_length=1, max_length=255)


class InviteRequestStats(BaseModel):
    """Statistics about invite requests"""

    total: int
    pending: int
    approved: int
    rejected: int
    existing_user: int = 0


# Public endpoint - no auth required
@router.post("", status_code=201)
@rate_limit(RATE_LIMITS["invite_request"])
async def create_invite_request(request: Request, payload: InviteRequestCreate, background_tasks: BackgroundTasks):
    """
    Submit a new invite request (public endpoint).

    Anyone can submit an invite request without authentication.
    Duplicate email submissions are allowed (users can re-submit).
    """
    try:
        # Honeypot check - if filled, it's a bot
        if payload.website:
            # Return fake success to not alert the bot
            return {
                "success": True,
                "message": "Thank you for your interest! We'll review your request and reach out soon.",
            }

        # Check for existing pending request with same email
        existing = (
            service_client.table("invite_requests")
            .select("id, status")
            .eq("email", payload.email)
            .eq("status", "pending")
            .execute()
        )

        if existing.data:
            # Return success anyway - we don't want to reveal if email exists
            return {
                "success": True,
                "message": "Thank you for your interest! We'll review your request and reach out soon.",
            }

        # The form offers a fixed list of age group names; store the id.
        age_group_id = None
        if payload.age_group:
            ag = service_client.table("age_groups").select("id").eq("name", payload.age_group).limit(1).execute()
            if not ag.data:
                raise HTTPException(status_code=422, detail="Choose an age group.")
            age_group_id = ag.data[0]["id"]

        # Insert new invite request
        result = (
            service_client.table("invite_requests")
            .insert(
                {
                    "email": payload.email,
                    "name": payload.name,
                    "team": payload.team,
                    "reason": payload.reason,
                    "wants_ios_beta": payload.wants_ios_beta,
                    "wants_android": payload.wants_android,
                    "requester_role": payload.requester_role,
                    "age_group_id": age_group_id,
                    "team_level": payload.team_level,
                    "jersey_number": payload.jersey_number,
                    "status": "pending",
                }
            )
            .execute()
        )

        if result.data:
            # Ping admins after the response is sent; never fails the request.
            background_tasks.add_task(
                notify_new_invite_request,
                payload.name,
                payload.team,
                payload.wants_ios_beta,
                payload.wants_android,
                payload.requester,
            )
            # Slack #mt-admin-new-users via sb-notify (SB-1959).
            background_tasks.add_task(
                emit_invite_request,
                payload.name,
                payload.team,
                payload.wants_ios_beta,
                payload.wants_android,
                payload.requester,
            )
            return {
                "success": True,
                "message": "Thank you for your interest! We'll review your request and reach out soon.",
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to submit invite request")

    except HTTPException:
        raise
    except Exception:
        logger.exception("Error creating invite request")
        raise HTTPException(status_code=500, detail="An error occurred while submitting your request") from None


# Admin endpoints
@router.get("", response_model=list[InviteRequestResponse])
async def list_invite_requests(
    current_user=Depends(get_current_user_required),
    status: str | None = Query(None, pattern="^(pending|approved|rejected|existing_user)$"),
    ios_beta: bool | None = Query(None, description="Filter by the iPhone-beta opt-in"),
    android: bool | None = Query(None, description="Filter by the Android-app opt-in (SB-1957)"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """
    List all invite requests (admin only).

    Supports filtering by status, iPhone-beta opt-in, and pagination.
    """
    if current_user.get("role") not in ["admin", "club_manager"]:
        raise HTTPException(status_code=403, detail="Only admins can view invite requests")

    try:
        query = (
            service_client.table("invite_requests")
            .select(REQUEST_SELECT)
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
        )

        if status:
            query = query.eq("status", status)

        if ios_beta is not None:
            query = query.eq("wants_ios_beta", ios_beta)

        if android is not None:
            query = query.eq("wants_android", android)

        result = query.execute()

        return result.data or []

    except Exception:
        logger.exception("Error listing invite requests")
        raise HTTPException(status_code=500, detail="Failed to retrieve invite requests") from None


@router.get("/stats", response_model=InviteRequestStats)
async def get_invite_request_stats(current_user=Depends(get_current_user_required)):
    """
    Get statistics about invite requests (admin only).
    """
    if current_user.get("role") not in ["admin", "club_manager"]:
        raise HTTPException(status_code=403, detail="Only admins can view invite request stats")

    try:
        # Get counts by status
        all_requests = service_client.table("invite_requests").select("status").execute()

        stats = {"total": 0, "pending": 0, "approved": 0, "rejected": 0, "existing_user": 0}

        if all_requests.data:
            stats["total"] = len(all_requests.data)
            for req in all_requests.data:
                status = req.get("status", "pending")
                if status in stats:
                    stats[status] += 1

        return stats

    except Exception:
        logger.exception("Error getting invite request stats")
        raise HTTPException(status_code=500, detail="Failed to retrieve statistics") from None


@router.get("/{request_id}", response_model=InviteRequestResponse)
async def get_invite_request(request_id: str, current_user=Depends(get_current_user_required)):
    """
    Get a specific invite request by ID (admin only).
    """
    if current_user.get("role") not in ["admin", "club_manager"]:
        raise HTTPException(status_code=403, detail="Only admins can view invite requests")

    try:
        result = service_client.table("invite_requests").select(REQUEST_SELECT).eq("id", request_id).execute()

        if not result.data:
            raise HTTPException(status_code=404, detail="Invite request not found")

        return result.data[0]

    except HTTPException:
        raise
    except Exception:
        logger.exception("Error getting invite request")
        raise HTTPException(status_code=500, detail="Failed to retrieve invite request") from None


@router.post("/test-rejection-email")
async def send_test_rejection_email(
    payload: TestRejectionEmail,
    current_user=Depends(get_current_user_required),
):
    """
    Send the rejection email to an arbitrary address so admins can preview
    the template before a real Reject (SB-1407), without a throwaway
    invite_requests row.

    Admin only.
    """
    if current_user.get("role") not in ["admin", "club_manager"]:
        raise HTTPException(status_code=403, detail="Only admins can send test emails")

    try:
        email_service = EmailService()
    except Exception:
        logger.exception("EmailService init failed for test-rejection-email")
        raise HTTPException(status_code=503, detail="Email service is unavailable") from None

    sent = email_service.send_invite_request_rejection(to_email=payload.to_email, name=payload.name)
    if not sent:
        raise HTTPException(status_code=502, detail="Email send failed")

    return {"success": True, "message": f"Test rejection email sent to {payload.to_email}"}


@router.put("/{request_id}/status")
async def update_invite_request_status(
    request_id: str,
    status_update: InviteRequestStatusUpdate,
    current_user=Depends(get_current_user_required),
):
    """
    Reject an invite request, close it as from an existing user, or reset
    one to pending (admin only). Only a rejection emails the requester;
    existing_user closes it silently (SB-1408).

    Approving is done by creating the invitation from the request
    (POST /api/invites/admin/... with invite_request_id), never here.
    """
    if current_user.get("role") not in ["admin", "club_manager"]:
        raise HTTPException(status_code=403, detail="Only admins can update invite requests")

    try:
        # Get current request
        existing = service_client.table("invite_requests").select("*").eq("id", request_id).execute()

        if not existing.data:
            raise HTTPException(status_code=404, detail="Invite request not found")

        previous = existing.data[0]
        # A linked request's invitation exists; resetting would strand it and
        # the request could never be linked again (SB-1392).
        if previous.get("invitation_id"):
            raise HTTPException(
                status_code=409, detail="Invite request already has an invitation; cancel the invitation instead"
            )

        # Get user ID
        user_id = current_user.get("id") or current_user.get("user_id") or current_user.get("sub")

        # Update the request
        update_data = {
            "status": status_update.status,
            "reviewed_by": user_id,
            "reviewed_at": datetime.utcnow().isoformat(),
        }

        if status_update.admin_notes:
            update_data["admin_notes"] = status_update.admin_notes

        result = service_client.table("invite_requests").update(update_data).eq("id", request_id).execute()

        if not result.data:
            raise HTTPException(status_code=500, detail="Failed to update invite request")

        updated_request = result.data[0]

        # On rejection, tell the requester (SB-1392) - once, not again when
        # an already-rejected request is rejected. Email failures are logged
        # but never fail the API call.
        email_sent = False
        if status_update.status == "rejected" and previous.get("status") != "rejected":
            try:
                email_service = EmailService()
                email_sent = email_service.send_invite_request_rejection(
                    to_email=updated_request["email"],
                    name=updated_request["name"],
                )
            except Exception:
                logger.exception(
                    "Failed to send invite-request rejection email",
                    extra={"request_id": request_id},
                )

        return {
            "success": True,
            "message": f"Invite request {status_update.status}",
            "request": updated_request,
            "email_sent": email_sent,
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Error updating invite request")
        raise HTTPException(status_code=500, detail="Failed to update invite request") from None


@router.delete("/{request_id}")
async def delete_invite_request(request_id: str, current_user=Depends(get_current_user_required)):
    """
    Delete an invite request (admin only).

    Use with caution - this permanently removes the request.
    """
    if current_user.get("role") not in ["admin", "club_manager"]:
        raise HTTPException(status_code=403, detail="Only admins can delete invite requests")

    try:
        # Check if request exists
        existing = service_client.table("invite_requests").select("id").eq("id", request_id).execute()

        if not existing.data:
            raise HTTPException(status_code=404, detail="Invite request not found")

        # Delete the request
        service_client.table("invite_requests").delete().eq("id", request_id).execute()

        return {"success": True, "message": "Invite request deleted successfully"}

    except HTTPException:
        raise
    except Exception:
        logger.exception("Error deleting invite request")
        raise HTTPException(status_code=500, detail="Failed to delete invite request") from None
