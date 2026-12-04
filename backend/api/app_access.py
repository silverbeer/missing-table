"""App access requests API (SB-1957).

A signed-in user asks for the Android app or the iPhone beta from their
profile; an admin approves or declines in Admin → App access. Rules and
writes: ``services/app_access.py``.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Literal

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from dao.supabase_client import create_supabase_client

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auth import get_current_user_required, require_admin
from dao.match_dao import SupabaseConnection as DbConnectionHolder
from notifications.invite_request_alerts import format_app_access_alert, notify_admins
from notifications.ops_events import emit_app_access_request
from services.app_access import AppAccessError, AppAccessService

logger = structlog.get_logger(__name__)

# Service-role client: the table has RLS on and no policies. The endpoints
# are the trust gate — a user only ever reads and writes their own rows.
_supabase_url = os.getenv("SUPABASE_URL", "")
_service_key = os.getenv("SUPABASE_SERVICE_KEY")
_client = create_supabase_client(_supabase_url, _service_key) if _service_key else DbConnectionHolder().client


def get_service() -> AppAccessService:
    return AppAccessService(_client)


router = APIRouter(prefix="/api/app-access", tags=["app-access"])


def _user_id(user: dict[str, Any]) -> str:
    uid = user.get("user_id") or user.get("id") or user.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="Sign in to ask for app access")
    return str(uid)


class AppAccessCreate(BaseModel):
    platform: Literal["android", "ios"]
    note: str | None = Field(None, max_length=500)
    # iPhone only: the Apple Account email TestFlight invites. Defaults to the account's email.
    testflight_email: str | None = Field(None, max_length=255)


class AppAccessDecision(BaseModel):
    admin_notes: str | None = Field(None, max_length=1000)


@router.get("/me")
async def my_app_access(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    service: AppAccessService = Depends(get_service),
):
    """``{android: {has_access, request}, ios: {has_access, request}}`` for the signed-in user."""
    try:
        return service.summary(_user_id(current_user))
    except HTTPException:
        raise
    except Exception:
        logger.exception("app_access_summary_failed")
        raise HTTPException(status_code=500, detail="Could not load your app access") from None


@router.post("/requests", status_code=201)
async def request_app_access(
    payload: AppAccessCreate,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    service: AppAccessService = Depends(get_service),
):
    """Ask for the Android app or the iPhone beta. 409 when it makes no sense (already has it, already asked)."""
    uid = _user_id(current_user)
    try:
        service.create(uid, payload.platform, note=payload.note, testflight_email=payload.testflight_email)
    except AppAccessError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except Exception:
        logger.exception("app_access_request_failed", platform=payload.platform)
        raise HTTPException(status_code=500, detail="Could not send your request. Try again.") from None
    who = current_user.get("display_name") or current_user.get("username") or "A user"
    background_tasks.add_task(notify_admins, format_app_access_alert(str(who), payload.platform))
    # Slack #mt-admin-new-users via sb-notify (SB-1959).
    background_tasks.add_task(emit_app_access_request, str(who), payload.platform)
    return service.summary(uid)


@router.get("/admin/requests")
async def list_app_access_requests(
    status: str | None = Query(None, pattern="^(pending|approved|declined)$"),
    _admin: dict[str, Any] = Depends(require_admin),
    service: AppAccessService = Depends(get_service),
):
    """Every request, newest first, with its user (admin)."""
    try:
        return service.list_admin(status)
    except Exception:
        logger.exception("app_access_list_failed")
        raise HTTPException(status_code=500, detail="Could not load app access requests") from None


def _decide(fn, request_id: str, *args):
    try:
        return fn(request_id, *args)
    except LookupError:
        raise HTTPException(status_code=404, detail="Request not found") from None
    except AppAccessError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except Exception:
        logger.exception("app_access_decision_failed", request_id=request_id)
        raise HTTPException(status_code=500, detail="Could not update the request") from None


@router.post("/admin/requests/{request_id}/approve")
async def approve_app_access(
    request_id: str,
    payload: AppAccessDecision | None = None,
    admin: dict[str, Any] = Depends(require_admin),
    service: AppAccessService = Depends(get_service),
):
    """Android: the account becomes an Android user. iPhone: added to TestFlight (its outcome on the row)."""
    return _decide(service.approve, request_id, _user_id(admin), payload.admin_notes if payload else None)


@router.post("/admin/requests/{request_id}/decline")
async def decline_app_access(
    request_id: str,
    payload: AppAccessDecision | None = None,
    admin: dict[str, Any] = Depends(require_admin),
    service: AppAccessService = Depends(get_service),
):
    return _decide(service.decline, request_id, _user_id(admin), payload.admin_notes if payload else None)


@router.post("/admin/requests/{request_id}/testflight/retry")
async def retry_app_access_testflight(
    request_id: str,
    _admin: dict[str, Any] = Depends(require_admin),
    service: AppAccessService = Depends(get_service),
):
    return _decide(service.retry_testflight, request_id)
