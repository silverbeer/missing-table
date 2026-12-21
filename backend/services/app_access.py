"""App access requests (SB-1957): a signed-in user asks for the Android app or
the iPhone beta from their profile; an admin approves or declines.

- Android: approving sets ``user_profiles.android_user`` (SB-1460), which shows
  the "Install the Android app" link on the web.
- iPhone: approving adds the user's Apple Account email to the TestFlight
  external group (``testflight_client``, SB-1314). The outcome is recorded on
  the request; a TestFlight failure never fails the approval, and an admin can
  retry it, as with an iPhone beta invite.

The rules are pure functions; ``AppAccessService`` does the reads and writes
through a service-role Supabase client (the table is RLS-on, no policies).
"""

from __future__ import annotations

from datetime import UTC, datetime

import structlog

from dao.profile_cache import forget_user_profile

logger = structlog.get_logger(__name__)

TABLE = "app_access_requests"
PLATFORMS = ("android", "ios")
PLATFORM_NAMES = {"android": "the Android app", "ios": "the iPhone beta"}


class AppAccessError(ValueError):
    """A request or decision the rules refuse; the message is safe to show."""


# --- pure rules -------------------------------------------------------------


def has_access(platform: str, profile: dict | None, requests: list[dict]) -> bool:
    """Whether the user already has ``platform``.

    Android is the profile flag, however it was set (an admin's edit, an
    invite, an approved request). The iPhone beta is an approved request whose
    TestFlight add went through.
    """
    if platform == "android":
        return bool((profile or {}).get("android_user"))
    return any(
        r.get("platform") == "ios" and r.get("status") == "approved" and r.get("testflight_status") == "added"
        for r in requests
    )


def check_can_request(platform: str, profile: dict | None, requests: list[dict]) -> None:
    """Raise ``AppAccessError`` when a new request makes no sense."""
    if platform not in PLATFORMS:
        raise AppAccessError("Unknown app")
    if has_access(platform, profile, requests):
        raise AppAccessError(f"You already have {PLATFORM_NAMES[platform]}.")
    if any(r.get("platform") == platform and r.get("status") == "pending" for r in requests):
        raise AppAccessError(f"Your request for {PLATFORM_NAMES[platform]} is already waiting for an admin.")


def latest_by_platform(requests: list[dict]) -> dict[str, dict | None]:
    """The newest request per platform (rows arrive in any order)."""
    out: dict[str, dict | None] = dict.fromkeys(PLATFORMS)
    for r in sorted(requests, key=lambda r: str(r.get("created_at") or "")):
        if r.get("platform") in out:
            out[r["platform"]] = r
    return out


def access_summary(profile: dict | None, requests: list[dict]) -> dict:
    """What the profile page shows: ``{android: {...}, ios: {...}}``.

    Each platform: ``has_access``, and the latest request as ``request`` (null
    when the user never asked), so the page can show pending / declined / the
    TestFlight outcome.
    """
    latest = latest_by_platform(requests)
    return {
        p: {"has_access": has_access(p, profile, requests), "request": public_request(latest[p])} for p in PLATFORMS
    }


def public_request(row: dict | None) -> dict | None:
    """A request as its owner sees it: no reviewer id, no tester id."""
    if not row:
        return None
    return {
        k: row.get(k)
        for k in (
            "id",
            "platform",
            "status",
            "note",
            "testflight_email",
            "testflight_status",
            "created_at",
            "reviewed_at",
        )
    }


def resolve_testflight_email(given: str | None, profile: dict | None) -> str | None:
    """The Apple Account email: as typed, else the account's email."""
    email = (given or "").strip() or ((profile or {}).get("email") or "").strip()
    return email or None


# --- reads and writes ---------------------------------------------------------


