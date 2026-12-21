"""The signed-in user's profile, cached for authentication (SB-2286).

Every authenticated request used to read ``user_profiles`` before its handler
ran: one Supabase round trip (about 50 ms from the cluster) on every call. The
row is now kept in Redis for AUTH_PROFILE_TTL seconds.

The trade-off, agreed 2026-12-21: a change made where the API cannot clear
this cache (a CLI script on a laptop, SQL in the dashboard) takes up to
AUTH_PROFILE_TTL seconds to reach requests. Changes made through the API clear
it at once: player_dao's writes clear every ``mt:dao:players:*`` key, and every
other writer of ``user_profiles`` calls ``forget_user_profile``.

Only found profiles are cached, so a new signup is recognised on its first
request. With Redis off (local, tests) nothing is cached.
"""

from __future__ import annotations

import json
from typing import Any

import structlog

from dao.base_dao import get_redis_client

logger = structlog.get_logger(__name__)

AUTH_PROFILE_TTL = 60


def _auth_key(user_id: str) -> str:
    # Under players:, so the admin cache page lists and clears it with the
    # rest of the profile cache, and PLAYERS_CACHE_PATTERN covers it.
    return f"mt:dao:players:auth:{user_id}"


def cached_profile_rows(user_id: str) -> list[dict[str, Any]] | None:
    """The cached ``user_profiles`` rows for this id, or None on a miss."""
    redis_client = get_redis_client()
    if not redis_client:
        return None
    try:
        cached = redis_client.get(_auth_key(user_id))
    except Exception as e:
        logger.warning("auth_profile_cache_get_error", error=str(e))
        return None
    return json.loads(cached) if cached else None


def remember_profile_rows(user_id: str, rows: list[dict[str, Any]]) -> None:
    """Cache a found profile. An empty result is never cached."""
    if not rows:
        return
    redis_client = get_redis_client()
    if not redis_client:
        return
    try:
        redis_client.setex(_auth_key(user_id), AUTH_PROFILE_TTL, json.dumps(rows, default=str))
    except Exception as e:
        logger.warning("auth_profile_cache_set_error", error=str(e))


def forget_user_profile(user_id: str | None) -> None:
    """Drop every cached copy of this user's profile. Call after writing it."""
    if not user_id:
        return
    redis_client = get_redis_client()
    if not redis_client:
        return
    try:
        redis_client.delete(_auth_key(user_id), f"mt:dao:players:profile:{user_id}")
    except Exception as e:
        logger.warning("auth_profile_cache_forget_error", error=str(e))
