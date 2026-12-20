"""mt ig post-carousel (SB-2035) and post-reel (SB-2179): a dry run unless --go names the previewed fingerprint."""

from pathlib import Path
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
    paths, _cap = slides
    client = MagicMock()
    r = _run(["ig", "post-carousel", paths[0], str(tmp_path / "nope.jpg")], client)
    assert r.exit_code != 0
    client.post_instagram_carousel.assert_not_called()


# ── post-reel (SB-2179) ────────────────────────────────────────────────────

REEL_DRY = {"dry_run": True, "bytes": 881520, "caption_chars": 5, "fingerprint": "feed1234feed1234", "configured": True}
REEL_POSTED = {
    "dry_run": False,
    "media_id": "m7",
    "permalink": "https://www.instagram.com/reel/xyz/",
    "fingerprint": "feed1234feed1234",
}


@pytest.fixture
def photos(tmp_path):
    from PIL import Image

    paths = []
    for i, fmt in ((1, "JPEG"), (2, "PNG")):
        p = tmp_path / f"{i}.{fmt.lower()}"
        Image.new("RGB", (1080, 1350), (30 * i, 60, 175)).save(p, format=fmt)
        paths.append(str(p))
    cap = tmp_path / "caption.txt"
    cap.write_text("Hello\n")
    return paths, str(cap)


@pytest.fixture
def fake_ffmpeg(monkeypatch):
    """FFmpeg found on PATH; running it writes a stand-in MP4 to the last argument."""
    import mt_cli

    calls = []

    def run(args, **kwargs):
        calls.append(args)
        Path(args[-1]).write_bytes(b"mp4")
        return MagicMock(returncode=0)

    monkeypatch.setattr(mt_cli.shutil, "which", lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None)
    monkeypatch.setattr(mt_cli.subprocess, "run", run)
    return calls


def test_reel_without_ffmpeg_says_so_and_calls_nothing(photos, monkeypatch):
    import mt_cli

    paths, cap = photos
    monkeypatch.setattr(mt_cli.shutil, "which", lambda name: None)
    client = MagicMock()
    r = _run(["ig", "post-reel", *paths, "--caption-file", cap], client)
    assert r.exit_code == 1
    assert "FFmpeg is not on your PATH" in r.output
    assert "brew install ffmpeg" in r.output
    client.post_instagram_reel.assert_not_called()


def test_reel_default_is_a_dry_run(photos, fake_ffmpeg, tmp_path):
    paths, cap = photos
    out = tmp_path / "out.mp4"
    client = MagicMock()
    client.post_instagram_reel.return_value = REEL_DRY
    r = _run(["ig", "post-reel", *paths, "--caption-file", cap, "--out", str(out)], client)
    assert r.exit_code == 0, r.output
    client.post_instagram_reel.assert_called_once_with(str(out), "Hello", dry_run=True, fingerprint=None)
    assert "feed1234feed1234" in r.output
    assert "1080x1350, 6s" in r.output
    assert len(fake_ffmpeg) == 1 and fake_ffmpeg[0][0] == "/usr/bin/ffmpeg"


def test_reel_go_publishes_with_the_fingerprint(photos, fake_ffmpeg):
    paths, cap = photos
    client = MagicMock()
    client.post_instagram_reel.return_value = REEL_POSTED
    r = _run(["ig", "post-reel", *paths, "--caption-file", cap, "--go", "feed1234feed1234"], client)
    assert r.exit_code == 0, r.output
    args, kwargs = client.post_instagram_reel.call_args
    assert args[0].endswith("reel.mp4") and args[1] == "Hello"
    assert kwargs == {"dry_run": False, "fingerprint": "feed1234feed1234"}
    assert "instagram.com/reel/xyz" in r.output


def test_reel_needs_two_to_ten_photos(photos, fake_ffmpeg):
    paths, _ = photos
    client = MagicMock()
    r = _run(["ig", "post-reel", paths[0]], client)
    assert r.exit_code == 1 and "2 to 10 photos" in r.output
    assert fake_ffmpeg == []


def test_reel_mismatched_shapes_fail_before_ffmpeg(photos, fake_ffmpeg, tmp_path):
    from PIL import Image

    paths, _ = photos
    square = tmp_path / "sq.jpg"
    Image.new("RGB", (1080, 1080)).save(square)
    client = MagicMock()
    r = _run(["ig", "post-reel", *paths, str(square)], client)
    assert r.exit_code == 1
    assert "photo 3: 1080x1080 does not match the first photo's shape (1080x1350)" in r.output
    assert fake_ffmpeg == []
    client.post_instagram_reel.assert_not_called()


def test_reel_ffmpeg_failure_is_reported(photos, monkeypatch):
    import subprocess

    import mt_cli

    paths, _ = photos
    monkeypatch.setattr(mt_cli.shutil, "which", lambda name: "/usr/bin/ffmpeg")

    def boom(args, **kwargs):
        raise subprocess.CalledProcessError(1, args, stderr="Unknown encoder 'libx264'")

    monkeypatch.setattr(mt_cli.subprocess, "run", boom)
    client = MagicMock()
    r = _run(["ig", "post-reel", *paths], client)
    assert r.exit_code == 1 and "Unknown encoder 'libx264'" in r.output
    client.post_instagram_reel.assert_not_called()


def test_reel_frame_size_caps_width_and_keeps_sides_even():
    import mt_cli

    assert mt_cli.reel_frame_size([(1080, 1350)]) == (1080, 1350)
    assert mt_cli.reel_frame_size([(2160, 3840)]) == (1080, 1920)
    assert mt_cli.reel_frame_size([(801, 1001)]) == (800, 1000)


def test_ffmpeg_args_make_a_reel_meta_takes():
    import mt_cli

    args = mt_cli.ffmpeg_reel_args("ffmpeg", [Path("a.jpg"), Path("b.png")], (1080, 1920), 2.5, Path("o.mp4"))
    joined = " ".join(args)
    assert args.count("-loop") == 2 and "-t 2.5 -i a.jpg" in joined
    assert "anullsrc" in joined and "-t 5 -i anullsrc" in joined  # silent track as long as the photos
    for flag in ("libx264", "yuv420p", "+faststart", "+bitexact", "-map_metadata -1", "-r 30"):
        assert flag in joined
    assert "concat=n=2:v=1:a=0" in joined
    assert args[-1] == "o.mp4"
