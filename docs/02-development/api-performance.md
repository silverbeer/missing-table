# API performance: handlers, processes, start-up

How the backend serves requests concurrently, and the rules that keep it that
way (SB-2284, epic _MT — Performance_).

To see the effect of a change in prod: [API speed dashboard](../07-operations/api-dashboard.md).

## `def`, not `async def`, unless the handler awaits

A FastAPI handler declared `async def` runs on the event loop. If its body only
makes blocking calls, as almost every MT handler does (the supabase client's
`.execute()` is synchronous), each request blocks **every other request in the
process** until it returns. A plain `def` handler runs in FastAPI's thread pool
(40 threads by default), so a slow query only holds its own thread.

| Write       | When                                                                                     |
| ----------- | ---------------------------------------------------------------------------------------- |
| `def`       | The handler calls DAOs, the supabase client, or anything else synchronous. The default.  |
| `async def` | The handler awaits something: an async HTTP client, `await request.json()`, a websocket. |

`tests/unit/test_no_blocking_async_routes.py` fails CI on an `async def` route
whose body never awaits. Auth dependencies (`get_current_user_required`, ...)
are already plain `def`, and the access log's request id follows a request into
its thread (anyio copies context variables).

Measured locally with k6 (10 parallel GETs per page; 10 users for 35 s), before
and after converting 245 handlers:

| p50 / p95                | Before           | After            |
| ------------------------ | ---------------- | ---------------- |
| Page, 1 user             | 274 / 355 ms     | 176 / 240 ms     |
| Page, 10 users           | 2,705 / 3,311 ms | 2,003 / 2,680 ms |
| `/api/version`, 10 users | 702 / 1,262 ms   | 7 / 169 ms       |
| Pages served in the run  | 135              | 176              |

## One process, for now

Prod runs one uvicorn process in a pod limited to 1 CPU. Under the load test the
process sits at about 93% CPU, so the remaining wait is Python work, not
blocking. Two workers halved the busy page time locally (p50 962 ms), but on a
laptop with spare cores. In prod they would share one CPU, add about 265 MiB,
and split the `/metrics` counters between processes (prometheus_client needs
multiprocess mode for that). Prod traffic is far below the test's, so the
lever is kept in reserve: set `UVICORN_WORKERS` in the backend's env. The rate
limiter already counts in Redis and the notification retry worker claims rows
atomically, so neither assumes one process.

The slowest call under load is `/api/leagues/available`; slow endpoints are
SB-2286.

## Start-up: the virtualenv, not `uv run`

See [python-toolchain.md](python-toolchain.md#in-mt): containers run
`uvicorn` and `python -m celery` from the image's virtualenv. `uv run` re-checks
the lock at every start and needs GitHub to do it.

## Polling

Two polls were 59% of all prod requests (14 days to 2026-12-21): the LIVE tab's
`GET /api/matches/live` (every signed-in tab, every 30 s) and the admin badge's
`GET /api/admin/attention/counts` (every 60 s). SB-2285:

- **Hidden tabs do not poll.** `frontend/src/utils/pollWhileVisible.js` stops
  the timer while the tab is hidden and fetches at once when it is shown
  again. Use it for any new poll.
- **`/api/matches/live` is cached 15 s** in Redis (`LIVE_MATCHES_CACHE_TTL`),
  keyed by both of its arguments. Kick-off, goals, full time and cancellation
  clear it through `MATCHES_CACHE_PATTERN`; the TTL bounds anything written
  where the API's cache cannot be cleared (the ingest worker).
- **The attention counts run in parallel.** Five count queries one after
  another took about 250 ms, and with a 60 s poll against a 30 s cache nearly
  every poll was a miss.
- **A failed read is not an empty one.** `get_live_matches` raises instead of
  returning `[]` (which told every tab nothing was live), and an uncountable
  app-access queue is `null`, shown as "could not be counted", never 0.

## One request per query on the page

A page with several filters must not fetch once per filter watcher. Start-up sets
the age group, season and tab together, and the Fixtures page (`MatchesView.vue`)
used to answer each of those with its own `/api/matches` request — three per load,
whichever landed last winning (SB-2282).

The pattern now: one `computed` key describes the query, one watcher fetches only
when that key differs from the last one requested, start-up makes the first
request itself once the filters have settled, and a sequence number drops any
response older than the newest request. `MatchesFetchCount.spec.js` pins one
request for a cold, linked, remembered and team-manager load.

## The signed-in user's profile

Authentication read `user_profiles` on every request: one Supabase round trip,
about 50 ms from the cluster, before any handler ran. Since SB-2286 the row is
cached in Redis for 60 s (`dao/profile_cache.py`).

The trade-off, agreed 2026-12-21: faster requests everywhere, in exchange for
changes made outside the API taking up to 60 s to apply. A CLI script
(`manage_users.py`) or SQL in the Supabase dashboard cannot clear the API's
cache, so a role change or ban made there reaches requests within a minute,
not at once. Changes made through the API apply at once:

- **Every writer of `user_profiles` calls `forget_user_profile(user_id)`**
  after the write, or is a `player_dao` method that clears
  `mt:dao:players:*`. `tests/unit/test_profile_cache.py` fails CI on a new
  writer that does neither.
- Team and club merges clear `mt:dao:*`.
- Only found profiles are cached, so a new signup works on its first request.
- With Redis off (local by default, tests), nothing is cached.

## Count in the database, not in Python

`read_all_pages` exists so a read of a whole season is not silently cut at
PostgREST's 1,000-row cap. It is the right tool for rows you need; it is the
wrong tool for a count. The leagues/divisions/competitions-present filters
paged all 15,700 matches of 2026-2027 (16 sequential round trips, 2-3.5 s on a
cache miss) only to count them. Since SB-2286 they call the `match_counts`
RPC, which groups in Postgres and returns a few hundred rows
(`MatchDAO._match_counts`). `count_matches` is the same rule in Python, used
when the RPC is missing (a backend deployed ahead of its migration).

PostgREST's own aggregates (`select=division_id,count()`) are disabled in
Supabase by default, so a count that needs grouping is an RPC.

## Response size

Responses over 1 KiB are gzipped by the app (`GZipMiddleware`, SB-2286); the
nginx ingress does not compress. `GET /api/teams` with no filter is 1.7 MB of
JSON (each team carries its age groups and divisions three ways:
`team_mappings`, `divisions_by_age_group`, `divisions_by_age_group_all`) and
68 KB gzipped. Event streams are never compressed.

For large lists that are already plain JSON from PostgREST, return
`JSONResponse(rows)` rather than the list: FastAPI's `jsonable_encoder` walks
every nested dict (about 70 ms for /api/teams on a laptop, several times that
on the prod pod), and plain JSON has nothing for it to convert.

The JWKS signing keys are cached for an hour (`JWKS_LIFESPAN_SECONDS` in
`auth.py`) instead of PyJWT's 5 minutes; an unknown key id still refetches at
once.

## Cache what every viewer sees alike

The leaderboards were rebuilt from a whole league's season on every call
(~0.9 s p50). The result is the same for every viewer, so
`mt_tools.leaderboards.get_leaderboards` caches it 5 minutes under
`mt:dao:matches:leaderboards:*` (SB-2286): a match write through the API clears
it, and the TTL bounds what the ingest worker writes. Cache in the builder, not
the endpoint: the matchup's badges and mt-mcp call the builder directly. Only a
successful build is cached, and never one with an explicit `today`.
