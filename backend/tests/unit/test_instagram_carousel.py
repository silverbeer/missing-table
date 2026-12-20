"""Carousel feed posts from supplied slides (SB-2035): the Graph client over a
fake Meta, the slide and caption checks, the preview fingerprint, and the
admin endpoint."""

from __future__ import annotations

import io

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from api import share_cards
from notifications import instagram_carousel as ic
from services import instagram
from services.instagram import InstagramClient, InstagramConfig, InstagramError
from tests.unit.test_instagram_posts import FakeCache

pytestmark = [pytest.mark.unit, pytest.mark.backend]

TOKEN = "secret-token-never-logged"
CONFIG = InstagramConfig(enabled=True, access_token=TOKEN, ig_user_id="1784", poster_user_ids=frozenset())
ADMIN = {"id": "admin-1", "role": "admin"}
MANAGER = {"id": "mgr-1", "role": "team_manager"}


def _img(size=(1080, 1350), fmt="JPEG", color=(30, 60, 175)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format=fmt)
    return out.getvalue()


# ── Graph client ───────────────────────────────────────────────────────────


@pytest.fixture
def meta(monkeypatch):
    """A fake Graph API that hands out a new container id per /media call."""
    state = {"quota": (0, 100), "calls": [], "fail": {}, "n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = (
            dict(request.url.params) if request.method == "GET" else dict(httpx.QueryParams(request.content.decode()))
        )
        state["calls"].append((request.method, path, params))
        for fragment, (status, body) in state["fail"].items():
            if fragment in path:
                return httpx.Response(status, json=body)
        if path.endswith("/content_publishing_limit"):
            used, total = state["quota"]
            return httpx.Response(200, json={"data": [{"quota_usage": used, "config": {"quota_total": total}}]})
        if path.endswith("/media"):
            state["n"] += 1
            return httpx.Response(200, json={"id": f"c{state['n']}"})
        if path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "media-9"})
        if path.endswith("/media-9"):
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/p/abc/"})
        if "/c" in path:
            return httpx.Response(200, json={"status_code": "FINISHED"})
        return httpx.Response(404, json={"error": {"message": "unknown"}})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        instagram.httpx, "AsyncClient", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw)
    )
    return state


def _client():
    return InstagramClient(CONFIG, poll_interval=0)


class TestPublishCarousel:
    async def test_items_then_carousel_then_publish(self, meta):
        media = await _client().publish_carousel(["https://x/1.jpg", "https://x/2.jpg"], "Launch")
        assert media == "media-9"
        posts = [(p, params) for m, p, params in meta["calls"] if m == "POST"]
        assert posts[0][1] == {"image_url": "https://x/1.jpg", "is_carousel_item": "true", "access_token": TOKEN}
        assert posts[1][1]["image_url"] == "https://x/2.jpg"
        carousel = posts[2][1]
        assert carousel["media_type"] == "CAROUSEL"
        assert carousel["children"] == "c1,c2"
        assert carousel["caption"] == "Launch"
        assert posts[3][0].endswith("/media_publish") and posts[3][1]["creation_id"] == "c3"

    async def test_items_carry_no_caption(self, meta):
        await _client().publish_carousel(["https://x/1.jpg", "https://x/2.jpg"], "Launch")
        items = [params for m, p, params in meta["calls"] if m == "POST" and params.get("is_carousel_item")]
        assert all("caption" not in p for p in items)

    @pytest.mark.parametrize("n", [1, 11])
    async def test_two_to_ten_items(self, meta, n):
        with pytest.raises(InstagramError, match="2 to 10"):
            await _client().publish_carousel([f"https://x/{i}.jpg" for i in range(n)])
        assert meta["calls"] == []

    async def test_meta_error_is_reported_without_the_token(self, meta):
        meta["fail"]["/media"] = (400, {"error": {"message": "Unsupported image", "code": 9004}})
        with pytest.raises(InstagramError) as e:
            await _client().publish_carousel(["https://x/1.jpg", "https://x/2.jpg"])
        assert "Unsupported image" in str(e.value)
        assert TOKEN not in str(e.value)

    async def test_full_quota_publishes_nothing(self, meta):
        meta["quota"] = (100, 100)
        with pytest.raises(instagram.QuotaExhausted):
            await _client().publish_carousel(["https://x/1.jpg", "https://x/2.jpg"])
        assert not [c for c in meta["calls"] if c[0] == "POST"]

    async def test_permalink(self, meta):
        assert await _client().permalink("media-9") == "https://www.instagram.com/p/abc/"

    async def test_unknown_permalink_is_none(self, meta):
        meta["fail"]["/media-9"] = (500, {"error": {"message": "boom"}})
        assert await _client().permalink("media-9") is None


