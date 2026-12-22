import asyncio
import functools
import hashlib
import os
import time
from collections import Counter
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator
from supabase_auth.errors import AuthApiError

import r2_client
from api.admin_attention import router as admin_attention_router
from api.admin_emails import router as admin_emails_router
from api.app_access import router as app_access_router
from api.channel_members import router as channel_members_router
from api.channel_requests import router as channel_requests_router
from api.club_notifications import platforms_router as notification_platforms_router
from api.club_notifications import router as club_notifications_router
from api.instagram_tags import router as instagram_tags_router
from api.invite_requests import router as invite_requests_router
from api.invites import router as invites_router
from api.moderation import router as moderation_router
from api.notification_channels import router as notification_channels_router
from api.push import router as push_router
from api.share_cards import router as share_cards_router
from api.webhooks_email import router as webhooks_email_router
from auth import (
    AuthManager,
    can_manage_match,
    fan_age_group_for_invite,
    get_current_user_required,
    require_admin,
    require_admin_or_service_account,
    require_match_management_permission,
    require_motd_editor,
    require_motw_editor,
    require_team_manager_or_admin,
    role_for_invite_type,
    security,
    viewer_sees_test_content,
)
from constants.positions import PLAYER_POSITIONS
from csrf_protection import provide_csrf_token
from middleware import TraceMiddleware
from models import (
    AdminPlayerTeamAssignment,
    AdminPlayerUpdate,
    AdvanceWinnerRequest,
    AgeGroupCreate,
    AgeGroupUpdate,
    BatchPlayerStatsUpdate,
    BulkAgeGroupUpdate,
    BulkRenumberRequest,
    BulkRosterCreate,
    Club,
    DivisionCreate,
    DivisionGuestCreate,
    DivisionUpdate,
    EnhancedMatch,
    ForfeitMatchRequest,
    ForgotPasswordRequest,
    GenerateBracketRequest,
    GoalEvent,
    GoalEventUpdate,
    JerseyNumberUpdate,
    LeagueCreate,
    LeagueUpdate,
    LineupSave,
    LiveCardEvent,
    LiveMatchClock,
    LivePenaltyKick,
    LivePositionChangeEvent,
    LiveSubstitutionEvent,
    MatchPatch,
    MatchSubmissionData,
    MessageEvent,
    PlayerCustomization,
    PlayerHistoryCreate,
    PlayerHistoryUpdate,
    PostMatchCard,
    PostMatchGoal,
    PostMatchSubstitution,
    ProfilePhotoSlot,
    RecordedShootout,
    RefreshTokenRequest,
    ResetPasswordRequest,
    RoleUpdate,
    RosterPlayerCreate,
    RosterPlayerUpdate,
    SeasonCreate,
    SeasonUpdate,
    Team,
    TeamMappingCreate,
    TeamMatchTypeMapping,
    TeamUpdate,
    UserLogin,
    UserProfile,
    UserProfileUpdate,
    UserSignup,
)
from models.instagram import normalize_hashtags
from mt_ai.api import router as mt_ai_router
from notifications import instagram_carousel, instagram_posts, instagram_reel
from notifications.event_keys import clock_event_key, fulltime_event_key, recorded_event_key
from notifications.score_change import final_alert_blocker, is_new_final_score
from notifications.tasks import notify_event_task
from services import EmailService, InviteService, instagram_tags
from services.content_filter import contains_objectionable_language
from services.invite_service import RedeemResult, invite_code_ref

# Legacy flag kept for backwards compatibility so existing envs keep working.
DISABLE_SECURITY = os.getenv("DISABLE_SECURITY", "false").lower() == "true"

from dao import tournament_filters
from dao.ai_conversation_dao import AIConversationDAO
from dao.audit_dao import AuditDAO
from dao.club_dao import ClubDAO, versioned_url
from dao.conference_standings import build_conference_standings, parse_conference_league
from dao.coverage_dao import CoverageDAO
from dao.exceptions import DuplicateRecordError
from dao.ingest_failures_dao import CONFLICT_KINDS, IngestFailuresDAO
from dao.league_dao import LeagueDAO
from dao.lineup_dao import LineupDAO
from dao.live_shootout import (
    recorded_shootout_refusal,
    shootout_tally,
    shootout_winner,
    start_shootout_refusal,
)
from dao.match_dao import AGENT_SEASON_PAGE, AGENT_SEASON_PAGE_MAX, UNSET, MatchDAO, find_same_match
from dao.match_dao import SupabaseConnection as DbConnectionHolder
from dao.match_event_dao import MatchEventDAO
from dao.match_type_dao import MatchTypeDAO
from dao.moderation_dao import ModerationDAO
from dao.motd_dao import MotdDAO, MotdPickError
from dao.motd_dao import in_slot as motd_in_slot
from dao.motw_dao import KEEP as MOTW_KEEP_REASONS
from dao.motw_dao import POOLS as MOTW_POOLS
from dao.motw_dao import MotwDAO, week_start_for
from dao.player_dao import PlayerDAO
from dao.player_stats_dao import PlayerStatsDAO
from dao.playoff_dao import PlayoffDAO
from dao.power_rating_dao import PowerRatingDAO
from dao.profile_cache import forget_user_profile
from dao.qop_rankings_dao import QoPRankingsDAO
from dao.roster_dao import RosterDAO
from dao.season_dao import SeasonDAO
from dao.team_dao import TeamDAO, with_club
from dao.tournament_announcement import MAX_TEXT_LENGTH as ANNOUNCEMENT_MAX_TEXT_LENGTH
from dao.tournament_announcement import announcement_error
from dao.tournament_dao import VALID_ROUNDS, TournamentDAO, fields_to_clear, tournament_visible


# Load environment variables with environment-specific support
def load_environment():
    """Load environment variables based on APP_ENV or default to local."""
    # First load base .env file
    load_dotenv()

    # Determine which environment to use
    app_env = os.getenv("APP_ENV", "local")  # Default to local

    # Load environment-specific file
    env_file = f".env.{app_env}"
    if os.path.exists(env_file):
        load_dotenv(env_file, override=True)
    else:
        # Fallback to .env.local for backwards compatibility
        if os.path.exists(".env.local"):
            load_dotenv(".env.local", override=True)


load_environment()

# Configure structured logging with JSON output for Loki
import match_checks
import my_club
import sending_off
from clock_correction import retime_events
from filter_memory import FilterMemoryUpdate, View, read_filter_memory
from logging_config import get_logger, setup_logging
from match_minutes import compute_minutes_played, minutes_lost_to_reds
from user_preferences import UnknownAgeGroupError, merge_preferences, read_preferences

setup_logging(service_name="backend")
logger = get_logger(__name__)

# Long-lived async services started with the app; mt-mcp's session manager
# registers here when it is mounted (SB-1302).
_lifespan_contexts: list = []

# Chat posts the live path could not finish are retried in the background
# (SB-1604). Off unless NOTIFICATION_RETRY_WORKER is on.
from notifications.retry_worker import retry_worker_lifespan

_lifespan_contexts.append(retry_worker_lifespan)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    async with AsyncExitStack() as stack:
        for make_context in _lifespan_contexts:
            await stack.enter_async_context(make_context())
        yield


def api_docs_urls(environment: str) -> dict[str, str | None]:
    """Where FastAPI serves its docs and schema; nowhere in production (SB-1768).

    MT is invite-only, and the schema maps every route. Tooling reads it in
    process (`app.openapi()`, `app.routes`) or from a local server, so turning
    the endpoints off in prod costs nothing.
    """
    if environment == "production":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}


app = FastAPI(
    title="Enhanced Sports League API",
    version="2.0.0",
    lifespan=_lifespan,
    **api_docs_urls(os.getenv("ENVIRONMENT", "development")),
)

# Setup Prometheus metrics - exposes /metrics endpoint for Grafana
from metrics_config import setup_metrics

setup_metrics(app)
logger.info("prometheus_metrics_enabled", endpoint="/metrics")

# Configure Rate Limiting (SB-640)
#
# Auth endpoints only, applied per route with @rate_limit(...). No global
# default limits and no SlowAPIMiddleware: the product polls (the LIVE tab)
# and posts in bulk (ingest), so a blanket 50/minute would read as an
# outage. See rate_limiter.py for why the key is the forwarded client IP.
from rate_limiter import RATE_LIMITS, install_rate_limiting, rate_limit, user_key

install_rate_limiting(app)

# Add CSRF Protection Middleware
# TODO: Fix middleware order issue
# app.middleware("http")(csrf_middleware)


# Configure CORS
def get_cors_origins():
    """Get CORS origins based on environment"""
    local_origins = [
        "http://localhost:8080",
        "http://localhost:8081",
        "http://192.168.1.2:8080",
        "http://192.168.1.2:8081",
    ]

    # Production origins (HTTPS only - HTTP redirects to HTTPS via Ingress)
    # After deprecating dev.missingtable.com (2025-11-19), only production domains remain
    production_origins = [
        "https://missingtable.com",
        "https://www.missingtable.com",
    ]

    # Allow additional CORS origins from environment variable
    extra_origins_str = os.getenv("CORS_ORIGINS", "")
    extra_origins = [origin.strip() for origin in extra_origins_str.split(",") if origin.strip()]

    # Get environment-specific origins
    environment = os.getenv("ENVIRONMENT", "development")

    # All production domains point to the same namespace (missing-table-dev)
    all_cloud_origins = production_origins

    # In production, only allow production origins (security best practice)
    # In development/dev, allow both local and cloud origins for flexibility
    if environment == "production":
        return all_cloud_origins + extra_origins
    else:
        # Development/dev environment: allow local origins + cloud origins (consolidated architecture)
        return local_origins + all_cloud_origins + extra_origins


origins = get_cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add trace middleware for distributed logging (session_id, request_id)
app.add_middleware(TraceMiddleware)

# Compress responses (SB-2286). The ingress does not, and GET /api/teams alone is
# 1.7 MB of JSON that gzips to 68 KB. Starlette leaves text/event-stream (mt-mcp,
# live updates) uncompressed, and skips anything under minimum_size.
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)

# Initialize Supabase connection - use CLI for local development
supabase_url = os.getenv("SUPABASE_URL", "")
logger.debug(
    "Supabase URL configuration",
    url=supabase_url,
    is_local="localhost" in supabase_url or "127.0.0.1" in supabase_url,
)
if "localhost" in supabase_url or "127.0.0.1" in supabase_url:
    logger.info("Using Supabase CLI local development", url=supabase_url)
else:
    logger.info("Using enhanced Supabase connection")

# Initialize all DAOs with shared connection
db_conn_holder_obj = DbConnectionHolder()
match_dao = MatchDAO(db_conn_holder_obj)
match_event_dao = MatchEventDAO(db_conn_holder_obj)
moderation_dao = ModerationDAO(db_conn_holder_obj)
team_dao = TeamDAO(db_conn_holder_obj)
club_dao = ClubDAO(db_conn_holder_obj)
player_dao = PlayerDAO(db_conn_holder_obj)
roster_dao = RosterDAO(db_conn_holder_obj)
player_stats_dao = PlayerStatsDAO(db_conn_holder_obj)
lineup_dao = LineupDAO(db_conn_holder_obj)
season_dao = SeasonDAO(db_conn_holder_obj)
league_dao = LeagueDAO(db_conn_holder_obj)
match_type_dao = MatchTypeDAO(db_conn_holder_obj)
playoff_dao = PlayoffDAO(db_conn_holder_obj)
audit_dao = AuditDAO(db_conn_holder_obj)
tournament_dao = TournamentDAO(db_conn_holder_obj)
ingest_failures_dao = IngestFailuresDAO(db_conn_holder_obj)
motw_dao = MotwDAO(db_conn_holder_obj)
motd_dao = MotdDAO(db_conn_holder_obj)
coverage_dao = CoverageDAO(db_conn_holder_obj)
power_rating_dao = PowerRatingDAO(db_conn_holder_obj)
ai_conversation_dao = AIConversationDAO(db_conn_holder_obj)

# Competitions whose standings are grouped by division (SB-833).
#
# get_league_table filters on division, so a match in one of these with no
# division_id lands in NO table at all — present in the database, invisible in
# the product. That is the same silent-hole failure SB-830 fixed on the ingest
# path, so the API refuses it up front rather than storing it.
#
# Flex is here for the same reason League is: its standings group by Flex
# bracket. Tournament and Friendly are deliberately absent — they legitimately
# carry no division.
DIVISION_SCOPED_MATCH_TYPES = frozenset({"League", "Flex"})


def require_division_for_competition(match_type: dict[str, Any] | None, division_id: int | None) -> None:
    """Reject a division-scoped match that carries no division.

    Raises:
        HTTPException: 422 when the competition needs a division and none was given.
    """
    if not match_type or division_id is not None:
        return
    name = match_type.get("name")
    if name in DIVISION_SCOPED_MATCH_TYPES:
        raise HTTPException(status_code=422, detail=f"division_id is required for {name} matches")


# === Simple Redis Caching ===
# Initialize Authentication Manager with a dedicated service client
# This prevents login operations from modifying the client used for profile lookups
from supabase import ClientOptions, create_client

# Both auth clients MUST be stateless (SB-115). With the library defaults
# (persist_session=True, auto_refresh_token=True), a session set by any
# user's login/refresh is stored on the shared client and supabase_auth's
# background thread silently refreshes it — rotating that user's refresh
# token server-side. The device still holds the pre-rotation token, so its
# next refresh is rejected as "already used" and the user is forced to log
# in again. Stateless options mean: no stored session, no background
# refresh thread, no cross-request session bleed.
_STATELESS_AUTH_OPTIONS = ClientOptions(auto_refresh_token=False, persist_session=False)

auth_service_client = create_client(
    os.getenv("SUPABASE_URL", ""),
    os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_ANON_KEY", ""),
    options=_STATELESS_AUTH_OPTIONS,
)
auth_manager = AuthManager(auth_service_client)

# Create a separate client for auth operations (login/signup/refresh)
# This prevents auth operations from modifying the client used by match_dao
auth_ops_client = create_client(
    os.getenv("SUPABASE_URL", ""),
    os.getenv("SUPABASE_ANON_KEY", ""),  # Auth operations use anon key
    options=_STATELESS_AUTH_OPTIONS,
)


def get_client_ip(request: Request) -> str:
    """Best-effort client IP resolving for logging/auditing."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


TEAM_SCOPE_DENIED = "You can only manage your own team"


def ensure_can_manage_team(user: dict[str, Any], team_id: int | None) -> None:
    """403 unless the user may manage this team (SB-1802).

    `require_team_manager_or_admin` checks the role only; every endpoint that
    takes a team from the caller must also check *which* team. Admins pass for
    any team; managers are scoped by `AuthManager.can_manage_team`.
    """
    if team_id is None or not auth_manager.can_manage_team(user, team_id):
        raise HTTPException(status_code=403, detail=TEAM_SCOPE_DENIED)


def ensure_can_manage_player(user: dict[str, Any], player_id: str) -> None:
    """403 unless the user may manage one of the player's current teams (SB-1802).

    A player with no current team belongs to no manager, so only an admin may
    edit them.
    """
    if user.get("role") == "admin":
        return
    team_ids = {entry.get("team_id") for entry in player_dao.get_all_current_player_teams(player_id)}
    if not any(auth_manager.can_manage_team(user, team_id) for team_id in team_ids if team_id is not None):
        raise HTTPException(status_code=403, detail=TEAM_SCOPE_DENIED)


# === Include API Routers ===
app.include_router(invites_router)
app.include_router(invite_requests_router)
app.include_router(channel_requests_router)
app.include_router(app_access_router)
app.include_router(club_notifications_router)
app.include_router(notification_platforms_router)
app.include_router(notification_channels_router)
app.include_router(channel_members_router)
app.include_router(push_router)
app.include_router(share_cards_router)  # SB-2008
app.include_router(instagram_tags_router)  # SB-2037
app.include_router(webhooks_email_router)
app.include_router(admin_emails_router)
app.include_router(admin_attention_router)
app.include_router(moderation_router)  # SB-1309 chat reports, blocks, review

# Version endpoint
import contextlib

from endpoints.version import router as version_router

app.include_router(version_router)
app.include_router(mt_ai_router)  # SB-1143; 503 unless MT_AI_ENABLED + its backend is configured (SB-1500)


def _mount_mt_mcp() -> None:
    """mt-mcp at /mcp (SB-1302): MT's tools over MCP, as the caller. Off by default."""
    from mt_ai.tools.deps import dao_tool_deps
    from mt_mcp import config as mcp_config
    from mt_mcp.auth import MTTokenVerifier
    from mt_mcp.server import ExactMountPath, build_http_app, build_server, protected_resource_routes

    if not mcp_config.mcp_enabled():
        return
    deps = dao_tool_deps()
    server = build_server(
        MTTokenVerifier(
            # The one place an OAuth client's token is accepted (SB-1970); TierGate caps it.
            lambda token: auth_manager.verify_token(token, allow_oauth_client=True),
            auth_manager.verify_ai_api_token,
            auth_manager.verify_delegated_token,  # sb-agents acting for a user (SB-1529)
        ),
        lambda: deps,
        issuer_url=mcp_config.issuer_url(),
        ingest=lambda: ingest_failures_dao,
        resource_url=mcp_config.public_url(),
    )
    if public_url := mcp_config.public_url():
        # OAuth discovery for Claude's connector (SB-1970), at the host root.
        app.router.routes.extend(protected_resource_routes(public_url, mcp_config.issuer_url()))
    app.mount(mcp_config.MOUNT_PATH, build_http_app(server, mcp_config.allowed_hosts()))
    # "/mcp" without the slash is the advertised resource: serve it, don't redirect.
    app.add_middleware(ExactMountPath, path=mcp_config.MOUNT_PATH)
    _lifespan_contexts.append(server.session_manager.run)
    logger.info("mt_mcp_enabled", path=mcp_config.MOUNT_PATH)


_mount_mt_mcp()


# Startup check: warn loudly if Web Push isn't configured.
# Push fan-out is a no-op without VAPID env vars, but the silent-skip
# pattern bit us hard with RESEND_API_KEY (see docs/features/SUPPORT_INBOX.md
# §Lessons learned #3). One WARN log at startup makes the missing-config
# state visible without crashing the pod.
def _check_push_config_on_startup() -> None:
    from notifications.web_push_sender import is_configured as _push_configured

    if not _push_configured():
        logger.warning(
            "push_notifications_not_configured",
            message=(
                "VAPID env vars not set — push notifications will be skipped. Populate via SB-50 (platform-bootstrap)."
            ),
        )


_check_push_config_on_startup()


# === Authentication Endpoints ===


@app.post("/api/auth/signup")
@rate_limit(RATE_LIMITS["signup"])
async def signup(request: Request, user_data: UserSignup):
    """User signup endpoint with username authentication.

    Invite-only (SB-1864): every signup needs a valid invite, and signup only
    ever creates a new account.
    """
    from auth import check_username_available, username_to_internal_email

    client_ip = get_client_ip(request)
    audit_logger = logger.bind(flow="auth_signup", username=user_data.username, client_ip=client_ip)

    try:
        # Validate the invite FIRST. No invite and a bad invite are the same
        # refusal: MT has no open registration.
        invite_service = InviteService(db_conn_holder_obj.client)
        invite_info = invite_service.validate_invite_code(user_data.invite_code) if user_data.invite_code else None
        if not invite_info:
            raise HTTPException(status_code=400, detail="Invalid or expired invite code")

        # If invite has email specified, verify it matches (if user provided
        # email). Case and stray spaces don't make it a different address, and
        # the refusal names no address (SB-1864).
        invited_email = (invite_info.get("email") or "").strip().lower()
        if invited_email and user_data.email:
            if invited_email != user_data.email.strip().lower():
                raise HTTPException(status_code=400, detail="This invite was sent to a different email address")

        # Roster-claim preflight (SB-287): block BEFORE creating the auth
        # user when the invite's roster spot can't be claimed - no orphan
        # accounts, and the registrant gets an actionable message.
        if invite_info.get("claimable") is False:
            raise HTTPException(
                status_code=400,
                detail=invite_info.get("claim_reason") or "This invite can no longer be used.",
            )

        # A taken username is a refusal, nothing more (SB-1864). It used to
        # rewrite that account's role from the invite with no password check,
        # so any invite could demote any user - the sole admin included. The
        # invite stays pending and no profile is touched.
        username_available = await check_username_available(db_conn_holder_obj.client, user_data.username)
        if not username_available:
            raise HTTPException(status_code=400, detail="Username is already taken")

        # An email another profile holds would fail the profile write after the
        # auth user exists. Refuse first, with the same words as any other
        # failed creation: whether an address has an account is not this
        # caller's to learn. UserSignup has already lowercased the address; the
        # unique lower(email) index stays the authority (see the profile write).
        if user_data.email and player_dao.get_user_profile_by_email(user_data.email):
            audit_logger.warning("auth_signup_failed", reason="email_in_use")
            raise HTTPException(status_code=400, detail=SIGNUP_NOT_CREATED)

        logger.info(f"Valid invite code for {invite_info['invite_type']}: {invite_code_ref(user_data.invite_code)}")

        # Convert username to internal email for Supabase Auth
        internal_email = username_to_internal_email(user_data.username)

        # Create Supabase Auth user with internal email
        # Use auth_ops_client to avoid modifying the match_dao client
        response = auth_ops_client.auth.sign_up(
            {
                "email": internal_email,
                "password": user_data.password,
                "options": {
                    "data": {
                        "username": user_data.username,
                        "display_name": user_data.display_name or user_data.username,
                        "is_username_auth": True,
                    }
                },
            }
        )

        if response.user:
            # Create/update user profile with username and optional contact info
            # Convert empty strings to None for optional fields; the invite
            # determines role and team/club.
            profile_data = {
                "id": response.user.id,
                "username": user_data.username,
                "email": user_data.email if user_data.email else None,  # Optional real email
                "phone_number": user_data.phone_number if user_data.phone_number else None,  # Optional phone
                "display_name": user_data.display_name or user_data.username,
                "role": role_for_invite_type(invite_info["invite_type"]),
                "team_id": invite_info.get("team_id"),
                "club_id": invite_info.get("club_id"),
                "assigned_age_group_id": fan_age_group_for_invite(invite_info),
            }

            # Insert user profile. No profile (e.g. the email's unique index
            # won a race with the check above) means no account: remove the
            # auth user and leave the invite pending.
            if not player_dao.create_or_update_user_profile(profile_data):
                audit_logger.warning("auth_signup_failed", reason="profile_write_failed", user_id=response.user.id)
                _discard_unredeemed_signup(response.user.id)
                raise HTTPException(status_code=400, detail=SIGNUP_NOT_CREATED)

            # Redeem the invitation. Redemption only succeeds on a still-pending
            # invite, so of two signups racing on one code only one keeps its
            # account; the other is removed again rather than left holding the
            # invite's role. A database error is not a lost race: the account
            # stays, the invite is still pending, and the log says so.
            redeemed = invite_service.redeem_invitation(user_data.invite_code, response.user.id)
            if redeemed is RedeemResult.UNAVAILABLE:
                audit_logger.warning("auth_signup_failed", reason="invite_redeem_lost", user_id=response.user.id)
                _discard_unredeemed_signup(response.user.id)
                raise HTTPException(status_code=400, detail="Invalid or expired invite code")
            if redeemed is not RedeemResult.REDEEMED:
                audit_logger.error("auth_signup_error", reason="invite_redeem_error", user_id=response.user.id)
                raise HTTPException(
                    status_code=500,
                    detail="Could not finish creating the account. Try signing in, or ask whoever sent the invite.",
                )
            logger.info(f"User {response.user.id} assigned role {profile_data['role']} via invite code")

            audit_logger.info("auth_signup_success", user_id=response.user.id, used_invite=True)

            message = f"Account created successfully! Welcome, {user_data.username}!"
            invite_type_display = invite_info["invite_type"].replace("_", " ")
            if invite_info.get("club_name"):
                message += f" You have been assigned to {invite_info['club_name']} as a {invite_type_display}."
            elif invite_info.get("team_name"):
                message += f" You have been assigned to {invite_info['team_name']} as a {invite_type_display}."

            return {"message": message, "user_id": response.user.id, "username": user_data.username}
        else:
            audit_logger.warning("auth_signup_failed", reason="supabase_user_missing")
            raise HTTPException(status_code=400, detail="Failed to create user")

    except HTTPException:
        raise
    except Exception as e:
        # Never echo the exception to the client, and never act on it: an
        # "already registered" auth user is a taken username, not an account
        # to update (SB-1864).
        audit_logger.error("auth_signup_error", error=str(e), email=user_data.email)
        logger.error(f"Signup error: {e}", exc_info=True)
        if "User already registered" in str(e):
            raise HTTPException(status_code=400, detail="Username is already taken") from e
        raise HTTPException(status_code=400, detail="Could not create the account. Please try again.") from e


# One refusal for every "the account could not be made" case at signup, so the
# response never says whether an email already has an account (SB-1864).
SIGNUP_NOT_CREATED = "Could not create the account. If you already have one, sign in instead."


def _discard_unredeemed_signup(user_id: str) -> None:
    """Remove an account created moments ago that signup is refusing.

    Same order as the admin delete: auth user, then profile (no FK cascade),
    each on its own so one failure doesn't leave the other behind. Best effort:
    logs, never raises - the caller is already refusing the signup.
    """
    try:
        auth_service_client.auth.admin.delete_user(user_id)
    except Exception:
        logger.exception("Could not remove the auth user of a refused signup", user_id=user_id)
    try:
        auth_service_client.table("user_profiles").delete().eq("id", user_id).execute()
        forget_user_profile(user_id)
    except Exception:
        logger.exception("Could not remove the profile of a refused signup", user_id=user_id)


@app.post("/api/auth/login")
@rate_limit(RATE_LIMITS["login"])
def login(request: Request, user_data: UserLogin):
    """User login endpoint with username authentication."""
    from auth import username_to_internal_email

    client_ip = get_client_ip(request)
    auth_logger = logger.bind(flow="auth_login", username=user_data.username, client_ip=client_ip)

    try:
        # Convert username to internal email for Supabase Auth
        internal_email = username_to_internal_email(user_data.username)

        # Authenticate with Supabase using internal email
        # Use auth_ops_client to avoid modifying the match_dao client
        response = auth_ops_client.auth.sign_in_with_password({"email": internal_email, "password": user_data.password})

        if response.user and response.session:
            # Get user profile with username, team, AND club info
            profile = player_dao.get_user_profile_with_relationships(response.user.id)
            if not profile:
                profile = {"username": user_data.username}  # Fallback

            auth_logger.info("auth_login_success", user_id=response.user.id)

            # Record login event
            try:
                auth_service_client.table("login_events").insert(
                    {
                        "user_id": str(response.user.id),
                        "username": user_data.username,
                        "client_ip": client_ip,
                        "success": True,
                        "role": profile.get("role"),
                    }
                ).execute()
            except Exception as log_err:
                logger.warning(f"Failed to record login event: {log_err}")

            return {
                "access_token": response.session.access_token,
                "refresh_token": response.session.refresh_token,
                # Surface token lifetime so the frontend can schedule a proactive
                # silent refresh instead of waiting to hit a 401 (see SB-78).
                "expires_at": response.session.expires_at,
                "expires_in": response.session.expires_in,
                "user": {
                    "id": response.user.id,
                    "username": profile.get("username"),
                    "email": profile.get("email"),  # Real email if provided
                    "display_name": profile.get("display_name"),
                    "role": profile.get("role"),
                    "team_id": profile.get("team_id"),
                    "club_id": profile.get("club_id"),
                    "team": profile.get("team"),
                    "club": profile.get("club"),
                    "created_at": profile.get("created_at"),
                    "updated_at": profile.get("updated_at"),
                },
            }
        else:
            auth_logger.warning("auth_login_failed", reason="invalid_credentials")
            # Record failed login event
            try:
                auth_service_client.table("login_events").insert(
                    {
                        "username": user_data.username,
                        "client_ip": client_ip,
                        "success": False,
                        "failure_reason": "invalid_credentials",
                    }
                ).execute()
            except Exception as log_err:
                logger.warning(f"Failed to record login event: {log_err}")
            raise HTTPException(status_code=401, detail="Invalid username or password")

    except HTTPException:
        raise
    except Exception as e:
        auth_logger.error("auth_login_error", error=str(e))
        logger.error(f"Login error: {e}", exc_info=True)
        # Record failed login event
        try:
            auth_service_client.table("login_events").insert(
                {
                    "username": user_data.username,
                    "client_ip": client_ip,
                    "success": False,
                    "failure_reason": "account_error",
                }
            ).execute()
        except Exception as log_err:
            logger.warning(f"Failed to record login event: {log_err}")
        raise HTTPException(status_code=401, detail="Invalid credentials") from e


def _verified_auth_email(user_id: str) -> str | None:
    """The address on auth.users, when it is one mail can be delivered to.

    Every account has a synthetic ``username@missingtable.local`` so Supabase
    Auth has a key. ``.local`` is reserved for mDNS, so that address is a
    sign-in identity and never a mailbox — returning one would send a reset
    into a black hole and report success.
    """
    try:
        for auth_user in auth_service_client.auth.admin.list_users():
            if str(auth_user.id) != str(user_id):
                continue
            email = (auth_user.email or "").strip().lower()
            if email and not email.endswith("@missingtable.local"):
                return email
            return None
    except Exception:
        logger.warning("Could not read auth.users for a password reset fallback", user_id=user_id)
    return None


def _backfill_profile_email(user_id: str, email: str, log) -> None:
    """Copy a verified auth address onto the profile, once.

    Best effort on purpose: the reset itself must go out even if this write
    fails. A clash is possible — user_profiles.email is UNIQUE, and another
    profile may already hold the address — and that is not a reason to deny
    someone their reset.
    """
    try:
        auth_service_client.table("user_profiles").update({"email": email}).eq("id", user_id).execute()
        forget_user_profile(user_id)
        log.info("forgot_password_profile_email_backfilled", user_id=user_id)
    except Exception as err:
        log.warning("forgot_password_profile_email_backfill_failed", user_id=user_id, error=str(err))


@app.post("/api/auth/forgot-password")
@rate_limit(RATE_LIMITS["password_reset"])
def forgot_password(request: Request, body: ForgotPasswordRequest):
    """
    Initiate password reset flow.

    Every path returns the same generic response. That is the whole design:
    the caller must not be able to tell an unknown username from a known one,
    nor a reachable account from an unreachable one.

    - An address on the profile: generate a token and send.
    - None there, but a verified one on auth.users: use it, and copy it across.
    - Neither: log it and return the generic response. Recovery goes through
      an admin setting the address (SB-1128). Accepting one from the caller
      here was an account takeover (SB-1129).
    - Unknown username: the same generic response.
    """
    client_ip = get_client_ip(request)
    pw_logger = logger.bind(flow="forgot_password", client_ip=client_ip)

    _GENERIC_RESPONSE = {"message": "If an account exists, a reset link has been sent."}

    try:
        user = player_dao.get_user_for_password_reset(body.identifier)

        if not user:
            # Generic response — don't reveal whether account exists
            pw_logger.info("forgot_password_user_not_found")
            return _GENERIC_RESPONSE

        user_id: str = user["id"]
        username: str = user.get("username", body.identifier)
        email_on_file: str | None = user.get("email")

        # No address on the profile: before giving up, use the verified one
        # MT already holds. Google sign-ins in particular have a real address
        # on auth.users that nothing ever copied across, so they looked
        # unreachable while we knew exactly how to reach them (SB-1129).
        if not email_on_file:
            email_on_file = _verified_auth_email(user_id)
            if email_on_file:
                _backfill_profile_email(user_id, email_on_file, pw_logger)

        # Still nothing. An address supplied in this request would prove
        # nothing — the endpoint is unauthenticated, so anyone who knows the
        # username could supply their own and be sent the reset link. That is
        # how this flow used to work, and it was an account takeover for every
        # account without an address. Recovery for these goes through an admin
        # setting the address (SB-1128), which is authenticated and audited.
        #
        # The response is the generic one, identical to an unknown username:
        # answering differently here would confirm both that the account
        # exists and that it is one of the vulnerable ones.
        if not email_on_file:
            pw_logger.warning("forgot_password_no_reachable_address", user_id=user_id)
            return _GENERIC_RESPONSE

        # Generate reset token and send email
        reset_token = auth_manager.create_password_reset_token(user_id)
        try:
            email_service = EmailService()
            # send_password_reset returns False on a refused send rather than
            # raising, so the except below only catches a missing API key.
            # Ignoring the result is how "email sent" came to be logged for
            # months while Resend rejected every one of them (SB-1126).
            sent = email_service.send_password_reset(email_on_file, reset_token, username)
        except Exception as email_err:
            pw_logger.error("forgot_password_email_send_failed", user_id=user_id, error=str(email_err))
            # Don't leak the failure to the caller — still return generic success
            return _GENERIC_RESPONSE

        if not sent:
            pw_logger.error("forgot_password_email_send_failed", user_id=user_id, error="provider_rejected")
            # The response stays generic either way: what the caller is told
            # must not depend on whether the account exists, or on whether
            # our mail provider is healthy. Only the log changes.
            return _GENERIC_RESPONSE

        pw_logger.info("forgot_password_email_sent", user_id=user_id)
        return _GENERIC_RESPONSE

    except HTTPException:
        raise
    except Exception as e:
        pw_logger.error("forgot_password_error", error=str(e))
        logger.error(f"Forgot password error: {e}", exc_info=True)
        return _GENERIC_RESPONSE  # Always return generic to prevent leaking info


@app.post("/api/auth/reset-password")
@rate_limit(RATE_LIMITS["password_reset"])
def reset_password(request: Request, body: ResetPasswordRequest):
    """
    Complete password reset: validate token and update the user's password.
    No authentication header required — the token is the proof of identity.
    """
    client_ip = get_client_ip(request)
    pw_logger = logger.bind(flow="reset_password", client_ip=client_ip)

    user_id = auth_manager.verify_password_reset_token(body.token)
    if not user_id:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link. Please request a new one.")

    try:
        auth_service_client.auth.admin.update_user_by_id(user_id, {"password": body.new_password})
        pw_logger.info("reset_password_success", user_id=user_id)
        return {"message": "Password updated successfully. You can now log in with your new password."}
    except Exception as e:
        pw_logger.error("reset_password_failed", user_id=user_id, error=str(e))
        logger.error(f"Password reset update failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update password. Please try again.") from e


@app.get("/api/auth/username-available/{username}")
async def check_username_availability(username: str):
    """
    Check if a username is available.

    Returns:
    - available: boolean
    - suggestions: list of alternative usernames if taken
    """
    import re

    from auth import check_username_available

    try:
        # Validate username format
        if not re.match(r"^[a-zA-Z0-9_]{3,50}$", username):
            return {
                "available": False,
                "message": "Username must be 3-50 characters (letters, numbers, underscores only)",
            }

        # Check availability
        available = await check_username_available(db_conn_holder_obj.client, username)

        if available:
            return {"available": True, "message": f"Username '{username}' is available!"}
        else:
            # Generate suggestions
            import hashlib

            hash_suffix = int(hashlib.md5(username.encode()).hexdigest(), 16) % 100
            suggestions = [
                f"{username}_1",
                f"{username}_2",
                f"{username}_{hash_suffix}",
            ]

            return {
                "available": False,
                "message": f"Username '{username}' is taken",
                "suggestions": suggestions,
            }

    except Exception as e:
        logger.error(f"Error checking username: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Error checking username availability") from e


@app.post("/api/auth/logout")
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """User logout endpoint.

    Revokes the *caller's own* session via the admin API. The previous
    implementation called sign_out() on the shared auth client, which
    revoked whatever session that client happened to hold — potentially a
    different user's (SB-115).

    scope="local" is load-bearing (SB-116): supabase_auth's admin.sign_out
    defaults to scope="global", which revokes EVERY session for the user —
    logging out on one device logged the user out of all devices.
    """
    try:
        auth_service_client.auth.admin.sign_out(credentials.credentials, "local")
        return {"success": True, "message": "Logged out successfully"}
    except Exception as e:
        logger.error(f"Logout error: {e}", exc_info=True)
        return {
            "success": True,  # Return success even on error since logout should be client-side primarily
            "message": "Logged out successfully",
        }


class OAuthCallbackData(BaseModel):
    """OAuth callback data from frontend."""

    access_token: str
    refresh_token: str | None = None
    provider: str = "google"
    invite_code: str | None = None  # Optional - required for signup, not required for login
    display_name: str | None = None  # Optional - user's custom display name from signup form


@app.post("/api/auth/oauth/callback")
async def oauth_callback(callback_data: OAuthCallbackData, request: Request):
    """
    Handle OAuth callback from frontend.

    After Supabase OAuth flow completes, the frontend sends the tokens here
    to verify and get/create the user profile.

    TWO FLOWS:
    1. LOGIN (no invite_code): For returning users who already have an account
    2. SIGNUP (with invite_code): For new users, invite determines role/team/club
    """
    from services.invite_service import InviteService

    client_ip = get_client_ip(request)
    is_login_flow = callback_data.invite_code is None
    oauth_logger = logger.bind(
        flow="auth_oauth_callback",
        provider=callback_data.provider,
        client_ip=client_ip,
        is_login_flow=is_login_flow,
    )

    try:
        # Verify the token by getting user info from Supabase FIRST
        # This is needed for both login and signup flows
        from supabase import create_client

        temp_client = create_client(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_ANON_KEY", ""))
        temp_client.auth.set_session(callback_data.access_token, callback_data.refresh_token or "")
        user_response = temp_client.auth.get_user()

        if not user_response or not user_response.user:
            oauth_logger.warning("oauth_callback_failed", reason="invalid_token")
            raise HTTPException(status_code=401, detail="Invalid OAuth token")

        supabase_user = user_response.user
        user_id = supabase_user.id
        email = supabase_user.email
        user_metadata = supabase_user.user_metadata or {}

        oauth_logger = oauth_logger.bind(user_id=user_id, email=email)

        # Check if user profile exists by email or user_id
        email_profile_response = (
            db_conn_holder_obj.client.table("user_profiles").select("*").eq("email", email).execute()
        )
        existing_by_email = email_profile_response.data[0] if email_profile_response.data else None

        profile_response = db_conn_holder_obj.client.table("user_profiles").select("*").eq("id", user_id).execute()
        existing_by_id = profile_response.data[0] if profile_response.data else None

        # Check if it's a trigger stub (incomplete profile)
        is_trigger_stub = (
            existing_by_id
            and existing_by_id.get("username") is None
            and existing_by_id.get("auth_provider") == "password"
        )

        # Determine existing profile (prefer email match, then id match)
        existing_profile = existing_by_email or (existing_by_id if not is_trigger_stub else None)

        # ===== LOGIN FLOW (no invite code) =====
        if is_login_flow:
            if not existing_profile:
                oauth_logger.warning("oauth_login_failed", reason="no_account")
                # Sign out of Supabase to clean up the session
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(temp_client.auth.sign_out)
                raise HTTPException(
                    status_code=400,
                    detail="No account found with this Google account. Please sign up with an invite code first.",
                )

            # Verify auth_provider is google (not password user trying to use OAuth)
            if existing_profile.get("auth_provider") == "password":
                oauth_logger.warning("oauth_login_failed", reason="wrong_auth_provider")
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(temp_client.auth.sign_out)
                raise HTTPException(
                    status_code=400,
                    detail="This account was created with username/password. Please use the login form instead.",
                )

            oauth_logger.info("oauth_login_success", username=existing_profile.get("username"))
            return {"message": "Login successful", "user": existing_profile}

        # ===== SIGNUP FLOW (with invite code) =====
        # Validate the invite code
        invite_service = InviteService(db_conn_holder_obj.client)
        invite_info = invite_service.validate_invite_code(callback_data.invite_code)

        if not invite_info:
            oauth_logger.warning("oauth_callback_failed", reason="invalid_invite_code")
            raise HTTPException(status_code=400, detail="Invalid or expired invite code")

        oauth_logger = oauth_logger.bind(invite_type=invite_info.get("invite_type"))

        # Roster-claim preflight (SB-287): reject before completing the
        # profile so an unclaimable invite doesn't mint a mis-roled account.
        if invite_info.get("claimable") is False:
            raise HTTPException(
                status_code=400,
                detail=invite_info.get("claim_reason") or "This invite can no longer be used.",
            )

        # Extract user info for signup
        display_name = (
            callback_data.display_name
            or user_metadata.get("full_name")
            or user_metadata.get("name")
            or email.split("@")[0]
        )
        avatar_url = user_metadata.get("avatar_url") or user_metadata.get("picture")

        # For signup, reject if account already exists
        if existing_profile:
            oauth_logger.warning(
                "oauth_callback_failed",
                reason="email_already_exists",
                existing_username=existing_profile.get("username"),
            )
            # The username stays out of the response (SB-1864): it is a login
            # credential, and this caller has not proven they own it.
            raise HTTPException(
                status_code=400,
                detail="An account with this email already exists. Please login instead.",
            )

        # Either new user OR trigger-created stub that needs to be completed
        # Was a fourth, divergent copy of this mapping: it produced "club_fan"
        # where the other three produced "club-fan" (SB-798).
        role = role_for_invite_type(invite_info.get("invite_type"))

        # Generate a unique username from email
        base_username = email.split("@")[0].replace(".", "_").replace("-", "_")[:40]
        username = base_username

        # Check if username exists and make unique if needed
        from auth import check_username_available

        counter = 1
        while not await check_username_available(db_conn_holder_obj.client, username):
            username = f"{base_username}_{counter}"
            counter += 1
            if counter > 100:
                # Fallback to UUID suffix
                import uuid

                username = f"{base_username}_{str(uuid.uuid4())[:8]}"
                break

        # Profile data with invite-based role and team/club
        profile_data = {
            "username": username,
            "display_name": display_name,
            "email": email,
            "role": role,
            "team_id": invite_info.get("team_id"),
            "club_id": invite_info.get("club_id"),
            "assigned_age_group_id": fan_age_group_for_invite(invite_info),
            "profile_photo_url": avatar_url,
            "auth_provider": callback_data.provider,
            "updated_at": datetime.utcnow().isoformat(),
        }

        if is_trigger_stub:
            # Update the stub profile created by Supabase trigger
            oauth_logger.info("oauth_updating_trigger_stub", user_id=user_id)
            db_conn_holder_obj.client.table("user_profiles").update(profile_data).eq("id", user_id).execute()
            forget_user_profile(user_id)
        else:
            # Create new profile (shouldn't happen if trigger exists, but handle it)
            profile_data["id"] = user_id
            profile_data["created_at"] = datetime.utcnow().isoformat()
            db_conn_holder_obj.client.table("user_profiles").insert(profile_data).execute()
            forget_user_profile(user_id)

        # Redeem the invite (marks as used) - do this for both update and insert.
        # The redemption is the claim, and it needs the profile row to exist
        # (the roster link references it), so it follows the write; losing the
        # claim to a concurrent signup undoes the write (SB-1864).
        redeemed = invite_service.redeem_invitation(callback_data.invite_code, user_id)
        if redeemed is RedeemResult.UNAVAILABLE:
            oauth_logger.warning("oauth_callback_failed", reason="invite_redeem_lost")
            if is_trigger_stub:
                stub_values = {field: existing_by_id.get(field) for field in profile_data}
                db_conn_holder_obj.client.table("user_profiles").update(stub_values).eq("id", user_id).execute()
                forget_user_profile(user_id)
            else:
                db_conn_holder_obj.client.table("user_profiles").delete().eq("id", user_id).execute()
                forget_user_profile(user_id)
            with contextlib.suppress(Exception):
                await asyncio.to_thread(temp_client.auth.sign_out)
            raise HTTPException(status_code=400, detail="Invalid or expired invite code")
        if redeemed is not RedeemResult.REDEEMED:
            # Not a lost race: the invite may still be pending. Leave the
            # profile as written; the log is the reconcile trail.
            oauth_logger.error("oauth_callback_error", reason="invite_redeem_error")
            raise HTTPException(status_code=500, detail="OAuth authentication failed")

        oauth_logger.info("oauth_signup_success", username=username, role=role)

        return {
            "success": True,
            "user": {
                "id": user_id,
                "email": email,
                "username": username,
                "display_name": display_name,
                "role": role,
                "team_id": invite_info.get("team_id"),
                "club_id": invite_info.get("club_id"),
                "profile_photo_url": avatar_url,
                "auth_provider": callback_data.provider,
                "is_new_user": True,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        oauth_logger.error("oauth_callback_error", error=str(e))
        logger.error(f"OAuth callback error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="OAuth authentication failed") from e


@app.get("/api/auth/profile")
def get_profile(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get current user's profile."""
    try:
        profile = player_dao.get_user_profile_with_relationships(current_user["user_id"])
        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found")

        return {
            "id": profile["id"],
            "username": profile.get("username"),
            "email": profile.get("email"),
            "role": profile["role"],
            "team_id": profile.get("team_id"),
            "club_id": profile.get("club_id"),
            "team": profile.get("team"),
            "club": profile.get("club"),
            "display_name": profile.get("display_name"),
            "player_number": profile.get("player_number"),
            "positions": profile.get("positions", []),
            "created_at": profile.get("created_at"),
            "updated_at": profile.get("updated_at"),
            # Photo fields
            "photo_1_url": profile.get("photo_1_url"),
            "photo_2_url": profile.get("photo_2_url"),
            "photo_3_url": profile.get("photo_3_url"),
            "profile_photo_slot": profile.get("profile_photo_slot"),
            "overlay_style": profile.get("overlay_style"),
            "primary_color": profile.get("primary_color"),
            "text_color": profile.get("text_color"),
            "accent_color": profile.get("accent_color"),
            # Social media handles
            "instagram_handle": profile.get("instagram_handle"),
            "snapchat_handle": profile.get("snapchat_handle"),
            "tiktok_handle": profile.get("tiktok_handle"),
            # Telegram/Discord handles
            "telegram_handle": profile.get("telegram_handle"),
            "discord_handle": profile.get("discord_handle"),
            "preferences": read_preferences(profile.get("preferences")),
            "filter_memory": read_filter_memory(profile.get("filter_memory")),
            # Personal info
            "first_name": profile.get("first_name"),
            "last_name": profile.get("last_name"),
            "hometown": profile.get("hometown"),
        }

    except Exception as e:
        logger.error(f"Get profile error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get profile") from e


class SquadPick(BaseModel):
    team_id: int = Field(..., ge=1)
    age_group_id: int = Field(..., ge=1)


class SquadFollows(BaseModel):
    """A fan's chosen squads in their own club, for match alerts (SB-1608).
    An empty list stops following every squad in the club."""

    squads: list[SquadPick] = Field(default_factory=list, max_length=100)


@functools.cache
def _my_team_deps():
    from mt_ai.tools.deps import dao_tool_deps

    return dao_tool_deps()


def _follow_dao():
    from api.push import _follow_dao as push_follow_dao

    return push_follow_dao()


@app.get("/api/me/team-options")
async def get_my_team_options(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """The squads a fan may follow: their club's teams, one entry per age group.

    `current_team_id`/`current_age_group_id` are the team a manager or admin
    assigned (by invite), never a fan's own choice (SB-1608)."""
    from mt_ai.tools.schemas import Viewer
    from mt_tools.my_team import PICK_ROLES, team_pick_options

    if current_user.get("role") not in PICK_ROLES:
        raise HTTPException(status_code=403, detail="Only fans pick squads; managers and players get theirs by invite")
    options = await asyncio.to_thread(team_pick_options, _my_team_deps(), current_user, Viewer.from_user(current_user))
    return options.model_dump()


@app.put("/api/me/squad-follows")
async def set_my_squad_follows(picks: SquadFollows, current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Replace which of their own club's squads a fan follows for alerts (SB-1608).

    Only squads in the fan's club, at an age group the team plays. Follows of
    other clubs' teams are untouched. Writes follows only: the team a manager
    assigned (`team_id`, `assigned_age_group_id`) stays as it was, and channel
    access does not change.
    """
    from mt_ai.tools.schemas import Viewer
    from mt_tools.my_team import PICK_ROLES, is_valid_pick, team_pick_options

    if current_user.get("role") not in PICK_ROLES:
        raise HTTPException(status_code=403, detail="Only fans pick squads; managers and players get theirs by invite")
    options = await asyncio.to_thread(team_pick_options, _my_team_deps(), current_user, Viewer.from_user(current_user))
    if options.status != "ok":
        raise HTTPException(status_code=400, detail="Your account isn't linked to a club yet")
    squads = {(p.team_id, p.age_group_id) for p in picks.squads}
    if any(not is_valid_pick(options, t, a) for t, a in squads):
        raise HTTPException(status_code=400, detail="Pick only squads in your club")
    club_team_ids = {o.team_id for o in options.options}
    ok = await asyncio.to_thread(_follow_dao().set_club_squads, current_user["user_id"], club_team_ids, squads)
    if not ok:
        raise HTTPException(status_code=500, detail="Could not save your squads")
    logger.info("squad_follows_set", user_id=current_user["user_id"], count=len(squads))
    return {"squads": [{"team_id": t, "age_group_id": a} for t, a in sorted(squads)]}


@app.put("/api/auth/profile")
def update_profile(profile_data: UserProfile, current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Update current user's profile."""
    try:
        update_data = {}
        if profile_data.display_name is not None:
            update_data["display_name"] = profile_data.display_name

        # Email update with validation
        if profile_data.email is not None:
            # Basic email format validation
            import re

            email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
            if profile_data.email.strip() and not re.match(email_pattern, profile_data.email):
                raise HTTPException(status_code=400, detail="Invalid email format")

            # Check for email uniqueness (if not empty)
            if profile_data.email.strip():
                existing = player_dao.get_user_profile_by_email(
                    profile_data.email, exclude_user_id=current_user["user_id"]
                )
                if existing:
                    logger.warning(
                        f"Email conflict: {profile_data.email!r} already on profile {existing.get('id')} "
                        f"(requesting user: {current_user['user_id']})"
                    )
                    raise HTTPException(status_code=409, detail="Email already in use")

            update_data["email"] = profile_data.email if profile_data.email.strip() else None

        # team_id is an authorization input, not a preference: can_manage_team and
        # can_edit_match grant a team manager whatever team their profile names, and
        # the profile is re-read on every request. So, like role, only an admin may
        # set it here (SB-1542); everyone else changes team through the admin edit.
        if profile_data.team_id is not None:
            if current_user.get("role") != "admin":
                raise HTTPException(status_code=403, detail="Only admins can change a team")
            update_data["team_id"] = profile_data.team_id
        if profile_data.player_number is not None:
            update_data["player_number"] = profile_data.player_number
        if profile_data.positions is not None:
            update_data["positions"] = profile_data.positions

        # Customization fields (overlay style and colors). The model gives
        # these non-null defaults, so test what the client actually sent -
        # otherwise any partial update resets them (SB-1286).
        sent = profile_data.model_fields_set
        if "overlay_style" in sent and profile_data.overlay_style is not None:
            if profile_data.overlay_style not in ("badge", "jersey", "caption", "none"):
                raise HTTPException(status_code=400, detail="Invalid overlay_style")
            update_data["overlay_style"] = profile_data.overlay_style
        for color_field in ("primary_color", "text_color", "accent_color"):
            if color_field in sent and getattr(profile_data, color_field) is not None:
                update_data[color_field] = getattr(profile_data, color_field)

        # Telegram/Discord handles
        if profile_data.telegram_handle is not None:
            update_data["telegram_handle"] = profile_data.telegram_handle or None
        if profile_data.discord_handle is not None:
            update_data["discord_handle"] = profile_data.discord_handle or None

        # Preferences merge into the stored object (SB-1286)
        if profile_data.preferences is not None:
            stored = player_dao.get_user_profile_with_relationships(current_user["user_id"]) or {}
            known_age_groups = (ag["id"] for ag in season_dao.get_all_age_groups())
            try:
                update_data["preferences"] = merge_preferences(
                    stored.get("preferences"), profile_data.preferences, known_age_groups
                )
            except UnknownAgeGroupError as e:
                raise HTTPException(status_code=400, detail=str(e)) from e

        # Only allow role updates by admins
        if profile_data.role is not None:
            if current_user.get("role") != "admin":
                raise HTTPException(status_code=403, detail="Only admins can change roles")
            update_data["role"] = profile_data.role

        if update_data:
            from datetime import datetime

            update_data["updated_at"] = datetime.now(UTC).isoformat()
            player_dao.update_user_profile(current_user["user_id"], update_data)

        # The frontend store gates on `success` (SB-1286).
        return {"success": True, "message": "Profile updated successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update profile error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update profile") from e


@app.put("/api/auth/filter-memory/{view}")
def save_filter_memory(
    view: View,
    update: FilterMemoryUpdate,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Remember one tab's filters for this account (SB-1715).

    Merges into the view's entry: unsent fields are kept, ``filters: null``
    forgets them. The browser keeps its own copy, so a failure here costs the
    viewer nothing on this device — it is a 503, never a reason to retry hard.
    """
    try:
        player_dao.set_filter_memory(current_user["user_id"], view, update.to_patch())
    except Exception as e:
        logger.warning("filter_memory_save_failed", view=view, error=str(e))
        raise HTTPException(status_code=503, detail="Could not save filters") from e
    return {"success": True}


# =============================================================================
# PLAYER PROFILE PHOTO ENDPOINTS
# =============================================================================

MAX_PHOTO_SIZE = 500 * 1024  # 500KB
ALLOWED_PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"]


class StorageHelper:
    """Helper for direct Supabase Storage API calls (bypasses RLS issues with client)."""

    def __init__(self):
        self.url = os.getenv("SUPABASE_URL")
        self.service_key = os.getenv("SUPABASE_SERVICE_KEY")

    def upload(self, bucket: str, file_path: str, content: bytes, content_type: str) -> dict:
        """Upload a file to storage using direct HTTP API."""
        headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        response = httpx.post(
            f"{self.url}/storage/v1/object/{bucket}/{file_path}",
            content=content,
            headers=headers,
            timeout=30.0,
        )
        if response.status_code not in (200, 201):
            raise Exception(f"Storage upload failed: {response.text}")
        return response.json()

    def delete(self, bucket: str, file_paths: list[str]) -> dict:
        """Delete files from storage using direct HTTP API."""
        headers = {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
        }
        response = httpx.delete(
            f"{self.url}/storage/v1/object/{bucket}",
            json={"prefixes": file_paths},
            headers=headers,
            timeout=30.0,
        )
        if response.status_code not in (200, 204):
            # Ignore 404s - file might already be gone
            if response.status_code != 404:
                raise Exception(f"Storage delete failed: {response.text}")
        return {"deleted": file_paths}

    def get_public_url(self, bucket: str, file_path: str) -> str:
        """Get the public URL for a file."""
        return f"{self.url}/storage/v1/object/public/{bucket}/{file_path}"


storage_helper = StorageHelper()


def require_player_role(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Dependency that requires team-player role."""
    if current_user.get("role") != "team-player":
        raise HTTPException(status_code=403, detail="This feature is only available for players")
    return current_user


@app.post("/api/auth/profile/photo/{slot}")
async def upload_player_photo(
    slot: int,
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(require_player_role),
):
    """Upload a profile photo to a slot (1, 2, or 3). Players only.

    Uploads the image to Supabase Storage and updates the user profile.
    Accepted formats: PNG, JPG/JPEG, WebP. Max size: 500KB.
    """
    # Validate slot
    if slot not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Slot must be 1, 2, or 3")

    # Validate file type
    if file.content_type not in ALLOWED_PHOTO_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed: JPG, PNG, WebP. Got: {file.content_type}",
        )

    # Read file content
    content = await file.read()

    # Validate file size
    if len(content) > MAX_PHOTO_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is 500KB. Got: {len(content) / 1024:.1f}KB",
        )

    # Determine file extension
    ext_map = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
    ext = ext_map.get(file.content_type, "jpg")
    user_id = current_user["user_id"]
    file_path = f"{user_id}/photo_{slot}.{ext}"

    try:
        # Upload to player-photos bucket using direct HTTP API
        storage_helper.upload("player-photos", file_path, content, file.content_type)

        # Get public URL
        public_url = storage_helper.get_public_url("player-photos", file_path)

        # Update user profile with the photo URL
        from datetime import datetime

        photo_column = f"photo_{slot}_url"
        update_data = {photo_column: public_url, "updated_at": datetime.now(UTC).isoformat()}

        # If no profile photo is set, set this as the profile photo
        profile = player_dao.get_user_profile_with_relationships(user_id)
        if not profile.get("profile_photo_slot"):
            update_data["profile_photo_slot"] = slot

        player_dao.update_user_profile(user_id, update_data)

        # Return updated profile
        updated_profile = player_dao.get_user_profile_with_relationships(user_id)
        return {
            "message": f"Photo uploaded to slot {slot}",
            "photo_url": public_url,
            "profile": updated_profile,
        }

    except Exception as e:
        logger.error(f"Error uploading player photo: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/auth/profile/photo/{slot}")
def delete_player_photo(slot: int, current_user: dict[str, Any] = Depends(require_player_role)):
    """Delete a profile photo from a slot (1, 2, or 3). Players only.

    If this was the profile photo, auto-selects the next available photo.
    """
    # Validate slot
    if slot not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Slot must be 1, 2, or 3")

    user_id = current_user["user_id"]

    try:
        # Get current profile
        profile = player_dao.get_user_profile_with_relationships(user_id)
        photo_column = f"photo_{slot}_url"
        current_url = profile.get(photo_column)

        if not current_url:
            raise HTTPException(status_code=404, detail=f"No photo in slot {slot}")

        # Delete from storage - try all extensions
        file_path = f"{user_id}/photo_{slot}"
        for ext in ["jpg", "png", "webp"]:
            try:
                storage_helper.delete("player-photos", [f"{file_path}.{ext}"])
            except Exception:
                pass  # File might not exist with this extension

        # Update profile to remove URL
        from datetime import datetime

        update_data = {photo_column: None, "updated_at": datetime.now(UTC).isoformat()}

        # If this was the profile photo, find next available
        if profile.get("profile_photo_slot") == slot:
            new_profile_slot = None
            for check_slot in [1, 2, 3]:
                if check_slot != slot and profile.get(f"photo_{check_slot}_url"):
                    new_profile_slot = check_slot
                    break
            update_data["profile_photo_slot"] = new_profile_slot

        player_dao.update_user_profile(user_id, update_data)

        # Return updated profile
        updated_profile = player_dao.get_user_profile_with_relationships(user_id)
        return {"message": f"Photo deleted from slot {slot}", "profile": updated_profile}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting player photo: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/auth/profile/photo/profile-slot")
def set_profile_photo_slot(
    slot_data: ProfilePhotoSlot, current_user: dict[str, Any] = Depends(require_player_role)
):
    """Set which photo slot is the profile picture. Players only.

    The specified slot must have a photo uploaded.
    """
    slot = slot_data.slot
    user_id = current_user["user_id"]

    try:
        # Get current profile
        profile = player_dao.get_user_profile_with_relationships(user_id)
        photo_url = profile.get(f"photo_{slot}_url")

        if not photo_url:
            raise HTTPException(status_code=400, detail=f"No photo in slot {slot}. Upload a photo first.")

        # Update profile photo slot
        from datetime import datetime

        player_dao.update_user_profile(
            user_id, {"profile_photo_slot": slot, "updated_at": datetime.now(UTC).isoformat()}
        )

        # Return updated profile
        updated_profile = player_dao.get_user_profile_with_relationships(user_id)
        return {"message": f"Profile photo set to slot {slot}", "profile": updated_profile}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting profile photo slot: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/auth/profile/customization")
def update_player_customization(
    customization: PlayerCustomization, current_user: dict[str, Any] = Depends(require_player_role)
):
    """Update player profile customization (colors, style). Players only.

    This is a convenience endpoint for updating multiple customization
    fields at once. All fields are optional.
    """
    user_id = current_user["user_id"]

    try:
        from datetime import datetime

        update_data = {"updated_at": datetime.now(UTC).isoformat()}

        # Personal info
        if customization.first_name is not None:
            update_data["first_name"] = customization.first_name
        if customization.last_name is not None:
            update_data["last_name"] = customization.last_name
        if customization.hometown is not None:
            update_data["hometown"] = customization.hometown
        # Visual customization
        if customization.overlay_style is not None:
            update_data["overlay_style"] = customization.overlay_style
        if customization.primary_color is not None:
            update_data["primary_color"] = customization.primary_color
        if customization.text_color is not None:
            update_data["text_color"] = customization.text_color
        if customization.accent_color is not None:
            update_data["accent_color"] = customization.accent_color
        if customization.player_number is not None:
            update_data["player_number"] = customization.player_number
        if customization.positions is not None:
            update_data["positions"] = customization.positions
        # Social media handles
        if customization.instagram_handle is not None:
            update_data["instagram_handle"] = customization.instagram_handle
        if customization.snapchat_handle is not None:
            update_data["snapchat_handle"] = customization.snapchat_handle
        if customization.tiktok_handle is not None:
            update_data["tiktok_handle"] = customization.tiktok_handle
        # Telegram/Discord handles
        if customization.telegram_handle is not None:
            update_data["telegram_handle"] = customization.telegram_handle
        if customization.discord_handle is not None:
            update_data["discord_handle"] = customization.discord_handle

        if len(update_data) > 1:  # More than just updated_at
            player_dao.update_user_profile(user_id, update_data)

        # Return updated profile
        updated_profile = player_dao.get_user_profile_with_relationships(user_id)
        return {"message": "Customization updated", "profile": updated_profile}

    except Exception as e:
        logger.error(f"Error updating player customization: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Player Team History Endpoints ===


@app.get("/api/auth/profile/history")
def get_player_history(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get player's team history across all seasons.

    Returns history entries ordered by season (most recent first),
    with full team, season, age_group, league, and division details.
    """
    user_id = current_user["user_id"]

    try:
        history = player_dao.get_player_team_history(user_id)
        return {"success": True, "history": history}
    except Exception as e:
        logger.error(f"Error getting player history: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/auth/profile/history/current")
def get_current_team_assignment(
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get player's current team assignment (is_current=true).

    Returns the current history entry with full related data,
    or null if no current assignment exists.
    """
    user_id = current_user["user_id"]

    try:
        current = player_dao.get_current_player_team_assignment(user_id)
        return {"success": True, "current": current}
    except Exception as e:
        logger.error(f"Error getting current team assignment: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/auth/profile/teams/current")
def get_all_current_teams(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get ALL current team assignments for a player.

    Returns all team assignments where is_current=true.
    This supports players being on multiple teams simultaneously
    (e.g., for futsal/soccer leagues).

    Returns:
        List of current teams with club info for team selector UI.
    """
    user_id = current_user["user_id"]

    try:
        teams = player_dao.get_all_current_player_teams(user_id)
        return {"success": True, "teams": teams}
    except Exception as e:
        logger.error(f"Error getting all current teams: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/auth/profile/history")
def create_player_history(
    history_data: PlayerHistoryCreate,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Create a new player team history entry.

    Players can add their own history entries for different seasons.
    The entry will automatically capture age_group, league, and division
    from the team's current configuration.
    """
    user_id = current_user["user_id"]

    try:
        entry = player_dao.create_player_history_entry(
            player_id=user_id,
            team_id=history_data.team_id,
            season_id=history_data.season_id,
            jersey_number=history_data.jersey_number,
            positions=history_data.positions,
            notes=history_data.notes,
            is_current=history_data.is_current,
            age_group_id=history_data.age_group_id,
        )

        if entry:
            return {"success": True, "entry": entry}
        else:
            raise HTTPException(status_code=500, detail="Failed to create history entry")

    except Exception as e:
        logger.error(f"Error creating player history entry: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/auth/profile/history/{history_id}")
def update_player_history(
    history_id: int,
    history_data: PlayerHistoryUpdate,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Update a player team history entry.

    Players can only update their own history entries.
    """
    user_id = current_user["user_id"]

    try:
        # Verify this entry belongs to the user
        existing = player_dao.get_player_history_entry_by_id(history_id)
        if not existing:
            raise HTTPException(status_code=404, detail="History entry not found")
        if existing.get("player_id") != user_id:
            raise HTTPException(status_code=403, detail="Not authorized to update this entry")

        entry = player_dao.update_player_history_entry(
            history_id=history_id,
            jersey_number=history_data.jersey_number,
            positions=history_data.positions,
            notes=history_data.notes,
            is_current=history_data.is_current,
        )

        if entry:
            return {"success": True, "entry": entry}
        else:
            raise HTTPException(status_code=500, detail="Failed to update history entry")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating player history entry: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/auth/profile/history/{history_id}")
def delete_player_history(history_id: int, current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Delete a player team history entry.

    Players can only delete their own history entries.
    """
    user_id = current_user["user_id"]

    try:
        # Verify this entry belongs to the user
        existing = player_dao.get_player_history_entry_by_id(history_id)
        if not existing:
            raise HTTPException(status_code=404, detail="History entry not found")
        if existing.get("player_id") != user_id:
            raise HTTPException(status_code=403, detail="Not authorized to delete this entry")

        success = player_dao.delete_player_history_entry(history_id)

        if success:
            return {"success": True, "message": "History entry deleted"}
        else:
            raise HTTPException(status_code=500, detail="Failed to delete history entry")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting player history entry: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Admin Player Management Endpoints ===


@app.get("/api/admin/players")
def get_admin_players(
    search: str | None = None,
    club_id: int | None = None,
    team_id: int | None = None,
    limit: int = Query(default=50, le=100),
    offset: int = Query(default=0, ge=0),
    include_roster_only: bool = Query(default=True),
    season_id: int | None = None,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Get all players with team assignments for admin management.

    Supports filtering by search text, club, and team. Returns paginated
    results with current team assignments. When include_roster_only is set
    (default), roster-only players (no account) are appended with
    source='roster'; season_id scopes that population (default: current
    season by date).
    """
    try:
        result = player_dao.get_all_players_admin(
            search=search,
            club_id=club_id,
            team_id=team_id,
            limit=limit,
            offset=offset,
            include_roster_only=include_roster_only,
            season_id=season_id,
        )
        return result

    except Exception as e:
        logger.error(f"Error getting admin players: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/admin/players/{player_id}")
def update_admin_player(
    player_id: str,
    data: AdminPlayerUpdate,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Update a player's profile info (admin/manager operation).

    Allows updating display_name, player_number, and positions.
    Managers may only edit players on a team they manage (SB-1802).
    """
    try:
        ensure_can_manage_player(current_user, player_id)

        result = player_dao.update_player_admin(
            player_id=player_id,
            display_name=data.display_name,
            player_number=data.player_number,
            positions=data.positions,
        )

        if result:
            return {"success": True, "player": result}
        else:
            raise HTTPException(status_code=404, detail="Player not found")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating admin player: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/admin/players/{player_id}/teams")
def add_admin_player_team(
    player_id: str,
    data: AdminPlayerTeamAssignment,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Assign a player to a team (admin/manager operation).

    Creates a player_team_history entry and a corresponding roster (players table)
    entry so the player appears in both the Admin/Players and Admin/Teams/Roster views.

    Managers must manage the target team and, if the player is already on a
    team, one of the player's current teams (SB-1802).
    """
    try:
        ensure_can_manage_team(current_user, data.team_id)
        if current_user.get("role") != "admin" and player_dao.get_all_current_player_teams(player_id):
            ensure_can_manage_player(current_user, player_id)

        # Use the existing create_player_history_entry method
        entry = player_dao.create_player_history_entry(
            player_id=player_id,
            team_id=data.team_id,
            season_id=data.season_id,
            jersey_number=data.jersey_number,
            is_current=data.is_current,
            age_group_id=data.age_group_id,
        )

        if not entry:
            raise HTTPException(status_code=500, detail="Failed to create team assignment")

        # Also create a roster (players table) entry if one doesn't already exist
        # for this user/team/season, so the player shows up in Admin/Teams/Roster.
        if data.jersey_number:
            existing_roster = roster_dao.get_player_by_user_profile_id(
                player_id, team_id=data.team_id, season_id=data.season_id
            )
            if not existing_roster:
                # Get player profile for name info
                profile = player_dao.get_user_profile_with_relationships(player_id)
                display_name = profile.get("display_name", "") if profile else ""
                name_parts = display_name.split(" ", 1) if display_name else [""]
                first_name = name_parts[0] if name_parts else None
                last_name = name_parts[1] if len(name_parts) > 1 else None

                roster_entry = roster_dao.create_player(
                    team_id=data.team_id,
                    season_id=data.season_id,
                    jersey_number=data.jersey_number,
                    first_name=first_name,
                    last_name=last_name,
                    created_by=current_user.get("user_id"),
                )
                # Link the roster entry to the user profile
                if roster_entry:
                    roster_dao.link_user_to_player(roster_entry["id"], player_id)

        # Backfill club_id on user_profiles if not already set.
        # Roster-managed players get player_team_history entries but their
        # user_profiles.club_id was never populated, causing them to see
        # unrelated clubs/leagues in the UI.
        team_info = team_dao.get_team_by_id(data.team_id)
        if team_info and team_info.get("club_id"):
            profile = player_dao.get_user_profile_with_relationships(player_id)
            if profile and not profile.get("club_id"):
                player_dao.update_user_profile(player_id, {"club_id": team_info["club_id"]})

        return {"success": True, "assignment": entry}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding admin player team: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/admin/players/teams/{history_id}/end")
def end_admin_player_team(
    history_id: int,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """End a player's team assignment (admin/manager operation).

    Sets is_current=false on the player_team_history entry. Managers may only
    end assignments to a team they manage (SB-1802).
    """
    try:
        if current_user.get("role") != "admin":
            entry = player_dao.get_player_history_entry_by_id(history_id)
            if not entry:
                raise HTTPException(status_code=404, detail="Assignment not found")
            ensure_can_manage_team(current_user, entry.get("team_id"))

        result = player_dao.end_player_team_assignment(history_id=history_id)

        if result:
            return {"success": True, "assignment": result}
        else:
            raise HTTPException(status_code=404, detail="Assignment not found")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error ending admin player team: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/auth/users")
def get_users(current_user: dict[str, Any] = Depends(require_admin)):
    """Get all users (admin only)."""
    try:
        return player_dao.get_all_user_profiles()

    except Exception as e:
        logger.error(f"Get users error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get users") from e


@app.post("/api/auth/refresh")
def refresh_token(request: Request, refresh_data: RefreshTokenRequest):
    """Refresh JWT token using refresh token."""
    refresh_logger = logger.bind(flow="auth_refresh", client_ip=get_client_ip(request))
    try:
        # Use auth_ops_client to avoid modifying the match_dao client
        response = auth_ops_client.auth.refresh_session(refresh_data.refresh_token)

        if response.session:
            refresh_logger.info("auth_refresh_success")
            return {
                "success": True,
                "session": {
                    "access_token": response.session.access_token,
                    "refresh_token": response.session.refresh_token,
                    "expires_at": response.session.expires_at,
                    "token_type": "bearer",
                },
            }
        else:
            refresh_logger.warning("auth_refresh_failed", reason="no_session")
            raise HTTPException(status_code=401, detail="Failed to refresh token")

    except HTTPException:
        raise
    except AuthApiError as e:
        # The auth API genuinely rejected the token (invalid / expired /
        # already-used). This is a real auth failure — 401 tells the frontend
        # to clear state and re-login.
        refresh_logger.warning("auth_refresh_rejected", error=str(e), code=getattr(e, "code", None))
        raise HTTPException(status_code=401, detail="Invalid refresh token") from e
    except Exception as e:
        # Anything else (AuthRetryableError, network/timeout, upstream 5xx) is
        # TRANSIENT — e.g. the network isn't ready on wake-from-sleep. Returning
        # 401 here would force a needless re-login (SB-123). Return 503 so the
        # frontend's transient path keeps the still-valid token and recovers on
        # the next refresh attempt.
        refresh_logger.warning("auth_refresh_transient", error=str(e))
        raise HTTPException(status_code=503, detail="Token refresh temporarily unavailable") from e


@app.get("/api/auth/me")
def get_current_user_info(current_user: dict = Depends(get_current_user_required)):
    """Get current user info for frontend auth state."""
    try:
        # Get fresh profile data with team AND club info
        profile = player_dao.get_user_profile_with_relationships(current_user["user_id"]) or {}

        # Include current team assignments from player_team_history. This is the source
        # of truth for team membership (user_profiles.team_id is only set during
        # invite-code signup, not when added via roster manager). Any non-admin role can
        # hold history rows, and the frontend personalizes its age-group / league /
        # division defaults from the first entry (SB-599).
        current_teams = []
        role = profile.get("role", "team-fan")
        if role != "admin":
            teams_data = player_dao.get_all_current_player_teams(current_user["user_id"])
            current_teams = [
                {
                    "team_id": t.get("team_id"),
                    "team": t.get("team"),
                    "season": t.get("season"),
                    "age_group": t.get("age_group"),
                    "league": t.get("league"),
                    "division": t.get("division"),
                }
                for t in teams_data
            ]

        return {
            "success": True,
            "user": {
                "id": current_user["user_id"],
                "email": current_user["email"],
                "profile": {
                    "username": profile.get("username"),
                    "email": profile.get("email"),
                    "role": role,
                    "team_id": profile.get("team_id"),
                    "club_id": profile.get("club_id"),
                    "display_name": profile.get("display_name"),
                    "name": profile.get("name"),
                    "player_number": profile.get("player_number"),
                    "positions": profile.get("positions"),
                    "team": profile.get("team"),
                    "club": profile.get("club"),
                    "current_teams": current_teams,
                    "created_at": profile.get("created_at"),
                    "updated_at": profile.get("updated_at"),
                    # Photo fields
                    "photo_1_url": profile.get("photo_1_url"),
                    "photo_2_url": profile.get("photo_2_url"),
                    "photo_3_url": profile.get("photo_3_url"),
                    "profile_photo_slot": profile.get("profile_photo_slot"),
                    "overlay_style": profile.get("overlay_style"),
                    "primary_color": profile.get("primary_color"),
                    "text_color": profile.get("text_color"),
                    "accent_color": profile.get("accent_color"),
                    # Social media handles
                    "instagram_handle": profile.get("instagram_handle"),
                    "snapchat_handle": profile.get("snapchat_handle"),
                    "tiktok_handle": profile.get("tiktok_handle"),
                    # Telegram/Discord handles
                    "telegram_handle": profile.get("telegram_handle"),
                    "discord_handle": profile.get("discord_handle"),
                    "preferences": read_preferences(profile.get("preferences")),
                    "filter_memory": read_filter_memory(profile.get("filter_memory")),
                    # Admin-set; shows the web's Android download link (SB-1460).
                    # Absent before the migration reaches an environment.
                    "android_user": bool(profile.get("android_user")),
                    # Personal info
                    "first_name": profile.get("first_name"),
                    "last_name": profile.get("last_name"),
                    "hometown": profile.get("hometown"),
                },
            },
        }

    except Exception as e:
        logger.error(f"Get user info error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get user info") from e


@app.get("/api/positions")
def get_positions(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get all available player positions."""
    return PLAYER_POSITIONS


@app.put("/api/auth/users/role")
def update_user_role(role_data: RoleUpdate, current_user: dict[str, Any] = Depends(require_admin)):
    """Update user role (admin only)."""
    try:
        from datetime import datetime

        update_data = {"role": role_data.role, "updated_at": datetime.now(UTC).isoformat()}

        if role_data.team_id:
            update_data["team_id"] = role_data.team_id

        player_dao.update_user_profile(role_data.user_id, update_data)

        return {"message": "User role updated successfully"}

    except Exception as e:
        logger.error(f"Update user role error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update user role") from e


@app.put("/api/auth/users/profile")
def update_user_profile(
    profile_data: UserProfileUpdate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update user profile information (admin only)."""
    import re

    try:
        update_data = {}

        # Validate and handle username update
        if profile_data.username is not None:
            username = profile_data.username.strip()

            # Validate username format
            if username and not re.match(r"^[a-zA-Z0-9_]{3,50}$", username):
                raise HTTPException(
                    status_code=400,
                    detail="Username must be 3-50 characters (letters, numbers, underscores only)",
                )

            # Check if username is already taken by another user
            if username:
                existing = player_dao.get_user_profile_by_username(username, exclude_user_id=profile_data.user_id)
                if existing:
                    raise HTTPException(status_code=409, detail=f"Username '{username}' is already taken")

                update_data["username"] = username.lower()

                # Update auth.users email to internal format
                # Use auth_service_client for admin operations (requires service key)
                internal_email = f"{username.lower()}@missingtable.local"
                try:
                    auth_service_client.auth.admin.update_user_by_id(
                        profile_data.user_id,
                        {
                            "email": internal_email,
                            "user_metadata": {
                                "username": username.lower(),
                                "is_username_auth": True,
                            },
                        },
                    )
                except Exception as e:
                    logger.warning(f"Failed to update auth.users email: {e}")

        # Handle display name update
        if profile_data.display_name is not None:
            update_data["display_name"] = profile_data.display_name.strip()

        # Handle email update (real email for notifications)
        if profile_data.email is not None:
            email = profile_data.email.strip()
            if email:
                # Basic email validation
                if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", email):
                    raise HTTPException(status_code=400, detail="Invalid email format")
            update_data["email"] = email

        if not update_data:
            raise HTTPException(status_code=400, detail="No fields to update")

        # Update user_profiles
        player_dao.update_user_profile(profile_data.user_id, update_data)

        return {"message": "User profile updated successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update user profile error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update user profile: {e!s}") from e


# What a user owns, and what removing them would do to it (SB-1132).
#
# CASCADE rows go with the user. player_team_history is the one that matters:
# deleting a player takes their roster history — which seasons, which teams,
# which jersey — and that is exactly the user-generated data MT exists to
# collect. An admin should see the number before agreeing, not after.
#
# SET NULL rows survive with their attribution cleared. Worth showing, but
# not worth stopping for.
#
# email_messages.sent_by_user_id is NO ACTION, so a user who has sent one
# cannot be deleted at all; the database refuses. Better to say so than to
# let it surface as a 500.
_DELETE_CASCADES = [
    ("player_team_history", "player_id", "squad history entries"),
    ("user_team_follows", "user_id", "followed teams"),
    ("user_bracket_follows", "user_id", "followed brackets"),
    ("push_subscriptions", "user_id", "push devices"),
    ("apns_devices", "user_id", "iOS push devices"),
    ("fcm_devices", "user_id", "Android push devices"),
    ("user_notification_preferences", "user_id", "notification preferences"),
    ("team_manager_assignments", "user_id", "team manager assignments"),
    ("channel_access_requests", "user_id", "channel access requests"),
    ("app_access_requests", "user_id", "app access requests"),
    ("channel_members", "user_id", "notification channel access"),
    ("ai_conversations", "user_id", "MT AI conversations"),
    ("user_blocks", "blocker_id", "users they blocked"),
    ("user_blocks", "blocked_id", "blocks against them"),
    ("content_reports", "reporter_id", "chat reports they filed"),
]

_DELETE_ORPHANS = [
    ("match_events", "created_by", "match events they recorded"),
    ("match_lineups", "created_by", "lineups they set"),
    ("players", "created_by", "players they added"),
    ("invitations", "invited_by_user_id", "invitations they sent"),
    ("content_reports", "reported_user_id", "chat reports against them"),
    ("content_reports", "resolved_by", "chat reports they resolved"),
    ("notification_channels", "created_by", "notification channels they set up"),
    ("channel_members", "decided_by", "channel access they decided"),
]

_DELETE_BLOCKERS = [
    ("email_messages", "sent_by_user_id", "support emails they sent"),
]


def _count_rows(table: str, column: str, user_id: str) -> int:
    """Best effort: a table that cannot be counted must not hide the others."""
    try:
        resp = auth_service_client.table(table).select("*", count="exact").eq(column, user_id).limit(1).execute()
        return resp.count or 0
    except Exception:
        logger.warning("Could not count rows for a delete preflight", table=table, column=column)
        return 0


def _delete_preflight(user_id: str) -> dict[str, Any]:
    """What deleting this user destroys, orphans, or is blocked by."""
    destroys = [
        {"what": label, "count": n}
        for table, column, label in _DELETE_CASCADES
        if (n := _count_rows(table, column, user_id)) > 0
    ]
    orphans = [
        {"what": label, "count": n}
        for table, column, label in _DELETE_ORPHANS
        if (n := _count_rows(table, column, user_id)) > 0
    ]
    blockers = [
        {"what": label, "count": n}
        for table, column, label in _DELETE_BLOCKERS
        if (n := _count_rows(table, column, user_id)) > 0
    ]
    return {"destroys": destroys, "orphans": orphans, "blockers": blockers}


def _guard_user_deletion(target: dict[str, Any], current_user: dict[str, Any]) -> None:
    """Refuse the two deletions nobody recovers from.

    Mirrors the guardrails on the edit endpoint, which refuses to strip the
    last admin role. Delete had none, so it would happily remove the last
    admin outright — locking everyone out of the screen that could undo it.
    """
    if str(target["id"]) == str(current_user.get("user_id")):
        raise HTTPException(
            status_code=400,
            detail="You cannot delete your own account. Ask another admin.",
        )

    if target.get("role") == "admin":
        admins = auth_service_client.table("user_profiles").select("id").eq("role", "admin").execute()
        if len(admins.data or []) <= 1:
            raise HTTPException(status_code=400, detail="Cannot delete the last admin.")


@app.get("/api/auth/users/{user_id}/delete-preflight")
def delete_user_preflight(
    user_id: str,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """What deleting this user would do, so the admin can decide knowing it."""
    profile = (
        auth_service_client.table("user_profiles")
        .select("id, username, display_name, role")
        .eq("id", user_id)
        .execute()
    )
    if not profile.data:
        raise HTTPException(status_code=404, detail="User not found")

    target = profile.data[0]
    preflight = _delete_preflight(user_id)

    # Reported rather than raised: the screen shows why the button is
    # disabled, instead of the admin finding out by pressing it.
    refusal = None
    try:
        _guard_user_deletion(target, current_user)
    except HTTPException as guard:
        refusal = guard.detail
    if preflight["blockers"] and not refusal:
        refusal = "This account has sent support email and cannot be deleted."

    return {"username": target.get("username"), "refusal": refusal, **preflight}


@app.delete("/api/auth/users/{user_id}")
def delete_user(
    user_id: str,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """
    Delete a user (admin only).

    Deletes from both auth.users and user_profiles table.
    user_profiles must be deleted explicitly (no FK cascade exists).
    """
    try:
        profile = auth_service_client.table("user_profiles").select("*").eq("id", user_id).execute()
        if not profile.data:
            raise HTTPException(status_code=404, detail="User not found")

        target = profile.data[0]

        # Refuse what nobody recovers from (SB-1132).
        _guard_user_deletion(target, current_user)

        # email_messages.sent_by_user_id is NO ACTION, so the database will
        # refuse this anyway — as an unhandled FK error and a 500. Say it in
        # words instead.
        preflight = _delete_preflight(user_id)
        if preflight["blockers"]:
            raise HTTPException(
                status_code=400,
                detail="This account has sent support email and cannot be deleted.",
            )

        # SB-1957: the iPhone beta testers from app access requests. Read now:
        # the rows cascade away with the profile.
        from services.app_access import AppAccessService, remove_testers

        app_access_testers = AppAccessService(auth_service_client).testflight_tester_ids(user_id)

        # Delete from auth.users
        try:
            auth_service_client.auth.admin.delete_user(user_id)
        except Exception as auth_err:
            # Auth user may already be gone (orphaned profile)
            logger.warning(f"Auth user {user_id} not in auth.users, continuing: {auth_err}")

        # Explicitly delete from user_profiles (no FK cascade exists)
        auth_service_client.table("user_profiles").delete().eq("id", user_id).execute()
        forget_user_profile(user_id)

        # An iPhone beta tester leaves the TestFlight group with the account
        # (SB-1314). Best effort: logs, never raises.
        InviteService(auth_service_client).remove_testflight_for_user(user_id)
        remove_testers(app_access_testers)

        # Invalidate cached user list so subsequent queries reflect the deletion
        from dao.base_dao import clear_cache

        clear_cache("mt:dao:players:*")

        # Durable record, same table as an edit. A log line disappears with
        # the pod; who removed an account should outlive it — and what went
        # with them, since the cascades are not recoverable from the row.
        try:
            auth_service_client.table("admin_user_audit_log").insert(
                {
                    "actor_id": current_user.get("user_id"),
                    "actor_username": current_user.get("username"),
                    "target_id": user_id,
                    "target_username": target.get("username"),
                    "changes": {
                        "deleted": {
                            "from": {
                                "username": target.get("username"),
                                "role": target.get("role"),
                                "email": target.get("email"),
                            },
                            "to": None,
                        },
                        "cascaded": preflight["destroys"],
                    },
                }
            ).execute()
        except Exception:
            logger.exception(
                "User deleted but the audit write failed",
                actor=current_user.get("username"),
                target=target.get("username"),
            )

        logger.info(
            "admin_user_deleted",
            actor=current_user.get("username"),
            target=target.get("username"),
            cascaded=preflight["destroys"],
        )
        return {"message": "User deleted successfully", "cascaded": preflight["destroys"]}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete user error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to delete user: {e!s}") from e


# === CSRF Token Endpoint ===


@app.get("/api/csrf-token")
async def get_csrf_token_endpoint(request: Request, response: Response):
    """Get CSRF token for the session."""
    return await provide_csrf_token(request, response)


# === Reference Data Endpoints ===


@app.get("/api/age-groups")
def get_age_groups(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get all age groups."""
    try:
        logger.info(f"age-groups endpoint - current_user: {current_user}")
        age_groups = season_dao.get_all_age_groups()
        logger.info(f"age-groups endpoint - returning {len(age_groups)} groups")
        return age_groups
    except Exception as e:
        logger.error(f"Error retrieving age groups: {e!s}", exc_info=True)
        raise HTTPException(
            status_code=503, detail="Database connection failed. Please check Supabase connection."
        ) from e


@app.get("/api/seasons")
def get_seasons(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get all seasons."""
    try:
        seasons = season_dao.get_all_seasons()
        return seasons
    except Exception as e:
        logger.error(f"Error retrieving seasons: {e!s}", exc_info=True)
        raise HTTPException(
            status_code=503, detail="Database connection failed. Please check Supabase connection."
        ) from e


@app.get("/api/seasons/match-counts")
def get_season_match_counts(current_user: dict[str, Any] = Depends(require_admin)):
    """Per-season match counts for the Admin → Seasons page (SB-61).

    Replaces the previous client-side approach of fetching all matches via
    /api/matches and counting them in the browser — which silently capped at
    Supabase's 1000-row default and showed bogus counts.
    """
    try:
        return season_dao.get_match_counts_by_season(include_test=viewer_sees_test_content(current_user))
    except Exception as e:
        logger.error(f"Error retrieving season match counts: {e!s}", exc_info=True)
        raise HTTPException(
            status_code=503,
            detail="Database connection failed. Please check Supabase connection.",
        ) from e


@app.get("/api/current-season")
def get_current_season(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get the current active season."""
    try:
        current_season = season_dao.get_current_season()
        if not current_season:
            # Default to 2024-2025 season if no current season found
            seasons = season_dao.get_all_seasons()
            current_season = next((s for s in seasons if s["name"] == "2024-2025"), seasons[0] if seasons else None)
        return current_season
    except Exception as e:
        logger.error(f"Error retrieving current season: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/active-seasons")
def get_active_seasons(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get active seasons (current and future) for scheduling new matches."""
    try:
        active_seasons = season_dao.get_active_seasons()
        return active_seasons
    except Exception as e:
        logger.error(f"Error retrieving active seasons: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/match-types")
def get_match_types(current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get all match types."""
    try:
        match_types = match_type_dao.get_all_match_types()
        return match_types
    except Exception as e:
        logger.error(f"Error retrieving match types: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/match-types/available")
def get_available_match_types(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    season_id: int | None = Query(None, description="Filter by season ID"),
    age_group_id: int | None = Query(None, description="Filter by age group ID"),
    division_id: int | None = Query(None, description="Scope to this division's teams"),
    league_id: int | None = Query(None, description="Scope to this league and its child leagues"),
):
    """Which competitions are actually played by this age group / division / league.

    With `league_id` (and no division) the answer spans the league and its
    child leagues: Homegrown's competitions are League and Flex, because Flex
    is a league whose parent is Homegrown (SB-1039). That is what the Table's
    Competition row is built from, before a conference is chosen.

    U13 and U14 play no Flex, and U13/U14/U15 have no Pro Player Pathway
    divisions. A competition tab that always yields an empty table is the
    loading skeleton CLAUDE.md warns about — it promises data that is not
    coming — so the client asks rather than hardcoding age-group ids that rot
    the first time MLS Next moves the boundary.

    With `division_id` the answer is scoped to that division's *teams*, not to
    matches carrying its division_id: a Homegrown team's Flex matches sit under
    a Flex bracket id, and they are exactly what the Flex tab would show.

    Each row carries `matches` (all) and `played` (completed), because
    "no results yet" and "not played here" are different answers.
    """
    try:
        return match_dao.get_competitions_present(
            season_id=season_id,
            age_group_id=age_group_id,
            division_id=division_id,
            include_test=viewer_sees_test_content(current_user),
            league_id=None if division_id else league_id,
        )
    except Exception as e:
        logger.error(f"Error retrieving available match types: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not list available competitions") from e


@app.get("/api/divisions")
def get_divisions(
    current_user: dict[str, Any] = Depends(get_current_user_required), league_id: int | None = None
):
    """Get all divisions, optionally filtered by league."""
    try:
        divisions = league_dao.get_divisions_by_league(league_id) if league_id else league_dao.get_all_divisions()
        return divisions
    except Exception as e:
        logger.error(f"Error retrieving divisions: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


def league_for_competition(leagues: list[dict], league_id: int, match_type_id: int | None) -> int:
    """Whose conferences to offer: the league's own, or a child league's (SB-1039).

    Flex is a league whose parent is Homegrown and whose match_type is Flex,
    so "Homegrown + Flex" resolves to the Flex conferences. Any other
    competition — League, the combined view, a type no child claims — stays
    with the league itself. Pure, tested directly.
    """
    if match_type_id is None:
        return league_id
    for league in leagues:
        if league.get("parent_league_id") == league_id and league.get("match_type_id") == match_type_id:
            return league["id"]
    return league_id


def divisions_worth_offering(divisions: list[dict], counts: dict[int, dict]) -> list[dict]:
    """The divisions that have fixtures, each with how many (SB-1035).

    Unlike leagues (SB-851) there is no `is_active` safety net here: a
    division's whole reason to appear in a filter is the table behind it, and
    a division with no fixtures at this age group has none. Pure, so the rule
    is tested directly rather than reproduced in a test.
    """
    offered = []
    for division in divisions:
        row = counts.get(division["id"])
        if not row or not row.get("matches"):
            continue
        offered.append({**division, "matches": row["matches"], "played": row.get("played", 0)})
    return offered


@app.get("/api/divisions/available")
def get_available_divisions(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    season_id: int | None = Query(None, description="Season the viewer is looking at"),
    age_group_id: int | None = Query(None, description="Age group the viewer is looking at"),
    league_id: int = Query(..., description="League whose divisions to offer"),
    match_type: str | None = Query(None, description="Competition the conferences are tables of"),
):
    """A league's divisions that actually have fixtures this season and age group.

    With `match_type`, the conferences of whichever league in the family is
    that competition's: Homegrown + Flex → the Flex conferences, because Flex
    is a child league of Homegrown with match_type Flex (SB-1039). League,
    the combined view, or an unknown name → the league's own conferences.

    `/api/divisions?league_id=` lists every division a league has ever had.
    With U15 / Homegrown / 2026-2027 that offered twelve, of which one has a
    fixture — Pathway does not exist at U15, and Florida U15-U19 has sent
    nothing (SB-1021). Eleven entries that each yield a blank table is the
    loading-skeleton failure CLAUDE.md warns about: a control promising data
    that is not coming (SB-1035).

    Each row carries `matches` and `played`, ordered by name. Same shape as
    `/api/leagues/available` and `/api/match-types/available`.
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        match_type_id = None
        if match_type:
            by_name = {t.get("name"): t.get("id") for t in match_type_dao.get_all_match_types()}
            match_type_id = by_name.get(match_type)
        leagues = league_dao.get_all_leagues(include_test=include_test)
        offering_league_id = league_for_competition(leagues, league_id, match_type_id)
        divisions = league_dao.get_divisions_by_league(offering_league_id)
        present = match_dao.get_divisions_present(
            season_id=season_id, age_group_id=age_group_id, include_test=include_test
        )
        counts = {row["division_id"]: row for row in present}
        return divisions_worth_offering(divisions, counts)
    except Exception as e:
        logger.error(f"Error fetching available divisions: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not list available divisions") from e


# === Enhanced Team Endpoints ===


@app.get("/api/teams")
def get_teams(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    match_type_id: int | None = None,
    age_group_id: int | None = None,
    division_id: int | None = None,
    include_parent: bool = False,
    include_game_count: bool = False,
    club_id: int | None = None,
    for_match_edit: bool = False,
):
    """
    Get teams, optionally filtered by match type, age group, division, or club.

    Args:
        match_type_id: Filter by match type
        age_group_id: Filter by age group (requires match_type_id)
        division_id: Filter by division (e.g., Bracket A for Futsal, Northeast for Homegrown)
        include_parent: If true, include parent club information
        include_game_count: If true, include count of games for each team (performance optimized)
        club_id: Filter to only teams belonging to this parent club
        for_match_edit: If true, return all teams (for match editing dropdowns)

    Note: Club managers automatically see only their club's teams unless for_match_edit=true.
    """
    try:
        # Club managers should only see their club's teams (unless editing matches)
        user_role = current_user.get("role")
        user_club_id = current_user.get("club_id")

        if user_role == "club_manager" and user_club_id and not for_match_edit:
            # Override any club_id filter - club managers only see their own club
            club_id = user_club_id

        # Get teams based on filters
        if match_type_id and age_group_id:
            teams = team_dao.get_teams_by_match_type_and_age_group(match_type_id, age_group_id, division_id=division_id)
            # Tournament opponents (created via get_or_create_opponent_team)
            # have only a team_mappings row for the age group and no
            # team_match_types row, so the strict filter above skips them.
            # For Tournament match edits, union them in.
            # Widen the candidate set when the strict filter cannot answer.
            #
            # This started as a Tournament-only union, because tournament
            # opponents get a team_mappings row and no team_match_types row.
            # Flex turned out to have the same shape and worse: no team in the
            # database has a Flex registration at all, against 1344 Flex
            # fixtures, so the strict filter returned nothing and every Flex
            # match's edit form had two empty, `required` dropdowns that
            # silently blocked the save (SB-1011).
            #
            # So the rule is no longer per-competition. Whenever a match edit
            # would otherwise be handed an unusable list, fall back to the
            # teams mapped to that age group. Being over-inclusive costs an
            # admin some scrolling; being empty costs them the form.
            if for_match_edit:
                match_type = match_type_dao.get_match_type_by_id(match_type_id)
                is_tournament = match_type and (match_type.get("name") or "").lower() == "tournament"
                if is_tournament or not teams:
                    extra = team_dao.get_teams_by_age_group_mapping(age_group_id)
                    if division_id and teams:
                        # A division was asked for and honoured; keep it.
                        extra = [t for t in extra if t.get("division_id") == division_id] or extra
                    seen = {t["id"] for t in teams}
                    teams = teams + [t for t in extra if t["id"] not in seen]
                    teams.sort(key=lambda t: (t.get("name") or "").lower())
        elif club_id:
            teams = team_dao.get_club_teams(club_id)
        else:
            teams = team_dao.get_all_teams()

        # The club's name and crest, so a team picker can search by one and show
        # the other (SB-2230). New dicts: the DAO's lists are cached.
        teams = with_club(teams, club_dao.get_all_clubs(include_team_counts=False))

        # Enrich teams with additional data if requested
        if include_parent or include_game_count:
            enriched_teams = []

            # Get game counts for all teams in one query (performance optimization)
            game_counts = {}
            if include_game_count:
                game_counts = team_dao.get_team_game_counts()

            # Pre-fetch clubs once (not inside loop!) for parent club lookup
            clubs_by_id = {}
            if include_parent:
                clubs = club_dao.get_all_clubs()
                clubs_by_id = {c["id"]: c for c in clubs}

            for team in teams:
                team_data = {**team}

                # Add parent club info if requested
                if include_parent:
                    if team.get("club_id"):
                        team_data["parent_club"] = clubs_by_id.get(team["club_id"])
                    else:
                        team_data["parent_club"] = None

                    # Check if this team is itself a parent club
                    if hasattr(team_dao, "is_parent_club"):
                        team_data["is_parent_club"] = team_dao.is_parent_club(team["id"])
                    else:
                        team_data["is_parent_club"] = False

                # Add game count if requested
                if include_game_count:
                    team_data["game_count"] = game_counts.get(team["id"], 0)

                enriched_teams.append(team_data)

            return JSONResponse(enriched_teams)

        # Plain JSON from PostgREST, so skip jsonable_encoder: it walked every
        # nested dict of 487 teams, ~70 ms here and several times that on the
        # 1-CPU prod pod, on every call including cache hits (SB-2286).
        return JSONResponse(teams)
    except Exception as e:
        logger.error(f"Error retrieving teams: {e!s}", exc_info=True)
        raise HTTPException(
            status_code=503, detail="Database connection failed. Please check Supabase connection."
        ) from e


@app.post("/api/teams")
def add_team(
    request: Request,
    team: Team,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Add a new team with age groups, division, and optional parent club.

    Division represents location (e.g., Northeast Division for Homegrown, New England Conference for Academy).
    All age groups for a team share the same division.

    Club managers can only add teams to their assigned club.
    """
    try:
        user_role = current_user.get("role")
        user_club_id = current_user.get("club_id")

        # Team managers cannot create teams (only manage existing ones)
        if user_role == "team-manager":
            raise HTTPException(status_code=403, detail="Team managers cannot create teams")

        # Club managers can only add teams to their assigned club
        if user_role == "club_manager":
            if not user_club_id:
                raise HTTPException(status_code=403, detail="Club manager must have a club assigned")
            # Force team to be created in the club manager's club
            if team.club_id and team.club_id != user_club_id:
                raise HTTPException(status_code=403, detail="Can only create teams for your assigned club")
            # Auto-assign club_id if not provided
            team.club_id = user_club_id

        # Call add_team with keyword arguments
        created = team_dao.add_team(
            name=team.name,
            city=team.city,
            age_group_ids=team.age_group_ids,
            match_type_ids=team.match_type_ids,
            division_id=team.division_id,
            club_id=team.club_id,
            academy_team=team.academy_team,
        )
        if created:
            return {"message": "Team added successfully", "team": created}
        raise HTTPException(status_code=500, detail="Failed to add team")
    except Exception as e:
        error_str = str(e)

        # Idempotency: teams.(name, division_id) is unique. If we hit that
        # constraint, the caller asked to add a team that already exists in
        # the same division — fetch the existing row and return it with 200
        # so the skill (and other callers) can recover deterministically.
        is_div_dup = "teams_name_division_unique" in error_str
        if is_div_dup:
            existing = team_dao.get_team_by_name_and_division(team.name, team.division_id)
            if existing:
                logger.info(
                    f"Returning existing team: {existing['name']} (id={existing['id']}, division_id={team.division_id})"
                )
                return {"message": "Team already exists", "team": existing}
            logger.error(f"Duplicate (name, division_id) for '{team.name}'/{team.division_id} but lookup found nothing")

        logger.error(f"Error adding team: {error_str}", exc_info=True)

        if (
            "teams_name_division_unique" in error_str
            or "teams_name_academy_unique" in error_str
            or "duplicate key value" in error_str.lower()
        ):
            raise HTTPException(status_code=409, detail="Team with this name already exists in this division") from e

        raise HTTPException(status_code=500, detail=error_str) from e


# === Enhanced Match Endpoints ===


def _viewer_can_manage(current_user: dict[str, Any] | None, match: dict) -> bool:
    """Whether the viewer may score or edit this match (SB-1454).

    Clients route a tap on a match by this instead of guessing from the role:
    a club manager only manages their own club's matches, and a fan none.
    """
    return can_manage_match(
        current_user,
        match.get("home_team_id"),
        match.get("away_team_id"),
        (match.get("home_team_club") or {}).get("id"),
        (match.get("away_team_club") or {}).get("id"),
    )


@app.get("/api/matches")
def get_matches(
    request: Request,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    season_id: int | None = Query(None, description="Filter by season ID"),
    age_group_id: int | None = Query(None, description="Filter by age group ID"),
    division_id: int | None = Query(None, description="Filter by division ID"),
    team_id: int | None = Query(None, description="Filter by team ID (home or away)"),
    match_type: str | None = Query(None, description="Filter by match type name"),
    start_date: str | None = Query(None, description="Filter by start date (YYYY-MM-DD)"),
    end_date: str | None = Query(None, description="Filter by end date (YYYY-MM-DD)"),
):
    """Get all matches with optional filters (requires authentication)."""
    try:
        matches = match_dao.get_all_matches(
            season_id=season_id,
            age_group_id=age_group_id,
            division_id=division_id,
            team_id=team_id,
            match_type=match_type,
            start_date=start_date,
            end_date=end_date,
            include_test=viewer_sees_test_content(current_user),
        )

        # Enrich matches with card event data
        match_ids = [m["id"] for m in matches if m.get("id")]
        if match_ids:
            card_events = match_event_dao.get_card_events_for_matches(match_ids)
            for m in matches:
                cards = card_events.get(m["id"], [])
                m["red_cards"] = [
                    {"team_id": c["team_id"], "player_name": c["player_name"]}
                    for c in cards
                    if c["event_type"] == "red_card"
                ]
                m["yellow_cards"] = [
                    {"team_id": c["team_id"], "player_name": c["player_name"]}
                    for c in cards
                    if c["event_type"] == "yellow_card"
                ]

        for m in matches:
            m["can_manage"] = _viewer_can_manage(current_user, m)

        return matches
    except Exception as e:
        logger.error(f"Error retrieving matches: {e!s}", exc_info=True)
        raise HTTPException(
            status_code=503, detail="Database connection failed. Please check Supabase connection."
        ) from e


@app.get("/api/matches/live")
def get_live_matches(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    include_manual: bool = Query(
        False,
        description="Also return matches that are under way but not being live-scored",
    ),
):
    """Get the matches someone is live-scoring right now.

    Used for the LIVE tab to check if there are active live matches.
    Returns minimal data for efficient polling.

    A match marked in progress without live scoring is under way, but it has no
    clock and no event feed — the LIVE tab would promise something nobody is
    driving. Pass include_manual=true for every match under way (SB-910).
    """
    try:
        live_matches = match_dao.get_live_matches(
            include_test=viewer_sees_test_content(current_user),
            live_scored_only=not include_manual,
        )
        return live_matches
    except Exception as e:
        logger.error(f"Error getting live matches: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/matches/preview/{home_team_id}/{away_team_id}")
def get_match_preview(
    home_team_id: int,
    away_team_id: int,
    season_id: int | None = Query(None, description="Season ID for recent form and common opponents"),
    age_group_id: int | None = Query(None, description="Filter by age group"),
    recent_count: int = Query(5, ge=1, le=20, description="Number of recent matches per team"),
    match_type_id: int | None = Query(
        None, description="Previewed match's competition; League/Flex narrows recent form to League/Flex"
    ),
    home_age_group_id: int | None = Query(
        None, description="Home team's own season age when it differs from the match's (SB-1908)"
    ),
    away_age_group_id: int | None = Query(
        None, description="Away team's own season age when it differs from the match's (SB-1908)"
    ),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get match preview data for two teams.

    Returns recent form for each team, common opponents (with match results),
    head-to-head history spanning all seasons, and QoP ranking data for both teams.
    """
    try:
        preview = match_dao.get_match_preview(
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            season_id=season_id,
            age_group_id=age_group_id,
            recent_count=recent_count,
            include_test=viewer_sees_test_content(current_user),
            match_type_id=match_type_id,
            home_age_group_id=home_age_group_id,
            away_age_group_id=away_age_group_id,
        )

        # Augment preview with QoP ranking data
        qop_defaults = {
            "has_qop_data": False,
            "home_qop_rank": None,
            "home_qop_rank_change": None,
            "away_qop_rank": None,
            "away_qop_rank_change": None,
        }
        try:
            home_team = team_dao.get_team_with_details(home_team_id)
            away_team = team_dao.get_team_with_details(away_team_id)

            home_division = home_team.get("division") if home_team else None
            away_division = away_team.get("division") if away_team else None
            home_division_id = home_division.get("id") if home_division else None
            away_division_id = away_division.get("id") if away_division else None
            home_age_group = home_team.get("age_group") if home_team else None
            home_age_group_id = home_age_group.get("id") if home_age_group else None

            if (
                home_division_id is None
                or away_division_id is None
                or home_division_id != away_division_id
                or home_age_group_id is None
            ):
                preview.update(qop_defaults)
            else:
                qop_data = QoPRankingsDAO.get_latest_with_delta(match_dao.client, home_division_id, home_age_group_id)
                if not qop_data.get("has_data"):
                    preview.update(qop_defaults)
                else:
                    rankings = qop_data["rankings"]

                    def find_team_rank(team_id: int, team_name: str | None) -> tuple[int | None, int | None]:
                        """Find rank and rank_change for a team, by team_id first then name."""
                        for entry in rankings:
                            if entry.get("team_id") == team_id:
                                return entry["rank"], entry.get("rank_change")
                        if team_name:
                            for entry in rankings:
                                if entry.get("team_name", "").lower() == team_name.lower():
                                    return entry["rank"], entry.get("rank_change")
                        return None, None

                    home_name = home_team.get("name") if home_team else None
                    away_name = away_team.get("name") if away_team else None
                    home_rank, home_rank_change = find_team_rank(home_team_id, home_name)
                    away_rank, away_rank_change = find_team_rank(away_team_id, away_name)

                    preview.update(
                        {
                            "has_qop_data": True,
                            "home_qop_rank": home_rank,
                            "home_qop_rank_change": home_rank_change,
                            "away_qop_rank": away_rank,
                            "away_qop_rank_change": away_rank_change,
                        }
                    )
        except Exception:
            logger.warning("Failed to fetch QoP data for match preview", exc_info=True)
            preview.update(qop_defaults)

        return preview
    except Exception as e:
        logger.error(f"Error building match preview: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/matches/{match_id}")
def get_match(
    request: Request,
    match_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get a specific match by ID (requires authentication)."""
    try:
        # Use get_match_by_id for efficient single-match lookup with club data
        match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))

        if not match:
            raise HTTPException(status_code=404, detail=f"Match with ID {match_id} not found")

        match["can_manage"] = _viewer_can_manage(current_user, match)
        return match
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving match {match_id}: {e!s}", exc_info=True)
        raise HTTPException(
            status_code=503, detail="Database connection failed. Please check Supabase connection."
        ) from e


def _maybe_notify_final_score(
    background_tasks: BackgroundTasks,
    before: dict | None,
    after: dict | None,
) -> None:
    """Fire a 'fulltime' follower notification when a write sets a new final score.

    Shared by the admin/skill match-write endpoints (tournament create/update
    and the regular league update/patch path). The live in-app scoring endpoints
    have their own goal/clock notifications and don't use this. (SB-77)

    No-op unless `is_new_final_score(before, after)` — so metadata-only edits and
    idempotent re-submissions of an already-recorded score never re-notify.
    """
    match_id = (after or {}).get("id")
    if match_id is None:
        return
    if is_new_final_score(before, after):
        event_key = fulltime_event_key(match_id, after.get("home_score"), after.get("away_score"))
        background_tasks.add_task(notify_event_task, "fulltime", match_id, None, event_key)


# How long a sent final-score alert is remembered, so a repeat call never
# alerts twice. Longer than the alert window itself.
FINAL_ALERT_CLAIM_TTL_SECONDS = 5 * 24 * 3600


def require_alert_sender(current_user: dict[str, Any] = Depends(get_current_user_required)) -> dict[str, Any]:
    """Admins, or a service account with manage_matches (the match-scraper worker)."""
    if current_user.get("role") == "admin":
        return current_user
    if current_user.get("role") == "service_account" and "manage_matches" in (current_user.get("permissions") or []):
        return current_user
    raise HTTPException(status_code=403, detail="Not allowed to send match alerts")


@app.post("/api/matches/{match_id}/final-score-alert")
async def final_score_alert(
    match_id: int,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_alert_sender),
):
    """Send the full-time alert for a score written outside this API (SB-1619).

    The match-scraper worker writes scores straight to the database, so it calls
    this after a write that set a new final score. The match is re-read here:
    only a completed match with both scores, dated in the last few days, alerts
    (a backfill must not). The alert goes to followers' devices and the chat
    channels, keyed by the score, and is claimed once so a repeat call never
    alerts twice. Always 200 for a known match: `queued` says what happened.
    """
    from api.club_notifications import claim_once

    match = await asyncio.to_thread(match_dao.get_match_by_id, match_id, True)
    blocker = final_alert_blocker(match, datetime.now(UTC).date())
    if blocker == "not_found":
        raise HTTPException(status_code=404, detail="Match not found")
    if blocker:
        logger.info("final_score_alert_skipped", match_id=match_id, reason=blocker)
        return {"match_id": match_id, "queued": False, "reason": blocker}
    event_key = fulltime_event_key(match_id, match.get("home_score"), match.get("away_score"))
    if not claim_once(f"alert:sent:{event_key}", FINAL_ALERT_CLAIM_TTL_SECONDS):
        logger.info("final_score_alert_skipped", match_id=match_id, reason="already_sent")
        return {"match_id": match_id, "queued": False, "reason": "already_sent"}
    background_tasks.add_task(notify_event_task, "fulltime", match_id, None, event_key)
    logger.info(
        "final_score_alert_queued",
        match_id=match_id,
        sender=current_user.get("service_name") or current_user.get("username"),
    )
    return {"match_id": match_id, "queued": True, "reason": None}


@app.post("/api/matches")
def add_match(
    request: Request,
    match: EnhancedMatch,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Add a new match (requires admin, team manager, or service account with manage_matches permission)."""
    try:
        # Use username for regular users, service_name for service accounts
        user_identifier = current_user.get("username") or current_user.get("service_name", "unknown")
        logger.info(f"POST /api/matches - User: {user_identifier}, Role: {current_user.get('role', 'unknown')}")
        logger.info(f"POST /api/matches - Match data: {match.model_dump()}")

        # Validate division_id for competitions whose standings need one
        match_type = match_type_dao.get_match_type_by_id(match.match_type_id)
        require_division_for_competition(match_type, match.division_id)

        success = match_dao.add_match(
            home_team_id=match.home_team_id,
            away_team_id=match.away_team_id,
            match_date=match.match_date,
            home_score=match.home_score,
            away_score=match.away_score,
            season_id=match.season_id,
            age_group_id=match.age_group_id,
            match_type_id=match.match_type_id,
            division_id=match.division_id,
            status=match.status,
            created_by=current_user.get("user_id"),  # Track who created the match
            source=match.source,  # Track source (manual, match-scraper, etc.)
            external_match_id=match.external_match_id,  # Store external match identifier if provided
            scheduled_kickoff=match.scheduled_kickoff.isoformat() if match.scheduled_kickoff else None,
            home_age_group_id=match.home_age_group_id,
            away_age_group_id=match.away_age_group_id,
        )
        if success:
            return {"message": "Match added successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to add match")
    except DuplicateRecordError as e:
        logger.warning(f"Duplicate match: {e.message}", details=e.details)
        raise HTTPException(status_code=409, detail=e.message) from e
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/matches/{match_id}")
def update_match(
    match_id: int,
    match: EnhancedMatch,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Update an existing match (requires admin, team manager, or service account with manage_matches)."""
    try:
        # Get current match to check permissions (also the before-snapshot for
        # the score-change notification below).
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Check if user can edit this match
        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to edit this match")

        # Validate division_id for competitions whose standings need one
        match_type = match_type_dao.get_match_type_by_id(match.match_type_id)
        require_division_for_competition(match_type, match.division_id)

        updated_match = match_dao.update_match(
            match_id=match_id,
            home_team_id=match.home_team_id,
            away_team_id=match.away_team_id,
            match_date=match.match_date,
            home_score=match.home_score,
            away_score=match.away_score,
            season_id=match.season_id,
            age_group_id=match.age_group_id,
            match_type_id=match.match_type_id,
            division_id=match.division_id,
            status=match.status,
            updated_by=current_user.get("user_id"),  # Track who updated the match
            external_match_id=match.external_match_id,  # Update external_match_id if provided
            scheduled_kickoff=match.scheduled_kickoff.isoformat() if match.scheduled_kickoff else None,
            # Only when sent: a client that predates SB-1444 must not clear a
            # playing-up side by leaving the field out of its full replace.
            **{
                field: getattr(match, field)
                for field in ("home_age_group_id", "away_age_group_id")
                if field in match.model_fields_set
            },
        )
        if updated_match:
            # Notify followers if this write set/changed the final score (SB-77).
            after = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
            _maybe_notify_final_score(background_tasks, current_match, after)
            return {"message": "Match updated successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to update match")
    except Exception as e:
        logger.error(f"Error updating match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.patch("/api/matches/{match_id}")
def patch_match(
    match_id: int,
    match_patch: MatchPatch,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Partially update a match (requires manage_matches permission).

    This endpoint allows updating specific fields without requiring all fields.
    Commonly used for score updates from match-scraper.
    """
    try:
        # Get current match to check permissions and get existing values (also
        # the before-snapshot for the score-change notification below).
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Check if user can edit this match
        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to edit this match")

        # Validate scores if provided
        if match_patch.home_score is not None and match_patch.home_score < 0:
            raise HTTPException(status_code=400, detail="home_score must be non-negative")
        if match_patch.away_score is not None and match_patch.away_score < 0:
            raise HTTPException(status_code=400, detail="away_score must be non-negative")

        for field in ("home_penalty_score", "away_penalty_score"):
            value = getattr(match_patch, field)
            if value is not None and value < 0:
                raise HTTPException(status_code=400, detail=f"{field} must be non-negative")

        # Same bounds the clients enforce on the half-length picker (SB-678).
        if match_patch.half_duration is not None and not (20 <= match_patch.half_duration <= 60):
            raise HTTPException(status_code=400, detail="half_duration must be between 20 and 60")

        # Validate match_status if provided (must match database CHECK constraint)
        valid_statuses = ["scheduled", "live", "completed", "postponed", "cancelled", "forfeit"]
        status_to_check = match_patch.match_status or match_patch.status
        if status_to_check is not None and status_to_check not in valid_statuses:
            raise HTTPException(status_code=400, detail=f"status must be one of: {', '.join(valid_statuses)}")

        # PATCH semantics: a field the caller never mentioned keeps whatever is
        # already stored; a field sent explicitly as null clears it. Pydantic
        # collapses both to None, so the difference has to come from
        # model_fields_set — without it a score could be set but never unset,
        # and a score typed onto the wrong match had to be cleared with SQL
        # against prod (SB-913).
        provided = match_patch.model_fields_set

        def patched(field: str, current):
            return getattr(match_patch, field) if field in provided else current

        # Same question for the shootout, but the DAO distinguishes the two
        # cases itself: UNSET leaves the stored value alone.
        def patched_or_unset(field: str):
            return getattr(match_patch, field) if field in provided else UNSET

        # Build update data, using existing values for fields not provided
        update_data = {
            "match_id": match_id,
            "home_team_id": match_patch.home_team_id
            if match_patch.home_team_id is not None
            else current_match["home_team_id"],
            "away_team_id": match_patch.away_team_id
            if match_patch.away_team_id is not None
            else current_match["away_team_id"],
            "match_date": match_patch.match_date if match_patch.match_date is not None else current_match["match_date"],
            "home_score": patched("home_score", current_match["home_score"]),
            "away_score": patched("away_score", current_match["away_score"]),
            "season_id": match_patch.season_id if match_patch.season_id is not None else current_match["season_id"],
            "age_group_id": match_patch.age_group_id
            if match_patch.age_group_id is not None
            else current_match["age_group_id"],
            "match_type_id": match_patch.match_type_id
            if match_patch.match_type_id is not None
            else current_match["match_type_id"],
            "division_id": match_patch.division_id
            if match_patch.division_id is not None
            else current_match.get("division_id"),
            "status": match_patch.match_status
            if match_patch.match_status is not None
            else (
                match_patch.status if match_patch.status is not None else current_match.get("match_status", "scheduled")
            ),
            "external_match_id": match_patch.external_match_id
            if match_patch.external_match_id is not None
            else current_match.get("external_match_id"),
            "scheduled_kickoff": match_patch.scheduled_kickoff.isoformat()
            if match_patch.scheduled_kickoff is not None
            else current_match.get("scheduled_kickoff"),
            "half_duration": match_patch.half_duration,
            # Shootout result. Declared on MatchPatch since penalties were
            # introduced, but never forwarded — so a manager scoring a level
            # knockout tie on this path lost the shootout silently (SB-906).
            "home_penalty_score": patched_or_unset("home_penalty_score"),
            "away_penalty_score": patched_or_unset("away_penalty_score"),
            "home_age_group_id": patched_or_unset("home_age_group_id"),
            "away_age_group_id": patched_or_unset("away_age_group_id"),
            "updated_by": current_user.get("user_id"),
        }

        # A shootout only exists because regulation ended level. Rejecting the
        # mismatch here keeps "2-1 (5-4 pens)" out of the database entirely.
        has_penalties = any(
            update_data[field] is not UNSET and update_data[field] is not None
            for field in ("home_penalty_score", "away_penalty_score")
        )
        if has_penalties and update_data["home_score"] != update_data["away_score"]:
            raise HTTPException(
                status_code=400,
                detail="penalty scores are only valid when the regulation score is level",
            )

        # Validate division_id for League matches (after building final update data)
        final_match_type_id = update_data["match_type_id"]
        final_division_id = update_data["division_id"]
        match_type = match_type_dao.get_match_type_by_id(final_match_type_id)
        require_division_for_competition(match_type, final_division_id)

        logger.info(f"PATCH /api/matches/{match_id} - Calling update_match with: {update_data}")
        updated_match = match_dao.update_match(**update_data)
        logger.info(f"PATCH /api/matches/{match_id} - Update success: {bool(updated_match)}")

        if updated_match:
            # Notify followers if this write set/changed the final score (SB-77).
            # This is the path match-scraper uses to post league results.
            after = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
            _maybe_notify_final_score(background_tasks, current_match, after)
            # Return the updated match data directly from update_match
            # This avoids read-after-write consistency issues
            logger.info(f"PATCH /api/matches/{match_id} - Returning updated match: {updated_match}")
            return updated_match
        else:
            logger.error(f"PATCH /api/matches/{match_id} - update_match returned None!")
            raise HTTPException(status_code=500, detail="Failed to update match")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error patching match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/matches/{match_id}")
def delete_match(match_id: int, current_user: dict[str, Any] = Depends(require_team_manager_or_admin)):
    """Delete a match (admin or team manager only)."""
    try:
        # Get current match to check permissions
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Check if user can edit this match
        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to delete this match")

        # Best-effort cleanup of the R2 match photo. We don't want a failed R2
        # delete to block the match deletion — orphans are recoverable, lost
        # match deletions are not. Logged so they're auditable.
        photo_key = current_match.get("photo_key")
        if photo_key and r2_client.is_configured():
            try:
                r2_client.delete_photo(photo_key)
            except Exception:
                logger.warning(
                    "Failed to delete R2 photo on match delete (continuing)",
                    extra={"match_id": match_id, "photo_key": photo_key},
                    exc_info=True,
                )

        success = match_dao.delete_match(match_id)
        if success:
            return {"message": "Match deleted successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to delete match")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Match photo upload/delete (SB-31). Photos are stored in Cloudflare R2 and
# used as the background of the Instagram share-image card (SB-32).
# ---------------------------------------------------------------------------

_MATCH_PHOTO_ALLOWED_TYPES = {"image/jpeg", "image/jpg", "image/png"}
_MATCH_PHOTO_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
_MATCH_PHOTO_RESIZE_MAX = (1920, 1920)  # bounded storage growth on R2
_MATCH_PHOTO_JPEG_QUALITY = 85


def _resize_photo_to_jpeg(content: bytes) -> bytes:
    """Resize to fit within 1920x1920, encode as JPEG q85. Bounds storage cost."""
    from io import BytesIO

    from PIL import Image as PILImage

    img = PILImage.open(BytesIO(content))
    # Drop alpha channel — JPEG can't represent it and Pillow errors otherwise.
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGB")
    img.thumbnail(_MATCH_PHOTO_RESIZE_MAX, PILImage.LANCZOS)
    buf = BytesIO()
    img.save(buf, "JPEG", quality=_MATCH_PHOTO_JPEG_QUALITY, optimize=True)
    return buf.getvalue()


@app.post("/api/matches/{match_id}/photo")
async def upload_match_photo(
    match_id: int,
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Upload a match photo to R2; returns a signed URL.

    Permission: admin OR team-manager whose team is in the match.
    Accepted formats: PNG, JPG/JPEG. Max upload: 5MB. Server-side resized to
    max 1920x1920 JPEG q85 before upload.
    """
    if not r2_client.is_configured():
        logger.error("match_photo_upload_unavailable: R2 not configured")
        raise HTTPException(status_code=503, detail="Photo upload is temporarily unavailable.")

    if file.content_type not in _MATCH_PHOTO_ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed: PNG, JPG. Got: {file.content_type}",
        )

    current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not current_match:
        raise HTTPException(status_code=404, detail="Match not found")

    if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
        raise HTTPException(status_code=403, detail="You don't have permission to manage this match's photo")

    content = await file.read()
    if len(content) > _MATCH_PHOTO_MAX_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Max 5MB. Got: {len(content) / 1024 / 1024:.2f}MB",
        )

    try:
        resized = _resize_photo_to_jpeg(content)
    except Exception as e:
        logger.error(f"Failed to resize match photo: {e!s}", exc_info=True)
        raise HTTPException(status_code=400, detail="Could not process image file") from e

    import uuid

    key = f"matches/{match_id}/{uuid.uuid4().hex}.jpg"

    # If there was a previous photo, drop it to avoid orphans. Best-effort.
    old_key = current_match.get("photo_key")
    if old_key:
        try:
            r2_client.delete_photo(old_key)
        except Exception:
            logger.warning(
                "Failed to delete previous match photo (continuing)",
                extra={"match_id": match_id, "old_key": old_key},
                exc_info=True,
            )

    try:
        signed_url = r2_client.upload_photo(key, resized, content_type="image/jpeg")
    except Exception as e:
        logger.error(f"R2 upload failed for match {match_id}: {e!s}", exc_info=True)
        raise HTTPException(status_code=502, detail="Failed to upload photo to storage") from e

    # Persist photo_key (canonical) and photo_url (cache of latest signed URL).
    # photo_url is the convenient form for the immediate IG-card generation;
    # callers needing a fresh URL later should re-mint from photo_key.
    response = (
        match_dao.client.table("matches")
        .update({"photo_url": signed_url, "photo_key": key})
        .eq("id", match_id)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to persist photo metadata")

    return {
        "photo_url": signed_url,
        "photo_key": key,
        "expires_in": r2_client.DEFAULT_SIGNED_URL_TTL_SECONDS,
        "bytes": len(resized),
    }


@app.delete("/api/matches/{match_id}/photo")
def delete_match_photo(
    match_id: int,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Delete a match's photo from R2 and clear photo_url/photo_key on the match."""
    current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not current_match:
        raise HTTPException(status_code=404, detail="Match not found")

    if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
        raise HTTPException(status_code=403, detail="You don't have permission to manage this match's photo")

    photo_key = current_match.get("photo_key")
    if not photo_key:
        return {"message": "No photo to delete"}

    if r2_client.is_configured():
        try:
            r2_client.delete_photo(photo_key)
        except Exception:
            logger.warning(
                "Failed to delete R2 photo (continuing with DB cleanup)",
                extra={"match_id": match_id, "photo_key": photo_key},
                exc_info=True,
            )

    response = (
        match_dao.client.table("matches").update({"photo_url": None, "photo_key": None}).eq("id", match_id).execute()
    )
    if not response.data:
        raise HTTPException(status_code=500, detail="Failed to clear photo metadata")

    return {"message": "Photo deleted"}


@app.get("/api/matches/team/{team_id}")
def get_matches_by_team(
    team_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    season_id: int | None = Query(None, description="Filter by season ID"),
    age_group_id: int | None = Query(None, description="Filter by age group ID"),
):
    """Get matches for a specific team."""
    try:
        matches = match_dao.get_matches_by_team(
            team_id,
            season_id=season_id,
            age_group_id=age_group_id,
            include_test=viewer_sees_test_content(current_user),
        )
        if not matches:
            return []

        # Enrich matches with card event data
        match_ids = [m["id"] for m in matches if m.get("id")]
        if match_ids:
            card_events = match_event_dao.get_card_events_for_matches(match_ids)
            for m in matches:
                cards = card_events.get(m["id"], [])
                m["red_cards"] = [
                    {"team_id": c["team_id"], "player_name": c["player_name"]}
                    for c in cards
                    if c["event_type"] == "red_card"
                ]
                m["yellow_cards"] = [
                    {"team_id": c["team_id"], "player_name": c["player_name"]}
                    for c in cards
                    if c["event_type"] == "yellow_card"
                ]

        return matches
    except Exception as e:
        logger.error(f"Error retrieving matches for team '{team_id}': {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Live Match Endpoints ===


def calculate_match_minute(match: dict) -> tuple[int | None, int | None]:
    """Calculate the current match minute based on timestamps.

    Args:
        match: Match dict with kickoff_time, halftime_start, second_half_start, half_duration

    Returns:
        Tuple of (match_minute, extra_time) where:
        - match_minute: The base minute (1-45 for first half, 46-90 for second half)
        - extra_time: Stoppage time minutes if applicable (e.g., 5 for "45+5")
    """
    from datetime import datetime

    kickoff_time = match.get("kickoff_time")
    halftime_start = match.get("halftime_start")
    second_half_start = match.get("second_half_start")
    half_duration = match.get("half_duration") or 45

    if not kickoff_time:
        return None, None

    now = datetime.now(UTC)

    # Parse kickoff time
    if isinstance(kickoff_time, str):
        kickoff_time = datetime.fromisoformat(kickoff_time.replace("Z", "+00:00"))

    # In second half
    if second_half_start:
        if isinstance(second_half_start, str):
            second_half_start = datetime.fromisoformat(second_half_start.replace("Z", "+00:00"))
        elapsed_seconds = (now - second_half_start).total_seconds()
        elapsed_minutes = int(elapsed_seconds / 60) + 1  # Round up to current minute
        total_minute = half_duration + elapsed_minutes

        # Check for stoppage time (beyond 90 for 45-min halves)
        full_time = half_duration * 2
        if total_minute > full_time:
            return full_time, total_minute - full_time
        return total_minute, None

    # At halftime - return end of first half
    if halftime_start:
        return half_duration, None

    # In first half
    elapsed_seconds = (now - kickoff_time).total_seconds()
    elapsed_minutes = int(elapsed_seconds / 60) + 1  # Round up to current minute

    # Check for stoppage time (beyond 45 for 45-min halves)
    if elapsed_minutes > half_duration:
        return half_duration, elapsed_minutes - half_duration
    return elapsed_minutes, None


def _blocked_by(current_user: dict[str, Any]) -> list[str]:
    """Users whose chat the viewer has blocked (SB-1309)."""
    user_id = current_user.get("user_id") or current_user.get("id")
    return moderation_dao.blocked_user_ids(str(user_id)) if user_id else []


@app.get("/api/matches/{match_id}/live")
def get_live_match_state(
    match_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get full live match state including clock timestamps and recent events.

    Returns match data with clock fields for the live match view.
    """
    try:
        match_state = match_dao.get_live_match_state(match_id, include_test=viewer_sees_test_content(current_user))
        if not match_state:
            raise HTTPException(status_code=404, detail="Match not found")

        # Get recent events, without chat from users the viewer blocked (SB-1309)
        events = match_event_dao.get_events(match_id, limit=50, exclude_messages_by=_blocked_by(current_user))
        match_state["recent_events"] = events

        # Every sub/position change, oldest first and chat-free (SB-1369), so
        # clients can rebuild the on-pitch XI however chatty the match gets.
        # Omitted if the read failed: clients treat the field as authoritative
        # when present and fall back to recent_events when it is absent.
        pitch_events = match_event_dao.get_pitch_events(match_id)
        if pitch_events is not None:
            match_state["pitch_events"] = pitch_events

        # Every penalty shootout kick, oldest first (SB-2127).
        match_state["shootout_kicks"] = (
            (match_event_dao.get_shootout_kicks(match_id) or []) if match_state.get("shootout_start") else []
        )

        # The "Post Instagram Stories" switch (SB-2021): available only to a
        # listed scorer, so nobody else sees it.
        match_state["instagram_stories"] = instagram_posts.stories_state(
            match_id, current_user.get("user_id") or current_user.get("id")
        )
        # The final-score post's preview sheet (SB-2038): offered to the same
        # scorers, and whether it already went out.
        match_state["instagram_final"] = instagram_posts.final_state(
            match_id, current_user.get("user_id") or current_user.get("id")
        )

        return match_state
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting live match state: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


class InstagramStoriesToggle(BaseModel):
    enabled: bool


@app.put("/api/matches/{match_id}/live/instagram-stories")
def set_instagram_stories(
    match_id: int,
    toggle: InstagramStoriesToggle,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Turn live Instagram Stories on or off for one match (SB-2021).

    Off by default. Only a scorer listed in INSTAGRAM_POSTER_USER_IDS who can
    edit this match may flip it.
    """
    current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not current_match:
        raise HTTPException(status_code=404, detail="Match not found")
    if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
        raise HTTPException(status_code=403, detail="You don't have permission to manage this match")
    user_id = current_user.get("user_id") or current_user.get("id")
    if not instagram_posts.should_post(user_id):
        raise HTTPException(status_code=403, detail="Instagram Stories are not available for this account")
    try:
        instagram_posts.set_stories(match_id, toggle.enabled)
    except Exception as e:
        logger.warning("instagram.stories_toggle_failed", match_id=match_id, error=str(e))
        raise HTTPException(status_code=503, detail="Could not change Instagram Stories right now") from None
    logger.info("instagram.stories_toggled", match_id=match_id, enabled=toggle.enabled)
    return instagram_posts.stories_state(match_id, user_id)


def _instagram_final_match(match_id: int, current_user: dict[str, Any]) -> dict[str, Any]:
    """The match, if this person may post its final score to Instagram."""
    current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not current_match:
        raise HTTPException(status_code=404, detail="Match not found")
    if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
        raise HTTPException(status_code=403, detail="You don't have permission to manage this match")
    if not instagram_posts.should_post(current_user.get("user_id") or current_user.get("id")):
        raise HTTPException(status_code=403, detail="Instagram posting is not available for this account")
    return current_match


class InstagramFinalPost(BaseModel):
    # A list, or one comma/space-separated string; with or without the #.
    hashtags: list[str] | str = []


@app.get("/api/matches/{match_id}/live/instagram-final")
def get_instagram_final(
    match_id: int,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """The final-score post's preview (SB-2038): caption, suggested hashtags, card templates.

    Every IG post is previewed before it goes; the scorer edits the hashtags
    and publishes with POST. Mentions appear only while they are switched on.
    """
    current_match = _instagram_final_match(match_id, current_user)
    return instagram_posts.final_draft(current_match)


@app.post("/api/matches/{match_id}/live/instagram-final")
async def post_instagram_final(
    match_id: int,
    body: InstagramFinalPost,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """Publish the final-score card with the hashtags the scorer approved (SB-2038).

    The card is drawn as the scorer. 409 when it already posted, 422 for a bad
    hashtag, 429 at Instagram's daily limit, 502/503 when it could not post.
    """
    _instagram_final_match(match_id, current_user)
    try:
        hashtags = normalize_hashtags(body.hashtags, limit=instagram_tags.API_MAX_HASHTAGS) or []
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    try:
        media_id = await instagram_posts.publish_final(match_id, credentials.credentials, hashtags)
    except instagram_posts.FinalPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    return {"posted": True, "media_id": media_id}


# The clock passes the scorer's token on to the card-renderer (SB-2017). Never
# required here: require_match_management_permission already authenticated.
_optional_bearer = HTTPBearer(auto_error=False)


@app.post("/api/matches/{match_id}/live/clock")
def update_match_clock(
    match_id: int,
    clock: LiveMatchClock,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Update match clock (start match, halftime, second half, end match).

    Only accessible by admins, club managers, and team managers who can edit this match.
    """
    try:
        # Get current match to check permissions.
        #
        # include_test is required here (SB-647). get_match_by_id defaults it
        # to False and filters is_test rows out, so without it every write
        # against the TSC test world 404s on this line, before any permission
        # check runs — which blocked the Android dry run entirely. Pass the
        # viewer's own visibility rather than a blanket True: a real user
        # still gets 404, admins and flagged test users get through.
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Check if user can edit this match
        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        # Validate action
        valid_actions = [
            "start_first_half",
            "start_halftime",
            "cancel_halftime",
            "start_second_half",
            "cancel_second_half",
            "start_shootout",
            "cancel_shootout",
            "end_match",
        ]
        if clock.action not in valid_actions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid action. Must be one of: {', '.join(valid_actions)}",
            )

        # Clock actions are idempotent: a retry of an already-applied action
        # (offline client replaying its sync queue) is a no-op, not an error.
        #
        # The state reads on the write paths below pass include_test=True on
        # purpose (SB-591): the caller has already been authorised to mutate
        # this match, so re-applying the visibility filter here would return
        # None mid-scoring and break an Android dry run against the TSC test
        # world. Visibility is enforced on the read endpoints, not here.
        action_timestamp_field = {
            "start_first_half": "kickoff_time",
            "start_halftime": "halftime_start",
            "start_second_half": "second_half_start",
            "start_shootout": "shootout_start",
            "end_match": "match_end_time",
        }
        already_applied_field = action_timestamp_field.get(clock.action)
        if already_applied_field and current_match.get(already_applied_field):
            return _live_state_with_kicks(match_id)
        # The undos (SB-1449): nothing to undo is a replay, so a no-op too.
        undone_field = {
            "cancel_halftime": "halftime_start",
            "cancel_second_half": "second_half_start",
            "cancel_shootout": "shootout_start",
        }.get(clock.action)
        if undone_field and not current_match.get(undone_field):
            return _live_state_with_kicks(match_id)
        if undone_field and current_match.get("match_end_time"):
            raise HTTPException(status_code=409, detail="Match has ended. Reopen it before correcting the clock.")

        # Penalty shootout (SB-2127). Going to pens needs a level score in a
        # competition that settles draws that way; backing out of it is only
        # for a mistaken tap, before any kick; and a shootout ends only once
        # it has a winner.
        shootout_kicks: list[dict] = []
        if clock.action == "start_shootout":
            live = match_dao.get_live_match_state(match_id, include_test=True)
            if not live:
                raise HTTPException(status_code=500, detail="Could not read the match")
            refusal = start_shootout_refusal(live)
            if refusal:
                raise HTTPException(status_code=409, detail=refusal)
        if clock.action in ("cancel_shootout", "end_match") and current_match.get("shootout_start"):
            kicks = match_event_dao.get_shootout_kicks(match_id)
            if kicks is None:
                raise HTTPException(status_code=500, detail="Could not read the shootout kicks")
            shootout_kicks = kicks
        if clock.action == "cancel_shootout" and shootout_kicks:
            raise HTTPException(
                status_code=409,
                detail="Kicks have been recorded. Undo them before leaving the shootout.",
            )
        if clock.action == "end_match" and current_match.get("shootout_start"):
            home_pens, away_pens = shootout_tally(
                shootout_kicks, current_match["home_team_id"], current_match["away_team_id"]
            )
            winner = shootout_winner(
                shootout_kicks,
                current_match["home_team_id"],
                current_match["away_team_id"],
                current_match.get("shootout_best_of"),
            )
            if winner is None:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"The shootout is not decided yet ({home_pens}-{away_pens}). "
                        "Record more kicks before ending the match."
                    ),
                )
            # Re-derive the result from the kicks, so the final pair is what
            # the timeline says even if a running-score write was lost.
            user_id_for_pens = current_user.get("user_id") or current_user.get("id")
            if not match_dao.update_penalty_scores(match_id, home_pens, away_pens, updated_by=user_id_for_pens):
                raise HTTPException(status_code=500, detail="Failed to record the shootout result")

        # Offline clients may report when the action actually happened;
        # accept it only within a sane window (not future, not ancient).
        occurred_at_iso = None
        if clock.occurred_at is not None:
            occurred_at = clock.occurred_at
            if occurred_at.tzinfo is None:
                occurred_at = occurred_at.replace(tzinfo=UTC)
            now = datetime.now(UTC)
            if occurred_at > now + timedelta(minutes=2) or occurred_at < now - timedelta(hours=3):
                raise HTTPException(
                    status_code=400,
                    detail="occurred_at must be within the last 3 hours and not in the future",
                )
            occurred_at_iso = occurred_at.isoformat()

        # Update the clock
        user_id = current_user.get("user_id") or current_user.get("id")
        result = match_dao.update_match_clock(
            match_id,
            clock.action,
            updated_by=user_id,
            half_duration=clock.half_duration,
            occurred_at=occurred_at_iso,
            best_of=clock.best_of if clock.action == "start_shootout" else None,
        )
        if not result:
            raise HTTPException(status_code=500, detail="Failed to update match clock")

        # Create status change event
        action_messages = {
            "start_first_half": "Match kicked off",
            "start_halftime": "Half-time",
            "cancel_halftime": "Returned to first half",
            "start_second_half": "Second half started",
            "cancel_second_half": "Returned to half-time",
            "start_shootout": "Penalty shootout",
            "cancel_shootout": "Shootout cancelled",
            "end_match": "Full-time",
        }
        match_event_dao.create_event(
            match_id=match_id,
            event_type="status_change",
            message=action_messages.get(clock.action, clock.action),
            created_by=user_id,
            created_by_username=current_user.get("username"),
        )

        # Events logged on the clock just undone carry its minutes — #10106's
        # goal at ~41' read 71' (SB-1449). Re-time them on the corrected clock.
        if undone_field:
            try:
                halftime_after = None if clock.action == "cancel_halftime" else current_match.get("halftime_start")
                changes = retime_events(
                    match_event_dao.get_events(match_id, limit=1000),
                    since=current_match[undone_field],
                    kickoff_time=current_match["kickoff_time"],
                    halftime_start=halftime_after,
                    second_half_start=None,
                    half_duration=current_match.get("half_duration") or 45,
                )
                for event_id, minute, extra in changes:
                    match_event_dao.update_event(event_id, match_minute=minute, extra_time=extra)
                logger.info("clock_correction_retimed", match_id=match_id, action=clock.action, events=len(changes))
                if changes:
                    result = match_dao.get_live_match_state(match_id, include_test=True) or result
            except Exception:
                # The clock itself is corrected; stale minutes can be edited by
                # hand, a failed undo at the pitch cannot.
                logger.exception("Failed to re-time events after clock correction", match_id=match_id)

        # Kickoff is what makes a starter a starter (SB-671). The lineup is only
        # a plan until this point — recording appearances when it was saved meant
        # a squad's GP rose days before the match, and a lineup entered for a
        # game that was never played counted forever.
        #
        # The idempotency guard above means this cannot double-write: a replayed
        # start_first_half returns before reaching here.
        if clock.action == "start_first_half":
            try:
                lineups = lineup_dao.get_lineups_for_match(match_id)
                started_count = 0
                for side in ("home", "away"):
                    lineup_row = lineups.get(side) or {}
                    for position in lineup_row.get("positions") or []:
                        player_id = position.get("player_id")
                        if player_id:
                            player_stats_dao.set_started(player_id, match_id, started=True)
                            started_count += 1
                logger.info("kickoff_appearances_recorded", match_id=match_id, players=started_count)
            except Exception:
                # A stats failure must not stop a match from starting — the
                # scorer is pitch-side and cannot debug this.
                logger.exception("Failed to record kickoff appearances", match_id=match_id)

        # Full time is when minutes become knowable (SB-1227): derive them from
        # the kickoff starters and the substitution/red-card timeline. Same
        # idempotency guarantee as kickoff — a replayed end_match returns early.
        if clock.action == "end_match":
            try:
                minutes = compute_minutes_played(
                    player_stats_dao.get_starter_ids(match_id),
                    match_event_dao.get_events(match_id, limit=1000),
                    current_match.get("half_duration") or 45,
                )
                player_stats_dao.record_minutes(match_id, minutes)
            except Exception:
                logger.exception("Failed to record minutes played", match_id=match_id)

        # When a match ends, invalidate stats cache so leaderboard picks up new goals
        if clock.action == "end_match":
            from dao.base_dao import clear_cache

            clear_cache("mt:dao:stats:*")

        # Fire notification for kickoff / halftime / fulltime (skip second_half)
        clock_to_event_type = {
            "start_first_half": "kickoff",
            "start_halftime": "halftime",
            "end_match": "fulltime",
        }
        notify_event = clock_to_event_type.get(clock.action)
        if notify_event:
            event_key = (
                fulltime_event_key(match_id, current_match.get("home_score"), current_match.get("away_score"))
                if notify_event == "fulltime"
                else clock_event_key(match_id, notify_event)
            )
            background_tasks.add_task(notify_event_task, notify_event, match_id, None, event_key)

        # The final-score Instagram post (SB-2017) is no longer published here:
        # every IG post is previewed first (SB-2038). The scorer's screen opens
        # the preview sheet on end_match, and POST .../live/instagram-final
        # publishes what they approved.

        # Kickoff and half-time go out as Instagram Stories (SB-2018).
        story_moment = {"start_first_half": "kickoff", "start_halftime": "halftime"}.get(clock.action)
        if story_moment and instagram_posts.should_post(user_id) and credentials:
            background_tasks.add_task(instagram_posts.post_story_task, match_id, credentials.credentials, story_moment)

        result["shootout_kicks"] = shootout_kicks if clock.action == "end_match" else []
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating match clock: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


def _live_state_with_kicks(match_id: int) -> dict | None:
    """Live state plus every shootout kick, oldest first (SB-2127).

    For write paths only: the read-back skips the test partition filter, the
    caller having been authorised already.
    """
    state = match_dao.get_live_match_state(match_id, include_test=True)
    if state is not None:
        kicks = match_event_dao.get_shootout_kicks(match_id) if state.get("shootout_start") else []
        state["shootout_kicks"] = kicks or []
    return state


@app.post("/api/matches/{match_id}/live/reopen")
def reopen_match(
    match_id: int,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Reopen a match that was ended by mistake.

    Clears match_end_time and reverts match_status to 'live'. Score and existing
    events are preserved — caller can resume scoring and click End Match again
    when the match is actually finished.

    Only accessible by admins, club managers, and team managers who can edit this match.
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        if current_match.get("match_status") != "completed":
            raise HTTPException(
                status_code=400,
                detail="Match is not completed — only completed matches can be reopened",
            )

        user_id = current_user.get("user_id") or current_user.get("id")
        result = match_dao.reopen_match(match_id, updated_by=user_id)
        if not result:
            raise HTTPException(status_code=500, detail="Failed to reopen match")

        match_event_dao.create_event(
            match_id=match_id,
            event_type="status_change",
            message="Match reopened",
            created_by=user_id,
            created_by_username=current_user.get("username"),
        )

        # Stats cache was invalidated by end_match; clear again so leaderboard
        # reflects the now-live state.
        from dao.base_dao import clear_cache

        clear_cache("mt:dao:stats:*")

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error reopening match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


def _goal_still_stands(event_id: int) -> bool:
    """A goal not undone (soft-deleted) since it was tapped."""
    event = match_event_dao.get_event_by_id(event_id)
    return bool(event) and not event.get("is_deleted")


@app.post("/api/matches/{match_id}/live/goal")
def post_goal(
    match_id: int,
    goal: GoalEvent,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Post a goal event and update the match score.

    Only accessible by admins, club managers, and team managers who can edit this match.

    Accepts either player_id (preferred, from roster) or player_name (legacy).
    When player_id is provided, the goal is tracked in player_match_stats.
    """
    try:
        # Get current match to check permissions and current scores
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Check if user can edit this match
        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        # Validate team_id is one of the match teams
        if goal.team_id not in [
            current_match["home_team_id"],
            current_match["away_team_id"],
        ]:
            raise HTTPException(status_code=400, detail="Team must be one of the match participants")

        # Resolve player name - either from player_id or from the request
        player_name = goal.player_name
        player_id = goal.player_id

        if player_id:
            # Validate player exists and is on the scoring team
            player = roster_dao.get_player_by_id(player_id)
            if not player:
                raise HTTPException(status_code=400, detail="Player not found")
            if player["team_id"] != goal.team_id:
                raise HTTPException(status_code=400, detail="Player must be on the scoring team")
            # Use player display name from roster
            player_name = player.get("display_name", f"#{player['jersey_number']}")

        # Require at least one identifier
        if not player_name and not player_id:
            raise HTTPException(status_code=400, detail="Either player_id or player_name is required")

        # Resolve assist player (roster only, same team, not the scorer)
        assist_player_name = None
        if goal.assist_player_id is not None:
            if goal.assist_player_id == player_id:
                raise HTTPException(status_code=400, detail="Assist player cannot be the goal scorer")
            assist_player = roster_dao.get_player_by_id(goal.assist_player_id)
            if not assist_player:
                raise HTTPException(status_code=400, detail="Assist player not found")
            if assist_player["team_id"] != goal.team_id:
                raise HTTPException(status_code=400, detail="Assist player must be on the scoring team")
            assist_player_name = assist_player.get("display_name", f"#{assist_player['jersey_number']}")

        # Idempotency: a replayed sync request (same client_event_id) already
        # incremented the score — return current state with no side effects.
        if goal.client_event_id and match_event_dao.get_event_by_client_id(goal.client_event_id):
            return match_dao.get_live_match_state(match_id, include_test=True)

        # Match minute: offline clients send the minute they recorded at tap
        # time; live clients fall back to the clock-derived minute.
        if goal.match_minute is not None:
            match_minute, extra_time = goal.match_minute, goal.extra_time
        else:
            match_minute, extra_time = calculate_match_minute(current_match)

        if goal.team_id == current_match["home_team_id"]:
            team_name = current_match.get("home_team_name", "Home")
        else:
            team_name = current_match.get("away_team_name", "Away")

        goal_message = f"GOAL! {team_name} - {player_name}"
        if assist_player_name:
            goal_message += f" (assist: {assist_player_name})"
        if goal.message:
            goal_message += f" ({goal.message})"

        user_id = current_user.get("user_id") or current_user.get("id")

        # Event insert FIRST: the unique index on client_event_id is the
        # idempotency gate — score/stats side effects only run after a fresh insert.
        event = match_event_dao.create_event(
            match_id=match_id,
            event_type="goal",
            message=goal_message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=goal.team_id,
            player_name=player_name,
            player_id=player_id,
            match_minute=match_minute,
            extra_time=extra_time,
            assist_player_id=goal.assist_player_id,
            assist_player_name=assist_player_name,
            client_event_id=goal.client_event_id,
        )
        if not event:
            if goal.client_event_id and match_event_dao.get_event_by_client_id(goal.client_event_id):
                # Lost a race with a concurrent replay — already applied
                return match_dao.get_live_match_state(match_id, include_test=True)
            raise HTTPException(status_code=500, detail="Failed to create goal event")

        # Calculate new scores
        home_score = current_match.get("home_score") or 0
        away_score = current_match.get("away_score") or 0
        if goal.team_id == current_match["home_team_id"]:
            home_score += 1
        else:
            away_score += 1

        result = match_dao.update_match_score(match_id, home_score, away_score, updated_by=user_id)
        if not result:
            raise HTTPException(status_code=500, detail="Failed to update match score")

        # Update player stats if roster players are identified
        if player_id:
            player_stats_dao.increment_goals(player_id, match_id)
        if goal.assist_player_id is not None:
            player_stats_dao.increment_assists(goal.assist_player_id, match_id)

        background_tasks.add_task(
            notify_event_task,
            "goal",
            match_id,
            {
                "team_id": goal.team_id,
                "player_name": player_name,
                "match_minute": match_minute,
                "extra_time": extra_time,
            },
            recorded_event_key(match_id, event["id"]),
        )

        # Each goal goes out as an Instagram Story (SB-2018), after a pause in
        # which an undo cancels it.
        if instagram_posts.should_post(user_id) and credentials:
            goal_event_id = event["id"]
            background_tasks.add_task(
                instagram_posts.post_story_task,
                match_id,
                credentials.credentials,
                "goal",
                goal_event_id=goal_event_id,
                still_stands=lambda: _goal_still_stands(goal_event_id),
                delay=instagram_posts.GOAL_STORY_DELAY_SECONDS,
            )

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error posting goal: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


def _record_second_yellow_red(
    match_id: int,
    card: LiveCardEvent,
    player_name: str,
    match_minute: int | None,
    extra_time: int | None,
    current_user: dict[str, Any],
    background_tasks: BackgroundTasks,
) -> dict | None:
    """Record the red a second yellow brings (SB-2116); the red event, or None.

    Keyed by a client id derived from the yellow's, so a replayed yellow finds
    this red instead of recording another. Never raises: the yellow is already
    recorded, and the red can be added by hand.
    """
    client_id = sending_off.second_yellow_client_id(card.client_event_id)
    try:
        if client_id:
            existing = match_event_dao.get_event_by_client_id(client_id)
            if existing:
                return existing
        user_id = current_user.get("user_id") or current_user.get("id")
        red = match_event_dao.create_event(
            match_id=match_id,
            event_type="red_card",
            message=sending_off.second_yellow_message(player_name),
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=card.team_id,
            player_name=player_name,
            player_id=card.player_id,
            match_minute=match_minute,
            extra_time=extra_time,
            client_event_id=client_id,
        )
        if not red:
            return match_event_dao.get_event_by_client_id(client_id) if client_id else None
        if card.player_id is not None:
            player_stats_dao.get_or_create_match_stats(card.player_id, match_id)
            player_stats_dao.client.table("player_match_stats").update({"red_cards": 1, "played": True}).eq(
                "player_id", card.player_id
            ).eq("match_id", match_id).execute()
        logger.info("live_second_yellow_red", match_id=match_id, player_id=card.player_id, minute=match_minute)
        background_tasks.add_task(
            notify_event_task,
            "red_card",
            match_id,
            {
                "team_id": card.team_id,
                "player_name": player_name,
                "match_minute": match_minute,
                "extra_time": extra_time,
            },
            recorded_event_key(match_id, red["id"]),
        )
        return red
    except Exception:
        logger.exception("Failed to record second-yellow red", match_id=match_id)
        return None


@app.post("/api/matches/{match_id}/live/card")
def post_live_card(
    match_id: int,
    card: LiveCardEvent,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record a card event during a live match.

    Creates a card event in the match timeline and updates player_match_stats.
    The match minute is auto-calculated from the match clock.
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        if card.team_id not in [current_match["home_team_id"], current_match["away_team_id"]]:
            raise HTTPException(status_code=400, detail="Team must be one of the match participants")

        # Resolve player from roster when an ID is given; otherwise accept a
        # free-text name/number (SB-117: opposing team may have no roster).
        if card.player_id is not None:
            player = roster_dao.get_player_by_id(card.player_id)
            if not player:
                raise HTTPException(status_code=400, detail="Player not found")
            if player["team_id"] != card.team_id:
                raise HTTPException(status_code=400, detail="Player must be on the specified team")
            player_name = player.get("display_name", f"#{player['jersey_number']}")
        else:
            player_name = (card.player_name or "").strip()
            if not player_name:
                raise HTTPException(status_code=400, detail="Either player_id or player_name is required")
        card_label = "RED CARD" if card.card_type == "red_card" else "YELLOW CARD"

        card_message = f"{card_label}: {player_name}"
        if card.message:
            card_message += f" ({card.message})"

        # Idempotency: replayed sync request returns the stored event, no side effects
        if card.client_event_id:
            existing = match_event_dao.get_event_by_client_id(card.client_event_id)
            if existing:
                return existing

        # A sent-off player's match is over (SB-2116). A red for him is the
        # red already recorded (a second yellow brought it, and a client may
        # still post its own), never a second; another yellow is refused.
        card_key = sending_off.player_key(card.team_id, card.player_id, player_name)
        match_events = match_event_dao.get_events(match_id, limit=1000)
        if sending_off.is_sent_off(match_events, card_key):
            if card.card_type == "yellow_card":
                raise HTTPException(status_code=409, detail=f"{player_name} was already sent off.")
            red = sending_off.existing_red(match_events, card_key)
            if red:
                return red

        # Match minute: client override (offline sync) or clock-derived
        if card.match_minute is not None:
            match_minute, extra_time = card.match_minute, card.extra_time
        else:
            match_minute, extra_time = calculate_match_minute(current_match)

        user_id = current_user.get("user_id") or current_user.get("id")

        event = match_event_dao.create_event(
            match_id=match_id,
            event_type=card.card_type,
            message=card_message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=card.team_id,
            player_name=player_name,
            player_id=card.player_id,
            match_minute=match_minute,
            extra_time=extra_time,
            client_event_id=card.client_event_id,
        )

        if not event:
            if card.client_event_id:
                existing = match_event_dao.get_event_by_client_id(card.client_event_id)
                if existing:
                    return existing
            raise HTTPException(status_code=500, detail="Failed to create card event")

        # Update player card stats
        # Player stats only track rostered players
        if card.player_id is not None:
            stats = player_stats_dao.get_or_create_match_stats(card.player_id, match_id)
            if stats:
                card_field = "red_cards" if card.card_type == "red_card" else "yellow_cards"
                current_count = stats.get(card_field, 0)
                player_stats_dao.client.table("player_match_stats").update(
                    {card_field: current_count + 1, "played": True}
                ).eq("player_id", card.player_id).eq("match_id", match_id).execute()

        logger.info(
            "live_card_recorded",
            match_id=match_id,
            player_id=card.player_id,
            card_type=card.card_type,
            minute=match_minute,
        )

        background_tasks.add_task(
            notify_event_task,
            card.card_type,  # "yellow_card" or "red_card"
            match_id,
            {
                "team_id": card.team_id,
                "player_name": player_name,
                "match_minute": match_minute,
                "extra_time": extra_time,
            },
            recorded_event_key(match_id, event["id"]),
        )

        # A second yellow is a sending-off: record the red with it, after the
        # yellow so fans hear them in order (SB-2116).
        if card.card_type == "yellow_card":
            yellows, reds = sending_off.card_counts([*match_events, event], card_key)
            if yellows >= 2 and reds == 0:
                red_event = _record_second_yellow_red(
                    match_id, card, player_name, match_minute, extra_time, current_user, background_tasks
                )
                if red_event:
                    event = {**event, "sending_off": red_event}

        return event

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording live card: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/matches/{match_id}/live/message")
@rate_limit(RATE_LIMITS["chat_message"], key_func=user_key)
def post_message(
    request: Request,
    match_id: int,
    message: MessageEvent,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Post a chat message to the live match stream.

    Any authenticated user can post messages, unless an admin has banned them
    from chat. Messages with objectionable language are refused (SB-1309).
    """
    try:
        user_id = current_user.get("user_id") or current_user.get("id")

        if contains_objectionable_language(message.message):
            # Never the text itself: the hash says whether one message is
            # being retried, the length is enough to spot spam.
            logger.info(
                "chat_message_rejected_by_filter",
                match_id=match_id,
                user_id=user_id,
                message_sha256=hashlib.sha256(message.message.encode()).hexdigest()[:12],
                message_length=len(message.message),
            )
            raise HTTPException(status_code=422, detail="Message contains language that isn't allowed")

        if user_id and moderation_dao.is_chat_banned(str(user_id)):
            raise HTTPException(status_code=403, detail="You can no longer post in chat")

        # Verify match exists
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Idempotency: replayed sync request returns the stored event
        if message.client_event_id:
            existing = match_event_dao.get_event_by_client_id(message.client_event_id)
            if existing:
                return existing

        # Create message event
        event = match_event_dao.create_event(
            match_id=match_id,
            event_type="message",
            message=message.message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            client_event_id=message.client_event_id,
        )

        if not event:
            if message.client_event_id:
                existing = match_event_dao.get_event_by_client_id(message.client_event_id)
                if existing:
                    return existing
            raise HTTPException(status_code=500, detail="Failed to post message")

        return event
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error posting message: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/matches/{match_id}/live/substitution")
def post_live_substitution(
    match_id: int,
    sub: LiveSubstitutionEvent,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record a substitution during a live match.

    Creates a substitution event in the match timeline. The match minute is
    auto-calculated from the match clock unless the client provides one
    (offline sync).

    Only accessible by admins, club managers, and team managers who can edit this match.
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        if sub.team_id not in [current_match["home_team_id"], current_match["away_team_id"]]:
            raise HTTPException(status_code=400, detail="Team must be one of the match participants")

        if sub.player_in_id == sub.player_out_id:
            raise HTTPException(status_code=400, detail="Player coming on and player coming off must differ")

        # Validate both players exist and are on the team
        player_in = roster_dao.get_player_by_id(sub.player_in_id)
        if not player_in:
            raise HTTPException(status_code=400, detail="Player coming on not found")
        if player_in["team_id"] != sub.team_id:
            raise HTTPException(status_code=400, detail="Player coming on must be on the specified team")

        player_out = roster_dao.get_player_by_id(sub.player_out_id)
        if not player_out:
            raise HTTPException(status_code=400, detail="Player coming off not found")
        if player_out["team_id"] != sub.team_id:
            raise HTTPException(status_code=400, detail="Player coming off must be on the specified team")

        # Idempotency: replayed sync request returns the stored event
        if sub.client_event_id:
            existing = match_event_dao.get_event_by_client_id(sub.client_event_id)
            if existing:
                return existing

        # A sent-off player can't come back on or be replaced (SB-2116).
        refusal = sending_off.substitution_refusal(
            match_event_dao.get_events(match_id, limit=1000), sub.player_in_id, sub.player_out_id
        )
        if refusal:
            raise HTTPException(status_code=409, detail=refusal)

        # Match minute: client override (offline sync) or clock-derived
        if sub.match_minute is not None:
            match_minute, extra_time = sub.match_minute, sub.extra_time
        else:
            match_minute, extra_time = calculate_match_minute(current_match)

        player_in_name = player_in.get("display_name", f"#{player_in['jersey_number']}")
        player_out_name = player_out.get("display_name", f"#{player_out['jersey_number']}")
        sub_message = f"SUB: {player_in_name} on for {player_out_name}"

        user_id = current_user.get("user_id") or current_user.get("id")

        event = match_event_dao.create_event(
            match_id=match_id,
            event_type="substitution",
            message=sub_message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=sub.team_id,
            player_id=sub.player_in_id,
            player_out_id=sub.player_out_id,
            match_minute=match_minute,
            extra_time=extra_time,
            client_event_id=sub.client_event_id,
        )

        if not event:
            if sub.client_event_id:
                existing = match_event_dao.get_event_by_client_id(sub.client_event_id)
                if existing:
                    return existing
            raise HTTPException(status_code=500, detail="Failed to create substitution event")

        # The player coming on has appeared, whether or not they go on to
        # score — without this a sub had no stats row at all (SB-1227).
        try:
            player_stats_dao.mark_played(sub.player_in_id, match_id)
        except Exception:
            logger.exception("Failed to mark substitute as played", match_id=match_id)

        logger.info(
            "live_substitution_recorded",
            match_id=match_id,
            player_in_id=sub.player_in_id,
            player_out_id=sub.player_out_id,
            minute=match_minute,
        )

        return event

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording live substitution: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/matches/{match_id}/live/position")
def post_live_position_change(
    match_id: int,
    change: LivePositionChangeEvent,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record a player changing position during a live match (SB-1351).

    Creates a position_change event in the match timeline: ``player_id`` now
    plays ``position``. Clients rebuild the current XI from the starting
    lineup plus substitution and position_change events replayed oldest-first.
    The match minute is auto-calculated from the match clock unless the client
    provides one (offline sync). Player stats are not touched.

    Only accessible by admins, club managers, and team managers who can edit this match.
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        if change.team_id not in [current_match["home_team_id"], current_match["away_team_id"]]:
            raise HTTPException(status_code=400, detail="Team must be one of the match participants")

        player = roster_dao.get_player_by_id(change.player_id)
        if not player:
            raise HTTPException(status_code=400, detail="Player not found")
        if player["team_id"] != change.team_id:
            raise HTTPException(status_code=400, detail="Player must be on the specified team")

        # Idempotency: replayed sync request returns the stored event
        if change.client_event_id:
            existing = match_event_dao.get_event_by_client_id(change.client_event_id)
            if existing:
                return existing

        # Match minute: client override (offline sync) or clock-derived
        if change.match_minute is not None:
            match_minute, extra_time = change.match_minute, change.extra_time
        else:
            match_minute, extra_time = calculate_match_minute(current_match)

        display_name = player.get("display_name", f"#{player['jersey_number']}")
        position_message = f"POS: {display_name} → {change.position}"

        user_id = current_user.get("user_id") or current_user.get("id")

        event = match_event_dao.create_event(
            match_id=match_id,
            event_type="position_change",
            message=position_message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=change.team_id,
            player_id=change.player_id,
            position=change.position,
            match_minute=match_minute,
            extra_time=extra_time,
            client_event_id=change.client_event_id,
        )

        if not event:
            if change.client_event_id:
                existing = match_event_dao.get_event_by_client_id(change.client_event_id)
                if existing:
                    return existing
            raise HTTPException(status_code=500, detail="Failed to create position change event")

        logger.info(
            "live_position_change_recorded",
            match_id=match_id,
            player_id=change.player_id,
            position=change.position,
            minute=match_minute,
        )

        return event

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording live position change: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/matches/{match_id}/live/penalty")
def post_live_penalty_kick(
    match_id: int,
    kick: LivePenaltyKick,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record one kick of a live penalty shootout (SB-2127).

    Only during a shootout (``start_shootout`` clock action, match not ended).
    The kick is a ``penalty_kick`` event; the running shootout score is
    re-derived from every kick and written to home/away_penalty_score, so
    viewers see the tally move. A shootout kick is never a goal: the score and
    player stats are untouched. Undo a kick by deleting its event.

    Returns the live state with every kick (``shootout_kicks``), oldest first.

    Only accessible by admins, club managers, and team managers who can edit this match.
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        if not auth_manager.can_edit_match(current_user, current_match["home_team_id"], current_match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        if kick.team_id not in [current_match["home_team_id"], current_match["away_team_id"]]:
            raise HTTPException(status_code=400, detail="Team must be one of the match participants")

        # Idempotency first: a replayed kick from a client that lost the
        # response returns the state it already produced.
        if kick.client_event_id and match_event_dao.get_event_by_client_id(kick.client_event_id):
            return _live_state_with_kicks(match_id)

        if not current_match.get("shootout_start"):
            raise HTTPException(status_code=409, detail="No penalty shootout is under way.")
        if current_match.get("match_end_time") or current_match.get("match_status") == "completed":
            raise HTTPException(status_code=409, detail="Match has ended. Reopen it before recording a kick.")

        player_name = kick.player_name
        if kick.player_id is not None:
            player = roster_dao.get_player_by_id(kick.player_id)
            if not player:
                raise HTTPException(status_code=400, detail="Player not found")
            if player["team_id"] != kick.team_id:
                raise HTTPException(status_code=400, detail="Player must be on the specified team")
            player_name = player.get("display_name") or f"#{player['jersey_number']}"

        team_name = (
            current_match.get("home_team_name")
            if kick.team_id == current_match["home_team_id"]
            else current_match.get("away_team_name")
        ) or "Team"
        saver_id, saver_name = _kick_saver(kick, current_match["home_team_id"], current_match["away_team_id"])
        # Absent kicker stays absent: the message names the team, not a guess.
        message = _kick_message(player_name or team_name, kick.scored, saver_name)

        user_id = current_user.get("user_id") or current_user.get("id")
        event = match_event_dao.create_event(
            match_id=match_id,
            event_type="penalty_kick",
            message=message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=kick.team_id,
            player_id=kick.player_id,
            player_name=player_name,
            client_event_id=kick.client_event_id,
            penalty_scored=kick.scored,
            saved_by_player_id=saver_id,
            saved_by_player_name=saver_name,
        )
        if not event:
            if kick.client_event_id and match_event_dao.get_event_by_client_id(kick.client_event_id):
                return _live_state_with_kicks(match_id)
            raise HTTPException(status_code=500, detail="Failed to record the kick")

        _resync_shootout_score(match_id, current_match, user_id)
        logger.info("live_penalty_kick_recorded", match_id=match_id, team_id=kick.team_id, scored=kick.scored)
        return _live_state_with_kicks(match_id)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording penalty kick: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


def _kick_saver(kick: LivePenaltyKick, home_id: int, away_id: int, label: str = "") -> tuple[int | None, str | None]:
    """The keeper who saved a missed kick, as (player_id, display name) (SB-2134).

    Only on a miss, and only someone from the other side. Raises 400 otherwise.
    (None, None) when no save was recorded.
    """
    if kick.saved_by_player_id is None and not kick.saved_by_player_name:
        return None, None
    if kick.scored:
        raise HTTPException(status_code=400, detail=f"{label}a scored kick has no save")
    if kick.saved_by_player_id is None:
        return None, kick.saved_by_player_name
    keeper = roster_dao.get_player_by_id(kick.saved_by_player_id)
    if not keeper:
        raise HTTPException(status_code=400, detail=f"{label}keeper not found")
    other_side = away_id if kick.team_id == home_id else home_id
    if keeper["team_id"] != other_side:
        raise HTTPException(status_code=400, detail=f"{label}the keeper must be on the other team")
    return kick.saved_by_player_id, keeper.get("display_name") or f"#{keeper['jersey_number']}"


def _kick_message(taker: str, scored: bool, saver: str | None) -> str:
    """'Pen: Eddie L scored ✅', or 'Pen: Achilles FC missed ❌ (saved by Cole R)'."""
    if scored:
        return f"Pen: {taker} scored ✅"
    return f"Pen: {taker} missed ❌" + (f" (saved by {saver})" if saver else "")


def _resync_shootout_score(match_id: int, match: dict, user_id: str | None) -> None:
    """Re-derive the shootout score from the kicks and store it (SB-2127).

    Counted from the timeline rather than incremented, so a retry or an undo
    can never drift the pair away from the kicks it summarises.
    """
    kicks = match_event_dao.get_shootout_kicks(match_id)
    if kicks is None:
        logger.warning("shootout_resync_skipped_read_failed", match_id=match_id)
        return
    home_pens, away_pens = shootout_tally(kicks, match["home_team_id"], match["away_team_id"])
    match_dao.update_penalty_scores(match_id, home_pens, away_pens, updated_by=user_id)


@app.put("/api/matches/{match_id}/shootout")
def put_recorded_shootout(
    match_id: int,
    shootout: RecordedShootout,
    dry_run: bool = False,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record a whole penalty shootout on a finished match (SB-2129).

    For a match that went to pens before kicks could be scored live (SB-2127).
    The kicks, in the order taken, replace any already recorded. They must
    replay to a decided shootout and agree with any shootout result the match
    already has: attribution never rewrites a result. Sends no notification
    and never touches the score or goals.

    With ``dry_run`` nothing is written; the response says what would be.

    Only accessible by admins, club managers, and team managers who can edit this match.
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        state = match_dao.get_live_match_state(match_id, include_test=include_test)
        if not state:
            raise HTTPException(status_code=404, detail="Match not found")
        home_id, away_id = state["home_team_id"], state["away_team_id"]

        if not auth_manager.can_edit_match(current_user, home_id, away_id):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        kicks = [{"team_id": k.team_id, "penalty_scored": k.scored} for k in shootout.kicks]
        refusal = recorded_shootout_refusal(state, kicks, shootout.best_of)
        if refusal:
            raise HTTPException(status_code=409, detail=refusal)

        # Resolve every kicker before writing anything, so a bad player id
        # cannot leave half a shootout behind.
        team_names = {home_id: state.get("home_team_name") or "Home", away_id: state.get("away_team_name") or "Away"}
        planned: list[dict] = []
        for number, kick in enumerate(shootout.kicks, start=1):
            player_name = kick.player_name
            if kick.player_id is not None:
                player = roster_dao.get_player_by_id(kick.player_id)
                if not player:
                    raise HTTPException(status_code=400, detail=f"Kick {number}: player not found")
                if player["team_id"] != kick.team_id:
                    raise HTTPException(status_code=400, detail=f"Kick {number}: player is not on that team")
                player_name = player.get("display_name") or f"#{player['jersey_number']}"
            saver_id, saver_name = _kick_saver(kick, home_id, away_id, label=f"Kick {number}: ")
            planned.append(
                {
                    "team_id": kick.team_id,
                    "player_id": kick.player_id,
                    "player_name": player_name,
                    "scored": kick.scored,
                    "saved_by_player_id": saver_id,
                    "saved_by_player_name": saver_name,
                    "message": _kick_message(player_name or team_names[kick.team_id], kick.scored, saver_name),
                }
            )

        home_pens, away_pens = shootout_tally([{**k, "event_type": "penalty_kick"} for k in kicks], home_id, away_id)
        existing = match_event_dao.get_shootout_kicks(match_id)
        if existing is None:
            raise HTTPException(status_code=500, detail="Could not read the kicks already recorded")
        summary = {
            "match_id": match_id,
            "best_of": shootout.best_of,
            "home_penalty_score": home_pens,
            "away_penalty_score": away_pens,
            "replaces": len(existing),
            "kicks": [
                {k: p[k] for k in ("team_id", "player_id", "player_name", "scored", "saved_by_player_name")}
                for p in planned
            ],
        }
        if dry_run:
            return {"dry_run": True, **summary}

        user_id = current_user.get("user_id") or current_user.get("id")
        for old in existing:
            if not match_event_dao.soft_delete_event(old["id"], user_id):
                raise HTTPException(status_code=500, detail="Could not replace the kicks already recorded")
        for p in planned:
            event = match_event_dao.create_event(
                match_id=match_id,
                event_type="penalty_kick",
                message=p["message"],
                created_by=user_id,
                created_by_username=current_user.get("username"),
                team_id=p["team_id"],
                player_id=p["player_id"],
                player_name=p["player_name"],
                penalty_scored=p["scored"],
                saved_by_player_id=p["saved_by_player_id"],
                saved_by_player_name=p["saved_by_player_name"],
            )
            if not event:
                raise HTTPException(status_code=500, detail="Failed to record a kick")

        started = state.get("shootout_start") or state.get("match_end_time") or datetime.now(UTC).isoformat()
        if not match_dao.record_shootout(match_id, shootout.best_of, started, home_pens, away_pens, updated_by=user_id):
            raise HTTPException(status_code=500, detail="Kicks recorded, but the shootout score was not saved")
        logger.info("recorded_shootout_saved", match_id=match_id, kicks=len(planned), replaced=len(existing))
        return {"dry_run": False, **summary}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording shootout: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/matches/{match_id}/live/events/{event_id}")
def delete_event(
    match_id: int,
    event_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Soft delete a match event (for moderation).

    Accessible by admins, club managers, and team managers who can edit this
    match — and by the author of a chat message, for that message only
    (SB-1309).
    """
    try:
        user_id = current_user.get("user_id") or current_user.get("id")

        # Get current match to check permissions
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Verify the event belongs to this match
        event = match_event_dao.get_event_by_id(event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        if event.get("match_id") != match_id:
            raise HTTPException(status_code=400, detail="Event does not belong to this match")

        own_message = (
            event.get("event_type") == "message"
            and event.get("created_by") is not None
            and str(event.get("created_by")) == str(user_id)
        )
        if not own_message:
            # Everyone else needs match management permission, as before.
            require_match_management_permission(current_user)
            if not auth_manager.can_edit_match(
                current_user, current_match["home_team_id"], current_match["away_team_id"]
            ):
                raise HTTPException(status_code=403, detail="You don't have permission to moderate this match")

        # Soft delete the event
        success = match_event_dao.soft_delete_event(event_id, deleted_by=user_id)

        if not success:
            raise HTTPException(status_code=500, detail="Failed to delete event")

        # If it was a goal, decrement the score
        if event.get("event_type") == "goal":
            team_id = event.get("team_id")
            home_score = current_match.get("home_score") or 0
            away_score = current_match.get("away_score") or 0

            if team_id == current_match["home_team_id"] and home_score > 0:
                home_score -= 1
            elif team_id == current_match["away_team_id"] and away_score > 0:
                away_score -= 1

            match_dao.update_match_score(match_id, home_score, away_score, updated_by=user_id)

            # Also decrement player stats if player_id was tracked
            goal_player_id = event.get("player_id")
            if goal_player_id:
                player_stats_dao.decrement_goals(goal_player_id, match_id)
            assist_player_id = event.get("assist_player_id")
            if assist_player_id:
                player_stats_dao.decrement_assists(assist_player_id, match_id)

        # An undone shootout kick moves the shootout score back (SB-2127).
        if event.get("event_type") == "penalty_kick" and current_match.get("shootout_start"):
            _resync_shootout_score(match_id, current_match, user_id)

        return {"message": "Event deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting event: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/matches/{match_id}/live/events")
def get_match_events(
    match_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    limit: int = Query(50, le=100, description="Maximum events to return"),
    before_id: int | None = Query(None, description="Return events before this ID"),
):
    """Get paginated events for a match.

    Used for loading more events in the activity stream.
    """
    try:
        events = match_event_dao.get_events(
            match_id, limit=limit, before_id=before_id, exclude_messages_by=_blocked_by(current_user)
        )
        return events
    except Exception as e:
        logger.error(f"Error getting match events: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Match Lineup Endpoints ===


def _suspension_risk(match: dict, team_id: int, current_user: dict[str, Any]) -> dict:
    """Who in the team was sent off in its previous match (SB-2116)."""
    empty = {"previous_match": None, "players": []}
    age_group_id = match.get("age_group_id")
    day = str(match.get("match_date") or "")[:10]
    if not age_group_id or not day:
        return empty
    candidates = match_dao.get_team_matches_through(team_id, age_group_id, day)
    prev = sending_off.previous_match(candidates, match)
    if not prev:
        return empty

    opponent_id = prev["away_team_id"] if prev["home_team_id"] == team_id else prev["home_team_id"]
    full = match_dao.get_match_by_id(prev["id"], include_test=viewer_sees_test_content(current_user)) or {}
    opponent = full.get("away_team_name") if full.get("home_team_id") == team_id else full.get("home_team_name")
    previous = {
        "id": prev["id"],
        "match_date": prev.get("match_date"),
        "opponent": opponent,
        "opponent_id": opponent_id,
    }

    players = []
    for p in sending_off.red_carded_players(match_event_dao.get_events(prev["id"], limit=1000), team_id):
        player = roster_dao.get_player_by_id(p["player_id"]) or {}
        players.append({**p, "jersey_number": player.get("jersey_number")})
    return {"previous_match": previous, "players": players}


@app.get("/api/matches/{match_id}/suspension-risk/{team_id}")
def get_suspension_risk(
    match_id: int,
    team_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Players of a team who were sent off in its previous match (SB-2116).

    A red can mean missing the next match, but how many depends on the
    competition, so MT asks rather than decides: clients show these players
    when the lineup is set and the scorer says whether each may play.

    Returns ``{previous_match: {id, match_date, opponent} | null, players:
    [{player_id, player_name, jersey_number}]}``. The previous match is the
    team's last completed or forfeited one at this match's age group. Nobody
    to flag is ``players: []`` (or ``previous_match: null`` when there was no
    earlier match), never 404.
    """
    try:
        match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not match:
            raise HTTPException(status_code=404, detail="Match not found")
        if team_id not in (match.get("home_team_id"), match.get("away_team_id")):
            raise HTTPException(status_code=400, detail="Team must be one of the match participants")

        return _suspension_risk(match, team_id, current_user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting suspension risk: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not check suspensions") from e


def _kickoff_facts(
    match: dict, team_id: int, team_name: str, current_user: dict[str, Any]
) -> match_checks.KickoffFacts:
    lineup = lineup_dao.get_lineup(match["id"], team_id, raise_on_error=True)
    return match_checks.KickoffFacts(
        team_id=team_id,
        team_name=team_name,
        size=match_checks.team_size(match.get("sport_type")),
        has_squad=bool(roster_dao.get_team_roster(team_id, match["season_id"], match.get("age_group_id"))),
        lineup=lineup.get("positions") if lineup else None,
        suspension_risk=_suspension_risk(match, team_id, current_user) if lineup else {},
    )


def _full_time_facts(match: dict, team_id: int, team_name: str, events: list[dict]) -> match_checks.FullTimeFacts:
    half = match.get("half_duration") or 45
    squad = roster_dao.get_team_roster(team_id, match["season_id"], match.get("age_group_id"))
    stats = player_stats_dao.get_team_match_stats(match["id"], team_id)
    if squad and not stats:
        # It lists every player on the team, so none means the read failed.
        raise RuntimeError("Could not read the team's match stats")
    return match_checks.FullTimeFacts(
        team_id=team_id,
        team_name=team_name,
        size=match_checks.team_size(match.get("sport_type")),
        match_minutes=2 * half,
        squad=squad,
        minutes={s["player_id"]: s.get("minutes_played") or 0 for s in stats},
        lost_to_reds=minutes_lost_to_reds(
            [s["player_id"] for s in stats if s.get("started")],
            [e for e in events if e.get("team_id") == team_id],
            half,
        ),
    )


@app.get("/api/matches/{match_id}/checks")
def get_match_checks(
    match_id: int,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Warnings for the scorer before kick-off and at full time (SB-2204).

    Returns ``{stage: "kickoff" | "full_time" | null, warnings: [{code,
    team_id, team_name, message, players}]}``. Nothing wrong, or nothing
    recorded to check, is ``warnings: []``. The rules are in match_checks.py;
    none of them blocks the match. A team manager sees their own team only.
    """
    try:
        match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not match:
            raise HTTPException(status_code=404, detail="Match not found")
        if not auth_manager.can_edit_match(current_user, match["home_team_id"], match["away_team_id"]):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        teams = [(match[f"{side}_team_id"], match.get(f"{side}_team_name") or "") for side in ("home", "away")]
        if current_user.get("role") == "team-manager":
            teams = [t for t in teams if t[0] == current_user.get("team_id")]

        stage = match_checks.stage(match)
        warnings: list[dict] = []
        if stage == match_checks.KICKOFF:
            warnings = match_checks.run(
                match_checks.KICKOFF_RULES, [_kickoff_facts(match, *t, current_user) for t in teams]
            )
        elif stage == match_checks.FULL_TIME:
            events = match_event_dao.get_events(match_id, limit=1000)
            warnings = match_checks.run(
                match_checks.FULL_TIME_RULES, [_full_time_facts(match, *t, events) for t in teams]
            )
        return {"stage": stage, "warnings": warnings}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not check this match") from e


@app.get("/api/matches/{match_id}/lineup/{team_id}")
def get_lineup(
    match_id: int,
    team_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get lineup for a team in a specific match.

    Returns lineup with formation name and player-position assignments,
    enriched with player details (jersey number, name).
    """
    try:
        lineup = lineup_dao.get_lineup(match_id, team_id)
        return lineup
    except Exception as e:
        logger.error(f"Error getting lineup: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# A lineup saved for a match already played is a record, not news.
_LINEUP_ALERT_STATUSES = frozenset({"scheduled", "tbd", "live"})


def _maybe_notify_lineup(
    background_tasks: BackgroundTasks, match_id: int, team_id: int, lineup: LineupSave, current_user: dict[str, Any]
) -> None:
    """Tell the squad's player channel its lineup is up (SB-1610).

    Once per match and team: re-saves are claimed by the delivery ledger's
    event key, so editing a lineup does not post again. An empty lineup, or one
    for a match already played, sends nothing.
    """
    if not lineup.positions:
        return
    match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not match or (match.get("match_status") or "scheduled") not in _LINEUP_ALERT_STATUSES:
        return
    if team_id not in (match.get("home_team_id"), match.get("away_team_id")):
        return
    extra = {"team_id": team_id, "formation": lineup.formation_name, "player_count": len(lineup.positions)}
    background_tasks.add_task(notify_event_task, "lineup", match_id, extra, f"match:{match_id}:lineup:{team_id}")


@app.put("/api/matches/{match_id}/lineup/{team_id}")
def save_lineup(
    match_id: int,
    team_id: int,
    lineup: LineupSave,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Save or update lineup for a team in a match.

    Admins, and managers of *this* team: a team manager for their own team, a
    club manager for their club's teams (SB-1915). The role dependency alone
    let any manager overwrite any team's lineup. A service account with
    manage_matches passed the role check and keeps that access.

    Saving a lineup deliberately records no appearance. A lineup is a plan, and a
    plan can be written days ahead or changed before kickoff — counting it as a
    game played meant a squad's GP rose the moment Sunday's lineup was entered on
    Friday (SB-671). Appearances are recorded when the match actually kicks off.
    """
    if current_user.get("role") != "service_account":
        ensure_can_manage_team(current_user, team_id)
    try:
        # Get user ID from current user
        user_id = current_user.get("id")

        # Convert Pydantic models to dicts for storage
        positions_data = [{"player_id": p.player_id, "position": p.position} for p in lineup.positions]

        # Save the lineup
        saved_lineup = lineup_dao.save_lineup(
            match_id=match_id,
            team_id=team_id,
            formation_name=lineup.formation_name,
            positions=positions_data,
            user_id=user_id,
        )

        if not saved_lineup:
            raise HTTPException(status_code=500, detail="Failed to save lineup")

        logger.info(
            "Lineup saved",
            match_id=match_id,
            team_id=team_id,
            formation=lineup.formation_name,
            player_count=len(lineup.positions),
        )
        try:
            _maybe_notify_lineup(background_tasks, match_id, team_id, lineup, current_user)
        except Exception as exc:  # an alert must never fail the save
            logger.warning("lineup_alert_failed", match_id=match_id, team_id=team_id, error_type=type(exc).__name__)

        return saved_lineup
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error saving lineup: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Post-Match Stats Endpoints ===


def validate_post_match_access(user: dict[str, Any], match: dict, team_id: int) -> None:
    """Validate user has access to edit post-match stats for a team.

    Checks:
    - Match is completed
    - User can edit the match
    - Team is a participant in the match

    Raises HTTPException on failure.
    """
    if match.get("match_status") != "completed":
        raise HTTPException(status_code=400, detail="Match must be completed to edit post-match stats")

    if team_id not in [match["home_team_id"], match["away_team_id"]]:
        raise HTTPException(status_code=400, detail="Team must be a participant in this match")

    if not auth_manager.can_edit_match(user, match["home_team_id"], match["away_team_id"]):
        raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

    # Team-scoped check: team managers can only edit their own team
    role = user.get("role")
    if role == "team-manager":
        user_team_id = user.get("team_id")
        if user_team_id != team_id:
            raise HTTPException(status_code=403, detail="Team managers can only edit stats for their own team")


@app.post("/api/matches/{match_id}/post-match/goal")
def post_match_add_goal(
    match_id: int,
    goal: PostMatchGoal,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record a goal for a completed match.

    Creates a goal event and increments the player's goal count in player_match_stats.
    Does NOT modify the match score (already set).
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        validate_post_match_access(current_user, current_match, goal.team_id)

        # Resolve player - either from roster or free-text name
        player_id = goal.player_id
        player_name = goal.player_name

        if player_id:
            player = roster_dao.get_player_by_id(player_id)
            if not player:
                raise HTTPException(status_code=400, detail="Player not found")
            if player["team_id"] != goal.team_id:
                raise HTTPException(status_code=400, detail="Player must be on the specified team")
            player_name = player.get("display_name", f"#{player['jersey_number']}")
        elif not player_name:
            raise HTTPException(status_code=400, detail="Either player_id or player_name is required")

        # Resolve assist player (roster only, same team, not the scorer)
        assist_player_name = None
        if goal.assist_player_id is not None:
            if goal.assist_player_id == player_id:
                raise HTTPException(status_code=400, detail="Assist player cannot be the goal scorer")
            assist_player = roster_dao.get_player_by_id(goal.assist_player_id)
            if not assist_player:
                raise HTTPException(status_code=400, detail="Assist player not found")
            if assist_player["team_id"] != goal.team_id:
                raise HTTPException(status_code=400, detail="Assist player must be on the specified team")
            assist_player_name = assist_player.get("display_name", f"#{assist_player['jersey_number']}")

        team_name = (
            current_match.get("home_team_name")
            if goal.team_id == current_match["home_team_id"]
            else current_match.get("away_team_name")
        )

        goal_message = f"GOAL! {team_name} - {player_name}"
        if assist_player_name:
            goal_message += f" (assist: {assist_player_name})"
        if goal.message:
            goal_message += f" ({goal.message})"

        user_id = current_user.get("user_id") or current_user.get("id")

        event = match_event_dao.create_event(
            match_id=match_id,
            event_type="goal",
            message=goal_message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=goal.team_id,
            player_name=player_name,
            player_id=player_id,
            match_minute=goal.match_minute,
            extra_time=goal.extra_time,
            assist_player_id=goal.assist_player_id,
            assist_player_name=assist_player_name,
        )

        if not event:
            raise HTTPException(status_code=500, detail="Failed to create goal event")

        # Increment player stats (only roster players)
        if player_id:
            player_stats_dao.increment_goals(player_id, match_id)
        if goal.assist_player_id is not None:
            player_stats_dao.increment_assists(goal.assist_player_id, match_id)

        logger.info(
            "post_match_goal_recorded",
            match_id=match_id,
            player_id=goal.player_id,
            team_id=goal.team_id,
            minute=goal.match_minute,
        )

        return event

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording post-match goal: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/matches/{match_id}/post-match/goal/{event_id}")
def post_match_remove_goal(
    match_id: int,
    event_id: int,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Remove a goal event from a completed match.

    Soft-deletes the event and decrements the player's goal count.
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        # Get the event to find team_id and player_id
        event = match_event_dao.get_event_by_id(event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        if event.get("match_id") != match_id:
            raise HTTPException(status_code=400, detail="Event does not belong to this match")
        if event.get("event_type") != "goal":
            raise HTTPException(status_code=400, detail="Event is not a goal")

        team_id = event.get("team_id")
        if team_id:
            validate_post_match_access(current_user, current_match, team_id)
        else:
            # No team_id on the event; just check general match access
            if not auth_manager.can_edit_match(
                current_user, current_match["home_team_id"], current_match["away_team_id"]
            ):
                raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        user_id = current_user.get("user_id") or current_user.get("id")
        success = match_event_dao.soft_delete_event(event_id, deleted_by=user_id)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to delete goal event")

        # Decrement player stats
        player_id = event.get("player_id")
        if player_id:
            player_stats_dao.decrement_goals(player_id, match_id)
        assist_player_id = event.get("assist_player_id")
        if assist_player_id:
            player_stats_dao.decrement_assists(assist_player_id, match_id)

        logger.info(
            "post_match_goal_removed",
            match_id=match_id,
            event_id=event_id,
            player_id=player_id,
        )

        return {"detail": "Goal removed"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing post-match goal: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/matches/{match_id}/post-match/substitution")
def post_match_add_substitution(
    match_id: int,
    sub: PostMatchSubstitution,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record a substitution for a completed match."""
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        validate_post_match_access(current_user, current_match, sub.team_id)

        # Validate both players exist and are on the team
        player_in = roster_dao.get_player_by_id(sub.player_in_id)
        if not player_in:
            raise HTTPException(status_code=400, detail="Player coming on not found")
        if player_in["team_id"] != sub.team_id:
            raise HTTPException(status_code=400, detail="Player coming on must be on the specified team")

        player_out = roster_dao.get_player_by_id(sub.player_out_id)
        if not player_out:
            raise HTTPException(status_code=400, detail="Player coming off not found")
        if player_out["team_id"] != sub.team_id:
            raise HTTPException(status_code=400, detail="Player coming off must be on the specified team")

        player_in_name = player_in.get("display_name", f"#{player_in['jersey_number']}")
        player_out_name = player_out.get("display_name", f"#{player_out['jersey_number']}")

        sub_message = f"SUB: {player_in_name} on for {player_out_name}"

        user_id = current_user.get("user_id") or current_user.get("id")

        event = match_event_dao.create_event(
            match_id=match_id,
            event_type="substitution",
            message=sub_message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=sub.team_id,
            player_id=sub.player_in_id,
            player_out_id=sub.player_out_id,
            match_minute=sub.match_minute,
            extra_time=sub.extra_time,
        )

        if not event:
            raise HTTPException(status_code=500, detail="Failed to create substitution event")

        logger.info(
            "post_match_substitution_recorded",
            match_id=match_id,
            player_in_id=sub.player_in_id,
            player_out_id=sub.player_out_id,
            minute=sub.match_minute,
        )

        return event

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording post-match substitution: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/matches/{match_id}/post-match/substitution/{event_id}")
def post_match_remove_substitution(
    match_id: int,
    event_id: int,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Remove a substitution event from a completed match."""
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        event = match_event_dao.get_event_by_id(event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        if event.get("match_id") != match_id:
            raise HTTPException(status_code=400, detail="Event does not belong to this match")
        if event.get("event_type") != "substitution":
            raise HTTPException(status_code=400, detail="Event is not a substitution")

        team_id = event.get("team_id")
        if team_id:
            validate_post_match_access(current_user, current_match, team_id)
        else:
            if not auth_manager.can_edit_match(
                current_user, current_match["home_team_id"], current_match["away_team_id"]
            ):
                raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        user_id = current_user.get("user_id") or current_user.get("id")
        success = match_event_dao.soft_delete_event(event_id, deleted_by=user_id)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to delete substitution event")

        logger.info(
            "post_match_substitution_removed",
            match_id=match_id,
            event_id=event_id,
        )

        return {"detail": "Substitution removed"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing post-match substitution: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/matches/{match_id}/post-match/card")
def post_match_add_card(
    match_id: int,
    card: PostMatchCard,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Record a card (yellow or red) for a completed match.

    Creates a card event and updates the player's card count in player_match_stats.
    """
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        validate_post_match_access(current_user, current_match, card.team_id)

        # Resolve player - either from roster or free-text name
        player_id = card.player_id
        player_name = card.player_name

        if player_id:
            player = roster_dao.get_player_by_id(player_id)
            if not player:
                raise HTTPException(status_code=400, detail="Player not found")
            if player["team_id"] != card.team_id:
                raise HTTPException(status_code=400, detail="Player must be on the specified team")
            player_name = player.get("display_name", f"#{player['jersey_number']}")
        elif not player_name:
            raise HTTPException(status_code=400, detail="Either player_id or player_name is required")

        card_label = "RED CARD" if card.card_type == "red_card" else "YELLOW CARD"

        card_message = f"{card_label}: {player_name}"
        if card.message:
            card_message += f" ({card.message})"

        user_id = current_user.get("user_id") or current_user.get("id")

        event = match_event_dao.create_event(
            match_id=match_id,
            event_type=card.card_type,
            message=card_message,
            created_by=user_id,
            created_by_username=current_user.get("username"),
            team_id=card.team_id,
            player_name=player_name,
            player_id=player_id,
            match_minute=card.match_minute,
            extra_time=card.extra_time,
        )

        if not event:
            raise HTTPException(status_code=500, detail="Failed to create card event")

        # Update player card stats (only if roster player)
        if player_id:
            stats = player_stats_dao.get_or_create_match_stats(player_id, match_id)
            if stats:
                card_field = "red_cards" if card.card_type == "red_card" else "yellow_cards"
                current_count = stats.get(card_field, 0)
                player_stats_dao.client.table("player_match_stats").update(
                    {card_field: current_count + 1, "played": True}
                ).eq("player_id", player_id).eq("match_id", match_id).execute()

        logger.info(
            "post_match_card_recorded",
            match_id=match_id,
            player_id=card.player_id,
            card_type=card.card_type,
            minute=card.match_minute,
        )

        return event

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording post-match card: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/matches/{match_id}/post-match/card/{event_id}")
def post_match_remove_card(
    match_id: int,
    event_id: int,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Remove a card event from a completed match."""
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        event = match_event_dao.get_event_by_id(event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        if event.get("match_id") != match_id:
            raise HTTPException(status_code=400, detail="Event does not belong to this match")
        if event.get("event_type") not in ("red_card", "yellow_card"):
            raise HTTPException(status_code=400, detail="Event is not a card")

        team_id = event.get("team_id")
        if team_id:
            validate_post_match_access(current_user, current_match, team_id)
        else:
            if not auth_manager.can_edit_match(
                current_user, current_match["home_team_id"], current_match["away_team_id"]
            ):
                raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        # Decrement player card stats
        player_id = event.get("player_id")
        if player_id:
            stats = player_stats_dao.get_match_stats(player_id, match_id)
            if stats:
                card_field = "red_cards" if event["event_type"] == "red_card" else "yellow_cards"
                new_count = max(0, stats.get(card_field, 0) - 1)
                player_stats_dao.client.table("player_match_stats").update({card_field: new_count}).eq(
                    "player_id", player_id
                ).eq("match_id", match_id).execute()

        user_id = current_user.get("user_id") or current_user.get("id")
        success = match_event_dao.soft_delete_event(event_id, deleted_by=user_id)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to delete card event")

        logger.info(
            "post_match_card_removed",
            match_id=match_id,
            event_id=event_id,
        )

        return {"detail": "Card removed"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing post-match card: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/matches/{match_id}/post-match/stats/{team_id}")
def post_match_get_stats(
    match_id: int,
    team_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get player stats for a team in a completed match."""
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        if team_id not in [current_match["home_team_id"], current_match["away_team_id"]]:
            raise HTTPException(status_code=400, detail="Team must be a participant in this match")

        stats = player_stats_dao.get_team_match_stats(match_id, team_id)
        return {"stats": stats}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting post-match stats: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/matches/{match_id}/post-match/stats/{team_id}")
def post_match_update_stats(
    match_id: int,
    team_id: int,
    batch: BatchPlayerStatsUpdate,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Batch update player stats (started, minutes_played) for a team in a completed match."""
    try:
        current_match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        if not current_match:
            raise HTTPException(status_code=404, detail="Match not found")

        validate_post_match_access(current_user, current_match, team_id)

        player_stats = [
            {
                "player_id": entry.player_id,
                "started": entry.started,
                "played": entry.played,
                "minutes_played": entry.minutes_played,
                "yellow_cards": entry.yellow_cards,
                "red_cards": entry.red_cards,
            }
            for entry in batch.players
        ]

        success = player_stats_dao.batch_update_stats(match_id, player_stats)
        if not success:
            raise HTTPException(status_code=500, detail="Failed to update player stats")

        logger.info(
            "post_match_stats_updated",
            match_id=match_id,
            team_id=team_id,
            player_count=len(batch.players),
        )

        # Return updated stats
        stats = player_stats_dao.get_team_match_stats(match_id, team_id)
        return {"stats": stats}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating post-match stats: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Enhanced League Table Endpoint ===


@app.get("/api/table")
def get_table(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    season_id: int | None = Query(None, description="Filter by season ID"),
    age_group_id: int | None = Query(None, description="Filter by age group ID"),
    division_id: int | None = Query(None, description="Filter by division ID"),
    match_type: str | None = Query(
        "League",
        description=(
            "A competition name (League, Flex, Tournament, ...), 'qualifying' for every "
            "competition flagged counts_for_qualification, or 'all' for every competition."
        ),
    ),
):
    """Get league table with enhanced filtering.

    A single competition is a standing. 'qualifying' and 'all' are combined
    views, and combined views count matches against teams outside the table —
    Flex brackets cut across Homegrown divisions. The `coverage` block says how
    many, so the UI can caption the table rather than present a record as a
    clean standing.
    """
    try:
        # If no season specified, use current season (or most recent as fallback)
        if not season_id:
            current_season = season_dao.get_current_season()
            if current_season:
                season_id = current_season["id"]
            else:
                # Fallback to most recent season (sorted by start_date desc)
                seasons = season_dao.get_all_seasons()
                if seasons:
                    season_id = seasons[0]["id"]

        result = match_dao.get_standings(
            season_id=season_id,
            age_group_id=age_group_id,
            division_id=division_id,
            match_type=match_type,
            include_test=viewer_sees_test_content(current_user),
        )
        table = result["standings"]
        coverage = result["coverage"]

        logger.info(
            "League table query",
            season_id=season_id,
            age_group_id=age_group_id,
            division_id=division_id,
            match_type=match_type,
            rows_returned=len(table) if isinstance(table, list) else "N/A",
        )

        # Enrich standings with QoP rankings data when division and age group are known
        has_qop_data = False
        qop_week_of = None
        if division_id and age_group_id:
            try:
                qop_data = QoPRankingsDAO.get_latest_with_delta(match_dao.client, division_id, age_group_id)
                has_qop_data = qop_data.get("has_data", False)
                qop_week_of = qop_data.get("week_of")

                if has_qop_data:
                    # Build lookups: team_id -> entry and team_name -> entry
                    qop_by_team_id: dict[int, dict] = {}
                    qop_by_team_name: dict[str, dict] = {}
                    for entry in qop_data.get("rankings", []):
                        tid = entry.get("team_id")
                        if tid is not None:
                            qop_by_team_id[tid] = entry
                        tname = entry.get("team_name", "")
                        if tname:
                            qop_by_team_name[tname.lower()] = entry

                    for row in table:
                        qop_entry = None
                        # Try team_id first
                        row_team_id = row.get("team_id")
                        if row_team_id is not None:
                            qop_entry = qop_by_team_id.get(row_team_id)
                        # Fallback to team_name (case-insensitive)
                        if qop_entry is None:
                            row_team_name = (row.get("team") or "").lower()
                            qop_entry = qop_by_team_name.get(row_team_name)

                        row["qop_rank"] = qop_entry["rank"] if qop_entry else None
                        row["qop_rank_change"] = qop_entry["rank_change"] if qop_entry else None
                else:
                    for row in table:
                        row["qop_rank"] = None
                        row["qop_rank_change"] = None
            except Exception:
                logger.exception(
                    "qop_enrichment_error",
                    division_id=division_id,
                    age_group_id=age_group_id,
                )
                has_qop_data = False
                qop_week_of = None
                for row in table:
                    row["qop_rank"] = None
                    row["qop_rank_change"] = None
        else:
            for row in table:
                row["qop_rank"] = None
                row["qop_rank_change"] = None

        return {
            "has_qop_data": has_qop_data,
            "qop_week_of": qop_week_of,
            "standings": table,
            "coverage": coverage,
        }
    except Exception as e:
        logger.error(f"Error generating league table: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/leaderboards/goals")
def get_goals_leaderboard(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    season_id: int = Query(..., description="Season ID (required)"),
    league_id: int | None = Query(None, description="Filter by league ID"),
    division_id: int | None = Query(None, description="Filter by division ID"),
    age_group_id: int | None = Query(None, description="Filter by age group ID"),
    # Repeatable (SB-1594): ?match_type_id=1&match_type_id=2 totals League +
    # Flex. A single value behaves exactly as before.
    match_type_id: list[int] | None = Query(
        None, description="Filter by match type ID (e.g. 4 for Playoff); repeat to combine types"
    ),
    tournament_id: int | None = Query(None, description="Filter by specific tournament ID"),
    limit: int = Query(50, description="Maximum results", ge=1, le=100),
):
    """Get goals leaderboard - top scorers filtered by season/league/division/age group/match type/tournament."""
    try:
        leaderboard = player_stats_dao.get_goals_leaderboard(
            season_id=season_id,
            league_id=league_id,
            division_id=division_id,
            age_group_id=age_group_id,
            match_type_id=match_type_id,
            tournament_id=tournament_id,
            limit=limit,
            include_test=viewer_sees_test_content(current_user),
        )

        logger.info(
            "Goals leaderboard query",
            season_id=season_id,
            league_id=league_id,
            division_id=division_id,
            age_group_id=age_group_id,
            match_type_id=match_type_id,
            tournament_id=tournament_id,
            limit=limit,
            rows_returned=len(leaderboard),
        )

        return leaderboard
    except Exception as e:
        logger.error(f"Error generating goals leaderboard: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Admin CRUD Endpoints ===


# Age Groups CRUD
@app.post("/api/age-groups")
def create_age_group(age_group: AgeGroupCreate, current_user: dict[str, Any] = Depends(require_admin)):
    """Create a new age group (admin only)."""
    try:
        result = season_dao.create_age_group(age_group.name)
        return result
    except Exception as e:
        logger.error(f"Error creating age group: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/age-groups/{age_group_id}")
def update_age_group(
    age_group_id: int,
    age_group: AgeGroupUpdate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update an age group (admin only)."""
    try:
        result = season_dao.update_age_group(age_group_id, age_group.name)
        if not result:
            raise HTTPException(status_code=404, detail="Age group not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating age group: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/age-groups/{age_group_id}")
def delete_age_group(age_group_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Delete an age group (admin only)."""
    try:
        result = season_dao.delete_age_group(age_group_id)
        if not result:
            raise HTTPException(status_code=404, detail="Age group not found")
        return {"message": "Age group deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting age group: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# Seasons CRUD
@app.post("/api/seasons")
def create_season(season: SeasonCreate, current_user: dict[str, Any] = Depends(require_admin)):
    """Create a new season (admin only)."""
    try:
        result = season_dao.create_season(season.name, season.start_date, season.end_date, is_current=season.is_current)
        return result
    except Exception as e:
        logger.error(f"Error creating season: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/seasons/{season_id}")
def update_season(season_id: int, season: SeasonUpdate, current_user: dict[str, Any] = Depends(require_admin)):
    """Update a season (admin only)."""
    try:
        result = season_dao.update_season(
            season_id, season.name, season.start_date, season.end_date, is_current=season.is_current
        )
        if not result:
            raise HTTPException(status_code=404, detail="Season not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating season: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/seasons/{season_id}/current")
def set_current_season(season_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Mark a season as the current season (admin only). Clears the flag from
    all other seasons — exactly one season is current at a time."""
    try:
        result = season_dao.set_current_season(season_id)
        if not result:
            raise HTTPException(status_code=404, detail="Season not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting current season: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/seasons/{season_id}")
def delete_season(season_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Delete a season (admin only)."""
    try:
        result = season_dao.delete_season(season_id)
        if not result:
            raise HTTPException(status_code=404, detail="Season not found")
        return {"message": "Season deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting season: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# Leagues CRUD
@app.get("/api/leagues")
def get_leagues(
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get all leagues (logged-in, SB-1768).

    Test leagues (SB-85) are hidden from real users; admins and test users
    see them.
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        leagues = league_dao.get_all_leagues(include_test=include_test)
        return leagues
    except Exception as e:
        logger.error(f"Error fetching leagues: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


def leagues_worth_offering(leagues: list[dict], counts: dict[int, int]) -> list[dict]:
    """Filter leagues to those worth putting in front of a viewer (SB-851).

    A league is offered when it is **active**, or when the season being viewed
    actually has matches in it. Pure, so the rule is tested directly rather
    than reproduced in a test — a copy passes while the original is broken.
    """
    return [
        {**league, "matches_this_season": counts.get(league["id"], 0)}
        for league in leagues
        if league.get("is_active") or counts.get(league["id"], 0) > 0
    ]


def in_display_order(leagues: list[dict]) -> list[dict]:
    """Leagues in `display_order`, NULLs last, then by name (SB-1035).

    Alphabetical put Academy first and Homegrown third. The order lives on the
    row, as match_types.display_order does, so it is one UPDATE to change and
    the frontend never carries a list of league names.
    """
    return sorted(
        leagues,
        key=lambda league: (
            league.get("display_order") is None,
            league.get("display_order") or 0,
            (league.get("name") or "").lower(),
        ),
    )


@app.get("/api/leagues/available")
def get_available_leagues(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    season_id: int | None = Query(None, description="Season the viewer is looking at"),
):
    """Leagues worth offering in a filter for this season (SB-851).

    A league is offered when it is **active**, or when the selected season
    actually has matches in it.

    Neither half alone works. Presence alone would empty a filter before a
    season starts — only U15 is loaded for 2026-2027, so the three legitimate
    Academy teams would vanish from a club's team picker along with the futsal
    ones. And `is_active` alone would hide Kick Futsal's 24 matches of
    2025-2026 history in the season that actually played them.

    So `is_active` is the pre-season safety net, and presence is what re-admits
    a dormant league to the seasons it played.

    Each row carries `matches_this_season`, so a client can order or annotate
    without asking again.

    NOTE: declared before /api/leagues/{league_id}. FastAPI matches in
    declaration order, and "available" is not an int.
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        leagues = league_dao.get_all_leagues(include_test=include_test)
        present = match_dao.get_leagues_present(season_id=season_id, include_test=include_test)
        counts = {row["league_id"]: row["matches"] for row in present}

        return in_display_order(leagues_worth_offering(leagues, counts))
    except Exception as e:
        logger.error(f"Error fetching available leagues: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not list available leagues") from e


@app.get("/api/leagues/{league_id}")
def get_league(
    league_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get league by ID (logged-in, SB-1768).

    A test league (SB-85) is 404 to viewers who cannot see test content, as
    it is absent from their `/api/leagues`.
    """
    # An id outside Postgres int4 is unknown, not a database error.
    if league_id < 1 or league_id > tournament_filters._MAX_ID:
        raise HTTPException(status_code=404, detail="League not found")
    try:
        league = league_dao.get_league_by_id(league_id)
        if not league or (league.get("is_test") and not viewer_sees_test_content(current_user)):
            raise HTTPException(status_code=404, detail="League not found")
        return league
    except HTTPException:
        raise
    except Exception as e:
        # The DAO raises on a database error; keep its text out of the response.
        logger.error(f"Error fetching league {league_id}: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not load league") from e


@app.post("/api/leagues")
def create_league(league: LeagueCreate, current_user: dict[str, Any] = Depends(require_admin)):
    """Create a new league (admin only)."""
    try:
        league_data = league.model_dump()
        result = league_dao.create_league(league_data)
        return result
    except Exception as e:
        logger.error(f"Error creating league: {e!s}", exc_info=True)
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.put("/api/leagues/{league_id}")
def update_league(
    league_id: int,
    league: LeagueUpdate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update a league (admin only)."""
    try:
        # Only include fields that were actually provided
        league_data = league.model_dump(exclude_unset=True)
        result = league_dao.update_league(league_id, league_data)
        if not result:
            raise HTTPException(status_code=404, detail="League not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating league: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/leagues/{league_id}")
def delete_league(league_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Delete a league (admin only). Will fail if divisions exist."""
    try:
        league_dao.delete_league(league_id)
        return {"message": "League deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting league: {e!s}", exc_info=True)
        if "foreign key" in str(e).lower():
            raise HTTPException(
                status_code=400,
                detail="Cannot delete league with existing divisions. Delete divisions first.",
            ) from e
        raise HTTPException(status_code=500, detail=str(e)) from e


# Divisions CRUD
@app.post("/api/divisions")
def create_division(division: DivisionCreate, current_user: dict[str, Any] = Depends(require_admin)):
    """Create a new division (admin only)."""
    try:
        division_data = division.model_dump()
        result = league_dao.create_division(division_data)
        return result
    except Exception as e:
        logger.error(f"Error creating division: {e!s}", exc_info=True)
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.put("/api/divisions/{division_id}")
def update_division(
    request: Request,
    division_id: int,
    division: DivisionUpdate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update a division (admin only)."""
    try:
        division_data = division.model_dump(exclude_unset=True)
        result = league_dao.update_division(division_id, division_data)
        if not result:
            raise HTTPException(status_code=404, detail="Division not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating division: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/divisions/{division_id}")
def delete_division(division_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Delete a division (admin only)."""
    try:
        result = league_dao.delete_division(division_id)
        if not result:
            raise HTTPException(status_code=404, detail="Division not found")
        return {"message": "Division deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting division: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# Teams CRUD (update existing)
@app.put("/api/teams/{team_id}")
def update_team(
    request: Request,
    team_id: int,
    team: TeamUpdate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update a team (admin only)."""
    try:
        logger.info(f"Updating team {team_id}: name={team.name}, club_id={team.club_id}")
        result = team_dao.update_team(team_id, team.name, team.city, team.academy_team, team.club_id)
        if not result:
            raise HTTPException(status_code=404, detail="Team not found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating team: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/teams/{team_id}")
def delete_team(team_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Delete a team (admin only)."""
    try:
        result = team_dao.delete_team(team_id)
        if not result:
            raise HTTPException(status_code=404, detail="Team not found")
        return {"message": "Team deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting team: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/teams/{team_id}/match-types")
def get_team_match_type_participation(
    team_id: int,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Get a team's active per-age-group match-type participation (admin only).

    Returns [{match_type_id, age_group_id}] so the admin UI can render which
    match types are enabled for each of the team's age groups.
    """
    try:
        return team_dao.get_team_match_type_participation(team_id)
    except Exception as e:
        logger.error(f"Error retrieving team match type participation: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/teams/{team_id}/match-types")
def add_team_match_type_participation(
    team_id: int,
    mapping: TeamMatchTypeMapping,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Add a team's participation in a specific match type and age group (admin only)."""
    try:
        success = team_dao.add_team_match_type_participation(team_id, mapping.match_type_id, mapping.age_group_id)
        if success:
            return {"message": "Team match type participation added successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to add team match type participation")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding team match type participation: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/teams/{team_id}/match-types/{match_type_id}/{age_group_id}")
def remove_team_match_type_participation(
    team_id: int,
    match_type_id: int,
    age_group_id: int,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Remove a team's participation in a specific match type and age group (admin only)."""
    try:
        success = team_dao.remove_team_match_type_participation(team_id, match_type_id, age_group_id)
        if success:
            return {"message": "Team match type participation removed successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to remove team match type participation")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error removing team match type participation: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Club Endpoints ===


@app.get("/api/clubs")
def get_clubs(include_teams: bool = True, current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get all clubs.

    Args:
        include_teams: If true, enriches clubs with their teams list (default: true)

    Returns:
        List of clubs with optional team details
    """
    try:
        # Get all clubs from clubs table
        logger.info(f"/api/clubs: Calling get_all_clubs DAO with include_team_counts: {not include_teams}")
        clubs = club_dao.get_all_clubs(include_team_counts=not include_teams)
        logger.info(f"/api/clubs: Fetched {len(clubs)} clubs")

        if not include_teams:
            # Return clubs without team details (faster for dropdowns)
            return clubs

        # Enrich with team details if requested (batched)
        club_ids = [club["id"] for club in clubs]
        teams = team_dao.get_teams_by_club_ids(club_ids)
        teams_by_club_id: dict[int, list[dict]] = {}
        for team in teams:
            club_id = team.get("club_id")
            if club_id is None:
                continue
            teams_by_club_id.setdefault(club_id, []).append(team)

        enriched_clubs = []
        for club in clubs:
            club_teams = teams_by_club_id.get(club["id"], [])
            enriched_club = {
                **club,
                "teams": club_teams,
                "team_count": len(club_teams),
            }
            enriched_clubs.append(enriched_club)
            logger.debug(f"Club '{club.get('name')}' has {len(club_teams)} teams")

        return enriched_clubs
    except Exception as e:
        logger.error(f"Error fetching clubs: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/clubs/{club_id}")
def get_club(club_id: int, current_user: dict[str, Any] = Depends(get_current_user_required)):
    """Get a single club by ID."""
    try:
        clubs = club_dao.get_all_clubs()
        club = next((c for c in clubs if c["id"] == club_id), None)
        if not club:
            raise HTTPException(status_code=404, detail=f"Club with id {club_id} not found")
        return club
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching club: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/clubs/{club_id}/teams")
def get_club_teams(
    club_id: int,
    include_stats: bool = True,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get all teams for a specific club."""
    try:
        teams = (
            team_dao.get_club_teams(club_id, include_test=viewer_sees_test_content(current_user))
            if include_stats
            else team_dao.get_club_teams_basic(club_id)
        )
        if not teams:
            raise HTTPException(status_code=404, detail=f"Club with id {club_id} not found")

        return teams
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching club teams: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/clubs")
def create_club(club: Club, current_user: dict[str, Any] = Depends(require_admin)):
    """Create a new club, or return the existing club if one with the same name exists.

    Idempotent on the club's name (case-insensitive). A duplicate-name insert
    is recovered by looking up the existing row and returning it with HTTP 200
    instead of 409. This lets the load-tournament-matches skill (and any other
    caller) re-run safely without having to look up first.
    """
    try:
        new_club = club_dao.create_club(
            name=club.name,
            city=club.city,
            website=club.website,
            description=club.description,
            logo_url=club.logo_url,
            primary_color=club.primary_color,
            secondary_color=club.secondary_color,
            pro_academy=club.pro_academy,
        )
        logger.info(f"Created new club: {new_club['name']}")
        return new_club
    except Exception as e:
        error_str = str(e)

        # Idempotency: clubs.name is unique. If we hit that constraint, the
        # caller asked to create a club that's already there — fetch the
        # existing row and return it with 200 instead of 409.
        is_name_dup = "duplicate key value violates unique constraint" in error_str.lower() and (
            "clubs_name_unique" in error_str.lower() or "clubs_name_key" in error_str.lower()
        )
        if is_name_dup:
            existing = club_dao.get_club_by_name(club.name)
            if existing:
                logger.info(f"Returning existing club: {existing['name']} (id={existing['id']})")
                return existing
            # Should be unreachable, but fall through to the explicit 409 below.
            logger.error(f"Duplicate-name conflict for '{club.name}' but lookup found nothing")

        logger.error(f"Error creating club: {error_str}", exc_info=True)

        if "duplicate key value violates unique constraint" in error_str.lower():
            raise HTTPException(status_code=409, detail="A club with this information already exists.") from e

        raise HTTPException(status_code=500, detail="An unexpected error occurred while creating the club.") from e


@app.put("/api/clubs/{club_id}")
def update_club(club_id: int, club: Club, current_user: dict[str, Any] = Depends(require_admin)):
    """Update a club (admin only)."""
    try:
        updated_club = club_dao.update_club(
            club_id=club_id,
            name=club.name,
            city=club.city,
            website=club.website,
            description=club.description,
            logo_url=club.logo_url,
            primary_color=club.primary_color,
            secondary_color=club.secondary_color,
            pro_academy=club.pro_academy,
        )
        if not updated_club:
            raise HTTPException(status_code=404, detail=f"Club with id {club_id} not found")
        logger.info(f"Updated club: {updated_club['name']}")
        return updated_club
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating club: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


def _upload_logo_png_variants(storage, bucket: str, base_name: str, content: bytes) -> None:
    """Upload 64px/128px PNG size variants, preserving aspect ratio.

    The source is fit inside a transparent square canvas (centered) so
    non-square logos are not distorted. Share cards can then pull a small
    render without downsampling the full asset at render time.
    """
    from io import BytesIO

    from PIL import Image as PILImage

    base_img = PILImage.open(BytesIO(content)).convert("RGBA")
    for suffix, px in [("_sm", 64), ("_md", 128)]:
        thumb = base_img.copy()
        thumb.thumbnail((px, px), PILImage.LANCZOS)
        canvas = PILImage.new("RGBA", (px, px), (0, 0, 0, 0))
        canvas.paste(thumb, ((px - thumb.width) // 2, (px - thumb.height) // 2))
        buf = BytesIO()
        canvas.save(buf, "PNG")
        storage.from_(bucket).upload(
            f"{base_name}{suffix}.png",
            buf.getvalue(),
            file_options={"content-type": "image/png", "upsert": "true"},
        )


@app.post("/api/clubs/{club_id}/logo")
async def upload_club_logo(
    club_id: int,
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Upload a logo image for a club (admin only).

    Uploads the image to Supabase Storage and returns the public URL.
    Accepted formats: PNG, JPG/JPEG. Max size: 2MB.
    """
    # Validate file type
    allowed_types = ["image/png", "image/jpeg", "image/jpg"]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed types: PNG, JPG. Got: {file.content_type}",
        )

    # Read file content
    content = await file.read()

    # Validate file size (2MB max)
    max_size = 2 * 1024 * 1024  # 2MB
    if len(content) > max_size:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is 2MB. Got: {len(content) / 1024 / 1024:.2f}MB",
        )

    # Determine file extension
    ext = "png" if file.content_type == "image/png" else "jpg"
    file_path = f"{club_id}.{ext}"

    try:
        # Get the Supabase client from the DAO
        storage = match_dao.client.storage

        # Upload base image to club-logos bucket (upsert to overwrite existing)
        storage.from_("club-logos").upload(
            file_path, content, file_options={"content-type": file.content_type, "upsert": "true"}
        )

        # Generate and upload size variants (_sm=64px, _md=128px) for PNGs
        if ext == "png":
            _upload_logo_png_variants(storage, "club-logos", str(club_id), content)
            logger.info(f"Uploaded size variants for club {club_id}")

        # Get public URL (points to base image)
        # Versioned, so a replaced crest is not served from cache (SB-1898).
        public_url = versioned_url(storage.from_("club-logos").get_public_url(file_path), int(time.time()))

        # Update the club with the new logo URL
        updated_club = club_dao.update_club(club_id=club_id, logo_url=public_url)

        if not updated_club:
            raise HTTPException(status_code=404, detail=f"Club with id {club_id} not found")

        logger.info(f"Uploaded logo for club {club_id}: {public_url}")
        return {"logo_url": public_url, "club": updated_club}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading club logo: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to upload logo: {e!s}") from e


@app.delete("/api/clubs/{club_id}")
def delete_club(club_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Delete a club (admin only).

    Note: This will fail if there are teams still associated with this club.
    """
    try:
        success = club_dao.delete_club(club_id)
        if success:
            logger.info(f"Deleted club with id {club_id}")
            return {"message": "Club deleted successfully"}
        else:
            raise HTTPException(status_code=404, detail=f"Club with id {club_id} not found")
    except HTTPException:
        raise
    except Exception as e:
        error_str = str(e)
        logger.error(f"Error deleting club: {error_str}", exc_info=True)

        # Check if it's a foreign key constraint violation
        if "foreign key constraint" in error_str.lower() or "violates" in error_str.lower():
            raise HTTPException(
                status_code=409,
                detail="Cannot delete club because it has teams associated with it. Remove team associations first.",
            ) from e

        raise HTTPException(status_code=500, detail="An unexpected error occurred while deleting the club.") from e


@app.post("/api/admin/clubs/{from_id}/merge-into/{into_id}")
def merge_club_into(
    from_id: int,
    into_id: int,
    dry_run: bool = True,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Fold duplicate club `from_id` into `into_id` (SB-1822), admin only.

    Dry run by default. The target keeps its own crest and colours; the
    source's fill only the ones the target lacks.
    """
    if from_id == into_id:
        raise HTTPException(status_code=400, detail="Choose two different clubs")
    try:
        result = club_dao.merge_club(from_id, into_id, dry_run=dry_run)
    except Exception as e:
        raise _merge_http_error(e, "club") from e
    _log_incomplete_dry_run(result, "club", from_id, into_id)
    if not dry_run:
        logger.info(
            "Club merged",
            from_id=from_id,
            into_id=into_id,
            tables=result.get("tables"),
            copied=result.get("copied"),
            actor=current_user.get("username"),
        )
    return result


@app.get("/api/admin/clubs/logo-gaps")
def get_club_logo_gaps(
    season_id: int | None = None,
    include_all: bool = Query(False, alias="all"),
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Crest gaps without SQL (SB-1815), admin only.

    Teams with no club (so no crest at all), clubs with no logo, and clubs
    whose logo_url is hot-linked from somewhere other than our club-logos
    bucket. Scoped to teams that played in the season (default: current) and
    their clubs; `all=true` reports every team and club.
    """
    try:
        target = None
        if not include_all:
            target = season_id if season_id is not None else season_dao.get_current_season_id()
            if target is None:
                raise HTTPException(status_code=400, detail="No current season is set")
        return club_dao.logo_gaps(target)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error reading club logo gaps: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not read club logo gaps") from e


# Team Mappings CRUD
@app.post("/api/team-mappings")
def create_team_mapping(
    mapping: TeamMappingCreate,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Create a team mapping (admin, or a manager for a team they manage)."""
    try:
        # Managers can only add mappings to teams they manage (SB-1802)
        ensure_can_manage_team(current_user, mapping.team_id)

        result = team_dao.create_team_mapping(mapping.team_id, mapping.age_group_id, mapping.division_id)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating team mapping: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/team-mappings/{team_id}/{age_group_id}/{division_id}")
def delete_team_mapping(
    team_id: int,
    age_group_id: int,
    division_id: int,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Delete a team mapping (admin, or a manager for a team they manage)."""
    try:
        # Managers can only delete mappings from teams they manage (SB-1802)
        ensure_can_manage_team(current_user, team_id)

        result = team_dao.delete_team_mapping(team_id, age_group_id, division_id)
        if not result:
            raise HTTPException(status_code=404, detail="Team mapping not found")
        return {"message": "Team mapping deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting team mapping: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# Division guests: teams with no row in a table they play fixtures in (SB-1598)
@app.get("/api/admin/division-guests")
def list_division_guests(
    season_id: int | None = None,
    age_group_id: int | None = None,
    division_id: int | None = None,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """List guests, narrowed by whichever filters are given. None is an empty list."""
    try:
        return match_dao.list_division_guests(season_id, age_group_id, division_id)
    except Exception as e:
        logger.error(f"Error listing division guests: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not list division guests") from e


@app.post("/api/admin/division-guests")
def add_division_guest(
    guest: DivisionGuestCreate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Hide a team from one table. Its matches still count for its opponents."""
    try:
        return match_dao.add_division_guest(**guest.model_dump(), created_by=current_user.get("user_id"))
    except Exception as e:
        logger.error(f"Error adding division guest: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not add division guest") from e


@app.delete("/api/admin/division-guests/{guest_id}")
def remove_division_guest(
    guest_id: int,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Give a team its row back."""
    try:
        removed = match_dao.remove_division_guest(guest_id)
    except Exception as e:
        logger.error(f"Error removing division guest: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not remove division guest") from e
    if not removed:
        raise HTTPException(status_code=404, detail="Division guest not found")
    return {"message": "Division guest removed"}


# === Match-Scraper Integration Endpoints ===


@app.post("/api/matches/submit")
def submit_match_async(
    match_data: MatchSubmissionData,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """
    Submit match data for async processing via Celery.

    This endpoint queues match data to Celery workers for:
    - Validation
    - Team lookup
    - Duplicate detection
    - Database insertion

    Returns a task ID for tracking the processing status.

    Requires: admin, team-manager, or service account with manage_matches permission
    """
    try:
        # Import Celery task
        from celery_tasks.match_tasks import process_match_data

        # Log the submission
        user_identifier = current_user.get("username") or current_user.get("service_name", "unknown")
        logger.info(f"POST /api/matches/submit - User: {user_identifier}")
        logger.info(f"POST /api/matches/submit - Match: {match_data.home_team} vs {match_data.away_team}")

        # Convert Pydantic model to dict for Celery
        match_dict = match_data.model_dump()

        # Queue the task to Celery
        task = process_match_data.delay(match_dict)

        logger.info(f"Queued match processing task: {task.id}")

        return {
            "success": True,
            "message": "Match data queued for processing",
            "task_id": task.id,
            "status_url": f"/api/matches/task/{task.id}",
            "match": {
                "home_team": match_data.home_team,
                "away_team": match_data.away_team,
                "match_date": match_data.match_date,
            },
        }

    except Exception as e:
        logger.error(f"Error submitting match for async processing: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to queue match: {e!s}") from e


@app.get("/api/matches/task/{task_id}")
def get_task_status(task_id: str, current_user: dict[str, Any] = Depends(require_match_management_permission)):
    """
    Get the status of a queued match processing task.

    Returns:
    - state: PENDING, STARTED, SUCCESS, FAILURE, RETRY
    - result: Task result if completed successfully
    - error: Error message if failed
    """
    try:
        from celery.result import AsyncResult

        task = AsyncResult(task_id)

        response = {
            "task_id": task_id,
            "state": task.state,
            "ready": task.ready(),
        }

        if task.ready():
            if task.successful():
                response["result"] = task.result
                response["message"] = "Task completed successfully"
            else:
                response["error"] = str(task.info)
                response["message"] = "Task failed"
        else:
            response["message"] = "Task is still processing"

        return response

    except Exception as e:
        logger.error(f"Error retrieving task status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get task status: {e!s}") from e


@app.post("/api/match-scraper/matches")
async def add_or_update_scraped_match(
    request: Request,
    match: EnhancedMatch,
    external_match_id: str,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Add or update a match from match-scraper with intelligent duplicate handling."""
    try:
        logger.info(f"POST /api/match-scraper/matches - External Match ID: {external_match_id}")
        logger.info(f"POST /api/match-scraper/matches - Match data: {match.model_dump()}")

        # Validate division_id for competitions whose standings need one
        match_type = match_type_dao.get_match_type_by_id(match.match_type_id)
        require_division_for_competition(match_type, match.division_id)

        # Check if match already exists by external_match_id
        existing_match_response = await check_match(
            date=match.match_date,
            homeTeam=str(match.home_team_id),
            awayTeam=str(match.away_team_id),
            season_id=match.season_id,
            age_group_id=match.age_group_id,
            match_type_id=match.match_type_id,
            division_id=match.division_id,
            external_match_id=external_match_id,
        )

        if existing_match_response["exists"]:
            existing_match_id = existing_match_response["match_id"]
            logger.info(f"Updating existing match {existing_match_id} with external_match_id {external_match_id}")

            # Update existing match
            updated_match = match_dao.update_match(
                match_id=existing_match_id,
                home_team_id=match.home_team_id,
                away_team_id=match.away_team_id,
                match_date=match.match_date,
                home_score=match.home_score,
                away_score=match.away_score,
                season_id=match.season_id,
                age_group_id=match.age_group_id,
                match_type_id=match.match_type_id,
                division_id=match.division_id,
                updated_by=current_user.get("user_id"),  # Track scraper updates
            )

            if updated_match:
                return {
                    "message": "Match updated successfully",
                    "action": "updated",
                    "match_id": existing_match_id,
                    "external_match_id": external_match_id,
                }
            else:
                raise HTTPException(status_code=500, detail="Failed to update match")
        else:
            logger.info(f"Creating new match with external_match_id {external_match_id}")

            # Create new match with external_match_id
            success = match_dao.add_match_with_external_id(
                home_team_id=match.home_team_id,
                away_team_id=match.away_team_id,
                match_date=match.match_date,
                home_score=match.home_score,
                away_score=match.away_score,
                season_id=match.season_id,
                age_group_id=match.age_group_id,
                match_type_id=match.match_type_id,
                division_id=match.division_id,
                external_match_id=external_match_id,
                created_by=current_user.get("user_id"),  # Track scraper creation
                source="match-scraper",  # Mark as scraped data
            )

            if success:
                return {
                    "message": "Match created successfully",
                    "action": "created",
                    "external_match_id": external_match_id,
                }
            else:
                raise HTTPException(status_code=500, detail="Failed to create match")

    except Exception as e:
        logger.error(f"Error in match-scraper match endpoint: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# === Backward Compatibility Endpoints ===


@app.get("/api/check-match")
def check_match(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    date: str = Query(..., description="Match date"),
    homeTeam: str = Query(..., description="Home team id"),
    awayTeam: str = Query(..., description="Away team id"),
    season_id: int | None = None,
    age_group_id: int | None = None,
    match_type_id: int | None = None,
    division_id: int | None = None,
    external_match_id: str | None = None,
):
    """Does this fixture exist already? Teams are ids, and the age group decides which of two."""
    try:
        if external_match_id:
            match = match_dao.get_match_by_external_id(external_match_id)
            if match:
                return {"exists": True, "match_id": match["id"], "match": match, "match_type": "external_match_id"}

        if not (homeTeam.isdigit() and awayTeam.isdigit()):
            return {"exists": False}

        # Only that day's matches of the home side. Unfiltered, the read stops
        # at one response of the newest matches and misses the rest (SB-2264).
        same_day = match_dao.get_all_matches(
            team_id=int(homeTeam),
            start_date=date,
            end_date=date,
            include_test=viewer_sees_test_content(current_user),
            raise_on_error=True,
        )
        match = find_same_match(same_day, int(homeTeam), int(awayTeam), age_group_id)
        if not match:
            return {"exists": False}

        context = {
            "season_id": season_id,
            "age_group_id": age_group_id,
            "match_type_id": match_type_id,
            "division_id": division_id,
        }
        enhanced_match = all(value is None or match.get(field) == value for field, value in context.items())
        return {
            "exists": True,
            "match_id": match["id"],
            "match": match,
            "match_type": "enhanced_context" if enhanced_match else "basic_context",
            "enhanced_match": enhanced_match,
        }
    except Exception as e:
        logger.error(f"Error checking match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not check for an existing match") from e


# === Team Roster & Player Profile Endpoints ===


def _viewer_club_ids(current_user: dict[str, Any]) -> set[int]:
    """The clubs a viewer belongs to, from every source that can name one.

    Club managers and fans carry a club_id, team members a team_id. Players
    added through the squad manager have neither, only player_team_history.
    """
    club_ids = set()
    if current_user.get("club_id"):
        club_ids.add(current_user["club_id"])
    if current_user.get("team_id"):
        user_team = team_dao.get_team_by_id(current_user["team_id"])
        if user_team and user_team.get("club_id"):
            club_ids.add(user_team["club_id"])
    if not club_ids:
        for entry in player_dao.get_all_current_player_teams(current_user["user_id"]):
            club = (entry.get("team") or {}).get("club") or {}
            if club.get("id"):
                club_ids.add(club["id"])
    return club_ids


def _ensure_own_club(current_user: dict[str, Any], club_id: int | None) -> None:
    """403 unless the viewer belongs to this club. Admins browse any club (SB-793)."""
    if current_user.get("role") == "admin":
        return
    if club_id is None or club_id not in _viewer_club_ids(current_user):
        raise HTTPException(status_code=403, detail="You can only view teams in your own club")


@app.get("/api/clubs/{club_id}/my-club")
def get_my_club(club_id: int, current_user: dict[str, Any] = Depends(get_current_user_required)):
    """My Club's header and team picker (SB-2222): the club's teams by league and age group.

    Own club only, admins any. `squad_size` counts this season's squad, so the
    page can open where there is one. Rules: `my_club.team_options`.
    """
    _ensure_own_club(current_user, club_id)
    try:
        club = team_dao.get_my_club(club_id)
        if not club:
            raise HTTPException(status_code=404, detail="Club not found")
        season = season_dao.get_current_season()
        rows = team_dao.get_my_club_rows(club_id, season["id"] if season else None)
        return {
            "club": club,
            "season": {"id": season["id"], "name": season["name"]} if season else None,
            "teams": my_club.team_options(**rows),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error loading My Club for club {club_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load the club") from e


@app.get("/api/teams/{team_id}/squad")
def get_team_squad(
    team_id: int,
    age_group_id: int | None = Query(None, description="Only players in this age group"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """This season's squad for My Club (SB-2222): everyone, not only players with an account.

    Own club only, admins any: it names minors. First name and last initial,
    unless a player with an account chose a display name. `squad` is null when
    nobody has added one, which is not the same as a squad with no players.
    """
    team = team_dao.get_team_by_id(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    _ensure_own_club(current_user, team.get("club_id"))
    try:
        season = season_dao.get_current_season()
        roster = roster_dao.get_squad_rows(team_id, season["id"], age_group_id) if season else []
        accounts = player_dao.get_team_players(team_id, age_group_id)
        return {"team_id": team_id, "age_group_id": age_group_id, "squad": my_club.squad(roster, accounts) or None}
    except Exception as e:
        logger.error(f"Error loading squad for team {team_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load the squad") from e


@app.get("/api/teams/{team_id}/usual-lineup")
def get_usual_lineup(
    team_id: int,
    age_group_id: int | None = Query(None, description="Only matches and players in this age group"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Who starts most often in each position this season, for My Club (SB-2223).

    Own club only, admins any, like the squad it draws on. `lineup` is null when
    nobody has saved a lineup for a match that was played.
    """
    team = team_dao.get_team_by_id(team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    _ensure_own_club(current_user, team.get("club_id"))
    try:
        season = season_dao.get_current_season()
        if not season:
            return {"team_id": team_id, "age_group_id": age_group_id, "lineup": None}
        squad_ids = {p["id"] for p in roster_dao.get_squad_rows(team_id, season["id"], age_group_id)}
        rows = lineup_dao.get_played_lineups(team_id, season["id"], age_group_id)
        lineup = my_club.usual_lineup(rows, squad_ids)
        return {"team_id": team_id, "age_group_id": age_group_id, "lineup": lineup}
    except Exception as e:
        logger.error(f"Error loading the usual lineup for team {team_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load the usual lineup") from e


@app.get("/api/teams/{team_id}/players")
def get_team_players(
    team_id: int,
    age_group_id: int | None = Query(
        None,
        description=(
            "Optional age group filter (SB-68). When set, returns only "
            "players whose player_team_history.age_group_id matches. "
            "When omitted, returns the full team roster regardless of age."
        ),
    ),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """
    Get all players on a team for the team roster page.

    Players can view rosters for any team within their club.
    This allows browsing teammates across different age groups.

    Returns player data needed for player cards:
    - id, display_name, player_number, positions
    - photo fields (photo_1_url, etc.)
    - customization fields (overlay_style, colors)
    - social media handles
    """
    try:
        # Get the requested team's club_id
        requested_team = team_dao.get_team_by_id(team_id)
        if not requested_team:
            raise HTTPException(status_code=404, detail="Team not found")
        requested_club_id = requested_team.get("club_id")

        # Admins belong to no club, so the membership check below can never
        # pass for them — user_club_ids comes out empty and every team is
        # refused. They browse any squad by design (SB-793).
        is_admin = current_user.get("role") == "admin"

        # Skipped for admins: the result is never consulted, and it can cost an
        # extra query on every roster they open.
        user_club_ids = set() if is_admin else _viewer_club_ids(current_user)

        # Authorization: user must belong to a team in the same club
        if not is_admin and requested_club_id not in user_club_ids:
            raise HTTPException(status_code=403, detail="You can only view rosters for teams in your club")

        # Get team info with relationships
        team = team_dao.get_team_with_details(team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found")

        # Get players
        players = player_dao.get_team_players(team_id, age_group_id)

        return {"success": True, "team": team, "players": players}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting team players: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get team players") from e


# === Roster Management Endpoints (new players table) ===


@app.get("/api/teams/{team_id}/roster")
def get_team_roster(
    team_id: int,
    season_id: int = Query(..., description="Season ID"),
    age_group_id: int | None = Query(
        None,
        description=(
            "Optional age group filter (SB-68). When set, returns only "
            "players whose players.age_group_id matches. When omitted, "
            "returns the full team roster regardless of age."
        ),
    ),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """
    Get team roster from the players table.

    Returns roster entries with jersey numbers, names, and account status.
    Managers can view any team's roster for stat entry purposes.
    """
    try:
        # Verify team exists
        team = team_dao.get_team_by_id(team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found")

        # Get roster from players table
        roster = roster_dao.get_team_roster(team_id, season_id, age_group_id)

        return {
            "success": True,
            "team_id": team_id,
            "season_id": season_id,
            "age_group_id": age_group_id,
            "roster": roster,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting team roster: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get team squad") from e


@app.post("/api/teams/{team_id}/roster")
def create_roster_entry(
    team_id: int,
    player: RosterPlayerCreate,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """
    Add a single player to the team roster.

    Requires admin or team_manager role.
    Jersey number must be unique within the team/season.
    """
    try:
        ensure_can_manage_team(current_user, team_id)

        # Verify team exists
        team = team_dao.get_team_by_id(team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found")

        # Check if jersey number is already taken within the age group
        # (jerseys are unique per team/season/age group for umbrella teams)
        existing = roster_dao.get_player_by_jersey(
            team_id, player.season_id, player.jersey_number, age_group_id=player.age_group_id
        )
        if existing:
            scope = " in this age group" if player.age_group_id is not None else ""
            raise HTTPException(
                status_code=409,
                detail=f"Shirt number {player.jersey_number} is already taken{scope} for this season",
            )

        # Create roster entry
        created = roster_dao.create_player(
            team_id=team_id,
            season_id=player.season_id,
            jersey_number=player.jersey_number,
            first_name=player.first_name,
            last_name=player.last_name,
            positions=player.positions,
            created_by=current_user["user_id"],
            age_group_id=player.age_group_id,
        )

        if not created:
            raise HTTPException(status_code=500, detail="Failed to add player to squad")

        return {"success": True, "player": created}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating roster entry: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to add player to squad") from e


@app.post("/api/teams/{team_id}/roster/bulk")
def bulk_create_roster(
    team_id: int,
    data: BulkRosterCreate,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """
    Bulk create roster entries.

    Requires admin or team_manager role.
    Skips duplicates (existing jersey numbers).
    """
    try:
        ensure_can_manage_team(current_user, team_id)

        # Verify team exists
        team = team_dao.get_team_by_id(team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found")

        # Get existing roster to filter duplicates. Jerseys are unique per
        # (team, season, age group): scope the check to the import's age group
        # so umbrella teams can reuse numbers across squads.
        existing_roster = roster_dao.get_team_roster(team_id, data.season_id)
        existing_numbers = {p["jersey_number"] for p in existing_roster if p.get("age_group_id") == data.age_group_id}

        # Filter out duplicates
        new_players = [p.model_dump() for p in data.players if p.jersey_number not in existing_numbers]

        if not new_players:
            return {
                "success": True,
                "created": [],
                "created_count": 0,
                "skipped_count": len(data.players),
                "message": "All shirt numbers already exist in this age group",
            }

        # Bulk create
        created = roster_dao.bulk_create_players(
            team_id=team_id,
            season_id=data.season_id,
            players=new_players,
            created_by=current_user["user_id"],
            age_group_id=data.age_group_id,
        )

        return {
            "success": True,
            "created": created,
            "created_count": len(created),
            "skipped_count": len(data.players) - len(new_players),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error bulk creating roster: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to bulk create squad") from e


@app.patch("/api/teams/{team_id}/players/age-group")
def bulk_assign_player_age_group(
    team_id: int,
    data: BulkAgeGroupUpdate,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """
    Bulk-assign age_group_id to existing roster entries (SB-69).

    Existing players predate the players.age_group_id column (SB-68) and have it
    NULL, which makes the live-match lineup empty for every team. This lets a
    manager tag a team's roster with the right age group in one action.

    Requires admin or team_manager role. The write is scoped to the team and
    season, so foreign player_ids are silently skipped rather than updated.
    """
    try:
        ensure_can_manage_team(current_user, team_id)

        # Verify team exists
        team = team_dao.get_team_by_id(team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found")

        # Validate the age group exists (FK would reject anyway; this is a clean 400)
        valid_age_group_ids = {ag["id"] for ag in season_dao.get_all_age_groups()}
        if data.age_group_id not in valid_age_group_ids:
            raise HTTPException(status_code=400, detail="Invalid age_group_id")

        updated = roster_dao.bulk_update_age_group(
            team_id=team_id,
            season_id=data.season_id,
            player_ids=data.player_ids,
            age_group_id=data.age_group_id,
        )

        return {
            "success": True,
            "updated": updated,
            "updated_count": len(updated),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error bulk-assigning age group: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to assign age group") from e


@app.put("/api/teams/{team_id}/roster/{player_id}")
def update_roster_entry(
    team_id: int,
    player_id: int,
    data: RosterPlayerUpdate,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """
    Update a roster entry's name or positions.

    Requires admin or team_manager role.
    """
    try:
        ensure_can_manage_team(current_user, team_id)

        # Verify player exists and belongs to team
        player = roster_dao.get_player_by_id(player_id)
        if not player:
            raise HTTPException(status_code=404, detail="Player not found")
        if player["team_id"] != team_id:
            raise HTTPException(status_code=404, detail="Player not on this team")

        # Update
        updated = roster_dao.update_player(
            player_id=player_id,
            first_name=data.first_name,
            last_name=data.last_name,
            positions=data.positions,
        )

        if not updated:
            raise HTTPException(status_code=500, detail="Failed to update squad player")

        return {"success": True, "player": updated}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating roster entry: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update squad player") from e


@app.put("/api/teams/{team_id}/roster/{player_id}/number")
def update_jersey_number(
    team_id: int,
    player_id: int,
    data: JerseyNumberUpdate,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """
    Change a player's jersey number.

    Requires admin or team_manager role.
    New number must not already be taken.
    """
    try:
        ensure_can_manage_team(current_user, team_id)

        # Verify player exists and belongs to team
        player = roster_dao.get_player_by_id(player_id)
        if not player:
            raise HTTPException(status_code=404, detail="Player not found")
        if player["team_id"] != team_id:
            raise HTTPException(status_code=404, detail="Player not on this team")

        # Check if new number is available. Scope to the player's age group to
        # match the unique index (team, season, age group, jersey) - umbrella
        # teams reuse numbers across squads.
        existing = roster_dao.get_player_by_jersey(
            team_id, player["season_id"], data.new_number, age_group_id=player.get("age_group_id")
        )
        if existing and existing["id"] != player_id:
            raise HTTPException(status_code=409, detail=f"Shirt number {data.new_number} is already taken")

        # Update number
        updated = roster_dao.update_jersey_number(player_id, data.new_number)

        if not updated:
            raise HTTPException(status_code=500, detail="Failed to update shirt number")

        return {"success": True, "player": updated}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating jersey number: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update shirt number") from e


@app.post("/api/teams/{team_id}/roster/renumber")
def bulk_renumber_roster(
    team_id: int,
    data: BulkRenumberRequest,
    season_id: int = Query(..., description="Season ID"),
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """
    Bulk renumber players (for roster reshuffles).

    Requires admin or team_manager role.
    Handles swaps without constraint violations.
    """
    try:
        ensure_can_manage_team(current_user, team_id)

        # Verify team exists
        team = team_dao.get_team_by_id(team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found")

        # Verify all players exist and belong to team
        for change in data.changes:
            player = roster_dao.get_player_by_id(change.player_id)
            if not player:
                raise HTTPException(status_code=404, detail=f"Player {change.player_id} not found")
            if player["team_id"] != team_id:
                raise HTTPException(status_code=400, detail=f"Player {change.player_id} not on this team")

        # Perform bulk renumber
        success = roster_dao.bulk_renumber(
            team_id=team_id, season_id=season_id, changes=[c.model_dump() for c in data.changes]
        )

        if not success:
            raise HTTPException(status_code=500, detail="Failed to renumber squad")

        # Return updated roster
        roster = roster_dao.get_team_roster(team_id, season_id)

        return {"success": True, "roster": roster}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error renumbering roster: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to renumber squad") from e


@app.delete("/api/teams/{team_id}/roster/{player_id}")
def delete_roster_entry(
    team_id: int,
    player_id: int,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """
    Remove a player from the roster.

    Soft delete when the player has match history, hard delete when nothing
    references them (SB-809). The jersey number is reissuable either way.

    Requires admin or team_manager role.
    """
    try:
        ensure_can_manage_team(current_user, team_id)

        # Verify player exists and belongs to team
        player = roster_dao.get_player_by_id(player_id)
        if not player:
            raise HTTPException(status_code=404, detail="Player not found")
        if player["team_id"] != team_id:
            raise HTTPException(status_code=404, detail="Player not on this team")

        # Soft delete if the player has history, hard delete otherwise
        success = roster_dao.delete_player(player_id)

        if not success:
            raise HTTPException(status_code=500, detail="Failed to remove player from squad")

        return {"success": True, "message": "Player removed from squad"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting roster entry: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to remove player from squad") from e


# =============================================================================
# Player Stats Endpoints
# =============================================================================


@app.get("/api/roster/{player_id}/stats")
def get_player_stats(
    player_id: int,
    season_id: int = Query(..., description="Season ID for stats"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """
    Get aggregated stats for a roster player in a season.

    Returns games_played, games_started, total_minutes, total_goals.
    Logged-in only (SB-1768): MT is invite-only.

    Real users get totals excluding test matches (SB-591), admins and test
    users get everything.
    """
    try:
        # Verify player exists
        player = roster_dao.get_player_by_id(player_id)
        if not player:
            raise HTTPException(status_code=404, detail="Player not found")

        # Get season stats
        stats = player_stats_dao.get_player_season_stats(
            player_id, season_id, include_test=viewer_sees_test_content(current_user)
        )

        return {
            "player_id": player_id,
            "jersey_number": player.get("jersey_number"),
            "display_name": player.get("display_name"),
            "season_id": season_id,
            "stats": stats
            or {
                "games_played": 0,
                "games_started": 0,
                "total_minutes": 0,
                "total_goals": 0,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting player stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get player stats") from e


@app.get("/api/teams/{team_id}/stats")
def get_team_stats(
    team_id: int,
    season_id: int = Query(..., description="Season ID for stats"),
    # Repeatable (SB-1599): ?match_type_id=1&match_type_id=2 totals League +
    # Flex. A single value behaves exactly as before.
    match_type_id: list[int] | None = Query(
        None, description="Restrict to a competition; repeat to combine; omit for all"
    ),
    age_group_id: int | None = Query(None, description="Restrict to players in one age group; omit for all"),
    rated_tournaments: bool = Query(
        False,
        description="Add tournaments flagged counts_for_power_rating to match_type_id; alone, only those tournaments",
    ),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """
    Get aggregated stats for all players on a team in a season.

    Returns list of players with their stats, sorted by goals (descending).
    Logged-in only (SB-1768): it names players, and MT is invite-only.

    Test matches never inflate a real player's totals for real users (SB-591).

    match_type_id narrows to a competition (SB-433) — a squad leaderboard that
    silently mixes friendlies into league totals is not comparable with the
    league table beside it. Repeat it to total several, e.g. League + Flex
    (SB-1599).

    age_group_id narrows a multi-age team (e.g. a Homegrown squad mapped to
    U13-U15) to one age group's players, matching the roster filter (SB-1258).

    rated_tournaments adds the MLS NEXT events (tournaments flagged
    counts_for_power_rating: Fest, GA Cup, ...) to the match types asked for.
    Without match_type_id it returns those tournaments only (SB-2200).
    """
    try:
        # Verify team exists
        team = team_dao.get_team_by_id(team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found")

        # One id stays a plain int so existing callers see the same response and
        # cache key; several are sorted so 1,2 and 2,1 share a cache entry.
        match_types: int | list[int] | None = None
        if match_type_id:
            match_types = match_type_id[0] if len(match_type_id) == 1 else sorted(set(match_type_id))

        # Get team stats
        stats = player_stats_dao.get_team_stats(
            team_id,
            season_id,
            include_test=viewer_sees_test_content(current_user),
            match_type_id=match_types,
            age_group_id=age_group_id,
            rated_tournaments=rated_tournaments,
        )

        return {
            "team_id": team_id,
            "team_name": team.get("name"),
            "season_id": season_id,
            "match_type_id": match_types,
            "age_group_id": age_group_id,
            "rated_tournaments": rated_tournaments,
            "players": stats,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting team stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get team stats") from e


@app.get("/api/me/player-stats")
def get_my_player_stats(
    season_id: int = Query(..., description="Season ID for stats"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """
    Get the current user's individual player stats for a season.

    Looks up the player record linked to the user's profile
    and returns their aggregated stats for the specified season.

    Returns:
        - player_id: The roster entry ID
        - jersey_number: Player's jersey number
        - season_id: The season these stats are for
        - stats: games_played, games_started, total_minutes, total_goals
        - linked: Whether the user has a linked player record
    """
    try:
        user_id = current_user["user_id"]

        # Find player record linked to this user
        player = roster_dao.get_player_by_user_profile_id(user_id)

        if not player:
            # User has no linked player record - return empty stats
            return {
                "player_id": None,
                "jersey_number": None,
                "display_name": None,
                "season_id": season_id,
                "stats": {
                    "games_played": 0,
                    "games_started": 0,
                    "total_minutes": 0,
                    "total_goals": 0,
                },
                "linked": False,
            }

        player_id = player["id"]

        # Get season stats
        stats = player_stats_dao.get_player_season_stats(player_id, season_id)

        return {
            "player_id": player_id,
            "jersey_number": player.get("jersey_number"),
            "display_name": player.get("display_name"),
            "season_id": season_id,
            "stats": stats
            or {
                "games_played": 0,
                "games_started": 0,
                "total_minutes": 0,
                "total_goals": 0,
            },
            "linked": True,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting my player stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get player stats") from e


@app.get("/api/players/{user_id}/profile")
def get_player_profile(user_id: str, current_user: dict[str, Any] = Depends(get_current_user_required)):
    """
    Get a specific player's full profile for the player detail view.

    Players can view profiles of anyone in their club.
    This allows browsing teammates across different age groups.

    Returns full profile data including:
    - Profile info (display_name, number, positions)
    - Photos and customization
    - Social media handles
    - Team info
    - Recent games (player's team matches)
    """
    try:
        # Get the target player's profile first
        target_profile = player_dao.get_user_profile_with_relationships(user_id)
        if not target_profile:
            raise HTTPException(status_code=404, detail="Player not found")

        # Allow viewing own profile
        if user_id == current_user["user_id"]:
            pass  # No authorization check needed
        else:
            # Get target player's teams and club IDs
            target_teams = player_dao.get_all_current_player_teams(user_id)
            target_club_ids = set()
            for team_entry in target_teams:
                team_data = team_entry.get("team", {})
                club_data = team_data.get("club", {})
                if club_data and club_data.get("id"):
                    target_club_ids.add(club_data["id"])

            # The viewer's clubs, from every source that can establish one.
            #
            # This used to read player_team_history alone, which meant it
            # authorized almost nobody: 32 of 33 accounts have no history rows.
            # Club managers and fans carry club_id and never appear in that
            # table, team managers carry team_id, and admins carry neither — so
            # the intersection below was empty and the endpoint refused
            # everyone except the one account with history, plus self-views
            # (SB-797). Mirrors the resolution in get_team_players.
            user_club_ids = set()

            if current_user.get("club_id"):
                user_club_ids.add(current_user["club_id"])

            if current_user.get("team_id"):
                viewer_team = team_dao.get_team_by_id(current_user["team_id"])
                if viewer_team and viewer_team.get("club_id"):
                    user_club_ids.add(viewer_team["club_id"])

            if not user_club_ids:
                user_teams = player_dao.get_all_current_player_teams(current_user["user_id"])
                for team_entry in user_teams:
                    team_data = team_entry.get("team", {})
                    club_data = team_data.get("club", {})
                    if club_data and club_data.get("id"):
                        user_club_ids.add(club_data["id"])

            # Admins belong to no club, so no intersection can ever succeed for
            # them. They browse any profile by design.
            is_admin = current_user.get("role") == "admin"

            # Authorization: must share at least one club
            if not is_admin and not (user_club_ids & target_club_ids):
                raise HTTPException(status_code=403, detail="You can only view profiles of players in your club")

        target_team_id = target_profile.get("team_id")

        # Get recent games for the player's team (if they have a team)
        recent_games = []
        if target_team_id:
            try:
                # Get matches for the team (already sorted by date desc, take first 5)
                matches = match_dao.get_matches_by_team(target_team_id)[:5]
                for match in matches:
                    recent_games.append(
                        {
                            "id": match.get("id"),
                            "match_date": match.get("match_date"),
                            "home_team": match.get("home_team"),
                            "away_team": match.get("away_team"),
                            "home_score": match.get("home_score"),
                            "away_score": match.get("away_score"),
                            "status": match.get("status"),
                        }
                    )
            except Exception as e:
                logger.warning(f"Could not fetch recent games: {e}")

        return {
            "success": True,
            "player": {
                "id": target_profile.get("id"),
                "display_name": target_profile.get("display_name"),
                "player_number": target_profile.get("player_number"),
                "positions": target_profile.get("positions"),
                # Photo fields
                "photo_1_url": target_profile.get("photo_1_url"),
                "photo_2_url": target_profile.get("photo_2_url"),
                "photo_3_url": target_profile.get("photo_3_url"),
                "profile_photo_slot": target_profile.get("profile_photo_slot"),
                # Customization
                "overlay_style": target_profile.get("overlay_style"),
                "primary_color": target_profile.get("primary_color"),
                "text_color": target_profile.get("text_color"),
                "accent_color": target_profile.get("accent_color"),
                # Social media
                "instagram_handle": target_profile.get("instagram_handle"),
                "snapchat_handle": target_profile.get("snapchat_handle"),
                "tiktok_handle": target_profile.get("tiktok_handle"),
                # Team info
                "team": target_profile.get("team"),
                "club": target_profile.get("club"),
            },
            "recent_games": recent_games,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting player profile: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get player profile") from e


# =============================================================================
# Playoff Bracket Endpoints
# =============================================================================


@app.get("/api/playoffs/bracket")
def get_playoff_bracket(
    current_user: dict[str, Any] = Depends(get_current_user_required),
    league_id: int = Query(..., description="League ID"),
    season_id: int = Query(..., description="Season ID"),
    age_group_id: int = Query(..., description="Age group ID"),
):
    """Get playoff bracket for a league/season/age group."""
    try:
        bracket = playoff_dao.get_bracket(league_id, season_id, age_group_id)
        return bracket
    except Exception as e:
        logger.error(f"Error fetching playoff bracket: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/playoffs/advance")
def advance_playoff_winner_by_manager(
    request: AdvanceWinnerRequest,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Advance the winner of a completed bracket slot to the next round.

    Team managers can advance when their team is the winner.
    Club managers can advance when any team in their club is the winner.
    Admins can advance any slot.
    """
    try:
        # Get slot with match data to verify permissions
        slot_response = (
            match_dao.client.table("playoff_bracket_slots")
            .select("*, match:matches(id, home_team_id, away_team_id, home_score, away_score, match_status)")
            .eq("id", request.slot_id)
            .execute()
        )
        if not slot_response.data:
            raise HTTPException(status_code=404, detail=f"Slot {request.slot_id} not found")

        slot = slot_response.data[0]
        match = slot.get("match")
        if not match:
            raise HTTPException(status_code=400, detail=f"Slot {request.slot_id} has no linked match")

        home_team_id = match.get("home_team_id")
        away_team_id = match.get("away_team_id")

        # Check if user can edit this match (team manager for their team, club manager for their club)
        if not auth_manager.can_edit_match(current_user, home_team_id, away_team_id):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        # For non-admins, verify their team is the winner (not just a participant)
        if current_user.get("role") != "admin":
            if match.get("match_status") not in ("completed", "forfeit"):
                raise HTTPException(status_code=400, detail="Match is not completed yet")
            if match.get("home_score") is None or match.get("away_score") is None:
                raise HTTPException(status_code=400, detail="Match has no scores")
            if match["home_score"] == match["away_score"]:
                raise HTTPException(status_code=400, detail="Match is level - admin must resolve")

            # Determine the winner
            winner_team_id = home_team_id if match["home_score"] > match["away_score"] else away_team_id

            # Check if user's team is the winner
            user_team_id = current_user.get("team_id")
            user_club_id = current_user.get("club_id")
            role = current_user.get("role")

            user_is_winner = False
            if role == "team-manager" and user_team_id == winner_team_id:
                user_is_winner = True
            elif role == "club_manager" and user_club_id:
                # Check if winner team belongs to user's club
                winner_club_id = auth_manager._get_team_club_id(winner_team_id)
                if winner_club_id == user_club_id:
                    user_is_winner = True

            if not user_is_winner:
                raise HTTPException(status_code=403, detail="Only the winning team's manager can advance the winner")

        # All checks passed, advance the winner
        result = playoff_dao.advance_winner(request.slot_id)
        return result
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error advancing playoff winner: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/playoffs/forfeit")
def forfeit_playoff_match_by_manager(
    request: ForfeitMatchRequest,
    current_user: dict[str, Any] = Depends(require_team_manager_or_admin),
):
    """Declare a forfeit on a playoff match.

    Team managers can forfeit their own team.
    Club managers can forfeit teams in their club.
    Admins can forfeit any team.
    """
    try:
        # Get slot with match data to verify permissions
        slot_response = (
            match_dao.client.table("playoff_bracket_slots")
            .select("*, match:matches(id, home_team_id, away_team_id, match_status)")
            .eq("id", request.slot_id)
            .execute()
        )
        if not slot_response.data:
            raise HTTPException(status_code=404, detail=f"Slot {request.slot_id} not found")

        slot = slot_response.data[0]
        match = slot.get("match")
        if not match:
            raise HTTPException(status_code=400, detail=f"Slot {request.slot_id} has no linked match")

        home_team_id = match.get("home_team_id")
        away_team_id = match.get("away_team_id")

        # Check if user can edit this match
        if not auth_manager.can_edit_match(current_user, home_team_id, away_team_id):
            raise HTTPException(status_code=403, detail="You don't have permission to manage this match")

        # For non-admins, verify the forfeit_team_id is their own team
        if current_user.get("role") != "admin":
            user_team_id = current_user.get("team_id")
            user_club_id = current_user.get("club_id")
            role = current_user.get("role")

            can_forfeit = False
            if role == "team-manager" and user_team_id == request.forfeit_team_id:
                can_forfeit = True
            elif role == "club_manager" and user_club_id:
                forfeit_club_id = auth_manager._get_team_club_id(request.forfeit_team_id)
                if forfeit_club_id == user_club_id:
                    can_forfeit = True

            if not can_forfeit:
                raise HTTPException(status_code=403, detail="You can only forfeit your own team")

        result = playoff_dao.forfeit_match(request.slot_id, request.forfeit_team_id)
        return result or {"message": "Forfeit recorded (final match)"}
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error forfeiting playoff match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/admin/playoffs/forfeit")
def forfeit_playoff_match(
    request: ForfeitMatchRequest,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Declare a forfeit on a playoff match (admin only)."""
    try:
        result = playoff_dao.forfeit_match(request.slot_id, request.forfeit_team_id)
        return result or {"message": "Forfeit recorded (final match)"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error forfeiting playoff match: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/admin/playoffs/generate")
def generate_playoff_bracket(
    request: GenerateBracketRequest,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Generate configurable playoff brackets from current standings (admin only).

    Creates bracket slots and QF matches for each configured tier.
    Tier names and start date are configurable.
    """
    try:
        # Get standings for both divisions
        standings_a = match_dao.get_league_table(
            season_id=request.season_id,
            age_group_id=request.age_group_id,
            division_id=request.division_a_id,
            match_type="League",
        )
        standings_b = match_dao.get_league_table(
            season_id=request.season_id,
            age_group_id=request.age_group_id,
            division_id=request.division_b_id,
            match_type="League",
        )

        # Convert tier configs to dict format for DAO
        tiers = [
            {
                "name": tier.name,
                "start_position": tier.start_position,
                "end_position": tier.end_position,
            }
            for tier in request.tiers
        ]

        bracket = playoff_dao.generate_bracket(
            league_id=request.league_id,
            season_id=request.season_id,
            age_group_id=request.age_group_id,
            standings_a=standings_a,
            standings_b=standings_b,
            division_a_id=request.division_a_id,
            division_b_id=request.division_b_id,
            start_date=request.start_date,
            tiers=tiers,
        )
        return bracket
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error generating playoff bracket: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/admin/playoffs/advance")
def advance_playoff_winner(
    request: AdvanceWinnerRequest,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Advance the winner of a completed bracket slot to the next round (admin only)."""
    try:
        result = playoff_dao.advance_winner(request.slot_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error advancing playoff winner: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/admin/playoffs/bracket")
def delete_playoff_bracket(
    current_user: dict[str, Any] = Depends(require_admin),
    league_id: int = Query(..., description="League ID"),
    season_id: int = Query(..., description="Season ID"),
    age_group_id: int = Query(..., description="Age group ID"),
):
    """Delete an entire playoff bracket and its matches (admin only)."""
    try:
        deleted = playoff_dao.delete_bracket(league_id, season_id, age_group_id)
        if deleted == 0:
            raise HTTPException(
                status_code=404,
                detail="No bracket found for this league/season/age group",
            )
        return {"message": "Bracket deleted successfully", "slots_deleted": deleted}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting playoff bracket: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# =============================================================================
# Goals Management Endpoints (Admin)
# =============================================================================


@app.get("/api/admin/goals")
def get_goal_events(
    current_user: dict[str, Any] = Depends(require_match_management_permission),
    season_id: int | None = Query(None, description="Filter by season"),
    age_group_id: int | None = Query(None, description="Filter by age group"),
    match_type_id: int | None = Query(None, description="Filter by match type"),
    team_id: int | None = Query(None, description="Filter by scoring team"),
    limit: int = Query(100, le=500, description="Maximum results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
):
    """List goal events with match context for admin management."""
    try:
        goals = match_event_dao.get_goal_events(
            season_id=season_id,
            age_group_id=age_group_id,
            match_type_id=match_type_id,
            team_id=team_id,
            limit=limit,
            offset=offset,
        )
        return goals
    except Exception as e:
        logger.error(f"Error getting goal events: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.patch("/api/admin/goals/{event_id}")
def update_goal_event(
    event_id: int,
    update: GoalEventUpdate,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Update a goal event's time or player (admin corrections).

    If player_id changes, adjusts both old and new player stats.
    """
    try:
        # Get the existing event
        event = match_event_dao.get_event_by_id(event_id)
        if not event:
            raise HTTPException(status_code=404, detail="Event not found")
        if event.get("event_type") != "goal":
            raise HTTPException(status_code=400, detail="Event is not a goal")
        if event.get("is_deleted"):
            raise HTTPException(status_code=400, detail="Cannot update a deleted event")

        match_id = event["match_id"]

        # If player_id is changing, adjust player stats
        old_player_id = event.get("player_id")
        new_player_id = update.player_id
        if new_player_id is not None and old_player_id != new_player_id:
            # Decrement old player's goals
            if old_player_id:
                player_stats_dao.decrement_goals(old_player_id, match_id)
            # Increment new player's goals
            player_stats_dao.increment_goals(new_player_id, match_id)

        # If assist_player_id is changing, adjust assist stats and resolve name.
        #
        # An explicit null means "clear the assist", which `is not None` cannot
        # express — so distinguish a field that was sent from one that was
        # omitted. Without this an assist could be added and changed but never
        # removed, which is the one correction a mis-tap actually needs (SB-432).
        assist_player_name = None
        clear_assist = False
        old_assist_id = event.get("assist_player_id")
        new_assist_id = update.assist_player_id
        assist_sent = "assist_player_id" in update.model_fields_set

        if assist_sent and new_assist_id is None:
            clear_assist = True
            if old_assist_id:
                player_stats_dao.decrement_assists(old_assist_id, match_id)
        elif new_assist_id is not None and old_assist_id != new_assist_id:
            # The same rules the create path enforces (app.py:3308-3318). Editing
            # must not be able to reach a state a new goal would be rejected for.
            scorer_id = new_player_id if new_player_id is not None else old_player_id
            if scorer_id is not None and new_assist_id == scorer_id:
                raise HTTPException(status_code=400, detail="Assist player cannot be the goal scorer")
            assist_player = roster_dao.get_player_by_id(new_assist_id)
            if not assist_player:
                raise HTTPException(status_code=400, detail="Assist player not found")
            if event.get("team_id") is not None and assist_player["team_id"] != event["team_id"]:
                raise HTTPException(status_code=400, detail="Assist player must be on the scoring team")
            assist_player_name = assist_player.get("display_name", f"#{assist_player['jersey_number']}")
            if old_assist_id:
                player_stats_dao.decrement_assists(old_assist_id, match_id)
            player_stats_dao.increment_assists(new_assist_id, match_id)

        # Build update kwargs (only pass non-None fields)
        update_kwargs = {}
        if update.match_minute is not None:
            update_kwargs["match_minute"] = update.match_minute
        if update.extra_time is not None:
            update_kwargs["extra_time"] = update.extra_time
        if update.player_name is not None:
            update_kwargs["player_name"] = update.player_name
        if update.player_id is not None:
            update_kwargs["player_id"] = update.player_id
        if update.assist_player_id is not None:
            update_kwargs["assist_player_id"] = update.assist_player_id
        if assist_player_name is not None:
            update_kwargs["assist_player_name"] = assist_player_name
        if clear_assist:
            # A flag, not a null id: the DAO treats None as "leave unchanged",
            # and both columns have to go together or the denormalized name
            # outlives the id it described and the timeline renders a phantom.
            update_kwargs["clear_assist"] = True

        updated = match_event_dao.update_event(event_id, **update_kwargs)
        if not updated:
            raise HTTPException(status_code=500, detail="Failed to update event")

        return updated
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating goal event: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# =============================================================================
# Cache Management Endpoints (Admin Only)
# =============================================================================


@app.get("/api/admin/cache")
def get_cache_stats(current_user: dict[str, Any] = Depends(require_admin)):
    """Get cache statistics and keys grouped by type (admin only)."""
    from dao.base_dao import get_redis_client

    redis_client = get_redis_client()
    if not redis_client:
        return {
            "enabled": False,
            "message": "Cache is disabled or Redis unavailable",
            "groups": {},
        }

    try:
        # Get all cache keys
        all_keys = list(redis_client.scan_iter(match="mt:dao:*", count=1000))

        # Group by type
        groups = {}
        for key in all_keys:
            # Key format: mt:dao:TYPE:...
            parts = key.split(":")
            cache_type = parts[2] if len(parts) >= 3 else "other"

            if cache_type not in groups:
                groups[cache_type] = {"count": 0, "keys": []}
            groups[cache_type]["count"] += 1
            groups[cache_type]["keys"].append(key)

        return {
            "enabled": True,
            "total_keys": len(all_keys),
            "groups": groups,
        }
    except Exception as e:
        logger.error(f"Error getting cache stats: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


class TeamReconcileRequest(BaseModel):
    """Names to check against MT, from a feed about to be loaded."""

    names: list[str] = Field(..., min_length=1, max_length=500)
    league: str | None = Field(
        None,
        description="League name as the feed spells it. Scopes alias resolution — "
        "the same string can point at different teams in different leagues.",
    )


@app.post("/api/teams/reconcile")
def reconcile_team_names(
    request: TeamReconcileRequest,
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Report which team names MT already knows. Creates nothing (SB-823).

    Lets a load be dry-run before it writes. The failure this prevents is not a
    crash: on the tournament path an unknown name silently CREATES a
    lightweight team, which is how a duplicate IFA appeared and had to be
    merged back by hand.

    Per name: `known` (matches teams.name), `alias` (resolved via team_aliases
    to a different canonical name) or `unknown`, with near-matches for the
    unknowns.

    Deliberately does not guess whether an unknown name is a rename or a new
    club. That is a human judgement — the evidence that "Red Bull New York"
    was a rename was its crest still being served from
    kitman.imgix.net/newyorkredbulls/, which no string comparison would think
    to check. This surfaces the candidates; a person decides, and the decision
    becomes an alias so the next run does not re-ask.

    Open to service accounts with manage_matches so match-scraper can call it,
    matching the auth on the match-submission endpoints.
    """
    try:
        league_id = None
        if request.league:
            league_record = league_dao.get_league_by_name(request.league)
            if league_record:
                league_id = league_record["id"]
            else:
                logger.warning("Reconcile: unknown league, alias resolution unscoped", league=request.league)

        results = team_dao.reconcile_names(request.names, league_id=league_id)
        counts = Counter(r["status"] for r in results)
        return {
            "results": results,
            "summary": {
                "total": len(results),
                "known": counts.get("known", 0),
                "alias": counts.get("alias", 0),
                "unknown": counts.get("unknown", 0),
            },
        }
    except Exception as e:
        logger.error(f"Error reconciling team names: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not reconcile team names") from e


# The stale hint for open ingest failures lives with the ingest tool logic, which
# mt-mcp's admin tools share (SB-1304).
from mt_tools.ingest import (
    DEFAULT_INGEST_FAILURE_STALE_AFTER_DAYS,  # noqa: F401  (re-exported for callers and tests)
    ingest_failure_stale_after_days,
)
from mt_tools.ingest import last_seen_before as _last_seen_before


@app.get("/api/admin/ingest-failures")
def get_ingest_failures(
    since: str | None = None,
    limit: int = 200,
    kind: str | None = None,
    include_conflicts: bool = False,
    current_user: dict[str, Any] = Depends(require_admin_or_service_account),
):
    """Names the match ingest could not resolve, newest first (SB-829).

    One row per distinct name, with the number of matches it cost — not one
    row per dropped match.

    Open to service accounts as well as admins because match-scraper reads it
    at the end of a run: its own report counts RabbitMQ publish errors, which
    succeed whether or not missing-table went on to accept the match. Without
    this endpoint a run that landed nothing still reports as green.

    Args:
        since: ISO 8601 timestamp; returns only names seen since then. A
            scraper run passes the time it started, so it reports what this
            run cost rather than every name that has ever been wrong.
        limit: Maximum rows (default 200).
        kind: Comma-separated kinds to return only those, e.g.
            "score_locked,scraped_overrode_manual" for the conflicts alone.
        include_conflicts: Return every kind. Without it, or `kind`, the
            conflict kinds (SB-1787) are left out: they are not dropped
            matches, and match-scraper reports `match_count` over this list
            as "rejected by MT".

    Each row carries `stale`: true when it has not been seen for
    `stale_after_days`. That is a hint for de-emphasising a row, not a
    judgement that it is fixed — a name fixed at the *sender* looks identical
    to one that simply was not scraped this week. Closing a row is a person's
    call: PATCH /api/admin/ingest-failures/{id}.
    """
    try:
        kinds = [k.strip() for k in kind.split(",") if k.strip()] if kind else None
        failures = ingest_failures_dao.open_failures(
            since=since, limit=limit, kinds=kinds, include_conflicts=include_conflicts
        )
        stale_after = ingest_failure_stale_after_days()
        cutoff = datetime.now(UTC) - timedelta(days=stale_after)

        for failure in failures:
            failure["stale"] = _last_seen_before(failure.get("last_seen"), cutoff)

        stale = [f for f in failures if f["stale"]]
        return {
            "failures": failures,
            "count": len(failures),
            # A conflict row (SB-1787) cost no match: it landed, or was held.
            "matches_dropped": sum(f.get("match_count", 0) for f in failures if f.get("kind") not in CONFLICT_KINDS),
            "stale_count": len(stale),
            "stale_after_days": stale_after,
            "since": since,
        }
    except Exception as e:
        logger.error(f"Error reading ingest failures: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not read ingest failures") from e


class IngestFailureResolve(BaseModel):
    """Why a person is closing an ingest failure."""

    note: str | None = Field(
        None,
        max_length=500,
        description='Why it was closed. "Fixed at the sender" and "not a real team" are different outcomes.',
    )


@app.patch("/api/admin/ingest-failures/{failure_id}")
def resolve_ingest_failure(
    failure_id: int,
    body: IngestFailureResolve | None = None,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Close an ingest failure by hand (SB-845).

    The automatic resolve fires when the same name later resolves, which is the
    right answer when the fix was to teach MT about the name. It cannot help
    when the fix was to stop *sending* it: that string is never submitted again,
    nothing triggers the resolve, and the row is reported on every future run as
    a problem that no longer exists.

    Admin only, not service accounts — this is a human deciding that a name is
    no longer a problem, and the decision is recorded rather than the row being
    deleted.
    """
    try:
        row = ingest_failures_dao.resolve_by_id(
            failure_id,
            resolved_by=current_user.get("user_id"),
            note=(body.note if body else None),
        )
        if row is None:
            raise HTTPException(status_code=404, detail=f"No ingest failure with id {failure_id}")
        return row
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resolving ingest failure: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not resolve ingest failure") from e


# Reviewed bulk creation of a tournament's teams and aliases (SB-1763). Ingest
# calls neither endpoint: a team is only created from a plan a person has read.
from dao.ingest_plan import PlanInputError
from dao.ingest_plan_dao import IngestPlanDAO, PlanDatabaseError

ingest_plan_dao = IngestPlanDAO(
    db_conn_holder_obj, team_dao=team_dao, club_dao=club_dao, ingest_failures_dao=ingest_failures_dao
)


class IngestPlanRequest(BaseModel):
    """The names a tournament uses, and optionally where each team plays its league."""

    teams: list[dict[str, Any]] = Field(
        ...,
        min_length=1,
        max_length=20000,
        description="Scraper messages (home_team, away_team, age_group, league, competition) "
        "or {name, age_group, league} entries.",
    )
    brackets: list[dict[str, Any]] | None = Field(
        None,
        max_length=5000,
        description="League standings brackets: {league, conference, age_group, teams: [names]}.",
    )


@app.post("/api/admin/ingest-plan")
def plan_ingest(
    request: IngestPlanRequest,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """What a tournament's team names resolve to, and what would fix the rest (SB-1763).

    Read-only — a POST only because the input is large. Each name is put
    through the resolver ingest uses, so "resolved" here is what ingest will
    do. Returns `{plan_id, database, report, actions}`; every action is
    `proposed` or `needs_review`, and none is applied until a reviewer marks
    it `approved` and sends the plan to POST /api/admin/ingest-plan/apply.
    `database` is a fingerprint of the database planned against, which apply
    requires back.
    """
    try:
        return ingest_plan_dao.plan(request.teams, request.brackets)
    except PlanInputError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error building ingest plan: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not build the ingest plan") from e


class IngestPlanApplyRequest(BaseModel):
    """A reviewed plan: only actions whose status is `approved` are applied."""

    plan_id: str = Field(..., min_length=1, max_length=100)
    database: str | None = Field(
        None,
        max_length=64,
        description="The plan's database fingerprint, as the planning endpoint returned it. "
        "Optional only so that leaving it out is refused with a reason.",
    )
    actions: list[dict[str, Any]] = Field(..., max_length=5000)
    dry_run: bool = Field(False, description="Make every check and report what would be written; write nothing.")


@app.post("/api/admin/ingest-plan/apply")
def apply_ingest_plan(
    request: IngestPlanApplyRequest,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Ensure the approved actions of a reviewed ingest plan (SB-1763).

    Admin only, not service accounts: this creates teams, and the approval is
    a person's. Idempotent — each action is re-checked against the database as
    it is now and reported on its own as `applied`, `already_applied`,
    `refused` (its precondition no longer holds, or it would duplicate a team
    name), `skipped` (not approved) or `failed`; one refusal does not stop the
    rest. An action that wrote anything reports the ids it created. Afterwards
    the teams cache is cleared and the open `team` ingest failures for the
    names applied are closed, if they now resolve, with the plan named.

    A plan made against another database — or carrying no fingerprint — is
    409 for the whole request, a dry run included, before any action is read:
    its team and club ids name different rows here.
    """
    try:
        return ingest_plan_dao.apply(
            request.plan_id,
            request.actions,
            database=request.database,
            dry_run=request.dry_run,
            user_id=current_user.get("user_id"),
        )
    except PlanDatabaseError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error applying ingest plan: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not apply the ingest plan") from e


# "What MT couldn't answer" (SB-1308) lives with the admin tool logic in mt_tools.
from mt_tools.ai_gaps import DEFAULT_DAYS as DEFAULT_AI_GAP_DAYS
from mt_tools.ai_gaps import MAX_DAYS as MAX_AI_GAP_DAYS
from mt_tools.ai_gaps import list_ai_gaps


@app.get("/api/admin/ai/gaps")
def get_ai_gaps(
    days: int = Query(DEFAULT_AI_GAP_DAYS, ge=1, le=MAX_AI_GAP_DAYS),
    tool: str | None = Query(None, max_length=100),
    current_user: dict[str, Any] = Depends(require_admin),
):
    """What MT AI could not answer (SB-1308): not_found and ambiguous tool calls
    over the last `days`, one row per tool and query, most asked first.

    Admin only, not service accounts: the queries are what people typed, and
    they can name minors. `gaps` is [] when nothing went unanswered;
    `total_calls` is every tool call in the window, the denominator.
    """
    result = list_ai_gaps(ai_conversation_dao, days=days, tool=tool)
    if result.error is not None:
        raise HTTPException(status_code=500, detail="Could not read the AI gap report")
    return result.model_dump(exclude={"error"})


@app.delete("/api/admin/cache")
def clear_all_cache(current_user: dict[str, Any] = Depends(require_admin)):
    """Clear all DAO cache entries (admin only)."""
    from dao.base_dao import clear_cache

    try:
        deleted = clear_cache("mt:dao:*")
        logger.info(f"Admin {current_user.get('username')} cleared all cache: {deleted} keys")
        return {"message": "Cache cleared", "deleted": deleted}
    except Exception as e:
        logger.error(f"Error clearing cache: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/admin/cache/{cache_type}")
def clear_cache_by_type(
    cache_type: str,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Clear cache entries for a specific type (admin only).

    Valid types are dao.base_dao.CACHE_TYPES — every namespace the DAOs write —
    plus the legacy aliases in CACHE_TYPE_ALIASES (SB-1278).
    """
    from dao.base_dao import CACHE_TYPE_ALIASES, CACHE_TYPES, clear_cache

    # Validate cache type to prevent arbitrary pattern injection
    if cache_type in CACHE_TYPE_ALIASES:
        prefix = CACHE_TYPE_ALIASES[cache_type]
    elif cache_type in CACHE_TYPES:
        prefix = cache_type
    else:
        valid_types = sorted(CACHE_TYPES | CACHE_TYPE_ALIASES.keys())
        raise HTTPException(
            status_code=400,
            detail=f"Invalid cache type. Valid types: {', '.join(valid_types)}",
        )

    try:
        deleted = clear_cache(f"mt:dao:{prefix}:*")
        logger.info(f"Admin {current_user.get('username')} cleared {cache_type} cache: {deleted} keys")
        return {"message": f"{cache_type} cache cleared", "deleted": deleted}
    except Exception as e:
        logger.error(f"Error clearing {cache_type} cache: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# =============================================================================
# User Login Activity Endpoints (Admin Only)
# =============================================================================


@app.get("/api/admin/users")
def get_all_users(current_user: dict[str, Any] = Depends(require_admin)):
    """Get all users with their last login time (admin only)."""
    try:
        profiles_resp = (
            auth_service_client.table("user_profiles")
            .select(
                "id, username, display_name, role, email, team_id, club_id, assigned_age_group_id, "
                "android_user, created_at"
            )
            .order("username")
            .execute()
        )
        profiles = profiles_resp.data or []

        # Get last login time for each user
        if profiles:
            user_ids = [p["id"] for p in profiles]
            # Fetch most recent login event per user_id
            events_resp = (
                auth_service_client.table("login_events")
                .select("user_id, success, created_at")
                .in_("user_id", user_ids)
                .order("created_at", desc=True)
                .execute()
            )
            events = events_resp.data or []

            # Build a map of user_id -> last login info
            last_login_map: dict[str, dict] = {}
            for ev in events:
                uid = ev["user_id"]
                if uid not in last_login_map:
                    last_login_map[uid] = {
                        "last_login_at": ev["created_at"],
                        "last_login_success": ev["success"],
                    }

            for profile in profiles:
                info = last_login_map.get(profile["id"], {})
                profile["last_login_at"] = info.get("last_login_at")
                profile["last_login_success"] = info.get("last_login_success")

        # Resolve affiliation to names (SB-803). The list previously carried
        # team_id and club_id but the UI showed neither, so an admin could not
        # see that an account named for a club was attached to nothing. Ids
        # alone do not fix that — a column of integers is no more readable.
        team_names: dict[int, str] = {}
        club_names: dict[int, str] = {}
        team_ids = {p["team_id"] for p in profiles if p.get("team_id")}
        club_ids = {p["club_id"] for p in profiles if p.get("club_id")}
        if team_ids:
            teams_resp = auth_service_client.table("teams").select("id, name").in_("id", list(team_ids)).execute()
            team_names = {t["id"]: t["name"] for t in (teams_resp.data or [])}
        if club_ids:
            clubs_resp = auth_service_client.table("clubs").select("id, name").in_("id", list(club_ids)).execute()
            club_names = {c["id"]: c["name"] for c in (clubs_resp.data or [])}
        for profile in profiles:
            profile["team_name"] = team_names.get(profile.get("team_id"))
            profile["club_name"] = club_names.get(profile.get("club_id"))

        return {"users": profiles, "total": len(profiles)}
    except Exception as e:
        logger.error(f"Error fetching users: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


class AdminUserUpdate(BaseModel):
    """Fields an admin may change on another user's profile (SB-803).

    All optional: a request changes only what it sends. `None` is a real value
    for team_id and club_id — it is how an assignment is cleared — so the
    "was this field sent at all?" question is answered with
    model_fields_set, not by testing for None.
    """

    role: str | None = None
    team_id: int | None = None
    club_id: int | None = None
    # A fan's "my team" age group (SB-1543); must be one the team plays.
    assigned_age_group_id: int | None = None
    # A contact address, which most accounts do not have: MT keys on username
    # and synthesises one for Supabase. Sending "" clears it (SB-1128).
    email: str | None = None
    # Gets the Android app download link on the web (SB-1460).
    android_user: bool | None = None


def _validated_admin_email(value: str | None, user_id: str) -> str | None:
    """The address to store, or None to clear it (SB-1128).

    Three things have to hold before an admin-supplied address is written:

    1. It is not a synthetic login identity. Every account has a
       ``username@missingtable.local`` so Supabase Auth has a key; ``.local``
       is reserved for mDNS and nothing can be delivered there. Storing one
       as a contact address makes an account look reachable when it is not.
    2. It is not already in use. This check is the only thing enforcing
       that: the baseline schema declares ``user_profiles_email_key UNIQUE
       (email)`` but production does not have it, and two accounts already
       share an address as a result (SB-1131). Until the constraint is
       restored, nothing below the application layer will catch a duplicate.
    3. It is not already in use *by an auth login either*. The unique
       constraint cannot see that: a Google account can hold the address on
       ``auth.users`` while its ``user_profiles.email`` is null, which is
       exactly how the duplicate accounts in SB-1124 came about. Checking one
       table would let an admin point two logins at one address.
    """
    if value is None:
        return None

    email = value.strip().lower()
    if not email:
        # Distinct from "not sent": an empty string is how the field is
        # cleared, and the caller has already established it was sent.
        return None

    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=400, detail="That is not a valid email address")

    if email.endswith("@missingtable.local"):
        raise HTTPException(
            status_code=400,
            detail="That is a sign-in identity, not a mailbox. Use a real address.",
        )

    clash = (
        auth_service_client.table("user_profiles")
        .select("id, username")
        .eq("email", email)
        .neq("id", user_id)
        .limit(1)
        .execute()
    )
    if clash.data:
        raise HTTPException(
            status_code=400,
            detail=f"{email} is already on the account '{clash.data[0].get('username')}'.",
        )

    try:
        for auth_user in auth_service_client.auth.admin.list_users():
            if (auth_user.email or "").lower() == email and str(auth_user.id) != str(user_id):
                raise HTTPException(
                    status_code=400,
                    detail=f"{email} is already used to sign in to another account.",
                )
    except HTTPException:
        raise
    except Exception:
        # A failure to enumerate auth users must not block a legitimate edit;
        # the UNIQUE constraint above is still in force.
        logger.warning("Could not check auth.users for an email clash", email_domain=email.split("@")[-1])

    return email


@app.patch("/api/admin/users/{user_id}")
def update_user_profile_admin(
    user_id: str,
    payload: AdminUserUpdate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update a user's role, team or club (admin only).

    Exists because editing a user previously required shell access to
    scripts/manage_users.py. That is fine at a desk and useless at a match,
    which is where the need actually arises (SB-803).
    """
    try:
        sent = payload.model_fields_set
        if not sent:
            raise HTTPException(status_code=400, detail="No fields to update")

        target_resp = (
            auth_service_client.table("user_profiles")
            .select("id, username, role, team_id, club_id, assigned_age_group_id, email, android_user")
            .eq("id", user_id)
            .limit(1)
            .execute()
        )
        target = (target_resp.data or [None])[0]
        if not target:
            raise HTTPException(status_code=404, detail="User not found")

        updates: dict[str, Any] = {}
        for field in ("role", "team_id", "club_id", "assigned_age_group_id", "email", "android_user"):
            if field in sent:
                updates[field] = getattr(payload, field)
        # The column is NOT NULL: an explicit null means "not an Android user".
        if "android_user" in updates:
            updates["android_user"] = bool(updates["android_user"])

        # An email an admin types is a contact address, and setting one is a
        # sharper act than it looks: whoever controls the address can take the
        # account through a password reset. It is allowed — an admin can
        # already change roles — but it is audited below, deliberately.
        if "email" in updates:
            updates["email"] = _validated_admin_email(updates["email"], user_id)

        # Guardrails on the admin role. Losing every admin locks everyone out
        # of exactly the screen that could undo it, and an admin removing
        # their own role is nearly always a misclick.
        if "role" in updates and target["role"] == "admin" and updates["role"] != "admin":
            if target["id"] == current_user["user_id"]:
                raise HTTPException(
                    status_code=400,
                    detail="You cannot remove your own admin role. Ask another admin.",
                )
            admin_count_resp = auth_service_client.table("user_profiles").select("id").eq("role", "admin").execute()
            if len(admin_count_resp.data or []) <= 1:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot remove the last admin.",
                )

        # Referential checks. The role/affiliation combination is deliberately
        # NOT enforced — accounts already exist as team-fans with no team, and
        # refusing to save would make those unfixable here.
        if updates.get("team_id") is not None and not team_dao.get_team_by_id(updates["team_id"]):
            raise HTTPException(status_code=400, detail="Team not found")
        # A new team makes the old age-group pick meaningless unless one is sent too.
        if "team_id" in updates and "assigned_age_group_id" not in updates and updates["team_id"] != target["team_id"]:
            updates["assigned_age_group_id"] = None
        if updates.get("assigned_age_group_id") is not None:
            team_id = updates.get("team_id", target.get("team_id"))
            if team_id is None:
                raise HTTPException(status_code=400, detail="An age group needs a team")
            mapping = (
                auth_service_client.table("team_mappings")
                .select("team_id")
                .eq("team_id", team_id)
                .eq("age_group_id", updates["assigned_age_group_id"])
                .limit(1)
                .execute()
            )
            if not mapping.data:
                raise HTTPException(status_code=400, detail="That team doesn't play that age group")
        if updates.get("club_id") is not None:
            # ClubDAO has no get-by-id; get_all_clubs is already cached and the
            # list is ~130 rows, so a membership test is cheaper than adding a
            # DAO method for one call site.
            known_club_ids = {c["id"] for c in club_dao.get_all_clubs(include_team_counts=False)}
            if updates["club_id"] not in known_club_ids:
                raise HTTPException(status_code=400, detail="Club not found")

        changes = {
            field: {"from": target.get(field), "to": value}
            for field, value in updates.items()
            if target.get(field) != value
        }
        if not changes:
            return {"success": True, "user_id": user_id, "changes": {}}

        auth_service_client.table("user_profiles").update(updates).eq("id", user_id).execute()
        forget_user_profile(user_id)

        # Record before returning. A privilege change with no trail of who made
        # it is the part of this feature that would be hard to live with.
        try:
            auth_service_client.table("admin_user_audit_log").insert(
                {
                    "actor_id": current_user["user_id"],
                    "actor_username": current_user.get("username"),
                    "target_id": user_id,
                    "target_username": target.get("username"),
                    "changes": changes,
                }
            ).execute()
        except Exception:
            # A failed audit write must not silently discard a successful
            # update, but it must be loud.
            logger.exception(
                "Admin user update succeeded but the audit write failed",
                actor=current_user.get("username"),
                target=target.get("username"),
                changes=changes,
            )

        logger.info(
            "Admin updated user profile",
            actor=current_user.get("username"),
            target=target.get("username"),
            changes=changes,
        )
        return {"success": True, "user_id": user_id, "changes": changes}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating user profile: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update user") from e


class TeamAliasCreate(BaseModel):
    """A string that should resolve to a team (SB-822/SB-824)."""

    external_name: str
    # Which external system uses this spelling. MLS Next moved from
    # mlssoccer.com to kitman for 2026-2027, so one team can carry a different
    # string per feed.
    source: str = "mlssoccer.com"
    # 'feed_variant' = another current spelling; 'former_name' = the club used
    # to be called this. Does not affect resolution — both resolve identically.
    kind: str = "feed_variant"
    # Optional: a former name belongs to the club, not to a league.
    league_id: int | None = None


@app.get("/api/admin/teams/{team_id}/aliases")
def list_team_aliases(team_id: int, current_user: dict[str, Any] = Depends(require_admin)):
    """Every alternate string that resolves to this team."""
    try:
        if not team_dao.get_team_by_id(team_id):
            raise HTTPException(status_code=404, detail="Team not found")
        return {"team_id": team_id, "aliases": team_dao.get_team_aliases(team_id)}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing team aliases: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list aliases") from e


@app.post("/api/admin/teams/{team_id}/aliases", status_code=201)
def create_team_alias(
    team_id: int,
    payload: TeamAliasCreate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Record a string that should resolve to this team.

    Exists so a rename can be made durable: once 'Long Island Soccer Club' is
    recorded as a former_name, a stale feed carrying the old string resolves to
    the renamed team instead of creating a second one (SB-825).
    """
    try:
        if not team_dao.get_team_by_id(team_id):
            raise HTTPException(status_code=404, detail="Team not found")
        if payload.kind not in ("feed_variant", "former_name"):
            raise HTTPException(status_code=400, detail="kind must be feed_variant or former_name")

        name = " ".join(payload.external_name.strip().split())
        if not name:
            raise HTTPException(status_code=400, detail="external_name is required")

        # A string that already resolves somewhere is the ambiguity this table
        # exists to prevent, so say where rather than raising a constraint error.
        # A league-scoped alias only collides inside its league (SB-1652).
        existing = team_dao.alias_conflict(name, team_id, league_id=payload.league_id)
        if existing:
            raise HTTPException(
                status_code=409,
                detail=f"'{name}' already resolves to team {existing['id']} ({existing.get('name')})",
            )

        created = team_dao.add_team_alias(
            team_id=team_id,
            external_name=name,
            source=payload.source,
            kind=payload.kind,
            league_id=payload.league_id,
        )
        logger.info(
            "Team alias recorded",
            team_id=team_id,
            external_name=name,
            kind=payload.kind,
            source=payload.source,
            actor=current_user.get("username"),
        )
        return {"success": True, "alias": created}
    except HTTPException:
        raise
    except Exception as e:
        error_str = str(e)
        if "unique" in error_str.lower() or "duplicate" in error_str.lower():
            raise HTTPException(status_code=409, detail="That alias already exists") from e
        logger.error(f"Error creating team alias: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create alias") from e


# merge_team/merge_club raise their own refusals with these SQLSTATEs
# (20261128120000_merge_team_club.sql). Anything else is unexpected.
_MERGE_REFUSALS = {
    "MTNF1": (404, "{What} not found"),
    "MTBLK": (409, "This {what} merge is blocked; run a dry run to see what needs resolving first"),
    "MTSAM": (400, "Choose two different {what}s"),
}


def _merge_http_error(e: Exception, what: str) -> HTTPException:
    """A merge RPC failure as a client error, without the database's wording."""
    refusal = _MERGE_REFUSALS.get(getattr(e, "code", None))
    if refusal:
        status, detail = refusal
        return HTTPException(status_code=status, detail=detail.format(what=what, What=what.capitalize()))
    logger.error(f"Error merging {what}: {e}", exc_info=True)
    return HTTPException(status_code=500, detail=f"Failed to merge {what}")


def _log_incomplete_dry_run(result: dict, what: str, from_id: int, into_id: int) -> None:
    """A dry run that stopped early: the payload names a SQLSTATE, the log keeps it."""
    if result.get("error"):
        logger.warning(
            f"{what.capitalize()} merge dry run stopped early",
            from_id=from_id,
            into_id=into_id,
            error=result.get("error"),
        )


@app.post("/api/admin/teams/{from_id}/merge-into/{into_id}")
def merge_team_into(
    from_id: int,
    into_id: int,
    dry_run: bool = True,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Fold duplicate team `from_id` into `into_id` (SB-1822), admin only.

    Dry run by default: the response lists per-table {moved, dropped} counts
    and any blockers, and nothing changes. `dry_run=false` does it for real,
    keeping the retired name as a former_name alias so the feed resolves
    either spelling.
    """
    if from_id == into_id:
        raise HTTPException(status_code=400, detail="Choose two different teams")
    try:
        result = team_dao.merge_team(from_id, into_id, dry_run=dry_run)
    except Exception as e:
        raise _merge_http_error(e, "team") from e
    _log_incomplete_dry_run(result, "team", from_id, into_id)
    if not dry_run:
        logger.info(
            "Team merged",
            from_id=from_id,
            into_id=into_id,
            tables=result.get("tables"),
            alias=result.get("alias"),
            actor=current_user.get("username"),
        )
    return result


@app.get("/api/admin/users/login-events")
def get_login_events(
    limit: int = 100,
    offset: int = 0,
    username: str | None = None,
    success: bool | None = None,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Get login events with optional filters (admin only)."""
    try:
        query = (
            auth_service_client.table("login_events")
            .select(
                "id, user_id, username, client_ip, success, failure_reason, role, created_at",
                count="exact",
            )
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
        )

        if username:
            query = query.ilike("username", f"%{username}%")
        if success is not None:
            query = query.eq("success", success)

        resp = query.execute()
        return {
            "events": resp.data or [],
            "total": resp.count or 0,
            "limit": limit,
            "offset": offset,
        }
    except Exception as e:
        logger.error(f"Error fetching login events: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# Android app download (SB-313). MT is invite-only, so the APK lives in a
# private R2 bucket and is never anonymously downloadable. Any authenticated
# user may fetch a short-lived presigned URL to install/update the app.
@app.get("/api/android/apk-url")
def get_android_apk_url(
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Return a short-lived presigned download URL for the latest Android APK."""
    # Client-facing errors stay generic — never leak env-var names / internal
    # config to end users. The real reason is logged server-side.
    if not r2_client.is_configured():
        logger.error("android_apk_url_unavailable: R2 not configured")
        raise HTTPException(
            status_code=503,
            detail="The Android app download is temporarily unavailable.",
        )
    try:
        # From R2 object metadata (release CI stamps both); None when absent.
        # version_code drives the update banner (SB-322); min_version_code
        # drives the force-upgrade gate (SB-328).
        version_code, min_version_code = r2_client.get_apk_versions()
        return {
            "download_url": r2_client.get_apk_download_url(),
            "version_code": version_code,
            "min_version_code": min_version_code,
        }
    except Exception as e:
        logger.error(f"android_apk_url_failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=503,
            detail="The Android app download is temporarily unavailable.",
        ) from e


# Health check
@app.get("/health")
def health_check():
    """Basic health check endpoint."""
    return {"status": "healthy", "version": "2.0.0", "schema": "enhanced"}


@app.get("/health/full")
def full_health_check():
    """Comprehensive health check including database connectivity."""
    health_status = {
        "status": "healthy",
        "version": "2.0.0",
        "schema": "enhanced",
        "timestamp": datetime.utcnow().isoformat(),
        "checks": {},
    }

    overall_healthy = True

    # Check basic API
    health_status["checks"]["api"] = {"status": "healthy", "message": "API is responding"}

    # Check database connectivity
    try:
        # Simple database connectivity test
        test_response = season_dao.get_all_age_groups()
        if isinstance(test_response, list):
            health_status["checks"]["database"] = {
                "status": "healthy",
                "message": "Database connection successful",
                "age_groups_count": len(test_response),
            }
        else:
            raise Exception("Unexpected response from database")

    except Exception as e:
        overall_healthy = False
        health_status["checks"]["database"] = {
            "status": "unhealthy",
            "message": f"Database connection failed: {e!s}",
        }

    # Check reference data availability
    try:
        seasons = season_dao.get_all_seasons()
        match_types = match_type_dao.get_all_match_types()

        health_status["checks"]["reference_data"] = {
            "status": "healthy",
            "message": "Reference data available",
            "seasons_count": len(seasons) if isinstance(seasons, list) else 0,
            "match_types_count": len(match_types) if isinstance(match_types, list) else 0,
        }

        # Check if we have essential reference data
        if not seasons or not match_types:
            health_status["checks"]["reference_data"]["status"] = "warning"
            health_status["checks"]["reference_data"]["message"] = "Some reference data missing"

    except Exception as e:
        health_status["checks"]["reference_data"] = {
            "status": "unhealthy",
            "message": f"Reference data check failed: {e!s}",
        }

    # Check authentication system
    try:
        if auth_manager and hasattr(auth_manager, "supabase"):
            health_status["checks"]["auth"] = {
                "status": "healthy",
                "message": "Authentication system operational",
            }
        else:
            health_status["checks"]["auth"] = {
                "status": "warning",
                "message": "Authentication manager not properly initialized",
            }
    except Exception as e:
        health_status["checks"]["auth"] = {
            "status": "unhealthy",
            "message": f"Authentication system error: {e!s}",
        }

    # Set overall status
    check_statuses = [check.get("status", "unknown") for check in health_status["checks"].values()]

    if "unhealthy" in check_statuses:
        health_status["status"] = "unhealthy"
        overall_healthy = False
    elif "warning" in check_statuses:
        health_status["status"] = "degraded"

    # Log health check outcome
    logger.info(
        "health_check_performed",
        status=health_status["status"],
        database_healthy="database" in health_status["checks"]
        and health_status["checks"]["database"]["status"] == "healthy",
        auth_healthy="auth" in health_status["checks"] and health_status["checks"]["auth"]["status"] == "healthy",
    )

    # Return appropriate HTTP status code
    if overall_healthy:
        return health_status
    else:
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail=health_status)


# === Agent Endpoints ===


@app.get("/api/agent/match-summary")
def get_agent_match_summary(
    season: str = Query(..., description="Season name, e.g. '2025-26'"),
    score_from: str | None = Query(None, description="needs_score window start (YYYY-MM-DD)"),
    score_to: str | None = Query(None, description="needs_score window end (YYYY-MM-DD)"),
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Get match summary for agent decision-making.

    Returns match counts grouped by age group, league, and division
    with status breakdowns to help the agent decide what to scrape.

    Optional score_from/score_to params narrow the needs_score calculation
    to a specific date window (e.g. last weekend only).
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        targets = match_dao.get_match_summary(
            season,
            score_from=score_from,
            score_to=score_to,
            include_test=include_test,
        )

        # Divisions MT knows about that hold no matches this season (SB-839).
        # Kept separate from `targets` because they answer a different
        # question: a target is incremental sync, this is a first load. Without
        # it a new division is invisible to the agent forever — no matches
        # means no target means no scrape means no matches.
        bootstrap = match_dao.get_bootstrap_divisions(season, include_test=include_test)

        return {
            "season": season,
            "generated_at": datetime.now(UTC).isoformat(),
            "targets": targets,
            "bootstrap_divisions": bootstrap,
        }
    except Exception as e:
        logger.error("agent_match_summary_failed", error=str(e), season=season)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/agent/matches")
def get_agent_matches(
    team: str = Query(..., description="MT canonical team name, e.g. 'IFA'"),
    age_group: str = Query(..., description="e.g. 'U14'"),
    league: str = Query(..., description="e.g. 'Homegrown'"),
    division: str = Query(..., description="e.g. 'Northeast'"),
    season: str = Query(..., description="e.g. '2025-2026'"),
    start_date: str | None = Query(None, description="Filter matches on or after this date (YYYY-MM-DD)"),
    end_date: str | None = Query(None, description="Filter matches on or before this date (YYYY-MM-DD)"),
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Get individual match records for a team — used by the audit agent for comparison.

    Returns matches involving the specified team (home or away) in the given
    age-group/league/division/season. Optional start_date/end_date narrow the
    results to a specific segment (e.g. spring only) to avoid false extra_in_mt
    findings from matches in a different season segment.
    """
    try:
        matches = match_dao.get_agent_matches(
            team=team,
            age_group=age_group,
            league=league,
            division=division,
            season=season,
            start_date=start_date,
            end_date=end_date,
            include_test=viewer_sees_test_content(current_user),
        )
        return {"matches": matches}
    except Exception as e:
        logger.error("agent_matches_failed", error=str(e), team=team, season=season)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/agent/season-matches")
def get_agent_season_matches(
    season_id: int = Query(..., description="Season id"),
    start_date: date | None = Query(None, description="On or after this date (YYYY-MM-DD)"),
    end_date: date | None = Query(None, description="On or before this date (YYYY-MM-DD)"),
    league_ids: str | None = Query(None, description="Comma-separated league ids, e.g. '1,2'"),
    page: int = Query(0, ge=0, description="0-based page number"),
    page_size: int = Query(AGENT_SEASON_PAGE, ge=1, le=AGENT_SEASON_PAGE_MAX, description="Rows per page"),
    current_user: dict[str, Any] = Depends(require_admin_or_service_account),
):
    """A season's matches, one page at a time, for match-scraper's reconcile (SB-1787).

    Page contract: rows are in (match_date, id) order; page `n` starts at row
    `n * page_size`. Ask for page 0, 1, 2… and stop at the first page whose
    `matches` is empty — a short page is not proof of the last one. Read
    every page before sending any change: a correction that moves a match's
    date moves it between pages, so sending while paging can skip or repeat
    rows.

    Each row carries what the reconcile compares (scores, shootout, status,
    date, home/away) and what decides whether a correction may land:
    `score_locked`, `source`, and `entered_by_person` (source is not one the
    feed writes). updated_by is not returned.

    Admins and service accounts with manage_matches only: a whole season
    across leagues is not a team or club manager's read.

    A database error is a 500, never an empty page: an empty answer would read
    as "MT has none of these matches" and the reconcile would resend a season.
    """
    parsed_league_ids: list[int] | None = None
    if league_ids:
        try:
            parsed_league_ids = [int(part) for part in league_ids.split(",") if part.strip()]
        except ValueError:
            raise HTTPException(status_code=422, detail="league_ids must be comma-separated integers") from None

    try:
        matches = match_dao.get_agent_season_matches(
            season_id=season_id,
            start_date=start_date.isoformat() if start_date else None,
            end_date=end_date.isoformat() if end_date else None,
            league_ids=parsed_league_ids,
            page=page,
            page_size=page_size,
            include_test=viewer_sees_test_content(current_user),
        )
    except Exception as e:
        logger.error("agent_season_matches_failed", error=str(e), season_id=season_id, page=page)
        raise HTTPException(status_code=500, detail="Could not read season matches") from e

    return {
        "season_id": season_id,
        "page": page,
        "page_size": page_size,
        "count": len(matches),
        "matches": matches,
    }


@app.patch("/api/agent/matches/cancel")
def cancel_agent_match(
    payload: dict[str, Any],
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Mark a match as cancelled based on natural key.

    Called by the audit processor when an extra_in_mt match is confirmed gone
    after the 7-day threshold. Sets match_status='cancelled' to hide it from
    the planner and future audit comparisons. Refuses to cancel scored matches.
    """
    required = ("home_team", "away_team", "match_date", "age_group", "league", "division", "season")
    missing = [f for f in required if not payload.get(f)]
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required fields: {missing}")

    try:
        found = match_dao.cancel_match(
            home_team=payload["home_team"],
            away_team=payload["away_team"],
            match_date=payload["match_date"],
            age_group=payload["age_group"],
            league=payload["league"],
            division=payload["division"],
            season=payload["season"],
        )
    except Exception as e:
        match_label = f"{payload.get('home_team')} vs {payload.get('away_team')}"
        logger.error("cancel_match_failed", error=str(e), match=match_label)
        raise HTTPException(status_code=500, detail=str(e)) from e

    if not found:
        raise HTTPException(status_code=404, detail="Match not found or already has a score")

    return {
        "status": "cancelled",
        "match": f"{payload['home_team']} vs {payload['away_team']} {payload['match_date']}",
    }


@app.get("/api/agent/audit/next-team")
def get_audit_next_team(
    season: str = Query(..., description="e.g. '2025-2026'"),
    division: str = Query(..., description="e.g. 'Northeast'"),
    league: str = Query(..., description="e.g. 'Homegrown'"),
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Return the next team to audit (least recently audited).

    Returns HTTP 204 when all teams were audited within the last 7 days.
    """
    try:
        team = audit_dao.get_next_team(season=season, division=division, league=league)
    except Exception as e:
        logger.error("audit_next_team_failed", error=str(e), season=season)
        raise HTTPException(status_code=500, detail=str(e)) from e

    if team is None:
        return Response(status_code=204)
    return team


@app.get("/api/agent/audit/teams")
def get_audit_teams(
    season: str = Query(..., description="e.g. '2025-2026'"),
    division: str = Query(..., description="e.g. 'Northeast'"),
    league: str = Query(..., description="e.g. 'Homegrown'"),
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Return full team list with audit scheduling state. Used for metrics/reporting."""
    try:
        teams = audit_dao.get_audit_teams(season=season, division=division, league=league)
        return {"teams": teams}
    except Exception as e:
        logger.error("audit_teams_failed", error=str(e), season=season)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/agent/audit/events")
def post_audit_events(
    payload: dict[str, Any],
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Submit audit findings for a completed team audit.

    Updates audit_teams.last_audited_at. Stores an audit_events row only when
    findings is non-empty. Returns 200 with empty findings if audit was clean.
    """
    required = ("event_id", "team", "age_group", "league", "division", "season")
    missing = [f for f in required if not payload.get(f)]
    if missing:
        raise HTTPException(status_code=422, detail=f"Missing required fields: {missing}")

    try:
        audit_dao.submit_audit_event(payload)
    except Exception as e:
        logger.error("audit_post_events_failed", error=str(e), event_id=payload.get("event_id"))
        raise HTTPException(status_code=500, detail=str(e)) from e

    findings = payload.get("findings", [])
    return {
        "event_id": payload["event_id"],
        "team": payload["team"],
        "age_group": payload["age_group"],
        "findings_stored": len(findings),
        "status": "findings" if findings else "clean",
    }


@app.get("/api/agent/audit/events")
def get_audit_events(
    season: str = Query(..., description="e.g. '2025-2026'"),
    status: str = Query("pending", description="pending | processed | ignored"),
    team: str | None = Query(None),
    age_group: str | None = Query(None),
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """List audit events. Defaults to pending events for the processor to consume."""
    try:
        events = audit_dao.get_events(season=season, status=status, team=team, age_group=age_group)
        return {"events": events}
    except Exception as e:
        logger.error("audit_get_events_failed", error=str(e), season=season)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.patch("/api/agent/audit/events/{event_id}")
def patch_audit_event(
    event_id: str,
    payload: dict[str, Any],
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Update the status of an audit event after the processor has handled it."""
    new_status = payload.get("status")
    if not new_status:
        raise HTTPException(status_code=422, detail="'status' field required")

    try:
        audit_dao.update_event_status(
            event_id=event_id,
            status=new_status,
            processed_at=payload.get("processed_at"),
        )
    except Exception as e:
        logger.error("audit_patch_event_failed", error=str(e), event_id=event_id)
        raise HTTPException(status_code=500, detail=str(e)) from e

    return {"event_id": event_id, "status": new_status}


@app.get("/api/agent/audit/summary")
def get_audit_summary(
    season: str = Query(..., description="e.g. '2025-2026'"),
    division: str = Query(..., description="e.g. 'Northeast'"),
    league: str = Query(..., description="e.g. 'Homegrown'"),
    current_user: dict[str, Any] = Depends(require_match_management_permission),
):
    """Audit coverage metrics: teams audited this week, findings breakdown, overdue teams."""
    try:
        summary = audit_dao.get_audit_summary(season=season, division=division, league=league)
        return summary
    except Exception as e:
        logger.error("audit_summary_failed", error=str(e), season=season)
        raise HTTPException(status_code=500, detail=str(e)) from e


# =============================================================================
# Tournament Endpoints
# =============================================================================


def _validate_announcement(value: str | None) -> str | None:
    """Reject an announcement the tournaments_announcement_check would (SB-1973)."""
    error = announcement_error(value)
    if error:
        raise ValueError(error)
    return value


class TournamentCreate(BaseModel):
    name: str
    season_id: int
    start_date: str
    end_date: str | None = None
    location: str | None = None
    description: str | None = None
    age_group_ids: list[int] = []
    is_active: bool = True
    # Up to 5 lines, each one line on a phone; one is shown per page load
    # (SB-1797, SB-1973). Blank = none.
    announcement: str | None = Field(None, max_length=ANNOUNCEMENT_MAX_TEXT_LENGTH)

    _check_announcement = field_validator("announcement")(_validate_announcement)


class TournamentUpdate(BaseModel):
    name: str | None = None
    season_id: int | None = None
    start_date: str | None = None
    end_date: str | None = None
    location: str | None = None
    description: str | None = None
    age_group_ids: list[int] | None = None
    is_active: bool | None = None
    # None leaves it unchanged; a blank string clears it (SB-1797). Lines as
    # on create (SB-1973).
    announcement: str | None = Field(None, max_length=ANNOUNCEMENT_MAX_TEXT_LENGTH)

    _check_announcement = field_validator("announcement")(_validate_announcement)


class TournamentMatchCreate(BaseModel):
    # Per side, exactly one of *_team_id / *_team_name. Picking an existing team
    # is preferred: name resolution matches exactly, so a typo mints a duplicate
    # lightweight team (SB-817).
    home_team_id: int | None = None
    home_team_name: str | None = None
    away_team_id: int | None = None
    away_team_name: str | None = None
    # Deprecated pre-SB-819 form, kept so existing clients keep working. A
    # tournament often has no "our team" at all — an admin loading a bracket may
    # track neither side — so home/away is the shape everything else uses.
    our_team_id: int | None = None
    opponent_team_id: int | None = None
    opponent_name: str | None = None
    match_date: str
    age_group_id: int
    season_id: int
    is_home: bool = True
    home_score: int | None = None
    away_score: int | None = None
    home_penalty_score: int | None = None
    away_penalty_score: int | None = None
    match_status: str = "scheduled"
    tournament_group: str | None = None
    tournament_round: str | None = None
    tournament_round_order: int | None = None
    scheduled_kickoff: str | None = None


class TournamentMatchUpdate(BaseModel):
    home_score: int | None = None
    away_score: int | None = None
    home_penalty_score: int | None = None
    away_penalty_score: int | None = None
    match_status: str | None = None
    tournament_group: str | None = None
    tournament_round: str | None = None
    tournament_round_order: int | None = None
    scheduled_kickoff: str | None = None
    match_date: str | None = None
    swap_home_away: bool = False
    home_team_id: int | None = None
    away_team_id: int | None = None


def _visible_tournament_or_404(tournament_id: int, current_user: dict[str, Any]) -> dict:
    """The tournament's `{id, is_active, is_test}`, or 404 if this viewer may not open it (SB-1768).

    Unknown, inactive and test tournaments read the same — "Tournament not
    found" — so the detail routes reveal nothing the index does not list.
    Only admins open inactive ones (the admin panel edits drafts by id).
    An id outside Postgres int4 is unknown, not a database error.
    """
    if tournament_id < 1 or tournament_id > tournament_filters._MAX_ID:
        raise HTTPException(status_code=404, detail="Tournament not found")
    tournament = tournament_dao.get_tournament_visibility(tournament_id)
    if not tournament_visible(
        tournament,
        viewer_sees_test_content(current_user),
        is_admin=current_user.get("role") == "admin",
    ):
        raise HTTPException(status_code=404, detail="Tournament not found")
    return tournament


@app.get("/api/tournaments")
def get_tournaments(
    season_id: int | None = None,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """List all active tournaments (logged-in, SB-1768), optionally filtered by season.

    Test tournaments (SB-85) are hidden from real users; admins and test users
    see them.
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        return tournament_dao.get_active_tournaments(include_test=include_test, season_id=season_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/tournaments/{tournament_id}")
def get_tournament(
    tournament_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get tournament detail with matches (logged-in, SB-1768).

    The tournament's match list is filtered to real fixtures unless the caller
    is an admin or test user (SB-591). An inactive or test tournament is 404
    to everyone else.
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        _visible_tournament_or_404(tournament_id, current_user)
        tournament = tournament_dao.get_tournament_by_id(tournament_id, include_test=include_test)
        if not tournament:
            raise HTTPException(status_code=404, detail="Tournament not found")
        return tournament
    except HTTPException:
        raise
    except Exception as e:
        # The visibility lookup raises on a database error; keep its text out of the response.
        logger.exception("Error loading tournament", tournament_id=tournament_id)
        raise HTTPException(status_code=500, detail="Could not load tournament") from e


@app.get("/api/tournaments/{tournament_id}/matches")
def get_tournament_matches(
    tournament_id: int,
    age_group_id: str | None = Query(None, description="Only this age group"),
    group: str | None = Query(None, description="Only this tournament_group, e.g. 'HD · A'"),
    round: str | None = Query(None, description="Only this round key, e.g. 'group_stage'"),
    on_date: str | None = Query(None, description="Only matches on this day (YYYY-MM-DD)"),
    conference_id: str | None = Query(None, description="Only matches with a team in this conference (division id)"),
    league: str | None = Query(None, description="Only matches with a team in this league: Homegrown or Academy"),
    team_id: str | None = Query(None, description="Only this team's matches, home or away"),
    stage: str | None = Query(
        None, description="Only this stage: a round key, or the competition a group names; 'none' for no round"
    ),
    club_id: str | None = Query(None, description="Only matches with one of this club's teams, either side"),
    limit: int = Query(tournament_filters.DEFAULT_LIMIT, description="Page size (max 500)"),
    offset: int = Query(0, description="Matches to skip"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """One page of a tournament's matches, filtered server-side (logged-in, SB-1749).

    Returns ``{matches, total, limit, offset}``; ``total`` is exact at any
    size. A filter value that cannot match (an age group that is not an id, an
    unknown round, a date that is not a day, a conference with no teams, a
    league other than Homegrown or Academy or one the conference is not in, a
    team or club that is not an id, a stage that is not a round key, a club
    with no teams) is 200 with no matches, never the unfiltered list (league,
    team_id, stage: SB-1870; club_id: SB-1953). An
    unknown tournament is 404, as is an inactive or test one for a viewer who
    cannot see it (SB-1768); a tournament with no matches is 200 and empty.
    """
    try:
        limit = tournament_filters.clamp_limit(limit)
        offset = tournament_filters.clamp_offset(offset)
        include_test = viewer_sees_test_content(current_user)
        _visible_tournament_or_404(tournament_id, current_user)
        filters = tournament_filters.resolve_match_filters(
            age_group_id,
            group,
            round,
            VALID_ROUNDS,
            on_date=on_date,
            conference_id=conference_id,
            league=league,
            team_id=team_id,
            stage=stage,
            club_id=club_id,
        )
        if not filters.satisfiable:
            return tournament_filters.empty_page(limit, offset)
        return tournament_dao.get_tournament_matches(
            tournament_id,
            age_group_id=filters.age_group_id,
            group=filters.group,
            round=filters.round,
            limit=limit,
            offset=offset,
            include_test=include_test,
            on_date=filters.on_date,
            conference_id=filters.conference_id,
            league=filters.league,
            team_id=filters.team_id,
            stage=filters.stage,
            club_id=filters.club_id,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error loading tournament matches", tournament_id=tournament_id)
        raise HTTPException(status_code=500, detail="Could not load tournament matches") from e


@app.get("/api/tournaments/{tournament_id}/filters")
def get_tournament_filters(
    tournament_id: int,
    age_group_id: str | None = Query(None, description="List the groups of this age group"),
    on_date: str | None = Query(None, description="Also count each age group's matches on this day (YYYY-MM-DD)"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """What a tournament's matches can be filtered by, with match counts (logged-in, SB-1749).

    Returns ``{facets_available, age_groups: [{id, name, matches,
    matches_on_date}], groups: [{key, division, label, matches}] | null,
    days: [{date, count}] | null, conferences: [{id, name, league,
    team_count}] | null, unplaced: {count, total} | null, leagues: [{league,
    match_count, team_count}], stages: [{key, label, count}] | null,
    unstaged_count, today}`` (days and conferences: SB-1753, SB-1865;
    leagues and stages: SB-1870). A league's null counts, a null ``stages``
    and a null ``unstaged_count`` mean not looked up, not zero.
    ``groups: []`` means the age group has no groups; ``null`` — and a null
    ``matches`` — means the counts could not be computed, which is not zero.
    An unknown tournament is 404, as is an inactive or test one for a viewer
    who cannot see it (SB-1768).
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        _visible_tournament_or_404(tournament_id, current_user)
        age_id, age_ok = tournament_filters.parse_age_group_id(age_group_id)
        payload = tournament_dao.get_tournament_filters(
            tournament_id,
            age_group_id=age_id,
            include_test=include_test,
            on_date=tournament_filters.parse_on_date(on_date),
        )
        if not age_ok and payload["groups"] is not None:
            # Not an age group at all, so it has no groups — not every group.
            payload = {**payload, "groups": []}
        return payload
    except HTTPException:
        raise
    except Exception as e:
        # The specifics stay in the server log; the client gets no internals.
        logger.exception("Error fetching tournament filters", tournament_id=tournament_id)
        raise HTTPException(status_code=500, detail="Could not load tournament filters") from e


@app.get("/api/tournaments/{tournament_id}/teams")
def search_tournament_teams(
    tournament_id: int,
    q: str | None = Query(None, description="Part of a team or club name, at least 2 characters"),
    limit: int = Query(tournament_filters.TEAM_SEARCH_DEFAULT_LIMIT, description="Most results (max 50)"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Teams playing in a tournament whose team or club name contains ``q`` (logged-in, SB-1870).

    Returns ``[{team_id, name, club_id, club_name, logo_url, age_groups: [{id,
    name}], league}]`` ordered by name; ``league`` is Homegrown, Academy or
    null (in no conference, or in both). A query under two characters is
    ``[]``. An unknown tournament is 404, as is an inactive or test one for a
    viewer who cannot see it (SB-1768).
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        _visible_tournament_or_404(tournament_id, current_user)
        return tournament_dao.search_tournament_teams(
            tournament_id,
            q,
            limit=tournament_filters.clamp_team_search_limit(limit),
            include_test=include_test,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error searching tournament teams", tournament_id=tournament_id)
        raise HTTPException(status_code=500, detail="Could not search tournament teams") from e


@app.get("/api/tournaments/{tournament_id}/brackets")
def get_tournament_brackets(
    tournament_id: int,
    age_group_id: str | None = Query(None, description="Only this age group's brackets"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """A tournament's knockout brackets (logged-in, SB-1986).

    Returns ``{brackets: [{age_group_id, group, rounds, first_round, matches,
    team_ids}]}``: one per age group and ``tournament_group`` with matches on
    knockout rounds. The page lists them, then loads one bracket's matches
    with ``/matches?age_group_id=&group=``. ``brackets: []`` means the
    tournament (or age group) has no knockout bracket. An age group that is
    not an id is 200 with none. An unknown tournament is 404, as is an
    inactive or test one for a viewer who cannot see it (SB-1768).
    """
    try:
        include_test = viewer_sees_test_content(current_user)
        _visible_tournament_or_404(tournament_id, current_user)
        age_id, age_ok = tournament_filters.parse_age_group_id(age_group_id)
        if not age_ok:
            return {"brackets": []}
        return {
            "brackets": tournament_dao.get_tournament_brackets(
                tournament_id, age_group_id=age_id, include_test=include_test
            )
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error listing tournament brackets", tournament_id=tournament_id)
        raise HTTPException(status_code=500, detail="Could not load tournament brackets") from e


# ── Post a club's or team's Fest day to Instagram (SB-2019) ────────────────


class InstagramDayPost(BaseModel):
    club_id: int | None = Field(None, gt=0)
    team_id: int | None = Field(None, gt=0)
    date: str | None = None
    # A team plays in several age groups; this picks the one to post.
    age_group_id: int | None = Field(None, gt=0)
    # Which of the pick's Stories to post (SB-2031); absent posts them all.
    templates: list[str] | None = Field(None, max_length=10)


def _instagram_day_subject(club_id: Any, team_id: Any, day: Any) -> tuple[str, int, str | None]:
    """(scope, id, day) from the request; 400 unless exactly one of club or team.

    A club's day needs the day. A team's card is its whole Fest schedule, so
    its day is optional and only picks which match keys the cards.
    """
    club, club_ok = tournament_filters.parse_age_group_id(None if club_id is None else str(club_id))
    team, team_ok = tournament_filters.parse_age_group_id(None if team_id is None else str(team_id))
    if bool(club) == bool(team) or not club_ok or not team_ok:
        raise HTTPException(status_code=400, detail="Give exactly one of club_id or team_id")
    parsed_day = tournament_filters.parse_on_date(day)
    if day not in (None, "") and parsed_day is None:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
    if club and parsed_day is None:
        raise HTTPException(status_code=400, detail="A club's day needs a date")
    return ("club", int(club), parsed_day) if club else ("team", int(team), parsed_day)


def _instagram_day_anchor(
    tournament_id: int, scope: str, subject_id: int, day: str | None, age_group_id: int | None = None
) -> tuple[dict[str, Any], str] | None:
    """The day's anchor match and its side, or None when there is nothing to post."""
    # Test matches never reach the public account.
    page = tournament_dao.get_tournament_matches(
        tournament_id,
        age_group_id=age_group_id,
        limit=50,
        offset=0,
        include_test=False,
        on_date=day,
        club_id=subject_id if scope == "club" else None,
        team_id=subject_id if scope == "team" else None,
    )
    return instagram_posts.find_anchor((page or {}).get("matches") or [], scope, subject_id)


def _day_key(day: str | None, age_group_id: int | None) -> str:
    """The once-only and last-posted keys' day part: the day and the age group."""
    return f"{day or 'all'}:{age_group_id or '-'}"


@app.get("/api/tournaments/{tournament_id}/instagram-day")
def get_instagram_day(
    tournament_id: int,
    club_id: str | None = Query(None, description="The club whose day to post"),
    team_id: str | None = Query(None, description="The team whose day to post"),
    date: str | None = Query(None, description="The day (YYYY-MM-DD); required for a club"),
    age_group_id: str | None = Query(None, description="For a team: the age group to post"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Whether this viewer may post this club's or team's day, and what would post (SB-2019).

    Returns ``{available, subject, stories: [{template, label}], last_posted_at,
    anchor}``; ``subject`` names what is posting ("IFA U19 · AD"), or is null.
    ``anchor`` ({match_id, side}) is what the cards are drawn from, so the
    sheet can preview each Story through /api/matches/{id}/share-card exactly
    as it will post (SB-2039: every IG post is previewed first).
    ``available`` is false for anyone who may not post (admins only, to
    start) and for a day with nothing to post, so the clients hide the button.
    """
    _visible_tournament_or_404(tournament_id, current_user)
    scope, subject_id, day = _instagram_day_subject(club_id, team_id, date)
    age_id, age_ok = tournament_filters.parse_age_group_id(age_group_id)
    if not age_ok:
        raise HTTPException(status_code=400, detail="age_group_id must be an id")
    closed = {"available": False, "subject": None, "stories": [], "last_posted_at": None, "anchor": None}
    if not instagram_posts.can_post_club_day(current_user, subject_id if scope == "club" else None):
        return closed
    try:
        anchor = _instagram_day_anchor(tournament_id, scope, subject_id, day, age_id)
    except Exception:
        logger.exception("instagram.day_lookup_failed", tournament_id=tournament_id)
        return closed
    if anchor is None:
        return closed
    match, side = anchor
    return {
        "available": True,
        "subject": instagram_posts.day_subject(match, scope, side, day),
        "stories": instagram_posts.day_stories(scope),
        "last_posted_at": instagram_posts.last_day_post(tournament_id, scope, subject_id, _day_key(day, age_id)),
        "anchor": {"match_id": int(match["id"]), "side": side},
    }


@app.post("/api/tournaments/{tournament_id}/instagram-day")
async def post_instagram_day(
    tournament_id: int,
    body: InstagramDayPost,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Post a club's or team's Fest day to the MissingTable Instagram Stories (SB-2019).

    A person starts every post; nothing here runs on its own. The cards are
    drawn as the caller. Returns ``{posted: [{template, media_id}],
    incomplete}``. 403 for anyone who may not post, 404 for a day with nothing
    to post, 409 for a repeat within ten minutes.
    """
    _visible_tournament_or_404(tournament_id, current_user)
    scope, subject_id, day = _instagram_day_subject(body.club_id, body.team_id, body.date)
    if not instagram_posts.can_post_club_day(current_user, subject_id if scope == "club" else None):
        raise HTTPException(status_code=403, detail="You can't post this day to Instagram")
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        instagram_posts.choose_day_stories(scope, body.templates)
    except instagram_posts.DayPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    found = _instagram_day_anchor(tournament_id, scope, subject_id, day, body.age_group_id)
    if found is None:
        raise HTTPException(status_code=404, detail="No matches to post for this day")
    anchor = (int(found[0]["id"]), found[1])
    try:
        result = await instagram_posts.post_day(
            tournament_id=tournament_id,
            scope=scope,
            subject_id=subject_id,
            day=_day_key(day, body.age_group_id),
            anchor=anchor,
            user_token=credentials.credentials,
            now_iso=datetime.now(UTC).isoformat(),
            templates=body.templates,
        )
    except instagram_posts.DayPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.day_posted", tournament_id=tournament_id, scope=scope, subject_id=subject_id, day=day)
    return result


def _motd_story_match(match_id: int, current_user: dict[str, Any]) -> dict[str, Any] | None:
    """The match when it is one of its tournament's Matches of the Day that
    day (any age group or stage), else None. A test match is never posted."""
    # Read as the viewer sees it, then refused: a test match is never posted.
    match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not match or match.get("is_test"):
        return None
    tournament_id, day = match.get("tournament_id"), match.get("match_date")
    if not tournament_id or not day:
        return None
    _visible_tournament_or_404(int(tournament_id), current_user)
    picks = motd_dao.list_for_day(int(tournament_id), str(day)[:10], include_test=False)
    return match if any((p.get("match") or {}).get("id") == match_id for p in picks) else None


@app.get("/api/matches/{match_id}/instagram-motd-story")
def get_instagram_motd_story(
    match_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Whether this viewer may post this Match of the Day card to the Story (SB-2082).

    Returns ``{available, posted_at}``. ``available`` is false for anyone who
    may not post (admins only, while Instagram posting is configured) and for
    a match that is not a Match of the Day, so the share modal hides the
    button. ``posted_at`` is when it went out, or null.
    """
    closed = {"available": False, "posted_at": None}
    if not instagram_posts.can_post_club_day(current_user):
        return closed
    try:
        if _motd_story_match(match_id, current_user) is None:
            return closed
    except HTTPException:
        raise
    except Exception:
        logger.exception("instagram.motd_lookup_failed", match_id=match_id)
        return closed
    return {"available": True, "posted_at": instagram_posts.motd_story_posted_at(match_id)}


@app.post("/api/matches/{match_id}/instagram-motd-story")
async def post_instagram_motd_story(
    match_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Post the Match of the Day card to the MissingTable Instagram Story (SB-2082).

    A person starts every post; the card is drawn as the caller, exactly as
    the share modal previews it. Returns ``{media_id, posted_at}``. 403 for
    anyone who may not post, 404 for a match that is not a Match of the Day,
    409 once it has posted, 429 near the daily limit, 502/503 when it could
    not post.
    """
    if not instagram_posts.can_post_club_day(current_user):
        raise HTTPException(status_code=403, detail="You can't post this to Instagram")
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if _motd_story_match(match_id, current_user) is None:
        raise HTTPException(status_code=404, detail="This match is not a Match of the Day")
    now_iso = datetime.now(UTC).isoformat()
    try:
        media_id = await instagram_posts.post_motd_story(match_id, credentials.credentials, now_iso)
    except instagram_posts.MotdPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.motd_posted", match_id=match_id)
    return {"media_id": media_id, "posted_at": now_iso}


# ── Post a tournament's knockout bracket to the Instagram Story (SB-2088) ──


class InstagramBracketPost(BaseModel):
    age_group_id: int = Field(..., gt=0)
    group: str = Field(..., min_length=1, max_length=200)


def _instagram_bracket_anchor(tournament_id: int, age_group_id: int, group: str) -> dict[str, Any] | None:
    """A match of this bracket to draw the card from, or None when it has none."""
    # Test matches never reach the public account.
    page = tournament_dao.get_tournament_matches(
        tournament_id,
        age_group_id=age_group_id,
        group=group,
        limit=200,
        offset=0,
        include_test=False,
    )
    return instagram_posts.bracket_anchor((page or {}).get("matches") or [])


class InstagramMatchStoryPost(BaseModel):
    mode: Literal["preview", "result"]


def _match_story_match(match_id: int, mode: str, current_user: dict[str, Any]) -> dict[str, Any] | None:
    """The match when its Fest Story card can be posted in this mode, else None.

    A Fest match the viewer can see, never a test match, and for a result
    one with a score (SB-2099).
    """
    match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not match or match.get("is_test") or not instagram_posts.is_fest_match(match):
        return None
    if match.get("tournament_id"):
        _visible_tournament_or_404(int(match["tournament_id"]), current_user)
    if mode == "result" and not instagram_posts.has_score(match):
        return None
    return match


@app.get("/api/matches/{match_id}/instagram-story")
def get_instagram_match_story(
    match_id: int,
    mode: Literal["preview", "result"] = Query(..., description="preview (the matchup) or result (the score)"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Whether this viewer may post this Fest match's Story card in this mode (SB-2099).

    Returns ``{available, posted_at}``. ``available`` is false for anyone who
    may not post (admins only, while Instagram posting is configured), for a
    match that is not a Fest match, a test match, and for ``result`` on a
    match with no score, so the clients hide the button. ``posted_at`` is
    when this mode last posted, or null.
    """
    closed = {"available": False, "posted_at": None}
    if not instagram_posts.can_post_club_day(current_user):
        return closed
    try:
        if _match_story_match(match_id, mode, current_user) is None:
            return closed
    except HTTPException:
        raise
    except Exception:
        logger.exception("instagram.match_story_lookup_failed", match_id=match_id)
        return closed
    return {"available": True, "posted_at": instagram_posts.match_story_posted_at(match_id, mode)}


@app.post("/api/matches/{match_id}/instagram-story")
async def post_instagram_match_story(
    match_id: int,
    body: InstagramMatchStoryPost,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Post a Fest match's preview or result card to the MissingTable Instagram Story (SB-2099).

    A person starts every post; the card is drawn as the caller, exactly as
    the share modal previews it. Returns ``{media_id, posted_at}``. 403 for
    anyone who may not post, 404 for a match that is not a Fest match (or a
    result with no score), 409 for the same mode within ten minutes, 429
    near the daily limit, 502/503 when it could not post.
    """
    if not instagram_posts.can_post_club_day(current_user):
        raise HTTPException(status_code=403, detail="You can't post this to Instagram")
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if _match_story_match(match_id, body.mode, current_user) is None:
        raise HTTPException(status_code=404, detail="There is no Fest Story card to post for this match")
    now_iso = datetime.now(UTC).isoformat()
    try:
        media_id = await instagram_posts.post_match_story(match_id, body.mode, credentials.credentials, now_iso)
    except instagram_posts.MatchStoryPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.match_story_posted", match_id=match_id, mode=body.mode)
    return {"media_id": media_id, "posted_at": now_iso}


class InstagramConferenceDayPost(BaseModel):
    age_group_id: int = Field(..., gt=0)
    stage: str = Field(..., min_length=1, max_length=100)
    conference_id: int = Field(..., gt=0)
    date: str
    mode: Literal["schedule", "results"]


def _conference_day(
    tournament_id: int, age_group_id: int, stage: str, conference_id: int, day: str
) -> tuple[dict[str, Any], tuple[dict[str, Any], str] | None, list[dict[str, Any]]] | None:
    """(conference, (anchor match, side) or None, the day's matches); None for an unknown conference."""
    conference = tournament_dao.conference(conference_id)
    if conference is None:
        return None
    # Test matches never reach the public account.
    page = tournament_dao.get_tournament_matches(
        tournament_id,
        age_group_id=age_group_id,
        stage=stage,
        conference_id=conference_id,
        on_date=day,
        include_test=False,
        limit=100,
        offset=0,
    )
    matches = (page or {}).get("matches") or []
    placed = {(r.get("team_id"), r.get("age_group_id")) for r in tournament_dao.conference_team_ages(conference_id)}
    return conference, instagram_posts.conference_day_anchor(matches, placed), matches


def _conference_day_day(date: str | None) -> str:
    day = tournament_filters.parse_on_date(date)
    if not day:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD")
    return day


@app.get("/api/tournaments/{tournament_id}/instagram-conference-day")
def get_instagram_conference_day(
    tournament_id: int,
    age_group_id: int = Query(..., gt=0, description="The age group"),
    stage: str = Query(..., min_length=1, description="The stage key, as the stage filter takes it"),
    conference_id: int = Query(..., gt=0, description="The conference (division id)"),
    date: str = Query(..., description="The day (YYYY-MM-DD)"),
    mode: Literal["schedule", "results"] = Query(..., description="schedule, or results with the scores"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Whether this viewer may post this conference's day to the Story, and what (SB-2102).

    Returns ``{available, subject, last_posted_at, anchor}``. ``subject``
    names it ("U15 · Showcase · Northeast HG · Sat Dec 5"); ``anchor``
    (``{match_id, side}``) is what the card is drawn from, for a preview
    through /api/matches/{id}/share-card with ``mode`` preview (schedule) or
    result (results). ``available`` is false for anyone who may not post,
    for a day with no matches, and for results before any score.
    """
    _visible_tournament_or_404(tournament_id, current_user)
    day = _conference_day_day(date)
    closed = {"available": False, "subject": None, "last_posted_at": None, "anchor": None}
    if not instagram_posts.can_post_club_day(current_user):
        return closed
    try:
        found = _conference_day(tournament_id, age_group_id, stage, conference_id, day)
    except Exception:
        logger.exception("instagram.conf_day_lookup_failed", tournament_id=tournament_id)
        return closed
    if found is None or found[1] is None:
        return closed
    conference, (match, side), matches = found
    if mode == "results" and not instagram_posts.has_any_score(matches):
        return closed
    subject = instagram_posts.conference_day_key(age_group_id, stage, conference_id, day)
    return {
        "available": True,
        "subject": instagram_posts.conference_day_subject(conference, match, day),
        "last_posted_at": instagram_posts.last_conference_day_post(tournament_id, subject, mode),
        "anchor": {"match_id": int(match["id"]), "side": side},
    }


@app.post("/api/tournaments/{tournament_id}/instagram-conference-day")
async def post_instagram_conference_day(
    tournament_id: int,
    body: InstagramConferenceDayPost,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Post a conference's Fest day to the MissingTable Instagram Story (SB-2102).

    A person starts every post; the card is drawn as the caller. Returns
    ``{media_id, posted_at}``. 403 for anyone who may not post, 404 for a day
    with nothing to post (or results before any score), 409 the same choice
    within ten minutes, 429 near the daily limit, 502/503 when it could not
    post.
    """
    _visible_tournament_or_404(tournament_id, current_user)
    day = _conference_day_day(body.date)
    if not instagram_posts.can_post_club_day(current_user):
        raise HTTPException(status_code=403, detail="You can't post this to Instagram")
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    found = _conference_day(tournament_id, body.age_group_id, body.stage, body.conference_id, day)
    if found is None or found[1] is None:
        raise HTTPException(status_code=404, detail="No matches to post for this conference on this day")
    _conference, (match, side), matches = found
    if body.mode == "results" and not instagram_posts.has_any_score(matches):
        raise HTTPException(status_code=404, detail="No results to post yet")
    now_iso = datetime.now(UTC).isoformat()
    try:
        media_id = await instagram_posts.post_conference_day(
            tournament_id=tournament_id,
            subject=instagram_posts.conference_day_key(body.age_group_id, body.stage, body.conference_id, day),
            mode=body.mode,
            anchor=(int(match["id"]), side),
            user_token=credentials.credentials,
            now_iso=now_iso,
        )
    except instagram_posts.ConferenceDayPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.conf_day_posted", tournament_id=tournament_id, conference_id=body.conference_id)
    return {"media_id": media_id, "posted_at": now_iso}


class InstagramConferenceTablePost(BaseModel):
    conference_id: int = Field(..., gt=0)
    # Absent: every age group.
    age_group_id: int | None = Field(None, gt=0)
    # Absent: the table now; a day: the table as it stood after it (SB-2112).
    through: str | None = None


def _through_day(value: str | None) -> str | None:
    """An optional ``through`` day: None when absent, 400 when not a date (SB-2112)."""
    if value is None or not str(value).strip():
        return None
    day = tournament_filters.parse_on_date(value)
    if not day:
        raise HTTPException(status_code=400, detail="through must be YYYY-MM-DD")
    return day


def _conference_table(
    tournament_id: int, conference_id: int, age_group_id: int | None
) -> tuple[dict[str, Any], tuple[dict[str, Any], str] | None] | None:
    """(conference, (anchor match, side) or None); None for an unknown conference."""
    conference = tournament_dao.conference(conference_id)
    if conference is None:
        return None
    # Test matches never reach the public account.
    page = tournament_dao.get_tournament_matches(
        tournament_id,
        age_group_id=age_group_id,
        conference_id=conference_id,
        include_test=False,
        limit=50,
        offset=0,
    )
    placed = {(r.get("team_id"), r.get("age_group_id")) for r in tournament_dao.conference_team_ages(conference_id)}
    return conference, instagram_posts.conference_day_anchor((page or {}).get("matches") or [], placed)


@app.get("/api/tournaments/{tournament_id}/instagram-conference-table")
def get_instagram_conference_table(
    tournament_id: int,
    conference_id: int = Query(..., gt=0, description="The conference to highlight (division id)"),
    age_group_id: int | None = Query(None, gt=0, description="One age group; absent for every age group"),
    through: str | None = Query(None, description="The table after this day (YYYY-MM-DD); absent for now"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Whether this viewer may post this conference's cross-conference table to the Story (SB-2103).

    Returns ``{available, subject, template, last_posted_at, anchor, through}``.
    ``through`` (SB-2112) posts the table as it stood after that day; the
    preview passes it on to /share-card. 400 when it is not a date.
    ``template`` is the card that posts (one age group, or all ages);
    preview it through /api/matches/{anchor.match_id}/share-card.
    ``available`` is false for anyone who may not post and for a conference
    with no match at this tournament (at this age group).
    """
    _visible_tournament_or_404(tournament_id, current_user)
    through_day = _through_day(through)
    closed = {
        "available": False,
        "subject": None,
        "template": None,
        "last_posted_at": None,
        "anchor": None,
        "through": through_day,
    }
    if not instagram_posts.can_post_club_day(current_user):
        return closed
    try:
        found = _conference_table(tournament_id, conference_id, age_group_id)
    except Exception:
        logger.exception("instagram.conf_table_lookup_failed", tournament_id=tournament_id)
        return closed
    if found is None or found[1] is None:
        return closed
    conference, (match, side) = found
    age = (match.get("age_group") or {}).get("name") or match.get("age_group_name") if age_group_id else None
    return {
        "available": True,
        "subject": instagram_posts.conference_table_subject(conference, age),
        "template": instagram_posts.conference_table_template(age_group_id),
        "last_posted_at": instagram_posts.last_conference_table_post(
            tournament_id, instagram_posts.conference_table_key(conference_id, age_group_id, through_day)
        ),
        "anchor": {"match_id": int(match["id"]), "side": side},
        "through": through_day,
    }


@app.post("/api/tournaments/{tournament_id}/instagram-conference-table")
async def post_instagram_conference_table(
    tournament_id: int,
    body: InstagramConferenceTablePost,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Post a conference's cross-conference table to the MissingTable Instagram Story (SB-2103).

    A person starts every post; the card is drawn as the caller. Returns
    ``{media_id, posted_at}``. 403 for anyone who may not post, 404 for a
    conference with no match here, 409 the same table within ten minutes,
    429 near the daily limit, 502/503 when it could not post.
    """
    _visible_tournament_or_404(tournament_id, current_user)
    through_day = _through_day(body.through)
    if not instagram_posts.can_post_club_day(current_user):
        raise HTTPException(status_code=403, detail="You can't post this to Instagram")
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    found = _conference_table(tournament_id, body.conference_id, body.age_group_id)
    if found is None or found[1] is None:
        raise HTTPException(status_code=404, detail="This conference has no matches to post here")
    _conference, (match, side) = found
    now_iso = datetime.now(UTC).isoformat()
    try:
        media_id = await instagram_posts.post_conference_table(
            tournament_id=tournament_id,
            subject=instagram_posts.conference_table_key(body.conference_id, body.age_group_id, through_day),
            template=instagram_posts.conference_table_template(body.age_group_id),
            anchor=(int(match["id"]), side),
            through=through_day,
            user_token=credentials.credentials,
            now_iso=now_iso,
        )
    except instagram_posts.ConferenceTablePostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.conf_table_posted", tournament_id=tournament_id, conference_id=body.conference_id)
    return {"media_id": media_id, "posted_at": now_iso}


def _image_story_match(match_id: int, current_user: dict[str, Any]) -> dict[str, Any] | None:
    """The match when a card of it may go to the Story: one the viewer sees, never a test match."""
    match = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
    if not match or match.get("is_test"):
        return None
    return match


@app.get("/api/matches/{match_id}/instagram-story/image")
def get_instagram_image_story(
    match_id: int,
    template: str = Query(..., description="The share modal's card, e.g. fest-photo"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Whether this viewer may post a share card of this match to the Story (SB-2106).

    Returns ``{available, posted_at}``: false for anyone who may not post
    (admins only, while Instagram posting is configured) and for a test
    match. ``posted_at`` is when this card last posted, or null.
    """
    closed = {"available": False, "posted_at": None}
    if not instagram_posts.can_post_club_day(current_user) or not instagram_posts.valid_template_name(template):
        return closed
    try:
        if _image_story_match(match_id, current_user) is None:
            return closed
    except Exception:
        logger.exception("instagram.image_story_lookup_failed", match_id=match_id)
        return closed
    return {"available": True, "posted_at": instagram_posts.image_story_posted_at(match_id, template)}


@app.post("/api/matches/{match_id}/instagram-story/image")
async def post_instagram_image_story(
    match_id: int,
    file: UploadFile = File(...),
    template: str = Form(...),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Post a share card, exactly as the admin's share modal drew it, to the Story (SB-2106).

    The modal sends the PNG it draws for Download, so a photo card, a team
    side and the card colours post as previewed. A card that is not 9:16 is
    centred on a 1080x1920 Story. Returns ``{media_id, posted_at}``. 400 not
    a card image, 403 not allowed, 404 no such match (or a test match), 409
    the same card within ten minutes, 429 near the daily limit, 502/503 when
    it could not post.
    """
    if not instagram_posts.can_post_club_day(current_user):
        raise HTTPException(status_code=403, detail="You can't post this to Instagram")
    if _image_story_match(match_id, current_user) is None:
        raise HTTPException(status_code=404, detail="Match not found")
    image = await file.read(instagram_posts.MAX_STORY_IMAGE_BYTES + 1)
    now_iso = datetime.now(UTC).isoformat()
    try:
        media_id = await instagram_posts.post_image_story(match_id, template, image, now_iso)
    except instagram_posts.ImageStoryPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.image_story_posted", match_id=match_id, template=template)
    return {"media_id": media_id, "posted_at": now_iso}


@app.post("/api/admin/instagram/carousel")
async def post_instagram_carousel(
    files: list[UploadFile] = File(...),
    caption: str = Form(""),
    dry_run: bool = Form(True),
    fingerprint: str | None = Form(None),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """A carousel feed post from supplied slides (SB-2035). Admin only.

    Dry run (the default) checks the 2-10 slides (JPEG or PNG, one shape,
    4:5 to 1.91:1) and the caption, publishes nothing, and returns
    ``{dry_run, slides, size, caption_chars, fingerprint, configured}``. A
    real post sends ``dry_run=false`` and the ``fingerprint`` that dry run
    returned, so only a previewed carousel can go out; it returns
    ``{media_id, permalink, fingerprint}``. 400 a bad slide or caption (every
    problem listed), 403 not an admin, 409 not what was previewed or already
    posted, 429 near the daily limit, 502/503 when it could not post.
    """
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    if len(files) > instagram_carousel.MAX_CAROUSEL_ITEMS:
        raise HTTPException(status_code=400, detail="A carousel takes at most 10 images.")
    images = [await f.read(instagram_carousel.MAX_IMAGE_BYTES + 1) for f in files]
    try:
        if dry_run:
            checked = instagram_carousel.check_carousel(images, caption)
            return {
                "dry_run": True,
                "slides": checked["slides"],
                "size": checked["size"],
                "caption_chars": len(caption),
                "fingerprint": checked["fingerprint"],
                "configured": instagram_carousel.configured(),
            }
        if not fingerprint:
            raise HTTPException(status_code=400, detail="A real post needs the fingerprint from its dry run.")
        result = await instagram_carousel.post_carousel(images, caption, fingerprint)
    except instagram_carousel.CarouselError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.carousel_posted", media_id=result["media_id"], user_id=current_user.get("id"))
    return {"dry_run": False, **result}


@app.post("/api/admin/instagram/reel")
async def post_instagram_reel(
    file: UploadFile = File(...),
    caption: str = Form(""),
    dry_run: bool = Form(True),
    fingerprint: str | None = Form(None),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """A Reel from a photo sequence `mt ig post-reel` stitched into an MP4 (SB-2179). Admin only.

    Dry run (the default) checks the MP4 (an MP4 with its moov atom first, at
    most 20 MB) and the caption, publishes nothing, and returns ``{dry_run,
    bytes, caption_chars, fingerprint, configured}``. A real post sends
    ``dry_run=false`` and the ``fingerprint`` that dry run returned; it returns
    ``{media_id, permalink, fingerprint}``. Errors as the carousel: 400 a bad
    video or caption, 403 not an admin, 409 not what was previewed or already
    posted, 429 near the daily limit, 502/503 when it could not post.
    """
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    video = await file.read(instagram_reel.MAX_VIDEO_BYTES + 1)
    try:
        if dry_run:
            checked = instagram_reel.check_reel(video, caption)
            return {
                "dry_run": True,
                "bytes": checked["bytes"],
                "caption_chars": len(caption),
                "fingerprint": checked["fingerprint"],
                "configured": instagram_reel.configured(),
            }
        if not fingerprint:
            raise HTTPException(status_code=400, detail="A real post needs the fingerprint from its dry run.")
        result = await instagram_reel.post_reel(video, caption, fingerprint)
    except instagram_reel.ReelError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.reel_posted", media_id=result["media_id"], user_id=current_user.get("id"))
    return {"dry_run": False, **result}


@app.get("/api/tournaments/{tournament_id}/instagram-bracket")
def get_instagram_bracket(
    tournament_id: int,
    age_group_id: str | None = Query(None, description="The bracket's age group"),
    group: str | None = Query(None, description="The bracket (its tournament_group)"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Whether this viewer may post this bracket's card to the Story (SB-2088).

    Returns ``{available, subject, last_posted_at, anchor}``. ``subject``
    names the bracket ("U16 · GA Cup Qualifier Bracket C"); ``anchor``
    (``{match_id, side}``) is the match the card is drawn from, for a
    preview through /api/matches/{id}/share-card. ``available`` is false for
    anyone who may not post (admins only, while Instagram posting is
    configured) and for a bracket with no matches, so the clients hide the
    button.
    """
    _visible_tournament_or_404(tournament_id, current_user)
    age_id, age_ok = tournament_filters.parse_age_group_id(age_group_id)
    if not age_ok or not age_id or not (group or "").strip():
        raise HTTPException(status_code=400, detail="Give age_group_id and group")
    closed = {"available": False, "subject": None, "last_posted_at": None, "anchor": None}
    if not instagram_posts.can_post_club_day(current_user):
        return closed
    try:
        match = _instagram_bracket_anchor(tournament_id, int(age_id), group)
    except Exception:
        logger.exception("instagram.bracket_lookup_failed", tournament_id=tournament_id)
        return closed
    if match is None:
        return closed
    return {
        "available": True,
        "subject": instagram_posts.bracket_subject((match.get("age_group") or {}).get("name"), group),
        "last_posted_at": instagram_posts.last_bracket_post(tournament_id, int(age_id), group),
        "anchor": {"match_id": int(match["id"]), "side": "home"},
    }


@app.post("/api/tournaments/{tournament_id}/instagram-bracket")
async def post_instagram_bracket(
    tournament_id: int,
    body: InstagramBracketPost,
    current_user: dict[str, Any] = Depends(get_current_user_required),
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
):
    """Post a bracket's card to the MissingTable Instagram Story (SB-2088).

    A person starts every post; the card is drawn as the caller, exactly as
    the share modal previews it. Returns ``{media_id, posted_at}``. 403 for
    anyone who may not post, 404 for a bracket with no matches, 409 for a
    repeat within ten minutes, 429 near the daily limit, 502/503 when it
    could not post.
    """
    _visible_tournament_or_404(tournament_id, current_user)
    if not instagram_posts.can_post_club_day(current_user):
        raise HTTPException(status_code=403, detail="You can't post this bracket to Instagram")
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    match = _instagram_bracket_anchor(tournament_id, body.age_group_id, body.group)
    if match is None:
        raise HTTPException(status_code=404, detail="This bracket has no matches to post")
    now_iso = datetime.now(UTC).isoformat()
    try:
        media_id = await instagram_posts.post_bracket_story(
            tournament_id=tournament_id,
            age_group_id=body.age_group_id,
            group=body.group,
            match_id=int(match["id"]),
            user_token=credentials.credentials,
            now_iso=now_iso,
        )
    except instagram_posts.BracketPostError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None
    logger.info("instagram.bracket_posted", tournament_id=tournament_id, age_group_id=body.age_group_id)
    return {"media_id": media_id, "posted_at": now_iso}


@app.get("/api/tournaments/{tournament_id}/conference-standings")
def get_tournament_conference_standings(
    tournament_id: int,
    league: str = Query(..., description="homegrown, academy or ppp (Pro Player Pathway)"),
    age_group_id: str | None = Query(None, description="Only this age group; every age group when absent"),
    team_id: str | None = Query(None, description="Name the conference this team plays for, to highlight it"),
    through: str | None = Query(None, description="Only matches on or before this day (YYYY-MM-DD)"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Conference-vs-conference standings of one league at a tournament (logged-in, SB-1971).

    Each row is a conference, treated like a team, counting only matches
    between two different conferences of ``league``. Returns ``{league,
    label, conferences: [{id, name, mp, w, d, l, gf, ga, gd, pts, ppg}],
    coverage: {counted, total, same_conference, other_league, unplaced,
    qualifier, to_play}, team_conference_id, through, through_day,
    result_days}``; ``ppg`` is null for a conference with no counted match,
    never zero.

    ``through`` (SB-2112) is the table as it stood after that day: later
    matches are left out of the table and its coverage; ``through_day`` is
    its number for the age group (1 on its first main-event day, SB-2115;
    null for every age group at once). ``result_days`` lists
    every day with a result as ``{date, day}``, to pick from. A ``through`` that is not a date
    is 400.

    A league other than homegrown, academy or ppp is 400. An age group or
    team that is not an id is 200 with an empty table, as on the match
    filters. An unknown tournament is 404, as is an inactive or test one for a
    viewer who cannot see it (SB-1768).
    """
    parsed_league = parse_conference_league(league)
    if parsed_league is None:
        raise HTTPException(status_code=400, detail="league must be homegrown, academy or ppp")
    through_day = _through_day(through)
    try:
        include_test = viewer_sees_test_content(current_user)
        _visible_tournament_or_404(tournament_id, current_user)
        age_id, age_ok = tournament_filters.parse_age_group_id(age_group_id)
        team, team_ok = tournament_filters.parse_age_group_id(team_id)
        if not age_ok:
            return build_conference_standings([], [], [], parsed_league) | {
                "team_conference_id": None,
                "through": through_day,
                "through_day": None,
                "result_days": [],
            }
        return tournament_dao.get_conference_standings(
            tournament_id,
            league=parsed_league,
            age_group_id=age_id,
            include_test=include_test,
            team_id=team if team_ok else None,
            through=through_day,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error computing conference standings", tournament_id=tournament_id)
        raise HTTPException(status_code=500, detail="Could not load conference tables") from e


@app.get("/api/admin/teams/lookup")
def admin_team_lookup(
    name: str,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Look up a team by name and return exact + similar matches without creating anything.

    Used by the load-tournament-matches skill to confirm team resolution before POSTing matches.
    Returns:
      { exact: team | null, similar: [team, ...] }
    """
    try:
        return tournament_dao.lookup_teams_by_name(name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/admin/tournaments")
def admin_get_tournaments(
    current_user: dict[str, Any] = Depends(require_admin),
):
    """List all tournaments including inactive ones (admin)."""
    try:
        return tournament_dao.get_all_tournaments()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/admin/tournaments", status_code=201)
def admin_create_tournament(
    payload: TournamentCreate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Create a new tournament (admin)."""
    try:
        return tournament_dao.create_tournament(
            name=payload.name,
            season_id=payload.season_id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            location=payload.location,
            description=payload.description,
            age_group_ids=payload.age_group_ids,
            is_active=payload.is_active,
            announcement=payload.announcement,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/admin/tournaments/{tournament_id}")
def admin_update_tournament(
    tournament_id: int,
    payload: TournamentUpdate,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update tournament metadata (admin)."""
    try:
        updated = tournament_dao.update_tournament(
            tournament_id=tournament_id,
            name=payload.name,
            season_id=payload.season_id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            location=payload.location,
            description=payload.description,
            age_group_ids=payload.age_group_ids,
            is_active=payload.is_active,
            announcement=payload.announcement,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Tournament not found")
        return updated
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/admin/tournaments/{tournament_id}", status_code=204)
def admin_delete_tournament(
    tournament_id: int,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Delete a tournament (admin). Matches are unlinked, not deleted."""
    try:
        tournament_dao.delete_tournament(tournament_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/api/admin/tournaments/{tournament_id}/logo")
async def admin_upload_tournament_logo(
    tournament_id: int,
    file: UploadFile = File(...),
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Upload a logo image for a tournament (admin only).

    Mirrors the club-logo flow: PNG/JPG, 2MB max, uploaded to Supabase
    Storage `tournament-logos` bucket. PNGs also get 64px/128px size
    variants so the IG share cards can pull a small render without
    downsampling the full asset at render time.
    """
    allowed_types = ["image/png", "image/jpeg", "image/jpg"]
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type. Allowed types: PNG, JPG. Got: {file.content_type}",
        )

    content = await file.read()
    max_size = 2 * 1024 * 1024  # 2MB
    if len(content) > max_size:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Maximum size is 2MB. Got: {len(content) / 1024 / 1024:.2f}MB",
        )

    ext = "png" if file.content_type == "image/png" else "jpg"
    file_path = f"{tournament_id}.{ext}"

    try:
        storage = match_dao.client.storage

        storage.from_("tournament-logos").upload(
            file_path, content, file_options={"content-type": file.content_type, "upsert": "true"}
        )

        # Size variants — only for PNGs, same as club logos.
        if ext == "png":
            _upload_logo_png_variants(storage, "tournament-logos", str(tournament_id), content)
            logger.info(f"Uploaded size variants for tournament {tournament_id}")

        public_url = versioned_url(storage.from_("tournament-logos").get_public_url(file_path), int(time.time()))

        updated = tournament_dao.update_tournament(tournament_id=tournament_id, logo_url=public_url)
        if not updated:
            raise HTTPException(status_code=404, detail=f"Tournament with id {tournament_id} not found")

        logger.info(f"Uploaded logo for tournament {tournament_id}: {public_url}")
        return {"logo_url": public_url, "tournament": updated}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading tournament logo: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to upload logo: {e!s}") from e


@app.post("/api/admin/tournaments/{tournament_id}/matches", status_code=201)
def admin_create_tournament_match(
    tournament_id: int,
    payload: TournamentMatchCreate,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Add a match to a tournament (admin)."""
    has_home = payload.home_team_id is not None or (payload.home_team_name or "").strip()
    if not has_home and payload.our_team_id is None:
        raise HTTPException(
            status_code=422,
            detail="Provide home_team_id/home_team_name and away_team_id/away_team_name",
        )
    try:
        created = tournament_dao.create_tournament_match(
            tournament_id=tournament_id,
            home_team_id=payload.home_team_id,
            home_team_name=payload.home_team_name,
            away_team_id=payload.away_team_id,
            away_team_name=payload.away_team_name,
            our_team_id=payload.our_team_id,
            opponent_name=payload.opponent_name,
            opponent_team_id=payload.opponent_team_id,
            match_date=payload.match_date,
            age_group_id=payload.age_group_id,
            season_id=payload.season_id,
            is_home=payload.is_home,
            home_score=payload.home_score,
            away_score=payload.away_score,
            home_penalty_score=payload.home_penalty_score,
            away_penalty_score=payload.away_penalty_score,
            match_status=payload.match_status,
            tournament_group=payload.tournament_group,
            tournament_round=payload.tournament_round,
            tournament_round_order=payload.tournament_round_order,
            scheduled_kickoff=payload.scheduled_kickoff,
        )
        # Skill often creates already-played matches in one shot (score + status
        # completed) — notify followers when that happens. A scheduled matchup
        # with no score is a no-op. (SB-77)
        _maybe_notify_final_score(background_tasks, None, created)
        return created
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.put("/api/admin/tournaments/{tournament_id}/matches/{match_id}")
def admin_update_tournament_match(
    tournament_id: int,
    match_id: int,
    payload: TournamentMatchUpdate,
    background_tasks: BackgroundTasks,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Update score, status, or context on a tournament match (admin)."""
    try:
        # Snapshot before the write so we only notify on a real score change —
        # the skill's upsert loop frequently re-PUTs metadata or identical
        # scores, which must stay silent. (SB-77)
        before = match_dao.get_match_by_id(match_id, include_test=viewer_sees_test_content(current_user))
        # A field sent as null is emptied; one left out is untouched (SB-2273).
        clear = fields_to_clear(payload.model_fields_set, payload.model_dump())
        updated = tournament_dao.update_tournament_match(
            match_id=match_id,
            clear=clear,
            home_score=payload.home_score,
            away_score=payload.away_score,
            home_penalty_score=payload.home_penalty_score,
            away_penalty_score=payload.away_penalty_score,
            match_status=payload.match_status,
            tournament_group=payload.tournament_group,
            tournament_round=payload.tournament_round,
            tournament_round_order=payload.tournament_round_order,
            scheduled_kickoff=payload.scheduled_kickoff,
            match_date=payload.match_date,
            swap_home_away=payload.swap_home_away,
            home_team_id=payload.home_team_id,
            away_team_id=payload.away_team_id,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Match not found")
        # Use the row the write RETURNED as `after`, not a re-read. get_match_by_id
        # is @dao_cache and update_tournament_match only invalidates the tournaments
        # cache (not matches:by_id), so a re-read here returns the stale pre-write
        # row and the score-change detector never fires. The returned row carries
        # home_score/away_score/match_status straight from the UPDATE. (SB-77)
        _maybe_notify_final_score(background_tasks, before, updated)
        return updated
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.delete("/api/admin/tournaments/{tournament_id}/matches/{match_id}", status_code=204)
def admin_delete_tournament_match(
    tournament_id: int,
    match_id: int,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Remove a match from a tournament (admin). Deletes the match record."""
    try:
        tournament_dao.delete_tournament_match(match_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


# === QoP Rankings Endpoints ===


class QoPSnapshot(BaseModel):
    """Request body for POST /api/qop-rankings.

    `detected_at` is the ISO date the scraper first observed this set of
    rankings.  The backend compares the rankings against the most recent
    stored snapshot and only writes a new row when the data has changed.
    """

    detected_at: str
    division: str
    age_group: str
    scraped_at: str | None = None
    source: str | None = None
    rankings: list[dict]


@app.post("/api/qop-rankings")
def ingest_qop_rankings(
    snapshot: QoPSnapshot,
    current_user: dict[str, Any] = Depends(require_admin_or_service_account),
):
    """Ingest a QoP rankings snapshot (admin or service account only).

    Idempotent — if the incoming rankings match the most recent stored
    snapshot for the same (division, age_group), no row is written and
    the response reports `status="unchanged"`.
    """
    try:
        result = QoPRankingsDAO.record_snapshot(match_dao.client, snapshot.model_dump())
        if result.get("status") == "inserted":
            from dao.base_dao import clear_cache

            clear_cache("mt:dao:qop:*")
        return result
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error ingesting QoP rankings: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/qop-rankings")
def get_qop_rankings(
    division_id: int = Query(..., description="Division ID"),
    age_group_id: int = Query(..., description="Age group ID"),
    snapshot_id: int | None = Query(
        None,
        description="Optional snapshot ID — omit to get the latest snapshot. "
        "Response includes prev_snapshot_id/next_snapshot_id for navigation.",
    ),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Get QoP rankings for a division/age_group with week-over-week deltas.

    When `snapshot_id` is omitted, returns the latest snapshot. When provided,
    returns that specific snapshot. In both cases the response carries
    `prev_snapshot_id` / `next_snapshot_id` (null at boundaries) so the client
    can step through history.

    Cached in Redis for 1 hour. Invalidated by POST /api/qop-rankings when a
    new snapshot is inserted, or via DELETE /api/admin/cache/qop.
    """
    from dao.base_dao import cache_get, cache_set

    cache_key = (
        f"mt:dao:qop:{division_id}:{age_group_id}:{snapshot_id}"
        if snapshot_id is not None
        else f"mt:dao:qop:{division_id}:{age_group_id}"
    )
    cached = cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        result = QoPRankingsDAO.get_with_delta(match_dao.client, division_id, age_group_id, snapshot_id)
        if result.get("has_data"):
            cache_set(cache_key, result, ttl=3600)
        return result
    except Exception as e:
        logger.error(f"Error retrieving QoP rankings: {e!s}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# =============================================================================
# Match of the Week (SB-1010)
# =============================================================================


class FeaturedReason(BaseModel):
    """One "Why this is the Match of the Week/Day" line (SB-1552, SB-1559)."""

    text: str = Field(..., min_length=1, max_length=200)
    kind: str | None = Field(None, max_length=40, description="Fact kind, e.g. stage, form, storyline.")


class MotwPick(BaseModel):
    """An admin's pick for the week."""

    match_id: int = Field(..., description="The match being featured.")
    blurb: str | None = Field(
        None,
        max_length=280,
        description=(
            "Optional editorial line for the hero card. Omitted and empty are "
            "different things: omitted leaves the blurb unset, empty clears it."
        ),
    )
    reasons: list[FeaturedReason] | None = Field(
        None,
        max_length=6,
        description=(
            "'Why this is the Match of the Week' lines. Omitted keeps the week's "
            "reasons if this match already holds it (a blurb edit) and clears "
            "them otherwise; null clears; [] records 'provided, empty'."
        ),
    )


def _motw_pool(pool: str | None) -> str | None:
    if pool is not None and pool not in MOTW_POOLS:
        raise HTTPException(status_code=400, detail=f"pool must be one of {', '.join(MOTW_POOLS)}")
    return pool


@app.get("/api/motw")
def get_match_of_the_week(
    week_start: str | None = None,
    age_group_id: int | None = None,
    pool: str | None = None,
):
    """The featured matches for a week (SB-1010, SB-1638).

    TEMPORARY exception to the invite-only rule (SB-1768 → SB-1863): the
    sb-agents MOTW readers (motw-agent, sb-support) call this with no token.
    Until they send one, it stays anonymous and real-only (no test picks for
    anyone). SB-1863 moves it to get_current_user_required.

    `week_start` is any date in the week of interest; it is snapped to that
    week's Monday, so the Matches tab can pass the Monday it is already
    showing and a caller poking at the API can pass a Saturday and still get
    the right answer. Defaults to the current week.

    One pick per (pool, age group) slot. `motw` is the pick for the slot named by
    `age_group_id` and `pool` (`main` or `pathway`); with no age group it is the
    week's first pick, main pool first, which is what apps released before
    SB-1638 show. `picks` is every slot's pick.

    Returns `motw: null` and `picks: []` with **200** when nobody has picked. A
    week with no pick is the ordinary state of this feature, and a 404 would put
    it on the error path where it triggers retries and alerts (CLAUDE.md rule 1).
    """
    pool = _motw_pool(pool)
    try:
        target = week_start_for(week_start) if week_start else week_start_for(datetime.now(UTC).date())
        picks = motw_dao.list_for_week(target, include_test=False)
        if age_group_id is None and pool is None:
            motw = picks[0] if picks else None
        else:
            motw = next(
                (
                    p
                    for p in picks
                    if (age_group_id is None or p["age_group_id"] == age_group_id) and p["pool"] == (pool or "main")
                ),
                None,
            )
        return {"week_start": target, "motw": motw, "picks": picks}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid week_start: {week_start}") from e
    except Exception as e:
        logger.error(f"Error reading match of the week: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not read match of the week") from e


@app.get("/api/admin/motw/candidates")
async def get_motw_candidates(
    week: str | None = None,
    limit: int = Query(5, ge=1, le=10),
    pool: str = "main",
    age_group: str | None = None,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Ranked Match of the Week candidates for a week (SB-1551), as `mt motw suggest` shows them.

    `pool` (`main` or `pathway`) and `age_group` (e.g. `U16`) name the slot
    (SB-1638); with no age group every age in the pool ranks together.

    The same result as mt-mcp's suggest_motw_candidates: candidates with a score
    breakdown, fact ids and the qualification rules each table feeds. An empty
    week is 200 with `candidates: []` and a `reason`; a failed read is 503.
    """
    from mt_tools.motw_candidates import suggest_from_deps

    result = await asyncio.to_thread(
        suggest_from_deps, _my_team_deps(), week, limit=limit, pool=pool, age_group=age_group
    )
    if result.error and result.error.kind == "invalid_args":
        raise HTTPException(status_code=400, detail=result.error.message)
    if result.error:
        raise HTTPException(status_code=503, detail="Match of the Week candidates are unavailable right now")
    return result.model_dump(mode="json")


LEADERBOARDS_CACHE_TTL = 300


@app.get("/api/leaderboards")
async def get_leaderboards(
    age_group: str,
    league: str = "Homegrown",
    season: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Cross-conference stat boards for a league and age group this season (SB-1781).

    The same result as mt-mcp's get_leaderboards and `mt leaders`. Logged-in
    users only: MT is invite-only, and these name teams. A stat board, not a
    ranking: conferences only meet at tournaments, and `coverage.note` says so.
    An age group with nothing played is 200 with empty boards and a `reason`;
    an unknown league, age group or season is 400; a failed read is 503.
    """
    from dao.base_dao import cache_get, cache_set
    from mt_tools.leaderboards import get_leaderboards as build_leaderboards

    # Built from a whole league's season, ~0.9 s, and the same for every viewer.
    # Under matches:, so a match write through the API clears it; the TTL bounds
    # what the ingest worker writes (SB-2286).
    key = f"mt:dao:matches:leaderboards:{league}:{age_group}:{season}:{limit}"
    cached = cache_get(key)
    if cached is not None:
        return cached

    result = await asyncio.to_thread(build_leaderboards, _my_team_deps(), league, age_group, season, limit=limit)
    if result.error and result.error.kind == "invalid_args":
        raise HTTPException(status_code=400, detail=result.error.message)
    if result.error:
        raise HTTPException(status_code=503, detail="Leaderboards are unavailable right now")
    body = result.model_dump(mode="json")
    cache_set(key, body, ttl=LEADERBOARDS_CACHE_TTL)
    return body


@app.get("/api/rankings")
async def get_rankings(
    age_group: str,
    league: str = "Homegrown",
    season: str | None = None,
    view: Literal["national", "conference"] | None = None,
    conference: str | None = None,
    listing: Literal["homegrown", "pro_academy"] = "homegrown",
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """The MT Power Rating for a league and age group, from its latest run (SB-1808).

    `listing=pro_academy` is the pro academies' own list (U16, U17, U19; SB-2139).

    The same result as mt-mcp's get_power_rating and `mt rankings`. Logged-in
    users only: MT is invite-only, and this names minors' teams. `view=national`
    is served only when the run is national; otherwise the conference lists,
    with `publication.reason`. No run yet is 200 with `teams` [] and a `reason`;
    an unknown league, age group, season or conference is 400; a failed read is 503.
    """
    from mt_tools.power_rating_read import get_power_rating

    result = await asyncio.to_thread(
        get_power_rating,
        _my_team_deps(),
        age_group,
        league,
        season,
        view=view,
        conference=conference,
        listing=listing,
    )
    if result.error and result.error.kind == "invalid_args":
        raise HTTPException(status_code=400, detail=result.error.message)
    if result.error:
        raise HTTPException(status_code=503, detail="The Power Rating is unavailable right now")
    return result.model_dump(mode="json")


@app.get("/api/rankings/teams/{team_id}")
async def get_rankings_team(
    team_id: int,
    age_group: str,
    league: str = "Homegrown",
    season: str | None = None,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """One team in the latest MT Power Rating run: why it moved (SB-1808).

    Rating, ranks, strength of schedule, the 3 matches that moved it most, every
    rated match, and one history point per week. The same result as mt-mcp's
    get_power_rating_team and `mt rankings team`. Logged-in users only. A team
    with no rated match (or no run yet) is 200 with `in_run` false and a `reason`;
    an unknown team, league, age group or season is 400; a failed read is 503.
    """
    from mt_tools.power_rating_read import get_power_rating_team

    result = await asyncio.to_thread(get_power_rating_team, _my_team_deps(), team_id, age_group, league, season)
    if result.error and result.error.kind == "invalid_args":
        raise HTTPException(status_code=400, detail=result.error.message)
    if result.error:
        raise HTTPException(status_code=503, detail="The Power Rating is unavailable right now")
    return result.model_dump(mode="json")


@app.get("/api/teams/{team_id}/dossier")
async def get_team_dossier(
    team_id: int,
    age_group_id: int | None = None,
    for_match_id: int | None = None,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """One team at one age group, inside its own conference tables (SB-1780).

    The same result as mt-mcp's get_team_dossier and `mt team dossier`. Logged-in
    users only: MT is invite-only. `for_match_id` takes the age from that match and
    says whether the team is playing up. A team with no results is 200 with null
    stats and `no_results`; an unknown team, age group or match, or neither an age
    group nor a match, is 400; a failed read is 503.
    """
    from mt_ai.tools.schemas import Viewer
    from mt_tools.team_dossier import get_team_dossier as build_dossier

    result = await asyncio.to_thread(
        build_dossier,
        _my_team_deps(),
        team_id,
        age_group_id,
        for_match_id=for_match_id,
        viewer=Viewer.from_user(current_user),
    )
    if result.error and result.error.kind == "invalid_args":
        raise HTTPException(status_code=400, detail=result.error.message)
    if result.error:
        raise HTTPException(status_code=503, detail="The team dossier is unavailable right now")
    return result.model_dump(mode="json")


# Seconds a caller should wait before retrying a 503 matchup (SB-1999).
MATCHUP_RETRY_AFTER_SECONDS = 5


@app.get("/api/matches/{match_id}/matchup")
async def get_matchup(
    match_id: int,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Both teams of one match, each inside its own conference tables (SB-1782).

    The same result as mt-mcp's get_matchup: the two team dossiers side by side,
    stat-board badges at each team's season age, and previous meetings. Logged-in
    users only: MT is invite-only. One side's dossier error is that side's
    `dossier.error`, not a failed call. An unknown match or one from another
    season is 400; a failed match read is 503.
    """
    from mt_ai.tools.schemas import Viewer
    from mt_tools.matchup import get_matchup as build_matchup

    result = await asyncio.to_thread(build_matchup, _my_team_deps(), match_id, viewer=Viewer.from_user(current_user))
    if result.error and result.error.kind == "invalid_args":
        raise HTTPException(status_code=400, detail=result.error.message)
    if result.error:
        # Transient by nature (a failed read): say when to try again (SB-1999).
        raise HTTPException(
            status_code=503,
            detail="The matchup is unavailable right now",
            headers={"Retry-After": str(MATCHUP_RETRY_AFTER_SECONDS)},
        )
    return result.model_dump(mode="json")


@app.get("/api/admin/coverage")
def get_competition_coverage(
    season_id: int | None = None,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Which conferences MT is actually receiving fixtures for (SB-1021).

    Every other "what competitions exist" endpoint derives from fixtures that
    arrived, so none of them can report a conference that sent nothing. This
    one diffs `division_age_groups` — what the league is expected to run —
    against what landed.

    `empty` rows are the finding: a conference the league runs that MT has no
    fixtures for. `unexpected` rows are the other direction, fixtures arriving
    for a combination nobody declared.

    A league with `declared: false` has no expectations on file at all, which
    is reported as such rather than as full coverage.
    """
    try:
        target = season_id or season_dao.get_current_season_id()
        if target is None:
            raise HTTPException(status_code=400, detail="No current season is set")
        return coverage_dao.report(target)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error reading competition coverage: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not read competition coverage") from e


@app.get("/api/admin/power-rating/audit")
async def get_power_rating_audit(
    age_group: str,
    league: str = "Homegrown",
    season: str | None = None,
    min_gap: int = Query(30, ge=0),  # mt_tools.power_rating.RANK_GAP_FLAG
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Elo vs Massey places in the latest Power Rating run (SB-1812), admin only.

    Teams whose two ranks, within their island, differ by more than `min_gap`
    places; `gap` is positive when Elo ranks the team higher. Investigate, never
    auto-fix. No run yet is 200 with `teams` [] and a `reason`; an unknown
    league, age group or season is 400; a failed read is 503.
    """
    from mt_tools.power_rating_audit import get_power_rating_audit as build_audit

    result = await asyncio.to_thread(build_audit, _my_team_deps(), age_group, league, season, min_gap=min_gap)
    if result.error and result.error.kind == "invalid_args":
        raise HTTPException(status_code=400, detail=result.error.message)
    if result.error:
        raise HTTPException(status_code=503, detail="The Power Rating audit is unavailable right now")
    return result.model_dump(mode="json")


@app.post("/api/admin/power-rating/recompute")
async def recompute_power_rating(
    season_id: int | None = None,
    age_group: list[str] | None = Query(None),
    league: str = "Homegrown",
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Recompute the MT Power Rating now, in-process (SB-1807).

    The same job the nightly Celery beat task runs: per age group (default
    U15, U16, U17, U19; repeat `age_group` to choose), a new run is written
    only when its input changed since the latest run. Returns the summary.
    An unknown league or age group, or no current season, is 400; an age group
    that fails is reported as `failed` in the summary, not as an error.
    """
    from services.power_rating_service import DEFAULT_AGE_GROUPS, InvalidRecomputeError, recompute

    try:
        summary = await asyncio.to_thread(
            recompute, power_rating_dao, season_id, tuple(age_group or DEFAULT_AGE_GROUPS), league
        )
    except InvalidRecomputeError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error recomputing the power rating: {e}", exc_info=True)
        raise HTTPException(status_code=503, detail="Could not recompute the power rating") from e
    return summary.model_dump(mode="json")


@app.post("/api/admin/motw")
def set_match_of_the_week(
    body: MotwPick,
    current_user: dict[str, Any] = Depends(require_motw_editor),
):
    """Feature a match, replacing whatever held its slot (SB-1010, SB-1638).

    Admins, and the MOTW agent's service account (`manage_motw`, SB-1553).

    The slot comes from the match: its week (from its own date, not today, so
    picking next week's fixture in advance fills next week's slot), its age
    group, and its pool (Pro Player Pathway or main). One pick per slot is
    enforced by a UNIQUE constraint rather than by this handler checking first
    — two admin tabs would beat the check.
    """
    try:
        reasons: Any = MOTW_KEEP_REASONS
        if "reasons" in body.model_fields_set:
            reasons = None if body.reasons is None else [r.model_dump() for r in body.reasons]
        result = motw_dao.set_for_match(
            body.match_id,
            blurb=body.blurb,
            reasons=reasons,
            selected_by=current_user.get("user_id"),
            # A service account has no user row: record which one picked (SB-1553).
            selected_by_service=current_user.get("service_name"),
        )
        if result is None:
            raise HTTPException(status_code=404, detail=f"No match with id {body.match_id}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error setting match of the week: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not set match of the week") from e


@app.delete("/api/admin/motw/{week_start}")
def clear_match_of_the_week(
    week_start: str,
    age_group_id: int | None = None,
    pool: str | None = None,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Unpick one slot, or the whole week when no slot is named (SB-1010, SB-1638).

    `age_group_id` with `pool` (default `main`) names the slot.

    Idempotent: clearing a slot nobody picked reports the same shape as
    clearing one that was, because the caller wanted it empty and it is.
    """
    pool = _motw_pool(pool)
    if age_group_id is not None and pool is None:
        pool = "main"
    try:
        target = week_start_for(week_start)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid week_start: {week_start}") from e

    try:
        cleared = motw_dao.clear_week(target, pool=pool, age_group_id=age_group_id)
        return {"week_start": target, "cleared": cleared}
    except Exception as e:
        logger.error(f"Error clearing match of the week: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not clear match of the week") from e


# =============================================================================
# Tournament Match of the Day (SB-1559)
# =============================================================================


# Same shape as the weekly pick's reasons; one model so the two cannot drift.
MotdReason = FeaturedReason


class MotdPick(BaseModel):
    """A pick for one tournament day, age group and stage (SB-1927)."""

    match_id: int = Field(..., description="The match being featured; must belong to the tournament.")
    match_date: str | None = Field(
        None, description="Optional guard: the day being picked. Rejected if the match is on a different day."
    )
    age_group_id: int | None = Field(
        None,
        description="Optional guard: the age group being picked. Rejected if the match is in a different one.",
    )
    stage: str | None = Field(
        None,
        max_length=64,
        description="Optional guard: the stage key being picked (e.g. ad_cup). Rejected if the match is in another.",
    )
    blurb: str | None = Field(None, max_length=280, description="Optional one-line headline.")
    reasons: list[MotdReason] | None = Field(
        None,
        max_length=6,
        description="Why this match. Omitted = never provided (null); [] = provided, empty.",
    )


def _iso_date(value: str, label: str) -> str:
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date().isoformat()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid {label}: {value}") from e


@app.get("/api/tournaments/{tournament_id}/motd")
def get_tournament_match_of_the_day(
    tournament_id: int,
    date: str | None = None,
    age_group_id: int | None = None,
    stage: str | None = None,
    current_user: dict[str, Any] = Depends(get_current_user_required),
):
    """Match of the Day for a tournament (SB-1559), one per age group (SB-1750) and stage (SB-1927).

    With `date`: `picks` is every age group's pick that day and `motd` is the
    one for `age_group_id` — or, with no age group, the day's first, which is
    the only pick a single-age tournament has. `{"motd": null}` when nobody
    picked that slot — **200**, not 404 (CLAUDE.md rule 1) — and never another
    age group's pick in its place.

    Without `date`: every pick in the tournament as `picks` (narrowed to
    `age_group_id` when given), so the page can choose "today" in the viewer's
    timezone rather than the server guessing which day it is at the venue.

    `stage` narrows both the same way the age group does: `motd` is then the
    pick for that stage, and never another stage's.

    An unknown tournament is 404, as is an inactive or test one for a viewer
    who cannot see it (SB-1768).
    """
    include_test = viewer_sees_test_content(current_user)
    try:
        _visible_tournament_or_404(tournament_id, current_user)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error reading match of the day: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not read match of the day") from e
    if date:
        day = _iso_date(date, "date")
        try:
            picks = motd_dao.list_for_day(tournament_id, day, include_test=include_test)
            motd = next((p for p in picks if motd_in_slot(p, age_group_id, stage)), None)
            return {"tournament_id": tournament_id, "match_date": day, "motd": motd, "picks": picks}
        except Exception as e:
            logger.error(f"Error reading match of the day: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Could not read match of the day") from e
    try:
        picks = motd_dao.list_for_tournament(tournament_id, include_test=include_test)
        picks = [p for p in picks if motd_in_slot(p, age_group_id, stage)]
        return {"tournament_id": tournament_id, "picks": picks}
    except Exception as e:
        logger.error(f"Error listing matches of the day: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not read match of the day") from e


@app.post("/api/admin/tournaments/{tournament_id}/motd")
def set_tournament_match_of_the_day(
    tournament_id: int,
    body: MotdPick,
    current_user: dict[str, Any] = Depends(require_motd_editor),
):
    """Feature a match for its tournament day, age group and stage, replacing that slot's pick.

    SB-1559, SB-1750, SB-1927. Admins, and the motd-agent's service account
    (`manage_motd`, SB-1925).

    The day, the age group and the stage come from the match itself, so
    another slot's pick for the day is untouched. A match from another
    tournament, or on a different day, age group or stage than the guards
    name, is a 400; an unknown match is a 404.
    """
    try:
        result = motd_dao.set_for_match(
            tournament_id,
            body.match_id,
            match_date=_iso_date(body.match_date, "match_date") if body.match_date else None,
            age_group_id=body.age_group_id,
            stage=body.stage,
            blurb=body.blurb,
            reasons=[r.model_dump() for r in body.reasons] if body.reasons is not None else None,
            selected_by=current_user.get("user_id"),
            # A service account has no user row: record which one picked (SB-1925).
            selected_by_service=current_user.get("service_name"),
        )
        if result is None:
            raise HTTPException(status_code=404, detail=f"No match with id {body.match_id}")
        return result
    except HTTPException:
        raise
    except MotdPickError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Error setting match of the day: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not set match of the day") from e


@app.delete("/api/admin/tournaments/{tournament_id}/motd/{match_date}")
def clear_tournament_match_of_the_day(
    tournament_id: int,
    match_date: str,
    age_group_id: int | None = None,
    stage: str | None = None,
    current_user: dict[str, Any] = Depends(require_admin),
):
    """Unpick a tournament day (SB-1559). Idempotent, like the MOTW clear.

    `age_group_id` and `stage` each narrow what is cleared (SB-1750,
    SB-1927); neither clears every pick that day. Admin only — the agent's
    account picks but never clears. `cleared` is how many went away; a
    delete that failed is a 500, never `cleared: 0`.
    """
    day = _iso_date(match_date, "match_date")
    try:
        cleared = motd_dao.clear_day(tournament_id, day, age_group_id=age_group_id, stage=stage)
        return {
            "tournament_id": tournament_id,
            "match_date": day,
            "age_group_id": age_group_id,
            "stage": stage,
            "cleared": cleared,
        }
    except Exception as e:
        logger.error(f"Error clearing match of the day: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not clear match of the day") from e


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False)
