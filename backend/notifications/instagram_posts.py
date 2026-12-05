"""Post the matches the owner live scores to Instagram (SB-2017, SB-2018).

When a person in INSTAGRAM_POSTER_USER_IDS live scores a match, MissingTable's
Instagram follows along:

- kickoff, every goal and half-time go out as Stories (SB-2018), drawn on the
  Fest Story card (1080x1920). A match the Fest card will not draw (not a Fest
  match) gets no Stories: there is no Story card for it.
  Stories are off for every match until the scorer turns them on for that
  match while live scoring (SB-2021): a per-match flag in Redis.
- the final score goes to the feed (SB-2017): the Fest square post, or the
  stadium card for anything else, with a caption.

Every card is drawn by the card-renderer as that person (their token, their
visibility), converted to JPEG, parked behind a public expiring link
(api/share_cards.py) and published through the Graph API (services/instagram.py).

Only matches that person live scores: the trigger is their own clock or goal
tap, so a scraped result, an admin edit or another scorer's match never posts.

Each moment posts once. A Redis key is claimed before anything is drawn; a
failed attempt releases it. Nothing here raises: these run as background tasks
after the scorer's response, and the scorer is pitch-side.
"""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING, Any, Literal

import structlog
from fastapi import HTTPException

from api import share_cards
from notifications import ops_events
from services.instagram import InstagramClient, InstagramConfig, InstagramError, QuotaExhausted

if TYPE_CHECKING:
    from collections.abc import Callable

logger = structlog.get_logger(__name__)

POSTED_KEY = "mt:instagram:posted:{match_id}:final"
STORY_KEY = "mt:instagram:posted:{match_id}:story:{moment}"
POSTED_TTL_SECONDS = 60 * 24 * 3600
FAILED_KIND = "mt.instagram_failed"
# A Fest match gets the Fest square post; anything else, or a Fest card the
# page will not draw for this match (422), gets the stadium card.
TEMPLATES = ("fest-post", "stadium")
DEFAULT_CAPTION_SUFFIX = "Scores, tables and brackets at missingtable.com"

Moment = Literal["kickoff", "goal", "halftime"]
STORY_TEMPLATE = "fest"
# Before kickoff the card is the matchup; after it, the score so far.
STORY_MODES: dict[str, str] = {"kickoff": "preview", "goal": "result", "halftime": "result"}
# A goal is often tapped by mistake and undone within seconds. Wait, then post
# only if it still stands, so an undone goal never reaches Instagram.
GOAL_STORY_DELAY_SECONDS = 45.0
# Stories leave this many of the 100 daily posts for the final-score posts.
STORY_QUOTA_RESERVE = 10
# The scorer's per-match "Post Instagram Stories" switch (SB-2021). Present =
# on. Outlives any match; a lost key means no Stories, the safe direction.
STORIES_KEY = "mt:instagram:stories:{match_id}"
STORIES_TTL_SECONDS = 3 * 24 * 3600


def should_post(user_id: str | None) -> bool:
    """Cheap gate for the endpoints, so nothing is queued when it would not post."""
    return InstagramConfig.from_env().posts_for(user_id)


def stories_on(match_id: int) -> bool:
    """Whether the scorer turned Stories on for this match. False if unknown."""
    cache = share_cards.get_cache()
    if cache is None:
        return False
    try:
        return bool(cache.get(STORIES_KEY.format(match_id=match_id)))
    except Exception as e:
        logger.warning("instagram.stories_flag_unreadable", match_id=match_id, error=str(e))
        return False


def set_stories(match_id: int, enabled: bool) -> None:
    """Turn Stories on or off for one match. Raises RuntimeError without Redis."""
    cache = share_cards.get_cache()
    if cache is None:
        raise RuntimeError("cache unavailable")
    key = STORIES_KEY.format(match_id=match_id)
    if enabled:
        cache.set(key, b"1", ex=STORIES_TTL_SECONDS)
    else:
        cache.delete(key)


def stories_state(match_id: int, user_id: str | None) -> dict[str, bool]:
    """What the live scoring screen shows: the switch, only to a listed scorer."""
    available = should_post(user_id)
    return {"available": available, "enabled": available and stories_on(match_id)}


def build_caption(match: dict[str, Any]) -> str | None:
    """The Fest feed's title and details (ops_events, SB-2002), plus a pointer home."""
    event = ops_events.build_match_final_event(match)
    if event is None:
        return None
    suffix = os.getenv("INSTAGRAM_CAPTION_SUFFIX", DEFAULT_CAPTION_SUFFIX).strip()
    parts = [event["title"], event.get("body"), suffix]
    return "\n".join(p for p in parts if p)


def _claim(cache: Any, key: str) -> bool:
    return bool(cache.set(key, b"1", nx=True, ex=POSTED_TTL_SECONDS))


def _release(cache: Any, key: str) -> None:
    try:
        cache.delete(key)
    except Exception as e:
        logger.warning("instagram.release_failed", key=key, error=str(e))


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


