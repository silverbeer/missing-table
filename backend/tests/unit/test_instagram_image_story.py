"""Any share card, as the admin's modal drew it, posted to the Instagram Story
(SB-2106): the canvas, the poster over fakes, and the two endpoints."""

from __future__ import annotations

import io
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from api import share_cards
from notifications import instagram_posts
from services.instagram import InstagramClient, InstagramError, QuotaExhausted
from tests.unit.test_instagram_day import ADMIN, MANAGER, FakeCache, on  # noqa: F401  (fixture)

pytestmark = [pytest.mark.unit, pytest.mark.backend]

NOW = "2026-12-10T15:00:00+00:00"
MATCH = {"id": 501, "is_test": False}


def _image(size=(1080, 1920), fmt="PNG", color=(200, 30, 30, 255)) -> bytes:
    out = io.BytesIO()
    img = Image.new("RGBA", size, color)
    (img.convert("RGB") if fmt == "JPEG" else img).save(out, format=fmt)
    return out.getvalue()


def _open(jpeg: bytes) -> Image.Image:
    return Image.open(io.BytesIO(jpeg))


class TestCanvas:
    def test_a_story_card_fills_the_story(self):
        out = _open(instagram_posts.story_canvas(_image((1080, 1920))))
        assert out.format == "JPEG"
        assert out.size == (1080, 1920)
        # No background band: the card's colour reaches the top edge.
        assert out.getpixel((540, 2))[0] > 150

    def test_a_square_post_is_centred_not_cropped(self):
        out = _open(instagram_posts.story_canvas(_image((1080, 1080))))
        assert out.size == (1080, 1920)
        # The Fest dusk above and below, the card in the middle.
        assert out.getpixel((540, 100))[0] < 60
        assert out.getpixel((540, 960))[0] > 150

    def test_a_jpeg_is_a_card_too(self):
        assert _open(instagram_posts.story_canvas(_image(fmt="JPEG"))).size == (1080, 1920)

    def test_not_an_image_is_refused(self):
        with pytest.raises(Exception):  # noqa: B017 - PIL's own error type
            instagram_posts.story_canvas(b"not an image")

    def test_an_oversized_image_is_refused(self):
        with pytest.raises(ValueError):
            instagram_posts.story_canvas(_image((5000, 10)))

    @pytest.mark.parametrize("name", ["fest-photo", "stadium", "team-path-story"])
    def test_card_names_are_accepted(self, name):
        assert instagram_posts.valid_template_name(name)

    @pytest.mark.parametrize("name", ["", None, "Fest Photo", "../x", "x" * 41, "fest:photo"])
    def test_anything_else_is_not_a_card_name(self, name):
        assert not instagram_posts.valid_template_name(name)


@pytest.fixture
def poster(monkeypatch, on):  # noqa: F811
    state = {"cache": FakeCache(), "published": [], "stashed": [], "publish_error": None}
    monkeypatch.setattr(share_cards, "get_cache", lambda: state["cache"])

    def fake_stash(jpeg):
        state["stashed"].append(jpeg)
        return "https://api.example/card.jpg"

    monkeypatch.setattr(share_cards, "stash_public_card", fake_stash)

    async def fake_publish(self, image_url, caption=None, kind="feed", *, reserve=0):
        if state["publish_error"]:
            raise state["publish_error"]
        state["published"].append((image_url, caption, kind, reserve))
        return "media-1"

    monkeypatch.setattr(InstagramClient, "publish_image", fake_publish)
    return state


async def _post(template="fest-photo", image=None):
    return await instagram_posts.post_image_story(501, template, image or _image(), NOW)


