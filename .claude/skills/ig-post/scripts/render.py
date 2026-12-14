"""Render HTML slides to Instagram-ready JPEGs (ig-post skill, SB-2036).

    cd backend && uv run python ../.claude/skills/ig-post/scripts/render.py \
        --out /path/to/post/jpg /path/to/post/slides/*.html

Each HTML file is one slide whose root is exactly --width x --height CSS px.
Fonts are waited for before the screenshot. Prints each JPEG's path, size and
sha256 prefix, so the preview can name exactly what will post.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("slides", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1350)
    ap.add_argument("--quality", type=int, default=92)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": args.width, "height": args.height}, device_scale_factor=1)
        for html in args.slides:
            page.goto(html.resolve().as_uri(), wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            overflow = page.evaluate(
                "[document.documentElement.scrollWidth, document.documentElement.scrollHeight]"
            )
            target = args.out / f"{html.stem}.jpg"
            page.screenshot(path=str(target), type="jpeg", quality=args.quality, full_page=False)
            digest = hashlib.sha256(target.read_bytes()).hexdigest()[:12]
            warn = ""
            if overflow[0] > args.width or overflow[1] > args.height:
                warn = f"  WARNING content is {overflow[0]}x{overflow[1]}, larger than the slide"
            print(f"{target}  {args.width}x{args.height}  sha256:{digest}{warn}")
        browser.close()


if __name__ == "__main__":
    main()
