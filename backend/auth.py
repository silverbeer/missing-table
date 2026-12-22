"""
Authentication and authorization utilities for the sports league backend.
"""

import logging
import os
import secrets
from datetime import UTC, datetime, timedelta
from functools import wraps
from typing import Any

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from supabase import Client

from dao.profile_cache import cached_profile_rows, remember_profile_rows

load_dotenv()

# JWKS client for ES256 token verification (cached)
_jwks_client: PyJWKClient | None = None
JWKS_LIFESPAN_SECONDS = 3600

logger = logging.getLogger(__name__)

# Canonical role for each invite_type (SB-798).
#
# This mapping existed in four places and one of them disagreed: the email /
# OAuth signup path mapped club_fan -> "club_fan" while the other three mapped
# it to "club-fan". Both spellings pass user_profiles_role_check, so nothing
# failed — the database simply accumulated the same role under two names
# depending on which door a user came through, and every exact-match comparison
# downstream then covered only half of them.
#
# Note the asymmetry is real, not a typo to "fix": club_manager is canonically
# the UNDERSCORE form, and "club-manager" is not permitted by the constraint at
# all. The others are canonically hyphenated.
INVITE_TYPE_TO_ROLE: dict[str, str] = {
    "club_manager": "club_manager",
    "club_fan": "club-fan",
    "team_manager": "team-manager",
    "team_player": "team-player",
    "team_fan": "team-fan",
}

# Role assigned when an invite carries no recognisable type.
DEFAULT_ROLE = "team-fan"


def role_for_invite_type(invite_type: str | None) -> str:
    """Canonical role for an invite_type, or the default for anything unknown."""
    return INVITE_TYPE_TO_ROLE.get(invite_type or "", DEFAULT_ROLE)


def fan_age_group_for_invite(invite: dict[str, Any]) -> int | None:
    """The age group a team-fan invite names, which becomes the fan's "my team" pick
    (SB-1543). Every other type: None, so re-signing into another role clears a stale
    pick. Managers and players keep age groups in their own tables."""
    return invite.get("age_group_id") if invite.get("invite_type") == "team_fan" else None


security = HTTPBearer()

# API-only accounts (SB-1145): the token audience accepted on /api/ai/* only,
# and how long an admin may mint one for.
AI_API_AUDIENCE = "mt-ai-api"
# A short-lived token MT mints for one chat turn answered by sb-agents (SB-1529): it lets
# mt-agent call mt-mcp as the signed-in user. Only mt-mcp accepts this audience, and caps
# it to read/my/self whatever the role (mt_mcp.scopes.DELEGATED_CAP).
DELEGATED_AUDIENCE = "mt-mcp-delegated"
DELEGATED_TTL_SECONDS = 300
AI_API_TOKEN_DEFAULT_DAYS = 7
AI_API_TOKEN_MAX_DAYS = 30


# ============================================================================
# Username Authentication Helper Functions
# ============================================================================


def username_to_internal_email(username: str) -> str:
    """
    Convert username to internal email format for Supabase Auth.

    Example: gabe_ifa_35 -> gabe_ifa_35@missingtable.local
    """
    return f"{username.lower()}@missingtable.local"


def internal_email_to_username(email: str) -> str | None:
    """
    Extract username from internal email format.

    Example: gabe_ifa_35@missingtable.local -> gabe_ifa_35
    Returns None if not an internal email.
    """
    if email.endswith("@missingtable.local"):
        return email.replace("@missingtable.local", "")
    return None


def is_internal_email(email: str) -> bool:
    """Check if email is an internal format."""
    return email.endswith("@missingtable.local")


async def check_username_available(supabase_client: Client, username: str) -> bool:
    """
    Check if username is available.

    Returns True if username is available, False if taken.
    """
    try:
        result = supabase_client.table("user_profiles").select("id").eq("username", username.lower()).execute()

        return len(result.data) == 0
    except Exception as e:
        logger.error(f"Error checking username availability: {e}")
        raise


