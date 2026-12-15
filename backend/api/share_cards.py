"""Share cards as PNGs for the phone apps (SB-2008).

- GET /api/matches/{match_id}/share-card?template=&mode=&side=  — image/png

The web draws its Instagram share cards in the browser. The phone apps get
the same cards from here: the card-renderer service (SB-2007) loads the web's
/render/card page (SB-2006) in headless Chromium *as the caller*, with the
caller's own token, so the card shows exactly what that user may see, and
screenshots it.

Logged-in users only, as the web share modal (SB-659). Cached in Redis per
user, card and the match's last update, for a few minutes: a second tap or a
template switch back is instant, and a score change draws a fresh card.
"""

from __future__ import annotations

import hashlib
import os
from datetime import date  # noqa: TC003 — FastAPI resolves it at runtime
from typing import Any, Literal

import httpx
import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials  # noqa: TC002 — FastAPI resolves it at runtime

from auth import get_current_user_required, security

logger = structlog.get_logger()

router = APIRouter(tags=["share-cards"])

# Mirrors RENDERABLE_TEMPLATES in frontend/src/utils/renderCard.js and the
# Template literal in card-renderer/app.py. Change all three together.
Template = Literal[
    "fest",
    "fest-post",
    "fest-schedule",
    "fest-schedule-story",
    "fest-motd",
    "stadium",
    "tournament-round",
    "team-path",
    "team-path-story",
    # SB-2019: a club's day, and a team's conference table, as Stories.
    "club-day-story",
    "fest-conference-story",
    # SB-2088: a knockout bracket, as a Story.
    "bracket-story",
    # SB-2102: a conference's matches on a Fest day, as a Story.
    "fest-conference-day-story",
    # SB-2103: a conference table across every age group, as a Story.
    "fest-conference-all-story",
]

CACHE_TTL_SECONDS = 300
# The renderer's own page timeout is 15 s; allow for its queue and the PNG.
RENDERER_TIMEOUT_SECONDS = 30.0
RETRY_AFTER_SECONDS = "10"


def renderer_url() -> str | None:
    """The card-renderer's base URL, or None where it is not deployed."""
    return os.getenv("CARD_RENDERER_URL") or None


# ── cache ──────────────────────────────────────────────────────────────────

_bytes_redis: Any = None


def get_cache() -> Any:
    """A Redis client for raw bytes, or None. The shared DAO client decodes
    responses to str, which would mangle a PNG. Fails open: no Redis is no
    cache, never an error."""
    global _bytes_redis
    if _bytes_redis is not None:
        return _bytes_redis
    try:
        import redis

        client = redis.from_url(
            os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            decode_responses=False,
            # A down cache must cost a share at most a second, never hang it.
            socket_connect_timeout=1,
            socket_timeout=1,
        )
        client.ping()
        _bytes_redis = client
    except Exception as e:
        logger.warning("share_card_cache_unavailable", error=str(e))
        return None
    return _bytes_redis


def cache_key(
    user_id: str, match_id: int, template: str, mode: str | None, side: str, stamp: str, through: str | None = None
) -> str:
    """Per user (the card is drawn with their visibility), per match state, per day a table stands after."""
    stamp_hash = hashlib.sha256(stamp.encode()).hexdigest()[:12]
    return f"mt:share-card:v2:{user_id}:{match_id}:{template}:{mode or '-'}:{side}:{through or '-'}:{stamp_hash}"


def match_stamp(match: dict[str, Any]) -> str:
    """What makes a card stale: any update to the match, its score, shootout or status.

    The shootout is named (SB-2126): result cards print it, so a PK score
    arriving must draw a fresh card even if updated_at somehow did not move.
    """
    keys = ("updated_at", "match_status", "home_score", "away_score", "home_penalty_score", "away_penalty_score")
    return "|".join(str(match.get(k)) for k in keys)


