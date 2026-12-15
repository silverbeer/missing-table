---
name: ig-post
description: Draft, preview and publish a carousel feed post to MT's Instagram (@getmissingtable) from a Claude session — a feature launch, a recap, an announcement. Designs 1080x1350 slides as HTML, renders them to JPEG, opens an Instagram-style preview (swipeable slides, folded caption, hashtags), and publishes through `mt ig post-carousel` only after the user says "Go" for that exact preview. Use when the user wants to post, announce or market something on MT's Instagram that is not a single match's card.
allowed-tools: Bash, Read, Write, Edit
---

# ig-post

A carousel feed post to `@getmissingtable`, from idea to permalink, without the
skill ever holding the Instagram token. Publishing goes through the MT backend
(`POST /api/admin/instagram/carousel`, SB-2035) via the `mt` CLI, as an admin.

Match cards (final score, Stories, MOTD, brackets) are **not** this skill: they
post from the app's share modal.

## Hard rules

1. **Nothing publishes without an explicit "Go"** from the user in chat, given
   after they saw the final preview. "Looks good", "ship it later", silence or
   a "Go" for an earlier version do not count. Any edit after the preview needs
   a new preview and a new "Go".
2. **Publishing needs the fingerprint of the previewed dry run.** `--go <fp>`
   only works if slides and caption are byte-identical to that dry run; the
   server refuses anything else. Never compute or guess a fingerprint.
3. **Public copy rules** (MT is invite-only; IG is public):
   - Never "MLS NEXT", "Homegrown" or "Academy". Say HG / AD, "national events".
   - No team, club or player names, ratings, scores or screenshots of logged-in
     pages unless the user explicitly asks for a specific one. Never anything
     identifying a player: players are minors.
   - No claim the product does not make true today. If a slide promises a
     feature (nightly updates, a public list), check it is live in prod first
     and say so if not.
4. **Hashtags are shown and editable** before the "Go": list them separately
   under the caption. No brand names in hashtags (#MLSNEXT etc.).
5. Never print the token or a password; log in with `mt login` (1Password), never
   `MT_PASSWORD=... mt login`.

## Flow

### 1. Brief
Ask (once, briefly) what the post announces and who it should move to act —
usually "request an invite at missingtable.com". Pick 3-6 slides: a hook, 1-3
explaining slides, a call to action.

### 2. Slides as HTML
Work in `~/.local/share/mt-ig-posts/<yyyy-mm-dd>-<slug>/` (durable, outside the
repo). One file per slide, `slides/01-hook.html`, `slides/02-...`:

- Root element exactly `width:1080px;height:1350px;overflow:hidden`,
  `body{margin:0}`.
- MT IG look: cream `#f7f3ea` or navy `#0c1838` grounds, navy `#1e40af` /
  `#0c1838` text, amber `#f59e0b` accent (`#b45309` for text on cream),
  Anton headlines + Inter body via Google Fonts `<link>`.
- Logo: `<img src="file:///<repo>/frontend/src/assets/ig/mt-logo-clear.png">`
  (blue on transparent: put it on a light ground).
- Large type: body ≥ 32px, headlines 100px+. Keep a 72-80px margin. A slide
  counter ("2 / 4") helps swipe-through.
- Caption in `caption.txt`: body first, then a blank line, then hashtags on one
  line. Write alt text per slide in `alt.txt` for the user to paste in the app.

### 3. Render
```bash
cd <repo>/backend && uv run python ../.claude/skills/ig-post/scripts/render.py \
    --out ~/.local/share/mt-ig-posts/<post>/jpg ~/.local/share/mt-ig-posts/<post>/slides/*.html
```
Any `WARNING content is ... larger than the slide` is overflow: fix and re-render.
Read each JPEG (the Read tool shows images) and check it yourself before the
user sees it.

### 4. Preview
Build the Instagram-style preview and open it in the user's browser:
```bash
python3 <repo>/.claude/skills/ig-post/scripts/preview.py ~/.local/share/mt-ig-posts/<post>
```
It writes `<post>/preview.html`: a phone-width feed post with swipeable
slides, dots and the slide badge, the caption folded after two lines with
"more", the hashtags, and a table of the exact files (name + sha256 prefix)
that will post. Nothing is uploaded. Use `--no-open` when there is no browser.

In chat, alongside it:
- the caption exactly as it will post, and the hashtags on their own line,
  inviting edits;
- what is still untrue or unlaunched, if anything (rule 3).

Iterate: edit HTML / caption → re-render → re-run preview.py (the browser tab
just needs a reload).

### 5. Dry run
```bash
mt --env prod ig post-carousel <jpg>/*.jpg --caption-file <post>/caption.txt
```
Prints `OK <n> slides, 1080x1350, caption <c> chars` and a `fingerprint`, or
every problem by slide. A warning that posting is not configured means the
environment cannot post. Show the user the result and ask for "Go".

### 6. Go
Only on an explicit "Go" for that preview:
```bash
mt --env prod ig post-carousel <jpg>/*.jpg --caption-file <post>/caption.txt --go <fingerprint>
```
Report the permalink. Then remind the user to add alt text in the app if wanted
(this tool does not set it).

Errors: 409 "not the ones previewed" → something changed since the dry run:
re-run step 5 and re-ask. 409 "already posted" → it is live; do not retry.
429 → daily cap; try later. 502 → Meta's message is in the error; fix and
re-preview.


### A reel instead of a carousel
For a short video made of the same slides (photos shown in turn, 30 fps), use
`mt ig post-reel` with the same files, caption, dry run and "Go" rules. It
needs FFmpeg on PATH (`brew install ffmpeg`). The dry run prints a `video:`
path: open that MP4 for the user as the preview, since the swipeable preview
is not what posts. `--seconds N` sets time per photo (default 3); keep it the
same between dry run and `--go`, or the fingerprint will not match. Details:
`docs/07-operations/instagram-posting.md`, "A reel from a photo sequence".