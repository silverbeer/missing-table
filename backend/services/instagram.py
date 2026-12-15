"""Publishing to the MissingTable Instagram account (SB-2017, SB-2018).

A thin client over the Instagram Graph API's content publishing flow:

1. ask how much of the daily publishing cap is left,
2. create a media container pointing at a public JPEG URL,
3. wait for the container to finish,
4. publish it.

The token is a system-user token from the "MissingTable Poster" Meta app
(Facebook-issued, so the host is graph.facebook.com) and does not expire. It
travels only in request parameters and is never logged.

Meta downloads the image itself, so `image_url` must be publicly reachable and
must be a JPEG: the only image format the API accepts.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Literal

import httpx
import structlog

logger = structlog.get_logger(__name__)

GRAPH_BASE = "https://graph.facebook.com/v21.0"
REQUEST_TIMEOUT_SECONDS = 30.0
# Images are usually ready at once; give Meta a minute before calling it stuck.
POLL_INTERVAL_SECONDS = 3.0
POLL_ATTEMPTS = 20
# Videos take minutes. Meta: "querying a container's status once per minute,
# for no more than 5 minutes". Poll a little faster, inside the same 5 minutes.
REEL_POLL_INTERVAL_SECONDS = 10.0
REEL_POLL_ATTEMPTS = 30

MediaKind = Literal["feed", "story"]
# Meta's limit on carousel items.
MAX_CAROUSEL_ITEMS = 10


class InstagramError(Exception):
    """A publish that did not happen. The message is safe to log."""


class QuotaExhausted(InstagramError):
    """The account has used its API publishing cap for the rolling 24 hours."""


@dataclass(frozen=True)
class InstagramConfig:
    enabled: bool
    access_token: str | None
    ig_user_id: str | None
    poster_user_ids: frozenset[str]

    @classmethod
    def from_env(cls) -> InstagramConfig:
        posters = os.getenv("INSTAGRAM_POSTER_USER_IDS", "")
        return cls(
            enabled=os.getenv("INSTAGRAM_POSTING_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"},
            access_token=os.getenv("INSTAGRAM_ACCESS_TOKEN") or None,
            ig_user_id=os.getenv("INSTAGRAM_USER_ID") or None,
            poster_user_ids=frozenset(p.strip() for p in posters.split(",") if p.strip()),
        )

    @property
    def ready(self) -> bool:
        """Switched on and has what it needs to call Meta."""
        return self.enabled and bool(self.access_token) and bool(self.ig_user_id)

    def posts_for(self, user_id: str | None) -> bool:
        """Whether a match this user live scores goes to Instagram."""
        return self.ready and bool(user_id) and str(user_id) in self.poster_user_ids


def _error_message(r: httpx.Response) -> str:
    try:
        err = r.json().get("error") or {}
    except ValueError:
        return f"HTTP {r.status_code}"
    # Meta's error message names the problem, never the token.
    return f"HTTP {r.status_code}: {err.get('message') or 'unknown error'} (code {err.get('code')})"


class InstagramClient:
    def __init__(self, config: InstagramConfig, *, base_url: str = GRAPH_BASE, poll_interval: float | None = None):
        if not config.access_token or not config.ig_user_id:
            raise InstagramError("Instagram is not configured")
        self._token = config.access_token
        self._ig = config.ig_user_id
        self._base = base_url.rstrip("/")
        self._poll_interval = POLL_INTERVAL_SECONDS if poll_interval is None else poll_interval
        self._reel_poll_interval = REEL_POLL_INTERVAL_SECONDS if poll_interval is None else poll_interval

    async def _call(self, client: httpx.AsyncClient, method: str, path: str, **params: Any) -> dict[str, Any]:
        params["access_token"] = self._token
        try:
            if method == "GET":
                r = await client.get(f"{self._base}/{path}", params=params)
            else:
                r = await client.post(f"{self._base}/{path}", data=params)
        except httpx.HTTPError as e:
            raise InstagramError(f"Graph API unreachable: {type(e).__name__}") from None
        if r.status_code != 200:
            raise InstagramError(_error_message(r))
        return r.json()

    async def quota_left(self, client: httpx.AsyncClient) -> int | None:
        """Posts left in the rolling 24 hours, or None if Meta would not say."""
        try:
            body = await self._call(client, "GET", f"{self._ig}/content_publishing_limit", fields="config,quota_usage")
            row = (body.get("data") or [{}])[0]
            return int(row["config"]["quota_total"]) - int(row["quota_usage"])
        except (InstagramError, KeyError, TypeError, ValueError) as e:
            # Meta enforces the cap itself at publish time; not knowing is not a reason to stop.
            logger.warning("instagram.quota_unknown", error=str(e))
            return None

    async def publish_image(
        self, image_url: str, caption: str | None = None, kind: MediaKind = "feed", *, reserve: int = 0
    ) -> str:
        """Publish one JPEG; returns the new media id. Raises InstagramError.

        `reserve` leaves that many posts of the daily cap unused, so a busy day
        of Stories cannot crowd out the final-score posts.
        """
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            left = await self.quota_left(client)
            if left is not None and left <= reserve:
                raise QuotaExhausted("Instagram publishing cap reached for the last 24 hours")

            params: dict[str, Any] = {"image_url": image_url}
            if kind == "story":
                # Stories take no caption.
                params["media_type"] = "STORIES"
            elif caption:
                params["caption"] = caption
            container = (await self._call(client, "POST", f"{self._ig}/media", **params)).get("id")
            if not container:
                raise InstagramError("Graph API returned no container id")

            await self._wait_until_finished(client, container)
            media = (await self._call(client, "POST", f"{self._ig}/media_publish", creation_id=container)).get("id")
            if not media:
                raise InstagramError("Graph API returned no media id")
            return str(media)

    async def publish_carousel(self, image_urls: list[str], caption: str | None = None, *, reserve: int = 0) -> str:
        """Publish 2-10 JPEGs as one carousel feed post; returns the new media id (SB-2035).

        One item container per image (`is_carousel_item`), then a CAROUSEL
        container that carries the caption, then publish. Counts as one post
        against the daily cap. Raises InstagramError.
        """
        if not 2 <= len(image_urls) <= MAX_CAROUSEL_ITEMS:
            raise InstagramError(f"A carousel takes 2 to {MAX_CAROUSEL_ITEMS} images")
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            left = await self.quota_left(client)
            if left is not None and left <= reserve:
                raise QuotaExhausted("Instagram publishing cap reached for the last 24 hours")

            children: list[str] = []
            for url in image_urls:
                item = (
                    await self._call(client, "POST", f"{self._ig}/media", image_url=url, is_carousel_item="true")
                ).get("id")
                if not item:
                    raise InstagramError("Graph API returned no item container id")
                children.append(str(item))
            for item in children:
                await self._wait_until_finished(client, item)

            params: dict[str, Any] = {"media_type": "CAROUSEL", "children": ",".join(children)}
            if caption:
                params["caption"] = caption
            container = (await self._call(client, "POST", f"{self._ig}/media", **params)).get("id")
            if not container:
                raise InstagramError("Graph API returned no container id")
            await self._wait_until_finished(client, container)
            media = (await self._call(client, "POST", f"{self._ig}/media_publish", creation_id=container)).get("id")
            if not media:
                raise InstagramError("Graph API returned no media id")
            return str(media)

    async def publish_reel(
        self, video_url: str, caption: str | None = None, *, share_to_feed: bool = True, reserve: int = 0
    ) -> str:
        """Publish one MP4 as a Reel; returns the new media id (SB-2179).

        A REELS container pointing at a public video URL (Meta downloads it),
        then a wait while Meta transcodes, then publish. `share_to_feed` also
        shows it on the profile grid, not only the Reels tab. Raises
        InstagramError.
        """
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            left = await self.quota_left(client)
            if left is not None and left <= reserve:
                raise QuotaExhausted("Instagram publishing cap reached for the last 24 hours")

            params: dict[str, Any] = {
                "media_type": "REELS",
                "video_url": video_url,
                "share_to_feed": "true" if share_to_feed else "false",
            }
            if caption:
                params["caption"] = caption
            container = (await self._call(client, "POST", f"{self._ig}/media", **params)).get("id")
            if not container:
                raise InstagramError("Graph API returned no container id")
            await self._wait_until_finished(
                client,
                container,
                attempts=REEL_POLL_ATTEMPTS,
                interval=self._reel_poll_interval,
            )
            media = (await self._call(client, "POST", f"{self._ig}/media_publish", creation_id=container)).get("id")
            if not media:
                raise InstagramError("Graph API returned no media id")
            return str(media)

    async def permalink(self, media_id: str) -> str | None:
        """The post's public URL, or None if Meta would not say (the post still went out)."""
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            try:
                return (await self._call(client, "GET", media_id, fields="permalink")).get("permalink")
            except InstagramError as e:
                logger.warning("instagram.permalink_unknown", error=str(e))
                return None

    async def _wait_until_finished(
        self,
        client: httpx.AsyncClient,
        container: str,
        *,
        attempts: int = POLL_ATTEMPTS,
        interval: float | None = None,
    ) -> None:
        wait = self._poll_interval if interval is None else interval
        for _ in range(attempts):
            status = (await self._call(client, "GET", container, fields="status_code")).get("status_code")
            if status == "FINISHED":
                return
            if status in {"ERROR", "EXPIRED"}:
                raise InstagramError(f"Container {status}")
            await asyncio.sleep(wait)
        raise InstagramError("Container not ready in time")
