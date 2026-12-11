"""card-renderer (SB-2007): the web's Instagram share cards as PNGs.

Loads the frontend's /render/card page (SB-2006) in headless Chromium as the
caller, waits for the page to say the card is drawn, and screenshots it. The
phone apps get exactly the card the web shares, with no second copy of any
design.

Cluster-internal only: the backend calls it (SB-2008) with the user's own
token, so the page sees what that user may see. It builds the page URL itself
from typed fields, never from a caller-supplied URL.

The token is a credential: it goes into the page's localStorage and nowhere
else. Never log it.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date  # noqa: TC003 — pydantic resolves it at runtime
from typing import Literal
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Response
from playwright.async_api import Browser, Playwright, async_playwright
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout
from pydantic import BaseModel, Field

log = logging.getLogger("card-renderer")

# Mirrors RENDERABLE_TEMPLATES in frontend/src/utils/renderCard.js.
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

CARD_SELECTOR = '[data-testid="ig-capture-card"]'
# The tallest card is a 9:16 Story; the screenshot is of the card alone.
VIEWPORT = {"width": 1080, "height": 1920}
CHROMIUM_ARGS = ["--disable-dev-shm-usage"]


@dataclass(frozen=True)
class Settings:
    base_url: str
    timeout_s: float
    concurrency: int

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            base_url=os.environ.get("CARD_BASE_URL", "https://missingtable.com").rstrip(
                "/"
            ),
            timeout_s=float(os.environ.get("CARD_TIMEOUT_S", "15")),
            concurrency=int(os.environ.get("CARD_CONCURRENCY", "1")),
        )


class RenderRequest(BaseModel):
    match_id: int = Field(gt=0)
    template: Template
    mode: Literal["preview", "result"] | None = None
    side: Literal["home", "away"] = "home"
    # The goal a live goal Story is about (SB-2097): the card names its scorer.
    goal: int | None = Field(default=None, gt=0)
    # A conference table as it stood after this day (SB-2112).
    through: date | None = None
    token: str = Field(min_length=1, repr=False)


class CardError(Exception):
    """The page said this card cannot be drawn for this match."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def card_url(base_url: str, req: RenderRequest) -> str:
    q = {"match": req.match_id, "template": req.template, "side": req.side}
    if req.mode:
        q["mode"] = req.mode
    if req.goal:
        q["goal"] = req.goal
    if req.through:
        q["through"] = req.through.isoformat()
    return f"{base_url}/render/card?{urlencode(q)}"


class Renderer:
    """One browser, a fresh context per card, `concurrency` cards at a time."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._sem = asyncio.Semaphore(settings.concurrency)
        self._lock = asyncio.Lock()
        self._pw: Playwright | None = None
        self._browser: Browser | None = None

    async def start(self) -> None:
        self._pw = await async_playwright().start()
        await self._ensure_browser()

    async def stop(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    @property
    def healthy(self) -> bool:
        return bool(self._browser and self._browser.is_connected())

    async def _ensure_browser(self) -> Browser:
        async with self._lock:
            if not self.healthy:
                assert self._pw is not None
                log.info("launching chromium")
                self._browser = await self._pw.chromium.launch(args=CHROMIUM_ARGS)
            assert self._browser is not None
            return self._browser

    async def render(self, req: RenderRequest) -> bytes:
        async with self._sem:
            browser = await self._ensure_browser()
            context = await browser.new_context(
                viewport=VIEWPORT,
                device_scale_factor=1,
                service_workers="block",
                # The site's CSP forbids eval, which wait_for_function needs.
                bypass_csp=True,
            )
            try:
                # Before any page script, so the page's first request carries it.
                await context.add_init_script(
                    f"window.localStorage.setItem('auth_token', {json.dumps(req.token)});"
                )
                page = await context.new_page()
                timeout_ms = self.settings.timeout_s * 1000
                await page.goto(
                    card_url(self.settings.base_url, req),
                    wait_until="domcontentloaded",
                    timeout=timeout_ms,
                )
                await page.wait_for_function(
                    "window.__MT_CARD_READY__ === true || !!window.__MT_CARD_ERROR__",
                    timeout=timeout_ms,
                )
                reason = await page.evaluate("window.__MT_CARD_ERROR__ || null")
                if reason:
                    raise CardError(str(reason))
                return await page.locator(CARD_SELECTOR).screenshot(
                    type="png", animations="disabled", timeout=timeout_ms
                )
            finally:
                await context.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    renderer = Renderer(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await renderer.start()
        yield
        await renderer.stop()

    app = FastAPI(
        title="card-renderer", lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.state.renderer = renderer

    @app.get("/health")
    async def health():
        if not renderer.healthy:
            raise HTTPException(503, "browser down")
        return {"status": "ok"}

    @app.post("/render", responses={200: {"content": {"image/png": {}}}})
    async def render(req: RenderRequest):
        try:
            png = await renderer.render(req)
        except CardError as e:
            # Not drawable for this match: a client error, with the page's reason.
            raise HTTPException(422, e.reason) from None
        except PlaywrightTimeout:
            log.warning(
                "render timed out: match=%s template=%s", req.match_id, req.template
            )
            raise HTTPException(504, "render timed out") from None
        except PlaywrightError as e:
            # Playwright messages carry call logs; keep the token out of them.
            detail = (e.message or "").replace(req.token, "***").splitlines()[:1]
            log.error(
                "render failed: match=%s template=%s: %s",
                req.match_id,
                req.template,
                detail,
            )
            raise HTTPException(503, "renderer error") from None
        return Response(png, media_type="image/png")

    return app


# Building the app starts nothing: the browser launches in the lifespan.
app = create_app()
