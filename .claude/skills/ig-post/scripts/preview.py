"""Build an Instagram-style preview of a carousel post and open it (ig-post skill).

    python3 .claude/skills/ig-post/scripts/preview.py ~/.local/share/mt-ig-posts/<post> [--no-open]

Reads <post>/jpg/*.jpg (in name order) and <post>/caption.txt, writes
<post>/preview.html: a phone-width feed post with swipeable slides, dots, the
caption folded after two lines as Instagram does, and the hashtags. Also lists
each slide's sha256 prefix, so the preview names exactly the files that a dry
run and "Go" will send. Local file only; nothing is uploaded.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import re
import subprocess
import sys
from pathlib import Path

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Preview: {title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{{margin:0;background:#e5e7eb;font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:#0f172a}}
.wrap{{display:flex;flex-wrap:wrap;gap:32px;justify-content:center;padding:32px 16px}}
.phone{{width:390px;background:#fff;border-radius:28px;overflow:hidden;box-shadow:0 10px 40px rgba(0,0,0,.15)}}
.head{{display:flex;align-items:center;gap:10px;padding:12px 14px}}
.avatar{{width:32px;height:32px;border-radius:50%;background:#1e40af;color:#fff;font-weight:700;font-size:12px;display:flex;align-items:center;justify-content:center}}
.strip{{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none}}
.strip::-webkit-scrollbar{{display:none}}
.strip img{{flex:none;width:390px;aspect-ratio:{ratio};object-fit:cover;scroll-snap-align:start}}
.count{{position:relative}}
.badge{{position:absolute;top:10px;right:10px;background:rgba(0,0,0,.6);color:#fff;border-radius:12px;padding:2px 8px;font-size:12px}}
.dots{{display:flex;gap:4px;justify-content:center;padding:10px 0 4px}}
.dots span{{width:6px;height:6px;border-radius:50%;background:#cbd5e1}}
.dots span.on{{background:#1e40af}}
.icons{{display:flex;gap:16px;padding:4px 14px;font-size:22px}}
.cap{{padding:4px 14px 18px;white-space:pre-line}}
.cap.fold .body{{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.more{{color:#64748b;background:none;border:0;padding:0;font:inherit;cursor:pointer}}
.tags{{color:#1e3a8a}}
.side{{width:420px;max-width:100%}}
.side h2{{font-size:15px;margin:0 0 8px}}
.side table{{border-collapse:collapse;width:100%;background:#fff;border-radius:8px;overflow:hidden}}
.side td{{padding:6px 10px;border-top:1px solid #e5e7eb;font-family:ui-monospace,monospace;font-size:12px}}
.box{{background:#fff;border-radius:8px;padding:12px;margin-top:16px;white-space:pre-wrap}}
.warn{{background:#fef3c7;border-radius:8px;padding:10px 12px;margin-top:16px}}
</style></head><body>
<div class="wrap">
 <div class="phone">
  <div class="head"><div class="avatar">MT</div><strong>getmissingtable</strong></div>
  <div class="count"><div class="strip" id="strip">{imgs}</div><span class="badge" id="badge">1/{n}</span></div>
  <div class="dots" id="dots">{dots}</div>
  <div class="icons" aria-hidden="true">&#9825; &#128172; &#10148;</div>
  <div class="cap fold" id="cap"><strong>getmissingtable</strong> <span class="body">{body}

<span class="tags">{tags}</span></span><button class="more" id="more">more</button></div>
 </div>
 <div class="side">
  <h2>What will post</h2>
  <table>{rows}</table>
  <div class="box"><strong>Caption</strong> ({chars} characters, {ntags} hashtags)
{caption}</div>
  {warn}
  <p style="color:#475569">Scroll the slides sideways. Nothing is posted from this page.
  Changing a slide or the caption needs a new render, preview and dry run.</p>
 </div>
</div>
<script>
const strip=document.getElementById('strip'),dots=[...document.querySelectorAll('#dots span')],badge=document.getElementById('badge');
strip.addEventListener('scroll',()=>{{const i=Math.round(strip.scrollLeft/strip.clientWidth);dots.forEach((d,k)=>d.classList.toggle('on',k===i));badge.textContent=(i+1)+'/{n}';}});
document.getElementById('more').onclick=e=>{{document.getElementById('cap').classList.remove('fold');e.target.remove();}};
</script></body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("post", type=Path)
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    post = args.post.expanduser().resolve()
    slides = sorted((post / "jpg").glob("*.jpg"))
    if not slides:
        sys.exit(f"No slides in {post / 'jpg'}: render first.")
    caption = (post / "caption.txt").read_text().strip() if (post / "caption.txt").is_file() else ""
    tag_line = re.compile(r"^(#\w+\s*)+$")
    lines = caption.splitlines()
    tags = " ".join(ln.strip() for ln in lines if tag_line.match(ln.strip()))
    body = "\n".join(ln for ln in lines if not tag_line.match(ln.strip())).strip()

    try:
        from PIL import Image

        with Image.open(slides[0]) as im:
            w, h = im.size
    except ImportError:
        w, h = 1080, 1350
    warn = []
    if not 2 <= len(slides) <= 10:
        warn.append(f"A carousel takes 2 to 10 slides; there are {len(slides)}.")
    if len(caption) > 2200:
        warn.append(f"Caption is {len(caption)} characters; the limit is 2,200.")
    ntags = len(re.findall(r"(?<!\w)#\w+", caption))
    if ntags > 30:
        warn.append(f"{ntags} hashtags; the limit is 30.")

    rows = "".join(
        f"<tr><td>{i}</td><td>{html.escape(p.name)}</td><td>{hashlib.sha256(p.read_bytes()).hexdigest()[:12]}</td></tr>"
        for i, p in enumerate(slides, start=1)
    )
    page = PAGE.format(
        title=html.escape(post.name),
        ratio=f"{w} / {h}",
        imgs="".join(f'<img src="{p.as_uri()}" alt="slide {i}">' for i, p in enumerate(slides, start=1)),
        n=len(slides),
        dots="".join('<span class="on"></span>' if i == 0 else "<span></span>" for i in range(len(slides))),
        body=html.escape(body),
        tags=html.escape(tags),
        rows=rows,
        chars=len(caption),
        ntags=ntags,
        caption=html.escape(caption),
        warn="".join(f'<div class="warn">{html.escape(m)}</div>' for m in warn),
    )
    out = post / "preview.html"
    out.write_text(page)
    print(out)
    if not args.no_open and sys.platform == "darwin":
        subprocess.run(["open", str(out)], check=False)


if __name__ == "__main__":
    main()