# ── checks ─────────────────────────────────────────────────────────────────


class TestCheckCarousel:
    def test_good_carousel(self):
        r = ic.check_carousel([_img(), _img(fmt="PNG")], "Hello #MissingTable")
        assert r["slides"] == 2 and r["size"] == "1080x1350"
        assert len(r["fingerprint"]) == 16
        assert all(j[:2] == b"\xff\xd8" for j in r["jpegs"])

    def test_one_slide_is_not_a_carousel(self):
        with pytest.raises(ic.CarouselError, match="2 to 10 images; got 1"):
            ic.check_carousel([_img()], "")

    def test_every_problem_is_listed_by_slide(self):
        with pytest.raises(ic.CarouselError) as e:
            ic.check_carousel([_img(), b"not an image", _img(size=(1080, 1080)), _img(fmt="GIF")], "")
        msg = e.value.message
        assert "slide 2: not an image" in msg
        assert "slide 3: 1080x1080 does not match slide 1's shape (1080x1350)" in msg
        assert "slide 4: GIF image" in msg

    def test_shape_is_measured_against_the_first_good_slide(self):
        with pytest.raises(ic.CarouselError) as e:
            ic.check_carousel([b"junk", _img(), _img(size=(1080, 1080))], "")
        assert "slide 3: 1080x1080 does not match slide 2's shape (1080x1350)" in e.value.message

    def test_too_tall_is_refused(self):
        with pytest.raises(ic.CarouselError, match=r"4:5 to 1\.91:1"):
            ic.check_carousel([_img(size=(1080, 1920)), _img(size=(1080, 1920))], "")

    def test_caption_limits(self):
        tags = " ".join(f"#t{i}" for i in range(31))
        with pytest.raises(ic.CarouselError, match="31 hashtags; the limit is 30"):
            ic.check_carousel([_img(), _img()], tags)
        with pytest.raises(ic.CarouselError, match="2201 characters"):
            ic.check_carousel([_img(), _img()], "x" * 2201)

    def test_fingerprint_changes_with_any_edit(self):
        a, b = _img(), _img(color=(200, 120, 20))
        base = ic.fingerprint([a, b], "cap")
        assert ic.fingerprint([a, b], "cap") == base
        assert ic.fingerprint([b, a], "cap") != base
        assert ic.fingerprint([a, b], "cap!") != base
        assert ic.fingerprint([a, _img(color=(10, 200, 90))], "cap") != base


# ── posting ────────────────────────────────────────────────────────────────


@pytest.fixture
def poster(monkeypatch):
    state = {"cache": FakeCache(), "published": [], "error": None}
    monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
    monkeypatch.setattr(share_cards, "get_cache", lambda: state["cache"])

    async def fake_publish(self, urls, caption=None, *, reserve=0):
        if state["error"]:
            raise state["error"]
        state["published"].append((urls, caption))
        return "media-9"

    async def fake_permalink(self, media_id):
        return "https://www.instagram.com/p/abc/"

    monkeypatch.setattr(InstagramClient, "publish_carousel", fake_publish)
    monkeypatch.setattr(InstagramClient, "permalink", fake_permalink)
    return state