class TestPostImageStory:
    async def test_posts_the_card_as_a_story(self, poster):
        assert await _post() == "media-1"
        (_url, caption, kind, reserve) = poster["published"][0]
        assert (caption, kind, reserve) == (None, "story", instagram_posts.STORY_QUOTA_RESERVE)
        assert _open(poster["stashed"][0]).size == (1080, 1920)
        assert instagram_posts.image_story_posted_at(501, "fest-photo") == NOW

    async def test_the_same_card_twice_is_409_another_card_is_not(self, poster):
        await _post()
        with pytest.raises(instagram_posts.ImageStoryPostError) as e:
            await _post()
        assert e.value.status == 409
        assert await _post("fest-post") == "media-1"

    async def test_not_an_image_is_400_and_claims_nothing(self, poster):
        with pytest.raises(instagram_posts.ImageStoryPostError) as e:
            await _post(image=b"nope")
        assert e.value.status == 400
        assert await _post() == "media-1"

    async def test_too_large_is_400(self, poster):
        with pytest.raises(instagram_posts.ImageStoryPostError) as e:
            await _post(image=b"x" * (instagram_posts.MAX_STORY_IMAGE_BYTES + 1))
        assert e.value.status == 400

    async def test_a_bad_card_name_is_400(self, poster):
        with pytest.raises(instagram_posts.ImageStoryPostError) as e:
            await _post("../etc")
        assert e.value.status == 400

    async def test_near_the_daily_limit_is_429_and_released(self, poster):
        poster["publish_error"] = QuotaExhausted("reserve")
        with pytest.raises(instagram_posts.ImageStoryPostError) as e:
            await _post()
        assert e.value.status == 429
        poster["publish_error"] = None
        assert await _post() == "media-1"

    async def test_instagram_refusing_is_502(self, poster):
        poster["publish_error"] = InstagramError("bad")
        with pytest.raises(instagram_posts.ImageStoryPostError) as e:
            await _post()
        assert e.value.status == 502
        assert instagram_posts.image_story_posted_at(501, "fest-photo") is None

    async def test_without_redis_nothing_posts(self, poster, monkeypatch):
        monkeypatch.setattr(share_cards, "get_cache", lambda: None)
        with pytest.raises(instagram_posts.ImageStoryPostError) as e:
            await _post()
        assert e.value.status == 503
        assert poster["published"] == []


class TestEndpoints:
    def _call(self, monkeypatch, user, method, *, match=MATCH, template="fest-photo", error=None, posted_at=None):
        from app import app
        from auth import get_current_user_required

        calls = {}

        async def fake_post(match_id, tmpl, image, now_iso):
            calls.update(match_id=match_id, template=tmpl, image=image)
            if error:
                raise error
            return "media-1"

        monkeypatch.setattr(instagram_posts, "post_image_story", fake_post)
        monkeypatch.setattr(instagram_posts, "image_story_posted_at", lambda mid, t: posted_at)
        app.dependency_overrides[get_current_user_required] = lambda: user
        try:
            with patch("app.match_dao") as mdao:
                mdao.get_match_by_id.return_value = match
                client = TestClient(app)
                url = "/api/matches/501/instagram-story/image"
                if method == "GET":
                    r = client.get(url, params={"template": template})
                else:
                    r = client.post(
                        url,
                        data={"template": template},
                        files={"file": ("card.png", b"png-bytes", "image/png")},
                    )
        finally:
            app.dependency_overrides.clear()
        return r, calls

    def test_an_admin_sees_the_button_for_any_card(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", template="stadium")
        assert r.status_code == 200
        assert r.json() == {"available": True, "posted_at": None}

    def test_says_when_it_last_posted(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", posted_at=NOW)
        assert r.json()["posted_at"] == NOW

    def test_anyone_else_sees_no_button(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, MANAGER, "GET")
        assert r.json()["available"] is False

    def test_no_button_while_instagram_is_off(self, monkeypatch):
        monkeypatch.setenv("INSTAGRAM_POSTING_ENABLED", "false")
        r, _ = self._call(monkeypatch, ADMIN, "GET")
        assert r.json()["available"] is False

    def test_no_button_on_a_test_match(self, monkeypatch, on):  # noqa: F811
        r, _ = self._call(monkeypatch, ADMIN, "GET", match={**MATCH, "is_test": True})
        assert r.json()["available"] is False

    def test_an_admin_posts_the_drawn_card(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST")
        assert r.status_code == 200
        assert r.json()["media_id"] == "media-1"
        assert calls == {"match_id": 501, "template": "fest-photo", "image": b"png-bytes"}

    def test_anyone_else_is_403(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, MANAGER, "POST")
        assert r.status_code == 403
        assert calls == {}

    def test_a_test_match_is_404(self, monkeypatch, on):  # noqa: F811
        r, calls = self._call(monkeypatch, ADMIN, "POST", match={**MATCH, "is_test": True})
        assert r.status_code == 404
        assert calls == {}

    def test_the_posters_reason_comes_through(self, monkeypatch, on):  # noqa: F811
        err = instagram_posts.ImageStoryPostError(409, "This card was just posted. Try again in a few minutes.")
        r, _ = self._call(monkeypatch, ADMIN, "POST", error=err)
        assert r.status_code == 409
        assert r.json()["detail"] == "This card was just posted. Try again in a few minutes."
