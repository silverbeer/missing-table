"""A Reel to @getmissingtable from a photo sequence we supply (SB-2179).

The sibling of the carousel (SB-2035): an admin turns 2-10 photos into an MP4
with `mt ig post-reel`, which stitches them with FFmpeg on the admin's machine
and sends the video here. The server never runs FFmpeg; it checks the MP4 is
one Meta will take, parks it behind a one-hour public link and publishes it as
a REELS container.

Every post is previewed, exactly as a carousel is: a dry run returns a
fingerprint of the video's bytes and the caption, and a real post must carry
it. `mt` encodes deterministically, so the same photos and options rebuild the
same bytes and the --go run matches its dry run.
"""

from __future__ import annotations

import struct
from typing import Any

import structlog

from api import share_cards
from notifications.instagram_carousel import CarouselError, check_caption, configured, fingerprint
from services.instagram import InstagramClient, InstagramConfig, QuotaExhausted

logger = structlog.get_logger(__name__)

# Meta takes 300 MB; a few still photos encode to well under 1 MB, and the
# video sits in Redis for an hour, so keep the door narrow.
MAX_VIDEO_BYTES = 20 * 1024 * 1024
RECENT_KEY = "mt:instagram:reel-recent:{fingerprint}"
RECENT_SECONDS = 24 * 3600

__all__ = ["MAX_VIDEO_BYTES", "ReelError", "check_reel", "configured", "post_reel"]

# A reel error is a carousel error: same statuses, same safe message.
ReelError = CarouselError


def _top_level_boxes(video: bytes) -> list[str]:
    """The MP4's top-level box types, in order. Raises ValueError when the
    file is not a well-formed ISO media file."""
    boxes: list[str] = []
    pos, end = 0, len(video)
    while pos < end:
        if end - pos < 8:
            raise ValueError("truncated box")
        size, kind = struct.unpack(">I4s", video[pos : pos + 8])
        if size == 1:
            if end - pos < 16:
                raise ValueError("truncated box")
            size = struct.unpack(">Q", video[pos + 8 : pos + 16])[0]
        elif size == 0:
            size = end - pos
        if size < 8 or pos + size > end:
            raise ValueError("bad box size")
        boxes.append(kind.decode("latin-1"))
        pos += size
    return boxes


def check_video(video: bytes) -> list[str]:
    """Problems with the MP4, in Meta's terms; empty when it is fine.

    Only the container is checked here (MP4, moov before mdat as Meta asks);
    codec, frame rate and duration are `mt`'s FFmpeg settings, and Meta has
    the last word on them when the container is processed.
    """
    if not video:
        return ["video is empty"]
    if len(video) > MAX_VIDEO_BYTES:
        return [f"video is {len(video) // 1024} KB; the limit is {MAX_VIDEO_BYTES // 1024} KB"]
    try:
        boxes = _top_level_boxes(video)
    except ValueError:
        return ["not an MP4 video"]
    if not boxes or boxes[0] != "ftyp":
        return ["not an MP4 video"]
    if "moov" not in boxes or "mdat" not in boxes:
        return ["MP4 has no video data"]
    if boxes.index("moov") > boxes.index("mdat"):
        return ["MP4's moov atom must come first (encode with -movflags +faststart)"]
    return []


def check_reel(video: bytes, caption: str) -> dict[str, Any]:
    """Validate a reel. Returns {bytes, fingerprint}; raises ReelError(400)
    listing every problem."""
    problems = check_video(video) + check_caption(caption)
    if problems:
        raise ReelError(400, "; ".join(problems))
    return {"bytes": len(video), "fingerprint": fingerprint([video], caption)}


async def post_reel(video: bytes, caption: str, approved: str) -> dict[str, Any]:
    """Publish a previewed reel. `approved` is the fingerprint its dry run returned.

    Returns {media_id, permalink, fingerprint}. Raises ReelError: 400 a bad
    video or caption, 409 not what was previewed or already posted, 429 near
    the daily cap, 502/503 when it could not post.
    """
    fp = check_reel(video, caption)["fingerprint"]
    if approved != fp:
        raise ReelError(409, "This video or this caption is not the one previewed. Run a new dry run.")
    config = InstagramConfig.from_env()
    cache = share_cards.get_cache()
    if not config.ready or cache is None:
        raise ReelError(503, "Posting to Instagram is unavailable right now.")
    recent = RECENT_KEY.format(fingerprint=fp)
    try:
        claimed = bool(cache.set(recent, b"1", nx=True, ex=RECENT_SECONDS))
    except Exception as e:
        logger.warning("instagram.reel_claim_failed", error=str(e))
        raise ReelError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise ReelError(409, "This reel was already posted in the last 24 hours.")
    client = InstagramClient(config)
    try:
        url = share_cards.stash_public_video(video)
        media_id = await client.publish_reel(url, caption or None)
    except QuotaExhausted:
        cache.delete(recent)
        raise ReelError(429, "Instagram's daily posting limit is used up. Try again later.") from None
    except Exception as e:
        cache.delete(recent)
        logger.warning("instagram.reel_publish_failed", error_type=type(e).__name__, error=str(e))
        raise ReelError(502, f"Instagram did not accept the post: {e}") from None
    permalink = await client.permalink(media_id)
    logger.info("instagram.posted", media_id=media_id, kind="reel", bytes=len(video), fingerprint=fp)
    return {"media_id": media_id, "permalink": permalink, "fingerprint": fp}
