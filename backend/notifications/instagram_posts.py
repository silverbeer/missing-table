"""Post the matches the owner live scores to Instagram (SB-2017, SB-2018).

When a person in INSTAGRAM_POSTER_USER_IDS live scores a match, MissingTable's
Instagram follows along:

- kickoff, every goal and half-time go out as Stories (SB-2018), drawn on the
  Fest Story card (1080x1920). A match the Fest card will not draw (not a Fest
  match) gets no Stories: there is no Story card for it.
  Stories are off for every match until the scorer turns them on for that
  match while live scoring (SB-2021): a per-match flag in Redis.
- the final score goes to the feed (SB-2017): the Fest square post, or the
  stadium card for anything else, with a caption. Since SB-2038 nothing
  posts it automatically: ending the match opens a preview sheet (card,
  caption, editable hashtags) and the scorer taps Post (publish_final). The caption ends with the
  hashtags of the match's tournament, leagues, clubs and teams (SB-2037), and
  @mentions only when INSTAGRAM_MENTIONS_ENABLED is on. Never a collab.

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
import re
from datetime import date
from typing import TYPE_CHECKING, Any, Literal

import structlog
from fastapi import HTTPException

from api import share_cards
from notifications import ops_events
from services import instagram_tags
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


def build_caption(match: dict[str, Any], tags: instagram_tags.PostTags | None = None) -> str | None:
    """The Fest feed's title and details (ops_events, SB-2002), a pointer home,
    then the resolved tags (SB-2037): mentions only when switched on, hashtags."""
    event = ops_events.build_match_final_event(match)
    if event is None:
        return None
    suffix = os.getenv("INSTAGRAM_CAPTION_SUFFIX", DEFAULT_CAPTION_SUFFIX).strip()
    parts = [event["title"], event.get("body"), suffix]
    caption = "\n".join(p for p in parts if p)
    tail = instagram_tags.caption_lines(tags) if tags else []
    return f"{caption}\n\n" + "\n".join(tail) if tail else caption


def match_tags(match: dict[str, Any]) -> instagram_tags.PostTags | None:
    """The match's tags, or None when they cannot be read: a post without
    hashtags beats no post."""
    try:
        from app import match_dao

        return instagram_tags.load_match_tags(match_dao.client, match)
    except Exception as e:
        logger.warning("instagram.tags_unavailable", match_id=match.get("id"), error=str(e))
        return None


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


class FinalPostError(Exception):
    """A final-score post that did not happen; `message` is safe to show the scorer."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def final_posted(match_id: int) -> bool:
    """Whether the final-score post for this match went out. False if unknown."""
    cache = share_cards.get_cache()
    if cache is None:
        return False
    try:
        return bool(cache.get(POSTED_KEY.format(match_id=match_id)))
    except Exception:
        return False


def final_state(match_id: int, user_id: str | None) -> dict[str, bool]:
    """What the live scoring screen shows: the preview sheet, to a listed scorer only."""
    available = should_post(user_id)
    return {"available": available, "posted": available and final_posted(match_id)}


def final_draft(match: dict[str, Any]) -> dict[str, Any]:
    """The preview sheet's contents (SB-2038): every IG post is seen before it goes.

    `caption` is the text without tags; `hashtags` the resolver's suggestion,
    edited by the scorer before posting; `mentions` only what would be written
    (none while INSTAGRAM_MENTIONS_ENABLED is off). `templates` is the order
    the card is tried in, so the preview draws the card that will post.
    """
    tags = match_tags(match) or instagram_tags.PostTags()
    on = instagram_tags.mentions_enabled()
    return {
        "match_id": match.get("id"),
        "caption": build_caption(match),
        "hashtags": list(tags.hashtags),
        "mentions": list(tags.mentions) if on else [],
        "mentions_enabled": on,
        "max_hashtags": instagram_tags.API_MAX_HASHTAGS,
        "templates": list(TEMPLATES),
        "posted": final_posted(int(match.get("id") or 0)),
    }


async def publish_final(match_id: int, user_token: str, hashtags: list[str]) -> str:
    """Publish the final-score card with the hashtags the scorer approved.

    Called from the preview sheet (SB-2038), never from a trigger. Mentions
    are resolved here and written only when INSTAGRAM_MENTIONS_ENABLED is on.
    Never a collab. Returns the media id; raises FinalPostError.
    """
    config = InstagramConfig.from_env()
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not config.ready or not renderer or cache is None:
        raise FinalPostError(503, "Posting to Instagram is unavailable right now.")
    key = POSTED_KEY.format(match_id=match_id)
    try:
        if not _claim(cache, key):
            raise FinalPostError(409, "This match is already on Instagram.")
    except FinalPostError:
        raise
    except Exception as e:
        logger.warning("instagram.final_claim_failed", match_id=match_id, error=str(e))
        raise FinalPostError(503, "Posting to Instagram is unavailable right now.") from None

    try:
        match = share_cards.get_match(match_id)
        if not match:
            raise FinalPostError(404, "Match not found.")
        if match.get("is_test"):
            raise FinalPostError(409, "Test matches are never posted.")
        resolved = match_tags(match) or instagram_tags.PostTags()
        caption = build_caption(match, instagram_tags.PostTags(hashtags=hashtags, mentions=resolved.mentions))
        if caption is None:
            raise FinalPostError(409, "The match has no final score yet.")
        try:
            png = await _render(renderer, match_id, user_token)
        except HTTPException as e:
            logger.warning("instagram.failed", match_id=match_id, stage="render", status=e.status_code)
            raise FinalPostError(502, "The card could not be drawn. Try again.") from None
        try:
            url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
            media_id = await InstagramClient(config).publish_image(url, caption, kind="feed")
        except QuotaExhausted:
            raise FinalPostError(429, "Instagram's daily posting limit is used up. Try again later.") from None
        except Exception as e:
            logger.warning("instagram.failed", match_id=match_id, error_type=type(e).__name__, error=str(e))
            raise FinalPostError(502, "Instagram did not accept the post. Try again.") from None
    except FinalPostError:
        _release(cache, key)
        raise
    except Exception as e:
        _release(cache, key)
        logger.warning("instagram.failed", match_id=match_id, error_type=type(e).__name__, error=str(e))
        raise FinalPostError(502, "Instagram did not accept the post. Try again.") from None
    logger.info("instagram.posted", match_id=match_id, media_id=media_id, kind="feed", hashtags=len(hashtags))
    return media_id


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
        payload: dict[str, Any] = {
            "match_id": match_id,
            "template": STORY_TEMPLATE,
            "mode": STORY_MODES[moment],
            "side": "home",
            "token": user_token,
        }
        # A goal Story names this goal's scorer and assist (SB-2097).
        if moment == "goal" and goal_event_id:
            payload["goal"] = goal_event_id
        png = await share_cards.render_png(renderer, payload)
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


