# card-renderer

The web's Instagram share cards as PNGs, for the phone apps (SB-2007).

Headless Chromium (Playwright) loads the frontend's `/render/card` page
(SB-2006) as the caller, waits for `window.__MT_CARD_READY__`, and
screenshots the card. One design, drawn by the web; Android and iOS share the
PNG.

```
POST /render  {match_id, template, mode?, side?, token}  → image/png
GET  /health
```

- `422` with the page's reason when the card cannot be drawn for that match
  (`template-unavailable`, `team-card`, `match`, …), `504` on timeout, `503`
  when the browser fails (it is relaunched on the next request).
- The URL is built from typed fields; callers never pass one. The token goes
  into the page's localStorage only and is never logged.
- Cluster-internal: no ingress. The backend calls it (SB-2008).

Settings: `CARD_BASE_URL` (default `https://missingtable.com`; the page calls
the API at its own host with no port, so use the public site, not the
in-cluster frontend on :8080), `CARD_TIMEOUT_S` (15), `CARD_CONCURRENCY` (1).

## Develop

```bash
cd card-renderer
uv sync                              # Python from .python-version, packages from uv.lock
uv run playwright install --only-shell chromium
uv run pytest tests                  # real renders against a stand-in page
```

The image tag is the git tree hash of this directory; CI builds it only when
this directory changes.
