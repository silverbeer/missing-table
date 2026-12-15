"""Reels from a photo sequence (SB-2179): the Graph client's REELS container
over a fake Meta, the MP4 and caption checks, the preview fingerprint, the
public video link and the admin endpoint."""

from __future__ import annotations

import struct

import pytest
from fastapi.testclient import TestClient

from api import share_cards
from notifications import instagram_reel as ir
from services import instagram
from services.instagram import InstagramClient, InstagramError
from tests.unit import test_instagram_carousel as carousel_tests
from tests.unit.test_instagram_carousel import ADMIN, CONFIG, MANAGER, TOKEN
from tests.unit.test_instagram_posts import FakeCache

pytestmark = [pytest.mark.unit, pytest.mark.backend]

# The carousel's fake Graph API, shared: a new container id per /media call.
meta = carousel_tests.meta


def _box(kind: bytes, payload: bytes = b"") -> bytes:
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


def _mp4(*kinds: bytes, data: bytes = b"frames") -> bytes:
    """A minimal ISO media file: just the top-level boxes the check reads."""
    kinds = kinds or (b"ftyp", b"moov", b"mdat")
    return b"".join(_box(k, data if k == b"mdat" else b"isom") for k in kinds)


# ── Graph client ───────────────────────────────────────────────────────────


class TestPublishReel:
    async def test_reels_container_then_publish(self, meta):
        media = await InstagramClient(CONFIG, poll_interval=0).publish_reel("https://x/a.mp4", "Launch")
        assert media == "media-9"
        posts = [(p, params) for m, p, params in meta["calls"] if m == "POST"]
        container = posts[0][1]
        assert container["media_type"] == "REELS"
        assert container["video_url"] == "https://x/a.mp4"
        assert container["share_to_feed"] == "true"
        assert container["caption"] == "Launch"
        assert "image_url" not in container and "children" not in container
        assert posts[1][0].endswith("/media_publish") and posts[1][1]["creation_id"] == "c1"

    async def test_no_caption_sends_none(self, meta):
        await InstagramClient(CONFIG, poll_interval=0).publish_reel("https://x/a.mp4")
        container = next(params for m, p, params in meta["calls"] if m == "POST")
        assert "caption" not in container

    async def test_full_quota_publishes_nothing(self, meta):
        meta["quota"] = (100, 100)
        with pytest.raises(instagram.QuotaExhausted):
            await InstagramClient(CONFIG, poll_interval=0).publish_reel("https://x/a.mp4")
        assert not [c for c in meta["calls"] if c[0] == "POST"]

    async def test_meta_error_is_reported_without_the_token(self, meta):
        meta["fail"]["/media"] = (400, {"error": {"message": "Unsupported video", "code": 2207026}})
        with pytest.raises(InstagramError) as e:
            await InstagramClient(CONFIG, poll_interval=0).publish_reel("https://x/a.mp4")
        assert "Unsupported video" in str(e.value)
        assert TOKEN not in str(e.value)

    def test_video_waits_longer_than_an_image(self):
        assert instagram.REEL_POLL_ATTEMPTS * instagram.REEL_POLL_INTERVAL_SECONDS >= 240
        assert InstagramClient(CONFIG)._reel_poll_interval == instagram.REEL_POLL_INTERVAL_SECONDS


# ── checks ─────────────────────────────────────────────────────────────────