# ── a club's or team's day, posted by hand from the Fest page (SB-2019) ─────

DayScope = Literal["club", "team"]
# What each pick posts, in order. A club-wide day spans many conferences, so
# no one table fits it: a club posts its day alone.
DAY_STORIES: dict[str, tuple[tuple[str, str], ...]] = {
    "club": (("club-day-story", "Club day"),),
    "team": (("fest-schedule-story", "Team schedule"), ("fest-conference-story", "Conference table")),
}
# Optional cards: a team in no HG/AD conference has no table, and that is fine.
OPTIONAL_DAY_TEMPLATES = frozenset({"fest-conference-story"})
DAY_RECENT_KEY = "mt:instagram:day-recent:{tournament_id}:{scope}:{subject_id}:{day}"
DAY_RECENT_SECONDS = 600
DAY_LAST_KEY = "mt:instagram:day-last:{tournament_id}:{scope}:{subject_id}:{day}"
DAY_LAST_TTL_SECONDS = 3 * 24 * 3600


class DayPostError(Exception):
    """A day post that did not happen; `message` is safe to show the user."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def can_post_club_day(user: dict[str, Any] | None, club_id: int | None = None) -> bool:
    """Who may post a day. Admins only, to start (SB-2019).

    `club_id` is here so a club manager can later post their own club's day
    by adding one condition, without touching the callers.
    """
    if not user or not InstagramConfig.from_env().ready:
        return False
    return user.get("role") == "admin"


def day_stories(scope: str) -> list[dict[str, str]]:
    return [{"template": t, "label": label} for t, label in DAY_STORIES.get(scope, ())]


def choose_day_stories(scope: str, templates: list[str] | None) -> list[str]:
    """The Stories to post, in posting order (SB-2031).

    None posts every Story of the pick, as before the choice existed, so an
    older client keeps working. An empty list, or a template the pick does
    not post, is a 400.
    """
    offered = [t for t, _label in DAY_STORIES.get(scope, ())]
    if templates is None:
        return offered
    if not templates:
        raise DayPostError(400, "Choose at least one Story to post.")
    if any(t not in offered for t in templates):
        raise DayPostError(400, "That Story can't be posted for this pick.")
    return [t for t in offered if t in templates]


_LEAGUE_BADGES = {"Homegrown": "HG", "Academy": "AD"}


def day_subject(match: dict[str, Any] | None, scope: str, side: str, day: str | None) -> str | None:
    """What the confirm sheet says is posting (SB-2031).

    "IFA Academy U19 · AD" for a team, "IFA · Sat Dec 5" for a club's day.
    Public wording: HG / AD, never the league's full name. None when the
    match does not name it.
    """
    if not match:
        return None
    if scope == "club":
        name = (match.get(f"{side}_team_club") or {}).get("name")
        if not name:
            return None
        when = _short_day(day)
        return f"{name} · {when}" if when else name
    name = (match.get(f"{side}_team") or {}).get("name")
    if not name:
        return None
    age = (match.get("age_group") or {}).get("name")
    head = f"{name} {age}" if age and age != "Unknown" else name
    badge = _LEAGUE_BADGES.get(match.get(f"{side}_team_league") or "")
    return f"{head} · {badge}" if badge else head


def _short_day(day: str | None) -> str | None:
    if not day:
        return None
    try:
        d = date.fromisoformat(day)
    except ValueError:
        return None
    return f"{d:%a} {d:%b} {d.day}"


def _team_id(match: dict[str, Any], side: str) -> Any:
    return match.get(f"{side}_team_id") or (match.get(f"{side}_team") or {}).get("id")


def _age_group_id(match: dict[str, Any]) -> Any:
    """The match's age group id. Tournament match pages carry it only as
    ``age_group: {id, name}``, single matches as ``age_group_id`` (SB-2114)."""
    return match.get("age_group_id") or (match.get("age_group") or {}).get("id")


def _age_group_name(match: dict[str, Any]) -> Any:
    return match.get("age_group_name") or (match.get("age_group") or {}).get("name")


def pick_anchor(matches: list[dict[str, Any]], scope: str, subject_id: int) -> tuple[int, str] | None:
    """A match of the club's or team's day to key the cards by, and its side.

    The cards are drawn from one match and a side (the renderer's one request
    shape); any match of the day leads to the same card.
    """
    found = find_anchor(matches, scope, subject_id)
    return (int(found[0]["id"]), found[1]) if found else None


def find_anchor(matches: list[dict[str, Any]], scope: str, subject_id: int) -> tuple[dict[str, Any], str] | None:
    """pick_anchor's match itself and its side, for naming the subject."""
    for m in matches or []:
        for side in ("home", "away"):
            if scope == "club":
                hit = (m.get(f"{side}_team_club") or {}).get("id") == subject_id
            else:
                hit = _team_id(m, side) == subject_id
            if hit and m.get("id"):
                return m, side
    return None


