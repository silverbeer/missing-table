"""Post the matches the owner live scores to Instagram (SB-2017).

When a person in INSTAGRAM_POSTER_USER_IDS ends a match on the live clock,
the final-score card goes to the MissingTable Instagram feed: drawn by the
card-renderer as that person (their token, their visibility), converted to
JPEG, parked behind a public expiring link (api/share_cards.py) and published
through the Graph API (services/instagram.py).

Only matches that person live scores: the trigger is their own end_match, so
a scraped result, an admin edit or another scorer's match never posts.

Once per match. A Redis key is claimed before anything is drawn; a failed
attempt releases it so a reopen-and-end can try again, and alerts the admin
channel through sb-notify. Never raises: it runs as a background task after
the scorer's response, and the scorer is pitch-side.
"""

from __future__ import annotations

import os
from typing import Any

import structlog
from fastapi import HTTPException

from api import share_cards
from notifications import ops_events
from services.instagram import InstagramClient, InstagramConfig, InstagramError

logger = structlog.get_logger(__name__)

POSTED_KEY = "mt:instagram:posted:{match_id}:final"
POSTED_TTL_SECONDS = 60 * 24 * 3600
FAILED_KIND = "mt.instagram_failed"
# A Fest match gets the Fest square post; anything else, or a Fest card the
# page will not draw for this match (422), gets the stadium card.
TEMPLATES = ("fest-post", "stadium")
DEFAULT_CAPTION_SUFFIX = "Scores, tables and brackets at missingtable.com"


def should_post(user_id: str | None) -> bool:
    """Cheap gate for the endpoint, so nothing is queued when it would not post."""
    return InstagramConfig.from_env().posts_for(user_id)


def build_caption(match: dict[str, Any]) -> str | None:
    """The Fest feed's title and details (ops_events, SB-2002), plus a pointer home."""
    event = ops_events.build_match_final_event(match)
    if event is None:
        return None
    suffix = os.getenv("INSTAGRAM_CAPTION_SUFFIX", DEFAULT_CAPTION_SUFFIX).strip()
    parts = [event["title"], event.get("body"), suffix]
    return "\n".join(p for p in parts if p)


def _claim(cache: Any, match_id: int) -> bool:
    return bool(cache.set(POSTED_KEY.format(match_id=match_id), b"1", nx=True, ex=POSTED_TTL_SECONDS))


def _release(cache: Any, match_id: int) -> None:
    try:
        cache.delete(POSTED_KEY.format(match_id=match_id))
    except Exception as e:
        logger.warning("instagram.release_failed", match_id=match_id, error=str(e))


async def _render(base_url: str, match_id: int, token: str) -> bytes:
    last: HTTPException | None = None
    for template in TEMPLATES:
        try:
            return await share_cards.render_png(
                base_url,
                {"match_id": match_id, "template": template, "mode": "result", "side": "home", "token": token},
            )
        except HTTPException as e:
            if e.status_code != 422:
                raise
            last = e
    raise last or HTTPException(422, "No card for this match")


def _alert(match_id: int, reason: str) -> None:
    ops_events._send(
        FAILED_KIND,
        {
            "source": ops_events.SOURCE,
            "kind": FAILED_KIND,
            "level": "warn",
            "title": f"Instagram post failed for match {match_id}",
            "body": reason,
            "links": [("Match", f"{ops_events._base_url()}/?matchId={match_id}")],
        },
    )


async def post_final_task(match_id: int, user_token: str) -> None:
    """Publish the final-score card for one match. Never raises."""
    config = InstagramConfig.from_env()
    if not config.ready:
        logger.info("instagram.skipped", match_id=match_id, reason="not_configured")
        return
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not renderer or cache is None:
        logger.warning("instagram.skipped", match_id=match_id, reason="renderer_or_cache_missing")
        _alert(match_id, "The card renderer or Redis is unavailable, so no card could be drawn.")
        return
    try:
        if not _claim(cache, match_id):
            logger.info("instagram.skipped", match_id=match_id, reason="already_posted")
            return
    except Exception as e:
        logger.warning("instagram.skipped", match_id=match_id, reason="claim_failed", error=str(e))
        return

    try:
        match = share_cards.get_match(match_id)
        if not match:
            raise InstagramError("match not found")
        if match.get("is_test"):
            logger.info("instagram.skipped", match_id=match_id, reason="test_match")
            _release(cache, match_id)
            return
        caption = build_caption(match)
        if caption is None:
            raise InstagramError("match has no final score")
        png = await _render(renderer, match_id, user_token)
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, caption, kind="feed")
        logger.info("instagram.posted", match_id=match_id, media_id=media_id, kind="feed")
    except HTTPException as e:
        _release(cache, match_id)
        reason = f"The card could not be drawn ({e.status_code}: {e.detail})."
        logger.warning("instagram.failed", match_id=match_id, stage="render", status=e.status_code)
        _alert(match_id, reason)
    except Exception as e:
        _release(cache, match_id)
        logger.warning("instagram.failed", match_id=match_id, error_type=type(e).__name__, error=str(e))
        _alert(match_id, str(e) if isinstance(e, InstagramError) else type(e).__name__)