def _ready(match_id: int) -> tuple[InstagramConfig, str, Any] | None:
    """Config, renderer URL and cache, or None (logged, and alerted if broken)."""
    config = InstagramConfig.from_env()
    if not config.ready:
        logger.info("instagram.skipped", match_id=match_id, reason="not_configured")
        return None
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not renderer or cache is None:
        logger.warning("instagram.skipped", match_id=match_id, reason="renderer_or_cache_missing")
        _alert(match_id, "The card renderer or Redis is unavailable, so no card could be drawn.")
        return None
    return config, renderer, cache


def _claimed(cache: Any, key: str, match_id: int) -> bool:
    try:
        if _claim(cache, key):
            return True
        logger.info("instagram.skipped", match_id=match_id, key=key, reason="already_posted")
    except Exception as e:
        logger.warning("instagram.skipped", match_id=match_id, key=key, reason="claim_failed", error=str(e))
    return False


async def post_final_task(match_id: int, user_token: str) -> None:
    """Publish the final-score card for one match to the feed. Never raises."""
    ready = _ready(match_id)
    if ready is None:
        return
    config, renderer, cache = ready
    key = POSTED_KEY.format(match_id=match_id)
    if not _claimed(cache, key, match_id):
        return

    try:
        match = share_cards.get_match(match_id)
        if not match:
            raise InstagramError("match not found")
        if match.get("is_test"):
            logger.info("instagram.skipped", match_id=match_id, reason="test_match")
            _release(cache, key)
            return
        caption = build_caption(match)
        if caption is None:
            raise InstagramError("match has no final score")
        png = await _render(renderer, match_id, user_token)
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, caption, kind="feed")
        logger.info("instagram.posted", match_id=match_id, media_id=media_id, kind="feed")
    except HTTPException as e:
        _release(cache, key)
        reason = f"The card could not be drawn ({e.status_code}: {e.detail})."
        logger.warning("instagram.failed", match_id=match_id, stage="render", status=e.status_code)
        _alert(match_id, reason)
    except Exception as e:
        _release(cache, key)
        logger.warning("instagram.failed", match_id=match_id, error_type=type(e).__name__, error=str(e))
        _alert(match_id, str(e) if isinstance(e, InstagramError) else type(e).__name__)


async def post_story_task(
    match_id: int,
    user_token: str,
    moment: Moment,
    *,
    goal_event_id: int | None = None,
    still_stands: Callable[[], bool] | None = None,
    delay: float = 0.0,
) -> None:
    """Publish one live moment of a Fest match as a Story. Never raises.

    A goal is keyed by its event id, so each goal posts once; `still_stands`
    is asked after `delay`, so a goal undone in the meantime does not post.
    """
    if _ready(match_id) is None:
        return
    if not stories_on(match_id):
        logger.info("instagram.skipped", match_id=match_id, moment=moment, reason="stories_off")
        return
    if delay:
        await asyncio.sleep(delay)
        # Switched off during the wait: honour it.
        if not stories_on(match_id):
            logger.info("instagram.skipped", match_id=match_id, moment=moment, reason="stories_off")
            return
    if still_stands is not None and not still_stands():
        logger.info("instagram.skipped", match_id=match_id, moment=moment, reason="undone")
        return
    # Re-read after the wait: the switch or the cache may have changed.
    ready = _ready(match_id)
    if ready is None:
        return
    config, renderer, cache = ready
    key = STORY_KEY.format(match_id=match_id, moment=f"goal:{goal_event_id}" if moment == "goal" else moment)
    if not _claimed(cache, key, match_id):
        return

    try:
        match = share_cards.get_match(match_id)
        if not match:
            raise InstagramError("match not found")
        if match.get("is_test"):
            logger.info("instagram.skipped", match_id=match_id, moment=moment, reason="test_match")
            _release(cache, key)
            return
        png = await share_cards.render_png(
            renderer,
            {
                "match_id": match_id,
                "template": STORY_TEMPLATE,
                "mode": STORY_MODES[moment],
                "side": "home",
                "token": user_token,
            },
        )
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
        logger.info("instagram.posted", match_id=match_id, media_id=media_id, kind="story", moment=moment)
    except HTTPException as e:
        _release(cache, key)
        if e.status_code == 422:
            # Not a Fest match: no Story card exists for it. Expected, not a failure.
            logger.info("instagram.skipped", match_id=match_id, moment=moment, reason="no_story_card")
            return
        logger.warning("instagram.failed", match_id=match_id, moment=moment, stage="render", status=e.status_code)
        _alert(match_id, f"The {moment} Story could not be drawn ({e.status_code}: {e.detail}).")
    except QuotaExhausted:
        # Stories stop short of the cap on purpose; saying so every goal is noise.
        _release(cache, key)
        logger.warning("instagram.skipped", match_id=match_id, moment=moment, reason="story_quota_reserve")
    except Exception as e:
        _release(cache, key)
        logger.warning("instagram.failed", match_id=match_id, moment=moment, error_type=type(e).__name__, error=str(e))
        detail = str(e) if isinstance(e, InstagramError) else type(e).__name__
        _alert(match_id, f"The {moment} Story did not post: {detail}")