def last_day_post(tournament_id: int, scope: str, subject_id: int, day: str) -> str | None:
    cache = share_cards.get_cache()
    if cache is None:
        return None
    key = DAY_LAST_KEY.format(tournament_id=tournament_id, scope=scope, subject_id=subject_id, day=day)
    try:
        value = cache.get(key)
    except Exception:
        return None
    return value.decode() if isinstance(value, bytes) else value


async def post_day(
    *,
    tournament_id: int,
    scope: DayScope,
    subject_id: int,
    day: str,
    anchor: tuple[int, str],
    user_token: str,
    now_iso: str,
    templates: list[str] | None = None,
) -> dict[str, Any]:
    """Draw and post a club's or team's day as Stories, in order.

    ``templates`` picks which of the pick's Stories post (SB-2031); None
    posts them all.

    Returns ``{"posted": [{template, media_id}], "incomplete": bool}``:
    incomplete when a later Story failed after an earlier one posted (the
    posted one stays up). Raises DayPostError when nothing posted.

    The user is waiting on this, so errors go back to them rather than to the
    admin channel. A double tap within DAY_RECENT_SECONDS is refused.
    """
    chosen = choose_day_stories(scope, templates)
    config = InstagramConfig.from_env()
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not config.ready or not renderer or cache is None:
        raise DayPostError(503, "Posting to Instagram is unavailable right now.")
    # The guard is per choice: posting the schedule alone does not block
    # adding the table a minute later, but the same tap twice is refused.
    recent = DAY_RECENT_KEY.format(tournament_id=tournament_id, scope=scope, subject_id=subject_id, day=day)
    if templates is not None:
        recent += ":" + "+".join(chosen)
    try:
        if not _claim_for(cache, recent, DAY_RECENT_SECONDS):
            raise DayPostError(409, "This day was just posted. Try again in a few minutes.")
    except DayPostError:
        raise
    except Exception as e:
        logger.warning("instagram.day_claim_failed", error=str(e))
        raise DayPostError(503, "Posting to Instagram is unavailable right now.") from None

    match_id, side = anchor
    client = InstagramClient(config)
    posted: list[dict[str, str]] = []
    incomplete = False
    for template in chosen:
        try:
            png = await share_cards.render_png(
                renderer, {"match_id": match_id, "template": template, "side": side, "token": user_token}
            )
        except HTTPException as e:
            if e.status_code == 422 and template in OPTIONAL_DAY_TEMPLATES:
                logger.info("instagram.day_card_skipped", template=template, reason=str(e.detail))
                continue
            logger.warning("instagram.day_render_failed", template=template, status=e.status_code)
            if posted:
                incomplete = True
                break
            _release(cache, recent)
            raise DayPostError(502, "The card could not be drawn. Try again.") from None
        try:
            url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
            media_id = await client.publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
        except QuotaExhausted:
            if posted:
                incomplete = True
                break
            _release(cache, recent)
            raise DayPostError(429, "Instagram's daily posting limit is nearly used up. Try again later.") from None
        except Exception as e:
            logger.warning("instagram.day_publish_failed", template=template, error=str(e))
            if posted:
                incomplete = True
                break
            _release(cache, recent)
            raise DayPostError(502, "Instagram did not accept the post. Try again.") from None
        posted.append({"template": template, "media_id": media_id})
        logger.info("instagram.posted", kind="story", template=template, scope=scope, subject_id=subject_id)

    if not posted and not incomplete:
        # Only optional cards were chosen, and none could be drawn.
        _release(cache, recent)
        raise DayPostError(404, "This team has no conference table to post.")

    try:
        cache.set(
            DAY_LAST_KEY.format(tournament_id=tournament_id, scope=scope, subject_id=subject_id, day=day),
            now_iso.encode(),
            ex=DAY_LAST_TTL_SECONDS,
        )
    except Exception as e:
        logger.warning("instagram.day_last_unrecorded", error=str(e))
    return {"posted": posted, "incomplete": incomplete}


def _claim_for(cache: Any, key: str, seconds: int) -> bool:
    return bool(cache.set(key, b"1", nx=True, ex=seconds))


# ── a tournament's Match of the Day, posted by hand as a Story (SB-2082) ────

MOTD_STORY_TEMPLATE = "fest-motd"
# Once per match, ever: the key holds when it posted, so the modal can say so.
MOTD_STORY_KEY = "mt:instagram:posted:{match_id}:story:motd"