class TestCheckReel:
    def test_good_reel(self):
        video = _mp4()
        r = ir.check_reel(video, "Hello #MissingTable")
        assert r["bytes"] == len(video) and len(r["fingerprint"]) == 16

    @pytest.mark.parametrize(
        ("video", "problem"),
        [
            (b"", "video is empty"),
            (b"\xff\xd8\xff a jpeg", "not an MP4 video"),
            (_mp4(b"moov", b"ftyp", b"mdat"), "not an MP4 video"),
            (_mp4(b"ftyp", b"mdat"), "MP4 has no video data"),
            (_mp4(b"ftyp", b"mdat", b"moov"), "moov atom must come first"),
            (_mp4()[:-3], "not an MP4 video"),
        ],
    )
    def test_bad_video(self, video, problem):
        with pytest.raises(ir.ReelError, match=problem) as e:
            ir.check_reel(video, "")
        assert e.value.status == 400

    def test_too_big(self, monkeypatch):
        monkeypatch.setattr(ir, "MAX_VIDEO_BYTES", 10)
        with pytest.raises(ir.ReelError, match="the limit is"):
            ir.check_reel(_mp4(), "")

    def test_caption_limits_are_the_carousel_ones(self):
        tags = " ".join(f"#t{i}" for i in range(31))
        with pytest.raises(ir.ReelError, match="31 hashtags; the limit is 30"):
            ir.check_reel(_mp4(), tags)

    def test_fingerprint_changes_with_any_edit(self):
        base = ir.check_reel(_mp4(), "cap")["fingerprint"]
        assert ir.check_reel(_mp4(), "cap")["fingerprint"] == base
        assert ir.check_reel(_mp4(), "cap!")["fingerprint"] != base
        assert ir.check_reel(_mp4(data=b"other"), "cap")["fingerprint"] != base


# ── the public link Meta downloads from ────────────────────────────────────


class TestPublicVideo:
    def test_parked_video_is_served_without_a_login_then_expires(self, monkeypatch):
        import app as app_module

        cache = FakeCache()
        monkeypatch.setattr(share_cards, "get_cache", lambda: cache)
        monkeypatch.setenv("APP_BASE_URL", "https://missingtable.com")
        monkeypatch.delenv("PUBLIC_API_BASE_URL", raising=False)
        url = share_cards.stash_public_video(b"mp4 bytes")
        assert url.startswith("https://missingtable.com/api/share-cards/public/") and url.endswith(".mp4")
        key = next(iter(cache.ttls))
        assert key.startswith(share_cards.PUBLIC_VIDEO_PREFIX)
        assert cache.ttls[key] == share_cards.PUBLIC_CARD_TTL_SECONDS

        client = TestClient(app_module.app)
        path = url.removeprefix("https://missingtable.com")
        r = client.get(path)
        assert r.status_code == 200
        assert r.headers["content-type"] == "video/mp4"
        assert r.content == b"mp4 bytes"
        # The card route never serves a video's key.
        assert client.get(path.removesuffix(".mp4") + ".jpg").status_code == 404

        cache.data.clear()  # the hour is up
        assert client.get(path).status_code == 404

    def test_no_cache_means_no_link(self, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(RuntimeError):
            share_cards.stash_public_video(b"mp4")


# ── posting ────────────────────────────────────────────────────────────────


@pytest.fixture
def poster(monkeypatch):
    state = {"cache": FakeCache(), "published": [], "error": None}
    monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "true")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", TOKEN)
    monkeypatch.setenv("INSTAGRAM_USER_ID", "1784")
    monkeypatch.setattr(share_cards, "get_cache", lambda: state["cache"])

    async def fake_publish(self, url, caption=None, *, share_to_feed=True, reserve=0):
        if state["error"]:
            raise state["error"]
        state["published"].append((url, caption))
        return "media-9"

    async def fake_permalink(self, media_id):
        return "https://www.instagram.com/reel/abc/"

    monkeypatch.setattr(InstagramClient, "publish_reel", fake_publish)
    monkeypatch.setattr(InstagramClient, "permalink", fake_permalink)
    return state


