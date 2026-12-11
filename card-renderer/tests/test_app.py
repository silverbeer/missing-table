"""card-renderer (SB-2007): request rules, and real renders in headless
Chromium against a stand-in /render/card page served locally."""

from __future__ import annotations

import struct
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import RenderRequest, Settings, card_url, create_app

# The stand-in page: draws a card for template=fest (as tall as `h`), says
# why not for template=fest-post, never finishes for template=stadium, and
# refuses unless the injected token arrived.
PAGE = """<!doctype html><html><body style="margin:0"><script>
// Finishes after a tick, as the real page does after its fetches: the
// renderer has to poll, which is where the site's CSP bites.
setTimeout(() => {
const q = new URLSearchParams(location.search);
const t = q.get('template');
if (localStorage.getItem('auth_token') !== 'tok-123') {
  window.__MT_CARD_ERROR__ = 'no-token';
} else if (t === 'fest') {
  const d = document.createElement('div');
  d.dataset.testid = 'ig-capture-card';
  d.style.cssText = 'width:1080px;height:' + (q.get('side') === 'away' ? 1920 : 1080) + 'px;background:#0a7';
  document.body.append(d);
  window.__MT_CARD_READY__ = true;
} else if (t === 'fest-post') {
  window.__MT_CARD_ERROR__ = 'template-unavailable';
}
}, 100);
</script></body></html>"""


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root: Path = tmp_path_factory.mktemp("site")
    (root / "render").mkdir()
    (root / "render" / "card").write_text(PAGE)

    class Handler(SimpleHTTPRequestHandler):
        def guess_type(self, path):
            return "text/html"

        def end_headers(self):
            # The site's own CSP: no eval (SB-2007 failed on it in prod).
            self.send_header(
                "Content-Security-Policy", "script-src 'self' 'unsafe-inline'"
            )
            super().end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(Handler, directory=str(root))
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="module")
def client(site):
    app = create_app(Settings(base_url=site, timeout_s=3, concurrency=1))
    with TestClient(app) as c:
        yield c


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def body(**over):
    return {"match_id": 501, "template": "fest", "token": "tok-123", **over}


# ── request rules ──────────────────────────────────────────────────────────


def test_url_is_built_from_typed_fields():
    req = RenderRequest(
        match_id=7, template="fest-post", mode="result", side="away", token="t"
    )
    assert (
        card_url("https://mt.example", req)
        == "https://mt.example/render/card?match=7&template=fest-post&side=away&mode=result"
    )


def test_url_names_the_goal_of_a_goal_story():
    """SB-2097: the card names this goal's scorer and assist."""
    req = RenderRequest(match_id=7, template="fest", mode="result", goal=88, token="t")
    assert card_url("https://mt.example", req).endswith("&mode=result&goal=88")


def test_url_names_the_day_a_conference_table_stands_after():
    """SB-2112: the table as it stood after this day."""
    req = RenderRequest(
        match_id=7, template="fest-conference-story", through="2026-12-05", token="t"
    )
    assert card_url("https://mt.example", req).endswith("&through=2026-12-05")


def test_a_through_must_be_a_day():
    with pytest.raises(ValidationError):
        RenderRequest(match_id=7, template="fest", through="Saturday", token="t")


def test_a_goal_must_be_a_positive_id():
    with pytest.raises(ValidationError):
        RenderRequest(match_id=7, template="fest", goal=0, token="t")


def test_url_leaves_mode_to_the_card_when_unset():
    req = RenderRequest(match_id=7, template="fest", token="t")
    assert card_url("https://mt.example", req).endswith(
        "?match=7&template=fest&side=home"
    )


def test_token_never_appears_in_the_request_repr():
    assert "secret-tok" not in repr(
        RenderRequest(match_id=1, template="fest", token="secret-tok")
    )


@pytest.mark.parametrize(
    "over",
    [
        {"match_id": 0},
        {"template": "overlay"},
        {"template": "fest-photo"},
        {"mode": "live"},
        {"side": "neutral"},
        {"token": ""},
    ],
)
def test_bad_requests_are_refused(client, over):
    assert client.post("/render", json=body(**over)).status_code == 422


# ── real renders ───────────────────────────────────────────────────────────


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_renders_the_card_at_its_own_size(client):
    r = client.post("/render", json=body())
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert png_size(r.content) == (1080, 1080)


def test_a_story_card_is_the_full_story_height(client):
    r = client.post("/render", json=body(side="away"))
    assert png_size(r.content) == (1080, 1920)


def test_the_pages_reason_comes_back_when_the_card_cannot_be_drawn(client):
    r = client.post("/render", json=body(template="fest-post"))
    assert r.status_code == 422
    assert r.json()["detail"] == "template-unavailable"


def test_the_callers_token_reaches_the_page(client):
    r = client.post("/render", json=body(token="someone-else"))
    assert r.status_code == 422
    assert r.json()["detail"] == "no-token"


def test_a_page_that_never_finishes_times_out(client):
    r = client.post("/render", json=body(template="stadium"))
    assert r.status_code == 504


def test_renders_again_after_the_browser_dies(client):
    renderer = client.app.state.renderer
    client.portal.call(renderer._browser.close)
    assert not renderer.healthy
    r = client.post("/render", json=body())
    assert r.status_code == 200