def get_match(match_id: int) -> dict[str, Any] | None:
    from app import match_dao

    return match_dao.get_match_by_id(match_id, raise_on_error=True)


# ── renderer ───────────────────────────────────────────────────────────────


async def render_png(base_url: str, payload: dict[str, Any]) -> bytes:
    """Ask the renderer for the card. Maps its answers onto this API's."""
    try:
        async with httpx.AsyncClient(timeout=RENDERER_TIMEOUT_SECONDS) as client:
            r = await client.post(f"{base_url.rstrip('/')}/render", json=payload)
    except httpx.TimeoutException:
        raise HTTPException(504, "The card took too long to draw") from None
    except httpx.HTTPError as e:
        logger.warning("share_card_renderer_unreachable", error=type(e).__name__)
        raise _unavailable() from None
    if r.status_code == 200:
        return r.content
    if r.status_code == 422:
        # The page's reason: this card cannot be drawn for this match.
        reason = _detail(r)
        raise HTTPException(422, reason if isinstance(reason, str) else "This card can't be drawn for this match")
    if r.status_code == 504:
        raise HTTPException(504, "The card took too long to draw")
    logger.warning("share_card_renderer_failed", status=r.status_code)
    raise _unavailable()


def _detail(r: httpx.Response) -> Any:
    try:
        return r.json().get("detail")
    except ValueError:
        return None


def _unavailable() -> HTTPException:
    return HTTPException(
        503,
        "Share cards are unavailable right now",
        headers={"Retry-After": RETRY_AFTER_SECONDS},
    )


# ── endpoint ───────────────────────────────────────────────────────────────


@router.get(
    "/api/matches/{match_id}/share-card",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}, "description": "The card, 1080 px wide"}},
)
async def get_share_card(
    match_id: int,
    template: Template = Query(...),
    mode: Literal["preview", "result"] | None = Query(None),
    side: Literal["home", "away"] = Query("home"),
    through: date | None = Query(None, description="A conference table as it stood after this day (SB-2112)"),
    current_user: dict[str, Any] = Depends(get_current_user_required),
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """One Instagram share card for this match as a PNG (SB-2008).

    `template` is one of the web's cards that need nothing picked by hand (no
    uploaded photo, no Match of the Week blurb). `mode` is preview or result
    (default: the card's own, by match status); `side` picks the team for the
    team cards (schedule, path); `through` cuts a conference table card off
    after that day. 404 for an unknown match; 422 with a reason
    when the card is not offered for this match (a Fest card outside the Fest,
    the Match of the Day card for a match that is not the pick); 503 when the
    renderer is down; 504 when the card takes too long.
    """
    base = renderer_url()
    if not base:
        raise _unavailable()

    try:
        match = get_match(match_id)
    except Exception:
        raise _unavailable() from None
    if not match:
        raise HTTPException(404, "Match not found")

    user_id = str(current_user.get("user_id") or "")
    through_day = through.isoformat() if through else None
    key = cache_key(user_id, match_id, template, mode, side, match_stamp(match), through_day)
    cache = get_cache()
    if cache is not None:
        try:
            hit = cache.get(key)
            if hit:
                return Response(hit, media_type="image/png", headers={"X-Cache": "hit"})
        except Exception as e:
            logger.warning("share_card_cache_read_failed", error=str(e))

    payload = {
        "match_id": match_id,
        "template": template,
        "mode": mode,
        "side": side,
        "token": credentials.credentials,
    }
    if through_day:
        payload["through"] = through_day
    png = await render_png(base, payload)
    if cache is not None:
        try:
            cache.setex(key, CACHE_TTL_SECONDS, png)
        except Exception as e:
            logger.warning("share_card_cache_write_failed", error=str(e))
    logger.info("share_card_rendered", match_id=match_id, template=template, bytes=len(png))
    return Response(png, media_type="image/png", headers={"X-Cache": "miss"})


# ── public cards for Instagram (SB-2017) ───────────────────────────────────
#
# Instagram's publishing API downloads the image itself, from a public URL,
# and takes JPEG only. The card above is login-gated PNG, so a card bound for
# Instagram is converted and parked in Redis under a random, unguessable key
# that expires within the hour: long enough for Meta to fetch it, short enough
# that the link is dead soon after. The route below is the only public read,
# serves only what was parked, and names nothing but the key.

PUBLIC_CARD_TTL_SECONDS = 3600
PUBLIC_CARD_PREFIX = "mt:share-card:public:"
PUBLIC_VIDEO_PREFIX = "mt:share-card:public-video:"
JPEG_QUALITY = 92


def png_to_jpeg(png: bytes) -> bytes:
    """Flatten onto white (JPEG has no alpha) and re-encode."""
    import io

    from PIL import Image

    with Image.open(io.BytesIO(png)) as img:
        rgba = img.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.split()[3])
        out = io.BytesIO()
        flat.save(out, format="JPEG", quality=JPEG_QUALITY)
        return out.getvalue()