class MotdPostError(Exception):
    """A Match of the Day Story that did not post; `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def motd_story_posted_at(match_id: int) -> str | None:
    """When this match's MOTD Story posted, or None (also when unknown)."""
    cache = share_cards.get_cache()
    if cache is None:
        return None
    try:
        value = cache.get(MOTD_STORY_KEY.format(match_id=match_id))
    except Exception:
        return None
    if not value:
        return None
    text = value.decode() if isinstance(value, bytes) else str(value)
    # A key from before it held a time still means "posted".
    return text if text != "1" else ""


async def post_motd_story(match_id: int, user_token: str, now_iso: str) -> str:
    """Draw the Match of the Day card as the admin and post it as a Story.

    The caller has checked that the match is a Match of the Day and that the
    person may post. The card is drawn exactly as the share modal previews it
    (without a photo). Returns the media id; raises MotdPostError.
    """
    config = InstagramConfig.from_env()
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not config.ready or not renderer or cache is None:
        raise MotdPostError(503, "Posting to Instagram is unavailable right now.")
    key = MOTD_STORY_KEY.format(match_id=match_id)
    try:
        claimed = bool(cache.set(key, now_iso.encode(), nx=True, ex=POSTED_TTL_SECONDS))
    except Exception as e:
        logger.warning("instagram.motd_claim_failed", match_id=match_id, error=str(e))
        raise MotdPostError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise MotdPostError(409, "This Match of the Day is already on the Story.")

    try:
        png = await share_cards.render_png(
            renderer,
            {"match_id": match_id, "template": MOTD_STORY_TEMPLATE, "side": "home", "token": user_token},
        )
    except HTTPException as e:
        _release(cache, key)
        logger.warning("instagram.motd_render_failed", match_id=match_id, status=e.status_code)
        if e.status_code == 422:
            raise MotdPostError(404, "This match is not a Match of the Day.") from None
        raise MotdPostError(502, "The card could not be drawn. Try again.") from None
    try:
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
    except QuotaExhausted:
        _release(cache, key)
        raise MotdPostError(429, "Instagram's daily posting limit is nearly used up. Try again later.") from None
    except Exception as e:
        _release(cache, key)
        logger.warning("instagram.motd_publish_failed", match_id=match_id, error_type=type(e).__name__, error=str(e))
        raise MotdPostError(502, "Instagram did not accept the post. Try again.") from None
    logger.info("instagram.posted", match_id=match_id, media_id=media_id, kind="story", template=MOTD_STORY_TEMPLATE)
    return media_id


# ── any Fest match's preview or result card, posted by hand (SB-2099) ──────

# The Fest Story card, the same one live scoring posts (STORY_TEMPLATE).
MATCH_STORY_MODES = ("preview", "result")
# A result is posted again as the score moves; the same tap twice is not.
MATCH_STORY_RECENT_KEY = "mt:instagram:match-story-recent:{match_id}:{mode}"
MATCH_STORY_RECENT_SECONDS = DAY_RECENT_SECONDS
MATCH_STORY_LAST_KEY = "mt:instagram:match-story-last:{match_id}:{mode}"


class MatchStoryPostError(Exception):
    """A match Story that did not post; `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def is_fest_match(match: dict[str, Any] | None) -> bool:
    """Mirrors the frontend's isFestTournament (utils/festCard.js)."""
    return "mls next fest" in str((match or {}).get("tournament_name") or "").lower()


def has_score(match: dict[str, Any] | None) -> bool:
    """A result card needs a score; absent is not 0-0."""
    m = match or {}
    return m.get("home_score") is not None and m.get("away_score") is not None


def match_story_posted_at(match_id: int, mode: str) -> str | None:
    """When this match's card in this mode last posted to the Story, or None."""
    cache = share_cards.get_cache()
    if cache is None:
        return None
    try:
        value = cache.get(MATCH_STORY_LAST_KEY.format(match_id=match_id, mode=mode))
    except Exception:
        return None
    if not value:
        return None
    return value.decode() if isinstance(value, bytes) else str(value)


async def post_match_story(match_id: int, mode: str, user_token: str, now_iso: str) -> str:
    """Draw a Fest match's Story card as the admin and post it as a Story.

    The caller has checked that the person may post and that the match is a
    Fest match (and, for a result, has a score). The card is drawn exactly as
    the share modal previews it, without a photo. Returns the media id;
    raises MatchStoryPostError. A repeat within MATCH_STORY_RECENT_SECONDS
    is refused (409).
    """
    if mode not in MATCH_STORY_MODES:
        raise MatchStoryPostError(400, "mode must be preview or result")
    config = InstagramConfig.from_env()
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not config.ready or not renderer or cache is None:
        raise MatchStoryPostError(503, "Posting to Instagram is unavailable right now.")
    recent = MATCH_STORY_RECENT_KEY.format(match_id=match_id, mode=mode)
    try:
        claimed = _claim_for(cache, recent, MATCH_STORY_RECENT_SECONDS)
    except Exception as e:
        logger.warning("instagram.match_story_claim_failed", match_id=match_id, error=str(e))
        raise MatchStoryPostError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise MatchStoryPostError(409, "This card was just posted. Try again in a few minutes.")

    try:
        png = await share_cards.render_png(
            renderer,
            {"match_id": match_id, "template": STORY_TEMPLATE, "mode": mode, "side": "home", "token": user_token},
        )
    except HTTPException as e:
        _release(cache, recent)
        logger.warning("instagram.match_story_render_failed", match_id=match_id, mode=mode, status=e.status_code)
        if e.status_code == 422:
            raise MatchStoryPostError(404, "This match has no Fest Story card.") from None
        raise MatchStoryPostError(502, "The card could not be drawn. Try again.") from None
    try:
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
    except QuotaExhausted:
        _release(cache, recent)
        raise MatchStoryPostError(429, "Instagram's daily posting limit is nearly used up. Try again later.") from None
    except Exception as e:
        _release(cache, recent)
        logger.warning(
            "instagram.match_story_publish_failed", match_id=match_id, error_type=type(e).__name__, error=str(e)
        )
        raise MatchStoryPostError(502, "Instagram did not accept the post. Try again.") from None

    try:
        cache.set(MATCH_STORY_LAST_KEY.format(match_id=match_id, mode=mode), now_iso.encode(), ex=POSTED_TTL_SECONDS)
    except Exception as e:
        logger.warning("instagram.match_story_last_unrecorded", match_id=match_id, error=str(e))
    logger.info(
        "instagram.posted", match_id=match_id, media_id=media_id, kind="story", template=STORY_TEMPLATE, mode=mode
    )
    return media_id