class TestPostCarousel:
    async def test_posts_what_was_previewed(self, poster):
        images = [_img(), _img()]
        fp = ic.check_carousel(images, "cap")["fingerprint"]
        r = await ic.post_carousel(images, "cap", fp)
        assert r == {"media_id": "media-9", "permalink": "https://www.instagram.com/p/abc/", "fingerprint": fp}
        urls, caption = poster["published"][0]
        assert len(urls) == 2 and all("/api/share-cards/public/" in u for u in urls)
        assert caption == "cap"

    async def test_an_edit_after_the_preview_is_409(self, poster):
        images = [_img(), _img()]
        fp = ic.check_carousel(images, "cap")["fingerprint"]
        with pytest.raises(ic.CarouselError) as e:
            await ic.post_carousel(images, "cap edited", fp)
        assert e.value.status == 409
        assert poster["published"] == []

    async def test_the_same_carousel_twice_is_409(self, poster):
        images = [_img(), _img()]
        fp = ic.check_carousel(images, "cap")["fingerprint"]
        await ic.post_carousel(images, "cap", fp)
        with pytest.raises(ic.CarouselError) as e:
            await ic.post_carousel(images, "cap", fp)
        assert e.value.status == 409
        assert len(poster["published"]) == 1

    async def test_a_refusal_is_502_and_can_be_retried(self, poster):
        images = [_img(), _img()]
        fp = ic.check_carousel(images, "cap")["fingerprint"]
        poster["error"] = InstagramError("HTTP 400: Unsupported image (code 9004)")
        with pytest.raises(ic.CarouselError) as e:
            await ic.post_carousel(images, "cap", fp)
        assert e.value.status == 502 and "Unsupported image" in e.value.message
        poster["error"] = None
        assert (await ic.post_carousel(images, "cap", fp))["media_id"] == "media-9"

    async def test_daily_cap_is_429(self, poster):
        images = [_img(), _img()]
        fp = ic.check_carousel(images, "cap")["fingerprint"]
        poster["error"] = instagram.QuotaExhausted("cap")
        with pytest.raises(ic.CarouselError) as e:
            await ic.post_carousel(images, "cap", fp)
        assert e.value.status == 429

    async def test_not_configured_is_503(self, poster, monkeypatch):
        monkeypatch.delenv("INSTAGRAM_POSTING_ENABLED")
        images = [_img(), _img()]
        fp = ic.check_carousel(images, "cap")["fingerprint"]
        with pytest.raises(ic.CarouselError) as e:
            await ic.post_carousel(images, "cap", fp)
        assert e.value.status == 503


# ── endpoint ───────────────────────────────────────────────────────────────


class TestEndpoint:
    def _post(self, user, data, images=None):
        from app import app
        from auth import get_current_user_required

        images = images if images is not None else [_img(), _img()]
        app.dependency_overrides[get_current_user_required] = lambda: user
        try:
            files = [("files", (f"{i}.jpg", b, "image/jpeg")) for i, b in enumerate(images)]
            return TestClient(app).post(
                "/api/admin/instagram/carousel", headers={"Authorization": "Bearer t"}, files=files, data=data
            )
        finally:
            app.dependency_overrides.clear()

    def test_dry_run_is_the_default_and_publishes_nothing(self, poster):
        r = self._post(ADMIN, {"caption": "cap"})
        assert r.status_code == 200
        body = r.json()
        assert body["dry_run"] is True and body["slides"] == 2 and body["size"] == "1080x1350"
        assert body["caption_chars"] == 3 and body["configured"] is True
        assert poster["published"] == []

    def test_dry_run_reports_the_exact_problem(self, poster):
        r = self._post(ADMIN, {"caption": ""}, images=[_img(), b"junk"])
        assert r.status_code == 400
        assert r.json()["detail"] == "slide 2: not an image"

    def test_real_post_with_the_previewed_fingerprint(self, poster):
        fp = self._post(ADMIN, {"caption": "cap"}).json()["fingerprint"]
        r = self._post(ADMIN, {"caption": "cap", "dry_run": "false", "fingerprint": fp})
        assert r.status_code == 200
        assert r.json()["permalink"] == "https://www.instagram.com/p/abc/"
        assert len(poster["published"]) == 1

    def test_real_post_needs_a_fingerprint(self, poster):
        r = self._post(ADMIN, {"caption": "cap", "dry_run": "false"})
        assert r.status_code == 400
        assert poster["published"] == []

    def test_admins_only(self, poster):
        r = self._post(MANAGER, {"caption": "cap"})
        assert r.status_code == 403
