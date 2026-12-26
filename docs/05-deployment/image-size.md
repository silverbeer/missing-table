# Backend image size

The prod backend image (`backend/Dockerfile`) has a size budget, checked in CI
by `scripts/check-image-size.sh` (SB-1220): 450 MB of filesystem inside the
image (`du -sx /`). Not `docker image inspect`'s size, which means compressed
content on some engines and unpacked bytes on others.

| | Before (v1.215.7) | After (SB-243 / SB-1220) |
|---|---|---|
| Image filesystem (`du -sx /`, amd64) | 1,457 MB | 375 MB |
| Virtualenv (`/app/.venv`) | 930 MB | 240 MB |

## What keeps it small

1. **Only what the app imports is a prod dependency.** Test, lint and debug
   tooling (pytest, ruff, playwright, debugpy, ...) lives in the `dev`
   dependency group. flask, pandas and rembg were removed in SB-243: nothing
   imported them.
2. **`uv sync --locked --no-dev`.** The dev group is never installed in the
   image.
3. **Two stages.** git and uv are needed to install the dependencies (two of
   them come from git), not to run the app. The builder stage has them; the
   runtime stage gets only the finished `/app/.venv` and the source.
4. **No compiler.** Every locked package ships a wheel for our Python, so the
   image installs no gcc or libpq-dev.

The project itself is not installed into the venv (`--no-install-project`),
so the `mt` and `mt-cli` entry points do not exist in the pod. Run the CLI
from a laptop against `--env prod`; inside a pod, `python mt_cli.py` works.

The runtime image has no curl, git or uv. Kubernetes probes are `httpGet`; the
Dockerfile `HEALTHCHECK` uses Python. Commands in a pod run the venv directly:
`kubectl exec ... -- python ...`, never `uv run`.

## When the check fails

CI runs it in two places:

- **On a PR** that changes `backend/Dockerfile`, `.dockerignore`,
  `pyproject.toml` or `uv.lock` (job `backend-image-size`). Other PRs skip the
  build.
- **On main**, before the image is pushed. A bloated image never deploys.

A failure means a change added weight. Find it before raising the budget:

```bash
docker run --rm --entrypoint sh <image> -c \
  'du -sm /app/.venv/lib/python3.*/site-packages/* | sort -rn | head -20'
```

If the dependency is a prod import and worth its size, raise the default in
`scripts/check-image-size.sh` and say why in the PR.