# ── any share card, exactly as the modal drew it, posted by hand (SB-2106) ──

# The modal posts the PNG it draws for Download, so a photo card, a team side
# and the card colours post as previewed. Server-drawn Stories above stay for
# the apps.
IMAGE_STORY_RECENT_KEY = "mt:instagram:image-story-recent:{match_id}:{template}"
IMAGE_STORY_RECENT_SECONDS = DAY_RECENT_SECONDS
IMAGE_STORY_LAST_KEY = "mt:instagram:image-story-last:{match_id}:{template}"
MAX_STORY_IMAGE_BYTES = 10 * 1024 * 1024
# A share card is at most 1080x1920; anything far past it is not one.
MAX_STORY_IMAGE_SIDE = 4096
STORY_SIZE = (1080, 1920)
# Behind a card that is not 9:16 (a square or 4:5 post): the Fest dusk.
STORY_BACKGROUND = (28, 18, 38)
_TEMPLATE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


class ImageStoryPostError(Exception):
    """A card Story that did not post; `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def valid_template_name(template: str | None) -> bool:
    """A card's name, as the modal calls it ("fest-photo"); only used in keys and logs."""
    return bool(template and _TEMPLATE_NAME.match(template))


def story_canvas(image: bytes) -> bytes:
    """The uploaded card as a 1080x1920 Story JPEG. Raises ValueError if it is not an image.

    A 9:16 card is scaled to fill; any other shape (a square or 4:5 post) is
    fitted inside and centred on the Fest dusk, so nothing is cropped.
    """
    import io

    from PIL import Image

    with Image.open(io.BytesIO(image)) as img:
        if img.format not in ("PNG", "JPEG"):
            raise ValueError("not a PNG or JPEG")
        w, h = img.size
        if not (0 < w <= MAX_STORY_IMAGE_SIDE and 0 < h <= MAX_STORY_IMAGE_SIDE):
            raise ValueError("image size out of range")
        rgba = img.convert("RGBA")
    target_w, target_h = STORY_SIZE
    scale = min(target_w / w, target_h / h)
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    card = rgba.resize(size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", STORY_SIZE, STORY_BACKGROUND)
    canvas.paste(card, ((target_w - size[0]) // 2, (target_h - size[1]) // 2), mask=card.split()[3])
    out = io.BytesIO()
    canvas.save(out, format="JPEG", quality=share_cards.JPEG_QUALITY)
    return out.getvalue()


def image_story_posted_at(match_id: int, template: str) -> str | None:
    """When this match's card last posted to the Story, or None (also when unknown)."""
    cache = share_cards.get_cache()
    if cache is None:
        return None
    try:
        value = cache.get(IMAGE_STORY_LAST_KEY.format(match_id=match_id, template=template))
    except Exception:
        return None
    if not value:
        return None
    return value.decode() if isinstance(value, bytes) else str(value)


async def post_image_story(match_id: int, template: str, image: bytes, now_iso: str) -> str:
    """Post a card the admin's browser drew as a Story. Returns the media id.

    The caller has checked the person may post and the match is not a test
    match. Raises ImageStoryPostError: 400 not a card image, 409 the same
    card within IMAGE_STORY_RECENT_SECONDS, 429/502/503 as other Stories.
    """
    if not valid_template_name(template):
        raise ImageStoryPostError(400, "Unknown card")
    if not image or len(image) > MAX_STORY_IMAGE_BYTES:
        raise ImageStoryPostError(400, "The card image is missing or too large.")
    try:
        jpeg = story_canvas(image)
    except Exception:
        raise ImageStoryPostError(400, "The card is not an image.") from None
    config = InstagramConfig.from_env()
    cache = share_cards.get_cache()
    if not config.ready or cache is None:
        raise ImageStoryPostError(503, "Posting to Instagram is unavailable right now.")
    recent = IMAGE_STORY_RECENT_KEY.format(match_id=match_id, template=template)
    try:
        claimed = _claim_for(cache, recent, IMAGE_STORY_RECENT_SECONDS)
    except Exception as e:
        logger.warning("instagram.image_story_claim_failed", match_id=match_id, error=str(e))
        raise ImageStoryPostError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise ImageStoryPostError(409, "This card was just posted. Try again in a few minutes.")
    try:
        url = share_cards.stash_public_card(jpeg)
        media_id = await InstagramClient(config).publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
    except QuotaExhausted:
        _release(cache, recent)
        raise ImageStoryPostError(429, "Instagram's daily posting limit is nearly used up. Try again later.") from None
    except Exception as e:
        _release(cache, recent)
        logger.warning(
            "instagram.image_story_publish_failed", match_id=match_id, error_type=type(e).__name__, error=str(e)
        )
        raise ImageStoryPostError(502, "Instagram did not accept the post. Try again.") from None
    try:
        cache.set(
            IMAGE_STORY_LAST_KEY.format(match_id=match_id, template=template), now_iso.encode(), ex=POSTED_TTL_SECONDS
        )
    except Exception as e:
        logger.warning("instagram.image_story_last_unrecorded", match_id=match_id, error=str(e))
    logger.info(
        "instagram.posted", match_id=match_id, media_id=media_id, kind="story", template=template, source="modal"
    )
    return media_id


# ── a conference's Fest day, posted by hand as a Story (SB-2102) ────────────

CONFERENCE_DAY_TEMPLATE = "fest-conference-day-story"
# The admin's words for the two moments -> the card's own modes.
CONFERENCE_DAY_MODES: dict[str, str] = {"schedule": "preview", "results": "result"}
CONFERENCE_DAY_RECENT_KEY = "mt:instagram:conf-day-recent:{tournament_id}:{subject}:{mode}"
CONFERENCE_DAY_RECENT_SECONDS = DAY_RECENT_SECONDS
CONFERENCE_DAY_LAST_KEY = "mt:instagram:conf-day-last:{tournament_id}:{subject}:{mode}"
CONFERENCE_DAY_LAST_TTL_SECONDS = 30 * 24 * 3600


class ConferenceDayPostError(Exception):
    """A conference day Story that did not post; `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def conference_day_anchor(
    matches: list[dict[str, Any]], placed: set[tuple[int, int]]
) -> tuple[dict[str, Any], str] | None:
    """A match of the day and the side whose team is placed in the conference.

    The render page reads the conference from that side's team at the match's
    age group, and the age group, stage and day from the match. Test matches
    never.
    """
    for m in matches or []:
        if not m.get("id") or m.get("is_test"):
            continue
        for side in ("home", "away"):
            team = _team_id(m, side)
            if team is not None and (team, _age_group_id(m)) in placed:
                return m, side
    return None


def has_any_score(matches: list[dict[str, Any]]) -> bool:
    """A results card needs at least one score; absent is not 0-0."""
    return any(m.get("home_score") is not None and m.get("away_score") is not None for m in matches or [])


def conference_day_subject(conference: dict[str, Any], match: dict[str, Any], day: str | None) -> str:
    """What the sheet says is posting: "U15 · Showcase · Northeast HG · Sat Dec 5"."""
    league = {"Homegrown": "HG", "Academy": "AD"}.get(str(conference.get("league") or ""), "")
    name = " ".join(p for p in (str(conference.get("name") or ""), league) if p)
    age = _age_group_name(match)
    stage = match.get("stage_label") or _humanize(match.get("tournament_round"))
    parts = [age if age and age != "Unknown" else None, stage, name, _short_day(day)]
    return " · ".join(p for p in parts if p)


def _humanize(key: Any) -> str | None:
    text = str(key or "").strip()
    return text.replace("_", " ").title() if text else None


def conference_day_key(age_group_id: int, stage: str, conference_id: int, day: str) -> str:
    return f"{age_group_id}:{stage}:{conference_id}:{day}"


def last_conference_day_post(tournament_id: int, subject: str, mode: str) -> str | None:
    """When this conference day last posted in this mode, or None (also when unknown)."""
    cache = share_cards.get_cache()
    if cache is None:
        return None
    try:
        value = cache.get(CONFERENCE_DAY_LAST_KEY.format(tournament_id=tournament_id, subject=subject, mode=mode))
    except Exception:
        return None
    return value.decode() if isinstance(value, bytes) else value


async def post_conference_day(
    *,
    tournament_id: int,
    subject: str,
    mode: str,
    anchor: tuple[int, str],
    user_token: str,
    now_iso: str,
) -> str:
    """Draw a conference day's card as the admin and post it as a Story.

    The caller has checked the person may post and found the anchor. ``mode``
    is schedule or results. Returns the media id; raises
    ConferenceDayPostError. The same choice within
    CONFERENCE_DAY_RECENT_SECONDS is refused (409).
    """
    if mode not in CONFERENCE_DAY_MODES:
        raise ConferenceDayPostError(400, "mode must be schedule or results")
    config = InstagramConfig.from_env()
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not config.ready or not renderer or cache is None:
        raise ConferenceDayPostError(503, "Posting to Instagram is unavailable right now.")
    recent = CONFERENCE_DAY_RECENT_KEY.format(tournament_id=tournament_id, subject=subject, mode=mode)
    try:
        claimed = _claim_for(cache, recent, CONFERENCE_DAY_RECENT_SECONDS)
    except Exception as e:
        logger.warning("instagram.conf_day_claim_failed", error=str(e))
        raise ConferenceDayPostError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise ConferenceDayPostError(409, "This was just posted. Try again in a few minutes.")

    match_id, side = anchor
    try:
        png = await share_cards.render_png(
            renderer,
            {
                "match_id": match_id,
                "template": CONFERENCE_DAY_TEMPLATE,
                "mode": CONFERENCE_DAY_MODES[mode],
                "side": side,
                "token": user_token,
            },
        )
    except HTTPException as e:
        _release(cache, recent)
        logger.warning("instagram.conf_day_render_failed", match_id=match_id, status=e.status_code)
        raise ConferenceDayPostError(502, "The card could not be drawn. Try again.") from None
    try:
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
    except QuotaExhausted:
        _release(cache, recent)
        raise ConferenceDayPostError(
            429, "Instagram's daily posting limit is nearly used up. Try again later."
        ) from None
    except Exception as e:
        _release(cache, recent)
        logger.warning(
            "instagram.conf_day_publish_failed", match_id=match_id, error_type=type(e).__name__, error=str(e)
        )
        raise ConferenceDayPostError(502, "Instagram did not accept the post. Try again.") from None

    try:
        cache.set(
            CONFERENCE_DAY_LAST_KEY.format(tournament_id=tournament_id, subject=subject, mode=mode),
            now_iso.encode(),
            ex=CONFERENCE_DAY_LAST_TTL_SECONDS,
        )
    except Exception as e:
        logger.warning("instagram.conf_day_last_unrecorded", error=str(e))
    logger.info(
        "instagram.posted", match_id=match_id, media_id=media_id, kind="story", template=CONFERENCE_DAY_TEMPLATE
    )
    return media_id


# ── a conference's cross-conference table, posted by hand (SB-2103) ────────

# One age group draws the team-day table card; all ages has its own.
CONFERENCE_TABLE_TEMPLATE = "fest-conference-story"
CONFERENCE_TABLE_ALL_TEMPLATE = "fest-conference-all-story"
CONFERENCE_TABLE_RECENT_KEY = "mt:instagram:conf-table-recent:{tournament_id}:{subject}"
CONFERENCE_TABLE_RECENT_SECONDS = DAY_RECENT_SECONDS
CONFERENCE_TABLE_LAST_KEY = "mt:instagram:conf-table-last:{tournament_id}:{subject}"
CONFERENCE_TABLE_LAST_TTL_SECONDS = 30 * 24 * 3600


class ConferenceTablePostError(Exception):
    """A conference table Story that did not post; `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def conference_table_template(age_group_id: int | None) -> str:
    return CONFERENCE_TABLE_TEMPLATE if age_group_id else CONFERENCE_TABLE_ALL_TEMPLATE


def conference_table_key(conference_id: int, age_group_id: int | None, through: str | None = None) -> str:
    """One table: a conference, an age group (or all), and the day it stands after (SB-2112).

    The table now keeps its SB-2103 key, so a post from before stays known.
    """
    key = f"{conference_id}:{age_group_id or 'all'}"
    return f"{key}:through-{through}" if through else key


def conference_table_subject(conference: dict[str, Any], age_group: str | None) -> str:
    """What the sheet says is posting: "Northeast HG · U15" or "Northeast HG · All ages"."""
    league = {"Homegrown": "HG", "Academy": "AD"}.get(str(conference.get("league") or ""), "")
    name = " ".join(p for p in (str(conference.get("name") or ""), league) if p)
    age = age_group if age_group and age_group != "Unknown" else "All ages"
    return f"{name} · {age}"


def last_conference_table_post(tournament_id: int, subject: str) -> str | None:
    """When this conference table last posted, or None (also when unknown)."""
    cache = share_cards.get_cache()
    if cache is None:
        return None
    try:
        value = cache.get(CONFERENCE_TABLE_LAST_KEY.format(tournament_id=tournament_id, subject=subject))
    except Exception:
        return None
    return value.decode() if isinstance(value, bytes) else value


async def post_conference_table(
    *,
    tournament_id: int,
    subject: str,
    template: str,
    anchor: tuple[int, str],
    user_token: str,
    now_iso: str,
    through: str | None = None,
) -> str:
    """Draw a conference table card as the admin and post it as a Story.

    The caller has checked the person may post and found the anchor (a match
    whose side team is placed in the conference). Returns the media id;
    raises ConferenceTablePostError. The same table within
    CONFERENCE_TABLE_RECENT_SECONDS is refused (409).
    """
    if template not in (CONFERENCE_TABLE_TEMPLATE, CONFERENCE_TABLE_ALL_TEMPLATE):
        raise ConferenceTablePostError(400, "Unknown conference table card")
    config = InstagramConfig.from_env()
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not config.ready or not renderer or cache is None:
        raise ConferenceTablePostError(503, "Posting to Instagram is unavailable right now.")
    recent = CONFERENCE_TABLE_RECENT_KEY.format(tournament_id=tournament_id, subject=subject)
    try:
        claimed = _claim_for(cache, recent, CONFERENCE_TABLE_RECENT_SECONDS)
    except Exception as e:
        logger.warning("instagram.conf_table_claim_failed", error=str(e))
        raise ConferenceTablePostError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise ConferenceTablePostError(409, "This table was just posted. Try again in a few minutes.")

    match_id, side = anchor
    payload = {"match_id": match_id, "template": template, "side": side, "token": user_token}
    if through:
        payload["through"] = through
    try:
        png = await share_cards.render_png(renderer, payload)
    except HTTPException as e:
        _release(cache, recent)
        logger.warning("instagram.conf_table_render_failed", match_id=match_id, status=e.status_code)
        raise ConferenceTablePostError(502, "The card could not be drawn. Try again.") from None
    try:
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
    except QuotaExhausted:
        _release(cache, recent)
        raise ConferenceTablePostError(
            429, "Instagram's daily posting limit is nearly used up. Try again later."
        ) from None
    except Exception as e:
        _release(cache, recent)
        logger.warning(
            "instagram.conf_table_publish_failed", match_id=match_id, error_type=type(e).__name__, error=str(e)
        )
        raise ConferenceTablePostError(502, "Instagram did not accept the post. Try again.") from None

    try:
        cache.set(
            CONFERENCE_TABLE_LAST_KEY.format(tournament_id=tournament_id, subject=subject),
            now_iso.encode(),
            ex=CONFERENCE_TABLE_LAST_TTL_SECONDS,
        )
    except Exception as e:
        logger.warning("instagram.conf_table_last_unrecorded", error=str(e))
    logger.info("instagram.posted", match_id=match_id, media_id=media_id, kind="story", template=template)
    return media_id


# ── a tournament's knockout bracket, posted by hand as a Story (SB-2088) ────

BRACKET_STORY_TEMPLATE = "bracket-story"
# The rounds the bracket card draws (frontend utils/bracketLayout); the
# anchor is one of them, so the card is drawn from a bracket match.
BRACKET_CARD_ROUNDS = frozenset({"round_of_32", "round_of_16", "quarterfinal", "semifinal", "final"})
# A bracket is posted again as results come in; the same tap twice is not.
BRACKET_RECENT_KEY = "mt:instagram:bracket-recent:{tournament_id}:{age_group_id}:{group}"
BRACKET_RECENT_SECONDS = DAY_RECENT_SECONDS
BRACKET_LAST_KEY = "mt:instagram:bracket-last:{tournament_id}:{age_group_id}:{group}"
BRACKET_LAST_TTL_SECONDS = 30 * 24 * 3600


class BracketPostError(Exception):
    """A bracket Story that did not post; `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def bracket_anchor(matches: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A bracket match to key the card by: the renderer's one request shape.

    The render page reads the bracket from its tournament, age group and
    group, so any bracket match draws the same card. Test matches never.
    """
    for m in matches or []:
        if m.get("id") and not m.get("is_test") and m.get("tournament_round") in BRACKET_CARD_ROUNDS:
            return m
    return None


def bracket_subject(age_group: str | None, group: str) -> str:
    """What the modal says is posting: "U16 · GA Cup Qualifier Bracket C"."""
    return f"{age_group} · {group}" if age_group and age_group != "Unknown" else group


def _bracket_key(template: str, tournament_id: int, age_group_id: int, group: str) -> str:
    return template.format(tournament_id=tournament_id, age_group_id=age_group_id, group=group)


def last_bracket_post(tournament_id: int, age_group_id: int, group: str) -> str | None:
    """When this bracket last posted to the Story, or None (also when unknown)."""
    cache = share_cards.get_cache()
    if cache is None:
        return None
    try:
        value = cache.get(_bracket_key(BRACKET_LAST_KEY, tournament_id, age_group_id, group))
    except Exception:
        return None
    return value.decode() if isinstance(value, bytes) else value


async def post_bracket_story(
    *,
    tournament_id: int,
    age_group_id: int,
    group: str,
    match_id: int,
    user_token: str,
    now_iso: str,
) -> str:
    """Draw a bracket's card as the admin and post it as a Story.

    The caller has checked the person may post and found ``match_id`` in the
    bracket. The card is drawn exactly as the share modal previews it.
    Returns the media id; raises BracketPostError. A repeat within
    BRACKET_RECENT_SECONDS is refused (409).
    """
    config = InstagramConfig.from_env()
    renderer = share_cards.renderer_url()
    cache = share_cards.get_cache()
    if not config.ready or not renderer or cache is None:
        raise BracketPostError(503, "Posting to Instagram is unavailable right now.")
    recent = _bracket_key(BRACKET_RECENT_KEY, tournament_id, age_group_id, group)
    try:
        claimed = _claim_for(cache, recent, BRACKET_RECENT_SECONDS)
    except Exception as e:
        logger.warning("instagram.bracket_claim_failed", error=str(e))
        raise BracketPostError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise BracketPostError(409, "This bracket was just posted. Try again in a few minutes.")

    try:
        png = await share_cards.render_png(
            renderer,
            {"match_id": match_id, "template": BRACKET_STORY_TEMPLATE, "side": "home", "token": user_token},
        )
    except HTTPException as e:
        _release(cache, recent)
        logger.warning("instagram.bracket_render_failed", match_id=match_id, status=e.status_code)
        raise BracketPostError(502, "The card could not be drawn. Try again.") from None
    try:
        url = share_cards.stash_public_card(share_cards.png_to_jpeg(png))
        media_id = await InstagramClient(config).publish_image(url, kind="story", reserve=STORY_QUOTA_RESERVE)
    except QuotaExhausted:
        _release(cache, recent)
        raise BracketPostError(429, "Instagram's daily posting limit is nearly used up. Try again later.") from None
    except Exception as e:
        _release(cache, recent)
        logger.warning("instagram.bracket_publish_failed", match_id=match_id, error_type=type(e).__name__, error=str(e))
        raise BracketPostError(502, "Instagram did not accept the post. Try again.") from None

    try:
        cache.set(
            _bracket_key(BRACKET_LAST_KEY, tournament_id, age_group_id, group),
            now_iso.encode(),
            ex=BRACKET_LAST_TTL_SECONDS,
        )
    except Exception as e:
        logger.warning("instagram.bracket_last_unrecorded", error=str(e))
    logger.info("instagram.posted", match_id=match_id, media_id=media_id, kind="story", template=BRACKET_STORY_TEMPLATE)
    return media_id