class TestPostReel:
    async def test_posts_what_was_previewed(self, poster):
        video = _mp4()
        fp = ir.check_reel(video, "cap")["fingerprint"]
        r = await ir.post_reel(video, "cap", fp)
        assert r == {"media_id": "media-9", "permalink": "https://www.instagram.com/reel/abc/", "fingerprint": fp}
        url, caption = poster["published"][0]
        assert "/api/share-cards/public/" in url and url.endswith(".mp4")
        assert caption == "cap"

    async def test_an_edit_after_the_preview_is_409(self, poster):
        fp = ir.check_reel(_mp4(), "cap")["fingerprint"]
        with pytest.raises(ir.ReelError) as e:
            await ir.post_reel(_mp4(data=b"re-encoded"), "cap", fp)
        assert e.value.status == 409
        assert poster["published"] == []

    async def test_the_same_reel_twice_is_409(self, poster):
        video = _mp4()
        fp = ir.check_reel(video, "cap")["fingerprint"]
        await ir.post_reel(video, "cap", fp)
        with pytest.raises(ir.ReelError) as e:
            await ir.post_reel(video, "cap", fp)
        assert e.value.status == 409
        assert len(poster["published"]) == 1

    async def test_a_refusal_is_502_and_can_be_retried(self, poster):
        video = _mp4()
        fp = ir.check_reel(video, "cap")["fingerprint"]
        poster["error"] = InstagramError("HTTP 400: Unsupported video (code 2207026)")
        with pytest.raises(ir.ReelError) as e:
            await ir.post_reel(video, "cap", fp)
        assert e.value.status == 502 and "Unsupported video" in e.value.message
        poster["error"] = None
        assert (await ir.post_reel(video, "cap", fp))["media_id"] == "media-9"

    async def test_daily_cap_is_429(self, poster):
        video = _mp4()
        fp = ir.check_reel(video, "cap")["fingerprint"]
        poster["error"] = instagram.QuotaExhausted("cap")
        with pytest.raises(ir.ReelError) as e:
            await ir.post_reel(video, "cap", fp)
        assert e.value.status == 429

    async def test_not_configured_is_503(self, poster, monkeypatch):
        monkeypatch.delenv("INSTAGRAM_POSTING_ENABLED")
        video = _mp4()
        fp = ir.check_reel(video, "cap")["fingerprint"]
        with pytest.raises(ir.ReelError) as e:
            await ir.post_reel(video, "cap", fp)
        assert e.value.status == 503


# ── endpoint ───────────────────────────────────────────────────────────────


class TestEndpoint:
    def _post(self, user, data, video=None):
        from app import app
        from auth import get_current_user_required

        video = video if video is not None else _mp4()
        app.dependency_overrides[get_current_user_required] = lambda: user
        try:
            return TestClient(app).post(
                "/api/admin/instagram/reel",
                headers={"Authorization": "Bearer t"},
                files=[("file", ("reel.mp4", video, "video/mp4"))],
                data=data,
            )
        finally:
            app.dependency_overrides.clear()

    def test_dry_run_is_the_default_and_publishes_nothing(self, poster):
        r = self._post(ADMIN, {"caption": "cap"})
        assert r.status_code == 200
        body = r.json()
        assert body["dry_run"] is True and body["bytes"] == len(_mp4())
        assert body["caption_chars"] == 3 and body["configured"] is True
        assert len(body["fingerprint"]) == 16
        assert poster["published"] == []

    def test_dry_run_reports_the_exact_problem(self, poster):
        r = self._post(ADMIN, {"caption": ""}, video=b"junk")
        assert r.status_code == 400
        assert r.json()["detail"] == "not an MP4 video"

    def test_real_post_with_the_previewed_fingerprint(self, poster):
        fp = self._post(ADMIN, {"caption": "cap"}).json()["fingerprint"]
        r = self._post(ADMIN, {"caption": "cap", "dry_run": "false", "fingerprint": fp})
        assert r.status_code == 200
        assert r.json()["permalink"] == "https://www.instagram.com/reel/abc/"
        assert len(poster["published"]) == 1

    def test_real_post_needs_a_fingerprint(self, poster):
        r = self._post(ADMIN, {"caption": "cap", "dry_run": "false"})
        assert r.status_code == 400
        assert poster["published"] == []

    def test_admins_only(self, poster):
        r = self._post(MANAGER, {"caption": "cap"})
        assert r.status_code == 403
