"""mt ig post-carousel (SB-2035): a dry run unless --go names the previewed fingerprint."""

from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

pytestmark = [pytest.mark.unit]

runner = CliRunner()

DRY = {
    "dry_run": True,
    "slides": 2,
    "size": "1080x1350",
    "caption_chars": 5,
    "fingerprint": "abcd1234abcd1234",
    "configured": True,
}
POSTED = {
    "dry_run": False,
    "media_id": "m9",
    "permalink": "https://www.instagram.com/p/abc/",
    "fingerprint": "abcd1234abcd1234",
}


def _run(args, client):
    import mt_cli

    with patch.object(mt_cli, "get_client", return_value=(client, MagicMock())):
        return runner.invoke(mt_cli.app, args)


@pytest.fixture
def slides(tmp_path):
    paths = []
    for i in (1, 2):
        p = tmp_path / f"{i}.jpg"
        p.write_bytes(b"\xff\xd8 fake")
        paths.append(str(p))
    cap = tmp_path / "caption.txt"
    cap.write_text("Hello\n")
    return paths, str(cap)


def test_default_is_a_dry_run(slides):
    paths, cap = slides
    client = MagicMock()
    client.post_instagram_carousel.return_value = DRY
    r = _run(["ig", "post-carousel", *paths, "--caption-file", cap], client)
    assert r.exit_code == 0, r.output
    client.post_instagram_carousel.assert_called_once_with(paths, "Hello", dry_run=True, fingerprint=None)
    assert "abcd1234abcd1234" in r.output


def test_go_publishes_with_the_fingerprint(slides):
    paths, cap = slides
    client = MagicMock()
    client.post_instagram_carousel.return_value = POSTED
    r = _run(["ig", "post-carousel", *paths, "--caption-file", cap, "--go", "abcd1234abcd1234"], client)
    assert r.exit_code == 0, r.output
    client.post_instagram_carousel.assert_called_once_with(
        paths, "Hello", dry_run=False, fingerprint="abcd1234abcd1234"
    )
    assert "instagram.com/p/abc" in r.output


def test_missing_slide_fails_before_any_call(slides, tmp_path):
    paths, cap = slides
    client = MagicMock()
    r = _run(["ig", "post-carousel", paths[0], str(tmp_path / "nope.jpg")], client)
    assert r.exit_code != 0
    client.post_instagram_carousel.assert_not_called()