def public_api_base() -> str:
    """The public site serves /api on its own host (the render page relies on it too)."""
    return (os.getenv("PUBLIC_API_BASE_URL") or os.getenv("APP_BASE_URL") or "https://missingtable.com").rstrip("/")


def stash_public_card(jpeg: bytes) -> str:
    """Park a JPEG for a public fetch; returns its URL. Raises if Redis is down:
    without the cache there is nothing for Meta to download."""
    import secrets

    cache = get_cache()
    if cache is None:
        raise RuntimeError("share-card cache unavailable")
    key = secrets.token_urlsafe(32)
    cache.setex(f"{PUBLIC_CARD_PREFIX}{key}", PUBLIC_CARD_TTL_SECONDS, jpeg)
    return f"{public_api_base()}/api/share-cards/public/{key}.jpg"


def stash_public_video(mp4: bytes) -> str:
    """Park an MP4 for Meta to fetch (a Reel, SB-2179); returns its URL. Same
    one-hour random key as a card, under its own prefix so the .jpg route can
    never serve it. Raises if Redis is down."""
    import secrets

    cache = get_cache()
    if cache is None:
        raise RuntimeError("share-card cache unavailable")
    key = secrets.token_urlsafe(32)
    cache.setex(f"{PUBLIC_VIDEO_PREFIX}{key}", PUBLIC_CARD_TTL_SECONDS, mp4)
    return f"{public_api_base()}/api/share-cards/public/{key}.mp4"


@router.get(
    "/api/share-cards/public/{key}.jpg",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "A card parked for Instagram"}},
)
async def get_public_card(key: str):
    """A card parked for Instagram to download (SB-2017). Public by design:
    Meta fetches it without a login. 404 once the key expires."""
    cache = get_cache()
    jpeg = None
    if cache is not None and len(key) <= 64:
        try:
            jpeg = cache.get(f"{PUBLIC_CARD_PREFIX}{key}")
        except Exception as e:
            logger.warning("public_card_read_failed", error=str(e))
    if not jpeg:
        raise HTTPException(404, "Not found")
    return Response(jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get(
    "/api/share-cards/public/{key}.mp4",
    response_class=Response,
    responses={200: {"content": {"video/mp4": {}}, "description": "A reel parked for Instagram"}},
)
async def get_public_video(key: str):
    """A reel parked for Instagram to download (SB-2179). Public by design,
    like the card route above: Meta fetches it without a login. 404 once the
    key expires."""
    cache = get_cache()
    mp4 = None
    if cache is not None and len(key) <= 64:
        try:
            mp4 = cache.get(f"{PUBLIC_VIDEO_PREFIX}{key}")
        except Exception as e:
            logger.warning("public_video_read_failed", error=str(e))
    if not mp4:
        raise HTTPException(404, "Not found")
    return Response(mp4, media_type="video/mp4", headers={"Cache-Control": "no-store"})