class AppAccessService:
    def __init__(self, client):
        self.client = client

    def _profile(self, user_id: str) -> dict | None:
        rows = (
            self.client.table("user_profiles")
            .select("id, username, display_name, email, android_user")
            .eq("id", user_id)
            .execute()
            .data
            or []
        )
        return rows[0] if rows else None

    def _requests(self, user_id: str) -> list[dict]:
        return self.client.table(TABLE).select("*").eq("user_id", user_id).execute().data or []

    def summary(self, user_id: str) -> dict:
        return access_summary(self._profile(user_id), self._requests(user_id))

    def create(self, user_id: str, platform: str, *, note: str | None, testflight_email: str | None) -> dict:
        profile = self._profile(user_id)
        requests = self._requests(user_id)
        check_can_request(platform, profile, requests)
        row = {"user_id": user_id, "platform": platform, "status": "pending", "note": (note or "").strip() or None}
        if platform == "ios":
            email = resolve_testflight_email(testflight_email, profile)
            if not email:
                raise AppAccessError("Add the email of your Apple Account so TestFlight can invite you.")
            row["testflight_email"] = email
        try:
            data = self.client.table(TABLE).insert(row).execute().data or []
        except Exception as e:
            # The one-pending index: a double click raced the check above.
            if "app_access_one_pending" in str(e):
                raise AppAccessError(
                    f"Your request for {PLATFORM_NAMES[platform]} is already waiting for an admin."
                ) from None
            raise
        if not data:
            raise RuntimeError("app access request not created")
        return data[0]

    def list_admin(self, status: str | None) -> list[dict]:
        query = (
            self.client.table(TABLE)
            .select("*, user:user_profiles!app_access_requests_user_id_fkey(id, username, display_name, email)")
            .order("created_at", desc=True)
            .limit(200)
        )
        if status:
            query = query.eq("status", status)
        return query.execute().data or []

    def _get(self, request_id: str) -> dict:
        rows = self.client.table(TABLE).select("*").eq("id", request_id).execute().data or []
        if not rows:
            raise LookupError("Request not found")
        return rows[0]

    def _review(self, request_id: str, admin_id: str, status: str, admin_notes: str | None) -> dict:
        update = {
            "status": status,
            "reviewed_by": admin_id,
            "reviewed_at": datetime.now(UTC).isoformat(),
        }
        if admin_notes is not None:
            update["admin_notes"] = admin_notes.strip() or None
        data = self.client.table(TABLE).update(update).eq("id", request_id).execute().data or []
        return data[0] if data else {}

    def approve(self, request_id: str, admin_id: str, admin_notes: str | None = None) -> dict:
        req = self._get(request_id)
        if req.get("status") != "pending":
            raise AppAccessError(f"This request is already {req.get('status')}.")
        if req["platform"] == "android":
            self.client.table("user_profiles").update({"android_user": True}).eq("id", req["user_id"]).execute()
            forget_user_profile(req["user_id"])
            return self._review(request_id, admin_id, "approved", admin_notes)
        reviewed = self._review(request_id, admin_id, "approved", admin_notes)
        return self._add_to_testflight({**req, **reviewed})

    def decline(self, request_id: str, admin_id: str, admin_notes: str | None = None) -> dict:
        req = self._get(request_id)
        if req.get("status") != "pending":
            raise AppAccessError(f"This request is already {req.get('status')}.")
        return self._review(request_id, admin_id, "declined", admin_notes)

    def retry_testflight(self, request_id: str) -> dict:
        req = self._get(request_id)
        if req.get("platform") != "ios" or req.get("status") != "approved":
            raise AppAccessError("Only an approved iPhone beta request goes to TestFlight.")
        if req.get("testflight_status") == "removed":
            raise AppAccessError("This tester was removed when their account was deleted.")
        return self._add_to_testflight(req)

    def _add_to_testflight(self, req: dict) -> dict:
        """Add the request's email to the TestFlight group; record the outcome. Never raises."""
        from services import testflight_client

        profile = self._profile(req["user_id"]) or {}
        first, _, last = (profile.get("display_name") or "").partition(" ")
        try:
            result = testflight_client.add_tester(req.get("testflight_email"), first or None, last or None)
        except Exception as e:  # add_tester never raises; belt and braces
            result = testflight_client.TesterResult(status=testflight_client.STATUS_FAILED, error=str(e))
        update = {"testflight_status": result.status, "testflight_error": result.error}
        if result.tester_id:
            update["testflight_tester_id"] = result.tester_id
        try:
            self.client.table(TABLE).update(update).eq("id", req["id"]).execute()
        except Exception as e:
            logger.error("app_access_testflight_record_failed", request_id=req["id"], error=str(e))
        if result.status != testflight_client.STATUS_ADDED:
            logger.warning("app_access_testflight_add_failed", request_id=req["id"], error=result.error)
        return {**req, **update}

    def testflight_tester_ids(self, user_id: str) -> list[str]:
        """The user's TestFlight testers from approved requests: read before the account is deleted."""
        try:
            rows = (
                self.client.table(TABLE)
                .select("testflight_tester_id")
                .eq("user_id", user_id)
                .eq("testflight_status", "added")
                .execute()
                .data
                or []
            )
        except Exception as e:
            logger.error("app_access_tester_lookup_failed", user_id=user_id, error=str(e))
            return []
        return [r["testflight_tester_id"] for r in rows if r.get("testflight_tester_id")]


def remove_testers(tester_ids: list[str]) -> int:
    """Remove TestFlight testers after an account is deleted. Best effort, never raises."""
    from services import testflight_client

    removed = 0
    for tester_id in tester_ids:
        try:
            result = testflight_client.remove_tester(tester_id)
        except Exception as e:
            logger.error("app_access_tester_remove_failed", error=str(e))
            continue
        if result.status == testflight_client.STATUS_REMOVED:
            removed += 1
    return removed