class AuthManager:
    def __init__(self, supabase_client: Client):
        self.supabase = supabase_client
        self.jwt_secret = os.getenv("SUPABASE_JWT_SECRET")
        self.service_account_secret = os.getenv("SERVICE_ACCOUNT_SECRET", secrets.token_urlsafe(32))

        if not self.jwt_secret:
            raise ValueError("SUPABASE_JWT_SECRET environment variable is required. Please set it in your .env file.")

    def verify_token(self, token: str, *, allow_oauth_client: bool = False) -> dict[str, Any] | None:
        """Verify JWT token and return user data.

        A token Supabase's OAuth 2.1 server issued to a third-party client (Claude's
        connector, SB-1970) is a normal session token plus a `client_id` claim. It is
        refused unless the caller opts in: only mt-mcp does, and caps its tiers
        (mt_mcp.scopes.OAUTH_CAP). Everywhere else it would be a full browser session.
        """
        global _jwks_client
        try:
            # Check token header to determine algorithm
            unverified_header = jwt.get_unverified_header(token)
            alg = unverified_header.get("alg", "HS256")

            if alg == "ES256":
                # Use JWKS for ES256 tokens (new Supabase CLI)
                supabase_url = os.getenv("SUPABASE_URL", "http://127.0.0.1:55321")
                jwks_url = f"{supabase_url}/auth/v1/.well-known/jwks.json"

                if _jwks_client is None:
                    # PyJWT re-downloads the key set every 300 s by default, inside
                    # whichever request comes next: at MT's traffic, a real share of
                    # requests (SB-2286). An unknown kid still refetches at once, so a
                    # new key works immediately; a key Supabase removes stays trusted
                    # for up to JWKS_LIFESPAN_SECONDS.
                    _jwks_client = PyJWKClient(jwks_url, lifespan=JWKS_LIFESPAN_SECONDS, timeout=5)

                signing_key = _jwks_client.get_signing_key_from_jwt(token)
                payload = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["ES256"],
                    audience="authenticated",
                )
            else:
                # Use symmetric secret for HS256 tokens (legacy/cloud)
                payload = jwt.decode(
                    token,
                    self.jwt_secret,
                    algorithms=["HS256"],
                    audience="authenticated",
                )

            user_id = payload.get("sub")
            if not user_id:
                return None

            oauth_client_id = payload.get("client_id")
            if oauth_client_id and not allow_oauth_client:
                logger.warning("OAuth client token refused outside mt-mcp")
                return None

            # Get user profile with role. Cached for 60 s (SB-2286): this ran on
            # every authenticated request. See dao/profile_cache.py.
            profile_rows = cached_profile_rows(user_id)
            if profile_rows is None:
                profile_rows = self.supabase.table("user_profiles").select("*").eq("id", user_id).execute().data or []
                remember_profile_rows(user_id, profile_rows)

            if not profile_rows:
                logger.warning(f"No profile found for user {user_id}")
                return None

            # If multiple profiles exist, take the first one (should be fixed by cleanup script)
            profile = profile_rows[0]
            if len(profile_rows) > 1:
                logger.warning(f"Multiple profiles found for user {user_id}, using first one")

            # An API account's auth user has no password and is banned, so no
            # session token should ever name one (SB-1150). Refuse it anyway:
            # their only credential is the /api/ai/* token (SB-1145), and it must
            # not become a general-purpose one.
            if profile.get("is_api_account"):
                logger.warning(f"Session token names API account {user_id}; refused")
                return None

            # Extract username from profile (primary identifier)
            username = profile.get("username")

            # Get email from JWT payload (might be internal email format)
            jwt_email = payload.get("email")

            # Distinguish between internal email (username@missingtable.local) and real email
            # Real email is stored in profile.email, internal email is in JWT
            if jwt_email and is_internal_email(jwt_email):
                # This is an internal email, extract username if not in profile
                if not username:
                    username = internal_email_to_username(jwt_email)
                real_email = profile.get("email")  # Optional real email from profile
            else:
                # Legacy user with real email in JWT
                real_email = jwt_email

            return {
                "user_id": user_id,
                "username": username,  # Primary identifier for username auth users
                "email": real_email,  # Real email (optional, for notifications)
                "role": profile["role"],
                "team_id": profile.get("team_id"),
                "club_id": profile.get("club_id"),  # For club managers
                "assigned_age_group_id": profile.get("assigned_age_group_id"),  # a fan's pick (SB-1543)
                "display_name": profile.get("display_name"),
                "is_test": profile.get("is_test", False),  # SB-85 test partition
                **({"oauth_client_id": oauth_client_id} if oauth_client_id else {}),
            }

        except jwt.ExpiredSignatureError:
            logger.warning("Token has expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {e}")
            return None
        except Exception as e:
            logger.error(f"Error verifying token: {e}")
            return None

    def create_service_account_token(self, service_name: str, permissions: list[str], expires_days: int = 365) -> str:
        """Create a service account JWT token for automated systems."""
        expiration = datetime.now(UTC) + timedelta(days=expires_days)

        payload = {
            "sub": f"service-{service_name}",
            "iss": "missing-table",
            "aud": "service-account",
            "exp": int(expiration.timestamp()),
            "iat": int(datetime.now(UTC).timestamp()),
            "service_name": service_name,
            "permissions": permissions,
            "role": "service_account",
        }

        return jwt.encode(payload, self.service_account_secret, algorithm="HS256")

    def verify_service_account_token(self, token: str) -> dict[str, Any] | None:
        """Verify service account JWT token and return service data."""
        try:
            payload = jwt.decode(token, self.service_account_secret, algorithms=["HS256"], audience="service-account")

            service_name = payload.get("service_name")
            permissions = payload.get("permissions", [])

            if not service_name:
                return None

            return {
                "service_id": payload.get("sub"),
                "service_name": service_name,
                "permissions": permissions,
                "role": "service_account",
                "is_service_account": True,
            }

        except jwt.ExpiredSignatureError:
            logger.warning("Service account token has expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid service account token: {e}")
            return None
        except Exception as e:
            logger.error(f"Error verifying service account token: {e}")
            return None

    def create_delegated_token(self, user_id: str, ttl_seconds: int = DELEGATED_TTL_SECONDS) -> str:
        """A token for mt-mcp, acting as `user_id`, for one sb-agents chat turn (SB-1529).

        The audience confines it: every other endpoint decodes with another audience and
        rejects it. Five minutes covers one turn; nothing refreshes it.
        """
        now = datetime.now(UTC)
        payload = {
            "sub": user_id,
            "iss": "missing-table",
            "aud": DELEGATED_AUDIENCE,
            "azp": "sb-agents",
            "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
            "iat": int(now.timestamp()),
            "jti": secrets.token_hex(8),
        }
        return jwt.encode(payload, self.service_account_secret, algorithm="HS256")

    def verify_delegated_token(self, token: str) -> dict[str, Any] | None:
        """A delegated token → the person's user data (marked `delegated`), or None.

        The profile is re-read, so a deleted user or changed role takes effect at once.
        API accounts are refused: delegation is for people.
        """
        try:
            payload = jwt.decode(token, self.service_account_secret, algorithms=["HS256"], audience=DELEGATED_AUDIENCE)
        except jwt.InvalidTokenError:  # expired, wrong audience or signature, malformed
            return None
        user_id = payload.get("sub")
        if not user_id:
            return None
        try:
            response = self.supabase.table("user_profiles").select("*").eq("id", user_id).execute()
        except Exception as e:
            logger.error(f"Error verifying delegated token: {e}")
            return None
        profile = response.data[0] if response.data else None
        if not profile or profile.get("is_api_account"):
            return None
        return {
            "user_id": user_id,
            "username": profile.get("username"),
            "email": None,
            "role": profile.get("role"),
            "team_id": profile.get("team_id"),
            "club_id": profile.get("club_id"),
            "assigned_age_group_id": profile.get("assigned_age_group_id"),
            "display_name": profile.get("display_name"),
            "is_test": profile.get("is_test", False),
            "is_api_account": False,
            "delegated": True,
        }

    def create_ai_api_token(self, user_id: str, expires_days: int = AI_API_TOKEN_DEFAULT_DAYS) -> str:
        """Create a short-lived token for an API-only account, valid on /api/ai/* only (SB-1145).

        The audience is what confines it: every other endpoint decodes with
        "authenticated" or "service-account" and so rejects this token.
        """
        if not 0 < expires_days <= AI_API_TOKEN_MAX_DAYS:
            raise ValueError(f"expires_days must be between 1 and {AI_API_TOKEN_MAX_DAYS}")
        now = datetime.now(UTC)
        payload = {
            "sub": user_id,
            "iss": "missing-table",
            "aud": AI_API_AUDIENCE,
            "exp": int((now + timedelta(days=expires_days)).timestamp()),
            "iat": int(now.timestamp()),
        }
        return jwt.encode(payload, self.service_account_secret, algorithm="HS256")

    def verify_ai_api_token(self, token: str) -> dict[str, Any] | None:
        """Verify an /api/ai/* token and return the API account's user data, or None.

        The profile is re-read on every request, so clearing is_api_account (or
        deleting the row) revokes outstanding tokens immediately.
        """
        try:
            payload = jwt.decode(token, self.service_account_secret, algorithms=["HS256"], audience=AI_API_AUDIENCE)
            user_id = payload.get("sub")
            if not user_id:
                return None
            response = self.supabase.table("user_profiles").select("*").eq("id", user_id).execute()
            profile = response.data[0] if response.data else None
            if not profile or not profile.get("is_api_account"):
                logger.warning(f"AI API token names {user_id}, which is not an API account")
                return None
            return {
                "user_id": user_id,
                "username": profile.get("username"),
                "email": None,
                "role": profile["role"],
                "team_id": profile.get("team_id"),
                "club_id": profile.get("club_id"),
                "assigned_age_group_id": profile.get("assigned_age_group_id"),  # a fan's pick (SB-1543)
                "display_name": profile.get("display_name"),
                "is_test": profile.get("is_test", False),
                "is_api_account": True,
            }
        except jwt.ExpiredSignatureError:
            logger.warning("AI API token has expired")
            return None
        except jwt.InvalidTokenError:
            return None
        except Exception as e:
            logger.error(f"Error verifying AI API token: {e}")
            return None

    def get_ai_user(self, credentials: HTTPAuthorizationCredentials) -> dict[str, Any]:
        """The caller of /api/ai/*: a logged-in person or an API account.

        Service accounts authenticate but are not allowed to chat: MT AI needs a
        user_profiles row to own the conversation and to decide test visibility.
        """
        token = credentials.credentials
        user = self.verify_token(token) or self.verify_ai_api_token(token)
        if user:
            return user
        if self.verify_service_account_token(token):
            raise HTTPException(status_code=403, detail="Service accounts cannot use MT AI.")
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    def create_password_reset_token(self, user_id: str) -> str:
        """Create a short-lived JWT for password reset (1 hour)."""
        expiration = datetime.now(UTC) + timedelta(hours=1)

        payload = {
            "sub": user_id,
            "iss": "missing-table",
            "aud": "password-reset",
            "exp": int(expiration.timestamp()),
            "iat": int(datetime.now(UTC).timestamp()),
        }

        return jwt.encode(payload, self.service_account_secret, algorithm="HS256")

    def verify_password_reset_token(self, token: str) -> str | None:
        """Verify a password reset JWT and return the user_id, or None if invalid/expired."""
        try:
            payload = jwt.decode(
                token,
                self.service_account_secret,
                algorithms=["HS256"],
                audience="password-reset",
            )
            user_id = payload.get("sub")
            return user_id if user_id else None
        except jwt.ExpiredSignatureError:
            logger.warning("Password reset token has expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid password reset token: {e}")
            return None
        except Exception as e:
            logger.error(f"Error verifying password reset token: {e}")
            return None

    def get_current_user(self, credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict[str, Any]:
        """FastAPI dependency to get current authenticated user or service account."""
        if not credentials:
            logger.warning("auth_failed: no_credentials")
            raise HTTPException(status_code=401, detail="Authentication required")

        # Try regular user token first
        user_data = self.verify_token(credentials.credentials)
        if user_data:
            logger.debug(f"auth_success: user={user_data.get('username')}")
            return user_data

        # Try service account token
        service_data = self.verify_service_account_token(credentials.credentials)
        if service_data:
            logger.debug(f"auth_success: service={service_data.get('service_name')}")
            return service_data

        logger.warning("auth_failed: invalid_token")
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    def require_role(self, required_roles: list):
        """Decorator to require specific roles."""

        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                # Get current user from kwargs (injected by FastAPI dependency)
                current_user = None
                for _key, value in kwargs.items():
                    if isinstance(value, dict) and "role" in value:
                        current_user = value
                        break

                if not current_user:
                    raise HTTPException(status_code=401, detail="Authentication required")

                user_role = current_user.get("role")
                if user_role not in required_roles:
                    raise HTTPException(status_code=403, detail=f"Access denied. Required roles: {required_roles}")

                return await func(*args, **kwargs)

            return wrapper

        return decorator

    def can_manage_team(self, user_data: dict[str, Any], team_id: int) -> bool:
        """Check if user can manage a specific team."""
        role = user_data.get("role")
        user_team_id = user_data.get("team_id")
        user_club_id = user_data.get("club_id")

        # Admins can manage any team
        if role == "admin":
            return True

        # Team managers can only manage their own team
        if role == "team-manager" and user_team_id == team_id:
            return True

        # Club managers can manage any team in their club
        if role == "club_manager" and user_club_id:
            team_club_id = self._get_team_club_id(team_id)
            if team_club_id and team_club_id == user_club_id:
                return True

        return False

    def _get_team_club_id(self, team_id: int) -> int | None:
        """Get the club_id for a team."""
        try:
            result = self.supabase.table("teams").select("club_id").eq("id", team_id).execute()
            if result.data and len(result.data) > 0:
                return result.data[0].get("club_id")
            return None
        except Exception as e:
            logger.error(f"Error getting team club_id: {e}")
            return None

    def can_edit_match(self, user_data: dict[str, Any], home_team_id: int, away_team_id: int) -> bool:
        """Check if user can edit a match between specific teams."""
        role = user_data.get("role")
        user_team_id = user_data.get("team_id")
        user_club_id = user_data.get("club_id")
        username = user_data.get("username", "unknown")

        logger.debug(
            f"can_edit_match check - User: {username}, Role: {role}, "
            f"user_team_id: {user_team_id}, user_club_id: {user_club_id}, "
            f"home_team_id: {home_team_id}, away_team_id: {away_team_id}"
        )

        # Admins can edit any match
        if role == "admin":
            logger.debug(f"can_edit_match: GRANTED - {username} is admin")
            return True

        # Service accounts with manage_matches permission can edit any match
        if role == "service_account":
            permissions = user_data.get("permissions", [])
            if "manage_matches" in permissions:
                logger.debug("can_edit_match: GRANTED - service account has manage_matches")
                return True

        # Team managers can edit matches involving their team
        if role == "team-manager" and user_team_id in [home_team_id, away_team_id]:
            logger.debug(f"can_edit_match: GRANTED - team manager's team ({user_team_id}) is in match")
            return True

        # Club managers can edit matches involving any team in their club
        if role == "club_manager" and user_club_id:
            home_club_id = self._get_team_club_id(home_team_id)
            away_club_id = self._get_team_club_id(away_team_id)
            logger.debug(
                f"can_edit_match: club_manager check - user_club_id: {user_club_id}, "
                f"home_team ({home_team_id}) club: {home_club_id}, "
                f"away_team ({away_team_id}) club: {away_club_id}"
            )
            if user_club_id in [home_club_id, away_club_id]:
                logger.debug("can_edit_match: GRANTED - club manager's club matches")
                return True
            else:
                logger.warning(
                    f"can_edit_match: DENIED - club_manager {username} (club {user_club_id}) "
                    f"cannot edit match between teams {home_team_id} (club {home_club_id}) "
                    f"and {away_team_id} (club {away_club_id})"
                )
        elif role == "club_manager" and not user_club_id:
            logger.warning(f"can_edit_match: DENIED - club_manager {username} has no club_id set")

        logger.debug(f"can_edit_match: DENIED - {username} ({role}) lacks permission")
        return False


def can_manage_match(
    user_data: dict[str, Any] | None,
    home_team_id: int | None,
    away_team_id: int | None,
    home_club_id: int | None,
    away_club_id: int | None,
) -> bool:
    """Whether a user may manage (score, edit) a match — the same rules as
    AuthManager.can_edit_match, for a match whose teams' clubs are known.

    Pure and silent (SB-1454): the match list stamps every row with this, so
    it must neither query a team's club per row nor log a denial for each of a
    fan's hundreds of matches. can_edit_match stays the enforcement point.
    """
    if not user_data:
        return False
    role = user_data.get("role")
    if role == "admin":
        return True
    if role == "service_account" and "manage_matches" in (user_data.get("permissions") or []):
        return True
    if role == "team-manager" and user_data.get("team_id") in (home_team_id, away_team_id):
        return True
    club_id = user_data.get("club_id")
    return role == "club_manager" and bool(club_id) and club_id in (home_club_id, away_club_id)


# Auth dependency functions for FastAPI
#
# There is deliberately no optional variant (SB-1768): MT is invite-only, so no
# route serves data to a caller who is not logged in.
# tests/unit/test_route_auth_guard.py enforces it.
def get_current_user_required(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict[str, Any]:
    """Get current user, raise exception if not authenticated."""
    # This will be injected by the main app
    from app import auth_manager

    return auth_manager.get_current_user(credentials)


def get_ai_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict[str, Any]:
    """The caller of /api/ai/*: a person or an API account; service accounts get 403."""
    from app import auth_manager

    return auth_manager.get_ai_user(credentials)


def viewer_sees_test_content(user: dict[str, Any] | None) -> bool:
    """Whether a viewer may see is_test content (SB-85 prod test partition).

    True for admins and flagged test users; False for anonymous and real users.
    Used by the public list endpoints to hide the TSC test world from real
    users while keeping it visible to test users + admins.
    """
    return bool(user) and (user.get("role") == "admin" or bool(user.get("is_test")))


def require_admin(
    current_user: dict[str, Any] = Depends(get_current_user_required),
) -> dict[str, Any]:
    """Require admin role."""
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


MANAGE_MOTW = "manage_motw"


def can_set_motw(user: dict[str, Any] | None) -> bool:
    """Admins, and service accounts granted `manage_motw` (SB-1553).

    The MOTW agent's account is a service-account JWT with only this permission:
    it may pick the Match of the Week and nothing else. Every other admin route
    checks `role == "admin"`, which a service account never has.
    """
    if not user:
        return False
    if user.get("role") == "admin":
        return True
    return user.get("role") == "service_account" and MANAGE_MOTW in (user.get("permissions") or [])


def require_motw_editor(
    current_user: dict[str, Any] = Depends(get_current_user_required),
) -> dict[str, Any]:
    """Require admin, or a service account with the `manage_motw` permission."""
    if not can_set_motw(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


MANAGE_MOTD = "manage_motd"


def can_set_motd(user: dict[str, Any] | None) -> bool:
    """Admins, and service accounts granted `manage_motd` (SB-1925).

    The tournament Match of the Day sibling of `can_set_motw`, with its own
    grant: the motd-agent's account may pick a tournament's Match of the Day
    and nothing else, and `manage_motw` does not imply it.
    """
    if not user:
        return False
    if user.get("role") == "admin":
        return True
    return user.get("role") == "service_account" and MANAGE_MOTD in (user.get("permissions") or [])


def require_motd_editor(
    current_user: dict[str, Any] = Depends(get_current_user_required),
) -> dict[str, Any]:
    """Require admin, or a service account with the `manage_motd` permission."""
    if not can_set_motd(current_user):
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


def require_team_manager_or_admin(
    current_user: dict[str, Any] = Depends(get_current_user_required),
) -> dict[str, Any]:
    """Require team-manager, club_manager, or admin role."""
    role = current_user.get("role")
    if role not in ["admin", "club_manager", "team-manager"]:
        raise HTTPException(status_code=403, detail="Team manager, club manager, or admin access required")
    return current_user


def require_admin_or_service_account(
    current_user: dict[str, Any] = Depends(get_current_user_required),
) -> dict[str, Any]:
    """Require admin role or service account with appropriate permissions."""
    role = current_user.get("role")

    # Allow admin users
    if role == "admin":
        return current_user

    # Allow service accounts with match management permissions
    if role == "service_account":
        permissions = current_user.get("permissions", [])
        if "manage_matches" in permissions:
            return current_user
        else:
            raise HTTPException(status_code=403, detail="Service account requires 'manage_matches' permission")

    raise HTTPException(status_code=403, detail="Admin or authorized service account access required")


def require_match_management_permission(
    current_user: dict[str, Any] = Depends(get_current_user_required),
) -> dict[str, Any]:
    """Require permission to manage matches (admin, club_manager, team-manager, or service account)."""
    import logging

    logger = logging.getLogger(__name__)

    role = current_user.get("role")
    # Use username for regular users, service_name for service accounts
    user_identifier = current_user.get("username") or current_user.get("service_name", "unknown")

    logger.info(f"Match management permission check - User: {user_identifier}, Role: {role}, User data: {current_user}")

    # Allow admin, club managers, and team managers
    if role in ["admin", "club_manager", "team-manager"]:
        logger.info(f"Access granted - User {user_identifier} has role {role}")
        return current_user

    # Allow service accounts with match management permissions
    if role == "service_account":
        permissions = current_user.get("permissions", [])
        if "manage_matches" in permissions:
            logger.info(f"Access granted - Service account {user_identifier} has manage_matches permission")
            return current_user
        else:
            logger.warning(
                f"Access denied - Service account {user_identifier} missing manage_matches permission. "
                f"Has: {permissions}"
            )
            raise HTTPException(status_code=403, detail="Service account requires 'manage_matches' permission")

    logger.warning(f"Access denied - User {user_identifier} has insufficient role: {role}")
    raise HTTPException(
        status_code=403,
        detail="Admin, club manager, team manager, or authorized service account access required",
    )
