"""A carousel feed post to @getmissingtable from images we supply (SB-2035).

Marketing posts (a feature launch, a recap) are not tied to a match, so they
come in as files: 2-10 slides and a caption, sent by an admin through
`mt ig post-carousel`, usually from the `ig-post` Claude skill.

Every post is previewed. A dry run checks the slides and caption and returns a
fingerprint of exactly those bytes; a real post must carry the fingerprint it
was previewed with, so nothing that was not previewed can go out, and any edit
after the preview needs a new one.
"""

from __future__ import annotations

import hashlib
import io
import re
from typing import Any

import structlog

from api import share_cards
from services.instagram import MAX_CAROUSEL_ITEMS, InstagramClient, InstagramConfig, QuotaExhausted

logger = structlog.get_logger(__name__)

MIN_ITEMS = 2
MAX_IMAGE_BYTES = 8 * 1024 * 1024  # Meta's limit for a feed image
MAX_SIDE = 4096
# Meta crops feed images outside 4:5 (portrait) to 1.91:1 (landscape).
MIN_RATIO = 4 / 5
MAX_RATIO = 1.91
RATIO_TOLERANCE = 0.01
MAX_CAPTION_CHARS = 2200
MAX_HASHTAGS = 30
MAX_MENTIONS = 20
RECENT_KEY = "mt:instagram:carousel-recent:{fingerprint}"
RECENT_SECONDS = 24 * 3600
_HASHTAG = re.compile(r"(?<!\w)#\w+")
_MENTION = re.compile(r"(?<!\w)@[\w.]+")


class CarouselError(Exception):
    """A carousel that will not post; `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def fingerprint(images: list[bytes], caption: str) -> str:
    """What a preview approved: every slide's bytes, in order, and the caption."""
    h = hashlib.sha256()
    for img in images:
        h.update(hashlib.sha256(img).digest())
    h.update(caption.encode())
    return h.hexdigest()[:16]


def check_caption(caption: str) -> list[str]:
    """Problems with a caption, in Meta's terms; empty when it is fine."""
    problems = []
    if len(caption) > MAX_CAPTION_CHARS:
        problems.append(f"caption is {len(caption)} characters; the limit is {MAX_CAPTION_CHARS}")
    if (n := len(_HASHTAG.findall(caption))) > MAX_HASHTAGS:
        problems.append(f"caption has {n} hashtags; the limit is {MAX_HASHTAGS}")
    if (n := len(_MENTION.findall(caption))) > MAX_MENTIONS:
        problems.append(f"caption has {n} @mentions; the limit is {MAX_MENTIONS}")
    return problems


def to_jpeg(image: bytes) -> tuple[bytes, tuple[int, int]]:
    """One slide as a JPEG and its size. Raises ValueError naming the problem."""
    from PIL import Image

    if not image:
        raise ValueError("empty file")
    if len(image) > MAX_IMAGE_BYTES:
        raise ValueError(f"{len(image) // 1024} KB; the limit is {MAX_IMAGE_BYTES // 1024} KB")
    try:
        img = Image.open(io.BytesIO(image))
        img.load()
    except Exception:
        raise ValueError("not an image") from None
    with img:
        if img.format not in ("PNG", "JPEG"):
            raise ValueError(f"{img.format} image; send JPEG or PNG")
        w, h = img.size
        if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
            raise ValueError(f"{w}x{h} is out of range")
        if img.format == "JPEG" and img.mode == "RGB":
            return image, (w, h)
        rgba = img.convert("RGBA")
    flat = Image.new("RGB", rgba.size, (255, 255, 255))
    flat.paste(rgba, mask=rgba.split()[3])
    out = io.BytesIO()
    flat.save(out, format="JPEG", quality=share_cards.JPEG_QUALITY)
    return out.getvalue(), (w, h)


def check_carousel(images: list[bytes], caption: str) -> dict[str, Any]:
    """Validate a carousel. Returns {slides, size, fingerprint, jpegs}; raises
    CarouselError(400) listing every problem, slide by slide."""
    if not MIN_ITEMS <= len(images) <= MAX_CAROUSEL_ITEMS:
        raise CarouselError(400, f"A carousel takes {MIN_ITEMS} to {MAX_CAROUSEL_ITEMS} images; got {len(images)}.")
    problems: list[str] = []
    jpegs: list[bytes] = []
    sizes: list[tuple[int, tuple[int, int]]] = []  # (slide number, size)
    for n, image in enumerate(images, start=1):
        try:
            jpeg, size = to_jpeg(image)
        except ValueError as e:
            problems.append(f"slide {n}: {e}")
            continue
        jpegs.append(jpeg)
        sizes.append((n, size))
    if sizes:
        first, (w0, h0) = sizes[0]
        ratio = w0 / h0
        if not MIN_RATIO - RATIO_TOLERANCE <= ratio <= MAX_RATIO + RATIO_TOLERANCE:
            problems.append(f"slide {first}: {w0}x{h0} is outside Instagram's 4:5 to 1.91:1 range")
        for n, (w, h) in sizes[1:]:
            if abs(w / h - ratio) > RATIO_TOLERANCE:
                problems.append(f"slide {n}: {w}x{h} does not match slide {first}'s shape ({w0}x{h0})")
    problems += check_caption(caption)
    if problems:
        raise CarouselError(400, "; ".join(problems))
    return {
        "slides": len(jpegs),
        "size": f"{sizes[0][1][0]}x{sizes[0][1][1]}",
        "fingerprint": fingerprint(images, caption),
        "jpegs": jpegs,
    }


def configured() -> bool:
    return InstagramConfig.from_env().ready


async def post_carousel(images: list[bytes], caption: str, approved: str) -> dict[str, Any]:
    """Publish a previewed carousel. `approved` is the fingerprint its dry run returned.

    Returns {media_id, permalink, fingerprint}. Raises CarouselError: 400 a
    bad slide or caption, 409 not what was previewed or already posted,
    429 near the daily cap, 502/503 when it could not post.
    """
    checked = check_carousel(images, caption)
    fp = checked["fingerprint"]
    if approved != fp:
        raise CarouselError(409, "These slides or this caption are not the ones previewed. Run a new dry run.")
    config = InstagramConfig.from_env()
    cache = share_cards.get_cache()
    if not config.ready or cache is None:
        raise CarouselError(503, "Posting to Instagram is unavailable right now.")
    recent = RECENT_KEY.format(fingerprint=fp)
    try:
        claimed = bool(cache.set(recent, b"1", nx=True, ex=RECENT_SECONDS))
    except Exception as e:
        logger.warning("instagram.carousel_claim_failed", error=str(e))
        raise CarouselError(503, "Posting to Instagram is unavailable right now.") from None
    if not claimed:
        raise CarouselError(409, "This carousel was already posted in the last 24 hours.")
    client = InstagramClient(config)
    try:
        urls = [share_cards.stash_public_card(j) for j in checked["jpegs"]]
        media_id = await client.publish_carousel(urls, caption or None)
    except QuotaExhausted:
        cache.delete(recent)
        raise CarouselError(429, "Instagram's daily posting limit is used up. Try again later.") from None
    except Exception as e:
        cache.delete(recent)
        logger.warning("instagram.carousel_publish_failed", error_type=type(e).__name__, error=str(e))
        raise CarouselError(502, f"Instagram did not accept the post: {e}") from None
    permalink = await client.permalink(media_id)
    logger.info("instagram.posted", media_id=media_id, kind="carousel", slides=checked["slides"], fingerprint=fp)
    return {"media_id": media_id, "permalink": permalink, "fingerprint": fp}
