# MT 2.0 — mt-mcp (MT's MCP Server)

> **Audience**: Anyone building MT AI, an mt-admin Claude skill, or an MT tool
> **Prerequisites**: [ai.md](ai.md), [current-state.md](current-state.md)
> **Status**: Decided 2026-10-10 (SB-1301). Built: `/mcp`, auth, tier gate, observability
> (SB-1302); both MT AI tools served over MCP (SB-1303); admin ingest tools, Claude Code connection and the
> `mt-admin` skill (SB-1304). Prod flag: off until enabled in `values-prod.yaml`. Epic: *MT — MCP Server (mt-mcp)*.

mt-mcp is the one typed tool layer for MT, served over the
[Model Context Protocol](https://modelcontextprotocol.io). Every agent that reads or
changes MT data — MT AI, Claude Code admin skills, later anything else — calls the
same tools, under the same authorization, with the same tests.

---

## Why

Before mt-mcp, MT AI's tools were plain Python functions registered directly with the
ADK agent ([ai.md](ai.md#tools)), and admin automation went through the `mt` CLI.
A second agent (Claude Code skills for admin work) would have meant a second copy of
each operation, a third once the CLI is counted. `STAT_FIELDS` already has to be kept
in step between `mt_cli.py` and `GoldenBoot.vue`; that is the failure to avoid.

MCP gives one contract with typed input and output schemas that any MCP client can
call. What it does **not** change: the tool logic stays in ordinary Python with
ordinary unit tests ([ai.md](ai.md), principle 2). mt-mcp is a thin adapter over it.

---

## Where it runs

**Inside the existing backend process**, in the same LKE pod, mounted at `/mcp`
(streamable HTTP), behind `MT_MCP_ENABLED`. This follows MT AI's placement decision
([ai.md](ai.md#where-mt-ai-runs)) for the same reasons: one image, one deploy, direct
DAO calls with the Redis DAO cache, no extra pod on a 4 GB node. Moving it to its own
Deployment of the same image stays a configuration change.

```text
backend/
  mt_mcp/
    server.py       # MCPServer, tools, TierGate middleware, HTTP app
    auth.py         # TokenVerifier over auth_manager; caller → Principal
    scopes.py       # role and client → visible tool tiers (pure)
    observe.py      # ToolCallObserver: per-call metrics + log line
    config.py       # MT_MCP_* settings
  mt_ai/tools/      # MT AI's read tools (logic + Pydantic models)
  mt_tools/         # every other tool's logic: ingest.py (admin, SB-1304); team writes next
```

```mermaid
flowchart LR
    U["Web / iOS / Android user"] --> AI["/api/ai/* (MT AI, ADK)"]
    AI -- "McpToolset, caller's bearer" --> M["/mcp (mt-mcp)"]
    CC["Claude Code<br/>mt-admin skills"] -- "admin bearer" --> M
    M --> V["TokenVerifier<br/>(auth_manager)"]
    M --> T["Tool logic<br/>mt_ai/tools"]
    T --> D["DAOs + Redis cache"]
    D --> DB[("Supabase")]
```

MT AI reaches mt-mcp over loopback HTTP from the same process. That is one extra local
hop per tool call, accepted in exchange for MT AI and every other client being
authorized by the same code path. Measured locally: a full turn (search over MCP, then
upcoming matches) against the real database took 0.37 s, model excluded.

### Configuration

| Variable | Default | Meaning |
|----------|---------|---------|
| `MT_MCP_ENABLED` | `false` | Mount `/mcp`, and serve every MT AI tool through it. Off = rollback: MT AI registers the same functions in-process |
| `MT_MCP_INTERNAL_URL` | `http://127.0.0.1:8000/mcp/` | How MT AI reaches it (loopback) |
| `MT_MCP_ALLOWED_HOSTS` | `api.missingtable.com` | Host headers accepted besides loopback (DNS-rebinding guard) |
| `MT_MCP_PUBLIC_URL` | unset | The public `/mcp` URL. Set, a 401 names `/.well-known/oauth-protected-resource/mcp` and the app serves it at the host root (SB-1970). Prod: `https://api.missingtable.com/mcp` |

The endpoint is **`/mcp/`** (trailing slash). `/mcp` answers `307` to it.

In prod the ingress routes `/mcp` to the backend (SB-1316); without that rule it falls
through to the frontend catch-all and nginx answers `405`. The flag alone is not enough:
MT AI reaches mt-mcp over loopback, but Claude Code reaches it through the ingress.

### Running it locally

```bash
MT_MCP_ENABLED=true ./missing-table.sh dev     # or: MT_MCP_ENABLED=true uv run python app.py
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/mcp/ \
  -H 'content-type: application/json' -d '{}'  # 401: a token is required
```

Any MCP client works with a bearer token from `/api/auth/login`; the tests in
`backend/tests/unit/mt_ai/test_mt_mcp_*.py` show the Python client.

### Claude Code (mt-admin skills, SB-1304)

The project `.mcp.json` declares the server; auth comes from the `mt` CLI:

```json
"mt-mcp": {
  "type": "http",
  "url": "${MT_MCP_URL:-http://127.0.0.1:8000/mcp/}",
  "headersHelper": "mt mcp headers"
}
```

`mt mcp headers` prints `{"Authorization": "Bearer …", "X-MT-Client": "claude-code"}`
from the `mt login` session of the targeted environment, refreshing the token when it
is within five minutes of expiry; messages go to stderr, so stdout is only the JSON.
Claude Code runs the helper on each connection and again after a 401/403, then retries
the call once ([Claude Code MCP docs](https://code.claude.com/docs/en/mcp.md)) — so an
expired session heals itself without a restart. The helper only runs after the project's
trust dialog is accepted. Prod: start Claude Code with
`APP_ENV=prod MT_MCP_URL=https://api.missingtable.com/mcp/` after `mt --env prod login`.

**Several roles at once (SB-1331).** `mt login <user>` also keeps each user's session
per environment, and `mt mcp headers --user <user>` speaks as that user — so one Claude
Code session can hold a server per role and see each role's tool tiers side by side.
Register them in local scope (private, not in `.mcp.json`):

```bash
claude mcp add-json --scope local mt-prod-club \
  '{"type":"http","url":"https://api.missingtable.com/mcp/","headersHelper":"mt --env prod mcp headers --user tom_club"}'
mt --env prod login tom_club     # in a real terminal; each user once
```

Without `--user` the helper uses whoever logged in last, as before.

The `mt-admin` skill (`.claude/skills/mt-admin/`) drives the admin tools: ingest failure
triage, and closing rows dry-run first, one confirmation each.

### MT AI + mt-mcp with a local Ollama model (SB-1315)

No Gemini key needed: MT AI runs a local model and calls its tools through `/mcp/`.

```bash
cd backend
uv sync --extra local-ai                       # litellm, pinned; never in the prod image
APP_ENV=local ../scripts/db_tools.sh migrate local    # ai_conversations etc., if missing
MT_AI_ENABLED=true MT_AI_MODEL=ollama_chat/gemma4:12b MT_MCP_ENABLED=true \
  uv run python app.py
# Ollama elsewhere (e.g. the mac mini): OLLAMA_API_BASE=http://<host>:11434
```

Then log in and `POST /api/ai/chat` (or use the web app's chat). Each tool call shows up as
an `mt_mcp.tool_call` log line with `client=mt-ai`. Verified 2026-10-10 with `gemma4:12b`:
schedule and team questions answered correctly through both MCP tools; a turn takes tens
of seconds on local hardware, and Gemma's reasoning text can leak into answers to
off-topic questions — a model-profile finding for evals, not an MCP one.

---

## Who it serves

| Role (`user_profiles.role`) | Scope | Notes |
|-----------------------------|-------|-------|
| `admin` | everything, incl. `is_test` content | |
| `club_manager` | every team in `club_id` | `can_manage_team`, `can_edit_match` |
| `team-manager` | one team, `team_id` | same checks |
| `team-player` | the player linked by `players.user_profile_id`; teams via `player_team_history` | players are **minors**: own records only (SB-1307) |
| `team-fan`, `club-fan` | a home team / club | read only |
| API account (`is_api_account`) | as its role | the `/api/ai/*` token (SB-1145) |
| `service_account` | — | **refused**: no profile to own provenance or decide visibility |

### Tool tiers

| Tier | Who | Examples |
|------|-----|----------|
| **read** | every role | `search_teams`, `get_upcoming_matches`, `get_recent_results` (built, SB-1526 — played matches from the team's side, head-to-head; see [ai.md](ai.md#recent-results-sb-1526)), `get_live_match` (built, SB-1584 — score, clock, goals and cards; players at most "#7 Tom D."; see [ai.md](ai.md#live-match-sb-1584)), `get_standings` (built, SB-1496 — with its coverage; see [ai.md](ai.md#standings-sb-1496)), `list_divisions` (built, SB-1503 — resolves a division by name for `get_standings`; see [ai.md](ai.md#divisions-sb-1503)), `suggest_motw_candidates` (built, SB-1551 — ranked Match of the Week candidates with fact ids and qualification rules; see [featured-matches.md](../featured-matches.md#suggesting-candidates-sb-1550)), `get_leaderboards` (built, SB-1781 — cross-conference stat boards for a league and age group, with coverage; a stat board, not a ranking; see [leaderboards.md](../leaderboards.md)), `get_team_dossier` (built, SB-1780 — one team at one age group inside its own conference tables: position, key wins, form, playing up, with fact ids; never compared across conferences; see [team-dossier.md](../team-dossier.md)), `get_matchup` (built, SB-1782 — both teams of one match side by side: their dossiers, stat-board badges at each side's season age, stakes, previous meetings and, for a tournament match, each side's tournament form (SB-1997); see [team-dossier.md](../team-dossier.md#matchup-both-sides-of-one-match-sb-1782)), `list_tournaments`, `get_tournament`, `get_tournament_matches`, `get_tournament_standings` (built, SB-2181 — tournaments kept in their own hierarchy; see [Tournament tools](#tournament-tools-sb-2181) below), `get_match_preview`, `get_match_result` (built, SB-2185 — one match before and after, shootout kick by kick; see [One match](#one-match-preview-and-result-sb-2185) below), `get_team_stats` (with coverage) |
| **my** | fans, players, managers | `get_my_team` (built, SB-1317) — "when do we play" without naming the team; `no_team` when none is set |
| **self** | `team-player` | `get_my_stats`, `get_my_profile` — own records only |
| **team-write** | `team-manager` (own team), `club_manager` (club's teams) | roster add/edit, live scoring |
| **admin** | `admin` | `list_ingest_failures`, `resolve_ingest_failure` (built, SB-1304); team mappings, users, audit next |

---

### Tournament tools (SB-2181)

MT stores no table per sub-tournament. A `tournaments` row has age groups
(`tournament_age_groups`); everything below that is on each match:
`tournament_round` (group_stage, round_of_16, final, showcase, consolation, …)
and the free-text `tournament_group`, which names the competition and the group
or bracket inside it ("Showcase · Group 17", "GA Cup Qualifier · Group A",
"GA Cup Qualifier Bracket C", "AD · Cup Bracket A", "Pro Player Pathway").
`dao.tournament_filters.match_stage_of` reads those into a stage (the
competition) and a stage group, the same reading the Tournaments page uses. The
tools reuse it and keep the hierarchy in every answer:

```
tournament → age group → competition → group or bracket → round → match
```

A league is not on the match either: it is each side's conference placement at
the match's age group. At MLS NEXT Fest a club's Homegrown and Academy teams play
in different showcase groups, so each group carries the league its sides share
(`"mixed"` when they differ, null when no side is placed).

| Tool | Answers |
|------|---------|
| `list_tournaments(season?)` | id, name, season, dates, location, age groups, match count (null = could not count) |
| `get_tournament(tournament_id, age_group?, competition?)` | per age group, its competitions with key, format (`groups`, `knockout`, `groups_and_knockout`, `fixtures`), `has_table`, rounds in order, counts, dates and matches by league; with `age_group`, each competition's groups and brackets (key, label, kind, league, teams, played). Fest has ~100 groups per age group, so without one only `group_count` comes back |
| `get_tournament_matches(tournament_id, age_group, competition?, group?, round?, team_id?, on_date?, limit, offset)` | results nested competition → group → match: home and away (club, league), score home side first (null until played), penalties, `decided_by`, `winner`, and goals with scorers. Paged, `next_offset` |
| `get_tournament_standings(tournament_id, age_group, competition, group?, team_id?)` | one table per group of a group-stage competition, MLS NEXT order (`dao.standings.calculate_standings`, so the tournament's shootout rule and head-to-head apply), each with played of scheduled. A knockout or fixtures-only competition answers `applicable: false` with a reason. At most 24 tables; narrow with `group` or `team_id` |

What 2026 MLS NEXT Fest (id 9) looks like through them, U15: GA Cup Qualifier
(groups A–G, then a knockout), Showcase (64 groups of 4), AD Cup (two 16-team
brackets), AD Cup Showcase, Showcase H2H and Showcase Consolation (fixtures).
Pro Player Pathway is its own competition at U17 and U19 (fixtures, no table).

**Goal scorers are user data.** They exist only where a manager live-scored the
match (`match_events`), read for a page in one query
(`MatchEventDAO.get_goal_events_for_matches`). `goals` null means not recorded,
never no goals. A goal entered without a scorer (an opponent's, typed as "X")
has a null scorer, and `goals_unattributed` counts those plus goals the score
has that nobody entered. Scorers are "#7 Tom D." at most, as in
`get_live_match`. The rows come from `TournamentDAO.get_tournament_match_rows`
(every row of one age group, past the 1,000-row cap, cached 60 s).

### One match: preview and result (SB-2185)

Two read tools that answer for one `match_id` what the match screen shows.

| Tool | Answers |
|------|---------|
| `get_match_preview` | Before kick-off: kick-off, venue (`location`), competition, age group, tournament round, and the screen's four blocks — `recent_form` (each side's last 5, W/D/L from that side), `common_opponents` (this season, League/Flex), `head_to_head` (same birth-year cohort, every season) and `lineups` |
| `get_match_result` | After the whistle: score, status, `decided_by`/`winner`, `goals` with scorer and assist, and `shootout` — the penalty shootout in the order taken: side, taker, `scored`/`missed`, and `saved_by` the keeper when a save was recorded |

The preview blocks come from `MatchDAO.get_match_preview` (the same read as
`GET /api/matches/preview/…`, each side at its own season age, SB-1908) and the
lineups from `LineupDAO.get_lineup`. Both swallow a failed read into an empty
answer for the page; the tool passes `raise_on_error=True`, so a failure is a
null block plus `error`, never "the sides have never met". `[]` is checked and
none; a side with no lineup set (or a formation with nobody in it) is null.
The match itself never appears in its own form or head-to-head.

**The shootout is user data.** Kicks are `penalty_kick` events
(`MatchEventDAO.get_shootout_kicks`, ordered by when they were logged).
`shootout` null means no kick was logged; the stored totals
(`home_penalties`/`away_penalties`) still stand, and the tool never rebuilds
kicks from them. A kick that was not scored is `missed`, as the app records it;
`saved_by` is set only when the keeper was recorded. `goals` follows the
tournament tools: null is not recorded. Every player — scorer, assist, taker,
keeper, lineup — is "#7 Tom D." at most.

## Authorization

Three layers, each with one job:

1. **Authentication.** A `TokenVerifier` wraps `auth_manager.verify_token` (Supabase
   session) and `verify_ai_api_token` (API accounts). Anything else — service-account
   tokens, garbage, expired — is a 401. The caller's profile becomes the request
   principal; tools read the viewer from it, **never from arguments**.
2. **Listing (convenience).** `tools/list` returns only the tiers the caller's role and
   client scope allow (`TierGate`, a server middleware; the client is the
   `X-MT-Client` header, which can only narrow). This keeps tool schemas — and so prompts — small. It is **not**
   a security boundary.
3. **Per-call scope check (the boundary).** Every tool re-checks on call. Team-scoped
   tools call `can_manage_team` / `can_edit_match` from `auth.py`; they never
   reimplement them. A refusal is a structured `not_permitted` result.

### Client scope sits on top of role

| Client | Token | Tiers |
|--------|-------|-------|
| MT AI | the end user's | read, my, self — **never** team-write or admin in v1, whatever the role ([ai.md](ai.md#auth)) |
| mt-admin skills (Claude Code) | the admin's | all |
| sb-agents mt-agent (`X-MT-Client: sb-agents`, SB-1493) | API account `sb_agents_public` (Slack/Telegram users have no MT identity) | read only, whatever the role |
| sb-agents mt-agent for a signed-in MT user (`X-MT-Client: sb-agents-user`, SB-1529) | a **delegated token** MT mints per chat turn (audience `mt-mcp-delegated`, 5 minutes, `auth.create_delegated_token`) | read, my, self — capped by the token itself (`DELEGATED_CAP`), with or without the header |

MT AI additionally passes a client-side `tool_filter`, so a server bug cannot widen it.

**Delegated tokens (SB-1529).** When MT AI answers through sb-agents, each turn mints a
token for the signed-in person (`auth.create_delegated_token`, HS256 with the service
secret, audience `mt-mcp-delegated`, 5-minute expiry, `azp: sb-agents`). Only mt-mcp
accepts it (`MTTokenVerifier`'s third verifier); every other endpoint decodes with another
audience and refuses it. Verification re-reads the profile (API accounts are refused) and
marks the principal `delegated`, and `allowed_tiers` then caps it to read/my/self even for
an admin. sb-agents forwards it only to mt-agent, which uses it for that request only
(sb-agents `docs/notes/mt-agent.md`, "Phase 2").

**OAuth connector tokens (SB-1970).** Claude Desktop / claude.ai connectors speak OAuth
only. Supabase's OAuth 2.1 server is the authorization server; mt-mcp stays a resource
server. With `MT_MCP_PUBLIC_URL` set, a 401 carries
`resource_metadata="https://api.missingtable.com/.well-known/oauth-protected-resource/mcp"`,
and that document names `SUPABASE_URL/auth/v1` as the authorization server. The ingress
routes `/.well-known/oauth-protected-resource` to the backend.

A token Supabase issues to a connector is a normal session token plus a `client_id` claim,
so it would otherwise work as a full browser session everywhere. `verify_token` refuses
any token with `client_id` unless the caller passes `allow_oauth_client=True`; only
mt-mcp does. The principal carries `oauth_client_id`, and `allowed_tiers` caps it to
`OAUTH_CAP` (read, my, self) whatever the role or `X-MT-Client` header.

`verify_token` guards MT's API only. A connector token would also reach Supabase
directly (PostgREST, Realtime, Storage) with the person's full RLS rights, so every RLS
table carries a RESTRICTIVE `oauth_clients_denied` policy for `authenticated`:
`(SELECT auth.jwt() ->> 'client_id') IS NULL` (migration `20261205120000_deny_oauth_clients`).
Session tokens have no `client_id`, so web, iOS and Android are unaffected.
`scripts/check_oauth_guard.py` runs daily in the Migration Drift Guard workflow and fails
when a table lacks the policy; **a new table's migration must add it**.

**Consent page.** Supabase's authorization path is `/oauth/consent` on the Site URL.
`OAuthConsent.vue` reads `?authorization_id=`, asks Supabase for the request
(`GET /auth/v1/oauth/authorizations/{id}`) with MT's stored access token, shows the client
name and what it may do, and posts the decision (`POST …/{id}/consent`,
`{"action": "approve"|"deny"}`), then follows the returned `redirect_url` (http(s) only).
Signed out, App.vue opens the login modal and keeps the link for a Google sign-in's round
trip. MT's Supabase client holds no session, so the calls go direct rather than through
`supabase.auth.oauth.*`.

Until Supabase's OAuth server is enabled on the project, all of this is inert: discovery
points at an authorization server that answers `OAuth server is disabled`.

Claude Code without OAuth: a static bearer through a `headersHelper` script
(`~/.config/mt/mcp-headers.sh`) reading a 30-day API-account token minted with
`scripts/manage_ai_users.py token <account> --days 30 --out -` in the prod pod.

### Rules for every tool

- **`is_test` visibility** comes from `viewer_sees_test_content(principal)`.
- **Absent is not zero** (root `CLAUDE.md`): missing user data is a successful result
  that says "not tracked", never `0`. Tests per tool cover unclaimed, claimed-empty and
  populated, with the no-user-data team as the default fixture.
- **Players are minors.** No tool returns another player's profile, except a manager
  reading their own roster.
- **Writes record provenance** — user and client — and obey rule 5: a manual entry
  never overwrites a scraped score.
- **Admin writes default to `dry_run=true`.**
- Error messages to clients carry no implementation detail; specifics go to logs.

---

## Typed tools: Pydantic in and out

MCP itself has no models — it is a protocol, and mt-mcp never calls an LLM. What
matters is that every tool is typed, and the SDK builds both schemas from Pydantic:

- **Input**: the tool function's type hints become the published `inputSchema`, and
  arguments are validated before the tool runs.
- **Output**: a tool that returns a Pydantic model (`search_teams` → `ResolveResult`)
  gets a published `outputSchema`, and its result travels as `structuredContent`.
  Tools return the model, never a hand-built dict.
- The models live with the tool logic (`mt_ai/tools/schemas.py`), so the in-process
  tests and the MCP surface share one definition.

MT AI unwraps `structuredContent` back to the plain result before the model sees it
(`unwrap_mcp_result`), so an MCP tool and an in-process tool look identical to the
model and to the `ai_tool_calls` trace — and the model is not shown each result twice.

---

## Observability

HTTP metrics see every call as `POST /mcp/`; mt-mcp adds per-tool signals in
`ToolCallObserver`, the outermost server middleware (so it also sees refused calls):

| Signal | Where | Use |
|--------|-------|-----|
| `mt_mcp_tool_calls_total{tool, client, role, outcome}` | `/metrics` → Grafana | Popular tools, who uses them, outcome mix |
| `mt_mcp_tool_call_seconds{tool, outcome}` | `/metrics` | Latency per tool |
| `mt_mcp.tool_call` event (tool, client, role, outcome, duration, user, arg names, request id) | structlog → Loki | Drill-down |
| `ai_tool_calls` rows, **with arguments** | Supabase (SB-1197) | Replay and evals for MT AI turns; the gap report below |

`outcome` is the tool's own verdict: `resolved` / `ambiguous` / `not_found` for
`search_teams`, `team` / `club` / `no_team` for `get_my_team`, `empty` when `get_upcoming_matches` checked and found nothing, an error kind such as `unavailable`, `refused` for a call the tier gate
turned away, `failed` for a protocol error. That makes the learning questions queries:
*which teams do people look for that MT cannot find* (not_found → aliases), *which
searches are ambiguous* (→ better disambiguation), *which tools are popular* (→ what
to build next), *who asks for tools they cannot have* (refused).

In prod the backend runs two uvicorn workers; each keeps its own counters, like the
existing HTTP metrics, so dashboards sum across scrapes (`sum by (...)`, `rate`).

Every label is bounded — unknown tool, client or role names collapse to `other` — and
argument **values** stay out of metrics and logs: tool arguments can name minors. The
dashboard, alerts and the "what MT couldn't answer" report are **SB-1308**.

### What MT couldn't answer (SB-1308)

The metrics say *how many* calls were `not_found` or `ambiguous`; only `ai_tool_calls`
says *what was asked*. The gap report reads it:

```bash
mt ai gaps --days 30                      # CLI
mt ai gaps --tool search_teams -d 7
GET /api/admin/ai/gaps?days=30&tool=...   # API, admin only
```

- **What counts.** A call's outcome is read the way `ToolCallObserver` labels it: the
  tool's `error_kind` if it reported one, else its result `status`. Only `not_found`
  and `ambiguous` are gaps — a `search_teams` `not_found` that carried
  `error.kind = unavailable` was an outage, not a gap.
- **Grouping.** One row per tool and query: `query` for tools that take one (case and
  spacing folded, latest spelling shown), otherwise the arguments minus `age_group`
  (`team_id=9999`). Each row has its count split into not_found/ambiguous, the age
  groups asked with it, and first/last seen. Most asked first.
- **Denominator.** `total_calls` — every tool call in the window, any outcome — ships
  with the list, so "12 gaps" always reads as "12 of N".
- **Absent is empty.** No gaps is `200` with `gaps: []`; a failed read is a `500`, never
  an empty list.
- **Admin only, everywhere.** The queries are what people typed and can name minors:
  the endpoint is `require_admin` (not service accounts), and the report logs no
  argument values. Pure logic: `backend/mt_tools/ai_gaps.py`; query:
  `AIConversationDAO.gap_tool_calls` (reads the result's `status` only, not the result).

What the output feeds:

| Gap | Feeds |
|-----|-------|
| `not_found` name that is a real MT team | a team alias (`mt team alias`), then the name resolves |
| `not_found` age group a team does not play in | nothing to fix — check `other_ages` was offered |
| recurring `ambiguous` query | better disambiguation in `search_teams`, or an alias |
| any recurring gap | an eval case in [ai-quality.md](ai-quality.md), so the fix stays fixed |
| a question no tool can answer | the next tool to build (with `tools/call` popularity from the metrics) |

**Non-AI clients have no persisted call log (decided 2026-10-10).** Only MT AI turns
write `ai_tool_calls`. The other mt-mcp clients today are admin skills (Claude Code):
low volume, and covered by the `mt_mcp.tool_call` Loki event, which carries outcome
but not argument values. Revisit if a non-admin MCP client ships — its gaps would
otherwise be counted in the metrics and invisible here.

The report is not (yet) an mt-mcp tool: the CLI and API cover the admin need, and an
admin-tier `list_ai_gaps` tool can wrap `list_ai_gaps()` unchanged if an mt-admin skill
wants it.

---

## Verified library facts (2026-12-21)

Read from installed code, not from memory. Re-check when either version moves.

**google-adk 2.17.1** (re-checked 2026-12-21, SB-2289; first written against 2.10.0)
- `google.adk.tools.mcp_tool.McpToolset` with `StreamableHTTPConnectionParams`
  (also SSE, stdio).
- `header_provider: Callable[[ReadonlyContext], dict[str, str] | Awaitable[...]]`
  (may be async in 2.17.1) sets headers per request — how MT AI forwards the caller's bearer. ADK caches tool lists per header
  identity.
- `tool_filter` (list or predicate) for the client-side cap.
- Requires the `google-adk[mcp]` extra (`mcp>=1.24,<3`), installed with the backend.

**mcp (Python SDK) 2.4.0** (re-checked 2026-12-21, SB-2289; first written against 2.3.0)
- The high-level server is `mcp.server.mcpserver.MCPServer`. The 1.x
  `mcp.server.fastmcp` path is gone — most examples online are 1.x.
- `MCPServer(token_verifier=..., auth=...)`; `TokenVerifier.verify_token(token)` is
  async → wrap the sync `auth_manager` call in `asyncio.to_thread`.
  `get_access_token()` returns the caller inside a tool.
- `streamable_http_app(streamable_http_path="/mcp", stateless_http=..., host=...,
  transport_security=...)` returns a Starlette app to mount; its session manager must
  run inside the FastAPI lifespan (the backend has none yet).
  2.4.0 adds `max_sessions`, `session_idle_timeout`, `json_cancel_on_disconnect`
  and `max_request_body_size`; mt-mcp leaves them at their defaults.
- Role-filtered listing uses the public `middleware=[...]` hook (`ServerMiddleware`:
  `(ctx, call_next)`), not an override of the private `_handle_list_tools`. `mcp` is
  still pinned exactly.
- `host` defaults to `127.0.0.1` with DNS-rebinding protection: allowed hosts must
  include `api.missingtable.com` or ingress traffic is rejected (`421`).

### What slice 1 taught (SB-1302)

- **ADK probes for Google mTLS before every MCP session** — `google.auth.default()`,
  which off-GCP waits on the metadata server: 3–10 s per turn, and the failure is cached
  only per toolset (per turn here). `mt_ai/agent.py` defaults
  `GOOGLE_API_USE_CLIENT_CERTIFICATE=false`; a regression test guards it.
- **mcp 2.x uses `httpx2`**, a separate package from `httpx`. A test client or an
  injected `httpx_client_factory` must build `httpx2.AsyncClient`.
- **The SDK sends `str(exc)` to the client** for an unexpected tool exception
  (prefixed "Error executing tool …"). Tools catch and raise a generic `ToolError`.
- **The caller's identity reaches tools run on worker threads**: `get_access_token()`
  is a contextvar, and anyio copies context into `to_thread`.
- **ADK's MCP tool retries a failed call once** (`retry_on_errors`). Harmless for reads;
  write tools (SB-1305) must be idempotent or carry an idempotency key.
- **Admin writes are dry-run by default and idempotent** (SB-1304): `resolve_ingest_failure`
  returns `would_resolve` until called with `dry_run=false`, and closing a closed row is
  `already_resolved`, never a re-stamp — so ADK's one automatic retry is harmless. The
  closer is the token's user, never an argument. The client (`claude-code`, `mt-ai`) is in
  the `mt_mcp.tool_call` log line next to the user id; the row itself records the user.
- **MT AI's toolset is built per turn** with static headers (the caller's token and
  `X-MT-Client: mt-ai`) and closed after it — simpler than `header_provider`, and one
  local `tools/list` per turn is cheap.

---

## Decisions

### Team membership and `team-player` accounts (SB-1307, 2026-10-10)

**Prod, measured 2026-10-10.** 33 profiles. Fans: 20, of which 2 set a `team_id` and 9 set
a `club_id`. `team-manager`: 3, **none** with a `team_id`. `team_manager_assignments` is
empty. `team-player`: 2. `player_team_history` holds 1 player, and that player is on more
than one team.

**1. Single-team for v1, behind one resolver.** No one in prod is constrained by one
`team_id`/`club_id` per profile yet. Most profiles set neither. So no membership table
yet. Every `my`-tier and team-write tool resolves the caller's team through one function
(SB-1317). A later membership table then changes that function and nothing else. A caller
with no team is a normal state: `200` with an explicit "no team set", never `404`.

*Built (SB-1317):* `resolve_my_team` in `backend/mt_tools/my_team.py` is the one place
my-tier and team-write tools read membership — `team_id`, else `club_id`, from the caller's
token. `auth.can_manage_team` reads the profile itself, and must change together with this
module when membership moves (SB-1319). The resolver returns `team`, `club` (with the club's
teams) or `no_team`. A `team_id` pointing at a deleted team, or at test content the caller
may not see, is logged and falls back to `club_id`; with nothing left the answer is
`no_team`. `teams: []` means none the caller can see: a club with no teams, or a team that
plays in no visible competition. Visibility is `search_teams`' team index. A failed read is
`unavailable`, never `no_team`. `get_my_team` is its first consumer. **SB-1305 team-write
tools must resolve the team through it, then re-check that team with `auth.py`
(`can_manage_team`) before writing.**

*A fan's assigned team (SB-1543, SB-1608):* "my team" is club + league + age group (IFA +
Homegrown + U15). A team row is a club in one league, so it is `team_id` plus
`assigned_age_group_id`. Only a team-fan invite (at signup) or an admin (user edit) writes
them. Fans used to pick it themselves with `PUT /api/me/team`. SB-1608 removed that, because
a self-pick overwrote the manager's assignment and the two could not be told apart. A fan now
follows squads in their club for alerts instead (`PUT /api/me/squad-follows`, see
`docs/08-integrations/live-match-notifications.md`). Those follows are not membership, and
`get_my_team` does not read them. With an assigned age group, `get_my_team` returns just that
entry, so "my team" needs no follow-up question. An assigned age group the team no longer
plays is ignored, not an empty answer. Managers and players keep the team their invite gave
them. Several teams per user waits for SB-1319.

*Active teams only (SB-1322):* a club accumulates every team it has ever had — IFA has 7,
4 of them dead — so `get_my_team` lists only **active** teams by default. Active means the
team has at least one match in the current season (`MatchDAO.team_has_matches_in_season`, a
cached `limit 1` existence check). It is derived from scraped fixtures, not an archive flag:
nobody has to maintain it, and a team that plays again next season reactivates on its own.
`include_inactive=true` returns every team. Each entry carries `active`, and the result
carries `season` (the season it was judged on) and `inactive_hidden` (teams left out —
hidden is never silent). So `teams: []` with `inactive_hidden: 7` is a club with nothing
playing yet (August, before schedules load), while `teams: []` with `inactive_hidden: 0` is
a club with nothing to show. A `team` caller's own team is always returned, marked
`active: false` if it is — never `no_team`. No current season, or a failed activity read,
is `unavailable`: "could not check" must not read as "everything inactive".

**2. Don't add a third membership mechanism.** Two already exist: `user_profiles.team_id`,
which `auth.py` reads, and `team_manager_assignments`, which is multi-team,
written by `TeamManagerService` and the invite flow, and empty in prod. When the first real
user needs two teams, generalize `team_manager_assignments` into the membership table
(SB-1319).

**3. A `team-player` account is the player's account.** There is no guardian or consent
layer: MT shows sports results, not a social feed. `self` tools resolve the player through
`players.user_profile_id`, which is already in the schema, and return that player's records
only. Who holds the login, the player or a parent, is not MT's concern (SB-1320 closed as
won't-do).

**Found on the way:** the 3 prod `team-manager` accounts have no team at all, so
`can_manage_team` grants them nothing (SB-1318).

## Open questions

| Question | Ticket |
|----------|--------|
| Do MT AI users ever get team-write tools? Not before tier-2 evals cover write trajectories ([ai-quality.md](ai-quality.md)). | — |
| Does the `mt` CLI become an MCP client, or keep calling the HTTP API over the same service functions? Either way, one owner per operation. | — |

---

## Slices

| # | Ticket | Outcome |
|---|--------|---------|
| 0 | SB-1301 | This document |
| 1 | SB-1302 | Tracer: `/mcp` mounted, JWT auth, role-filtered listing, `search_teams`; MT AI calls it via `McpToolset` |
| 2 | SB-1303 | All MT AI tools served over MCP; in-process registration removed |
| 3 | SB-1304 | Admin tier (ingest failures) + Claude Code connection + first mt-admin skill |
| 4 | SB-1305 | Team-write tier for team/club managers |
| — | SB-1317 | The my-team resolver + `get_my_team` (the first `my`-tier tool) |
| 5 | SB-1306 | My/self tiers for fans and players (needs SB-1317) |
| — | SB-1308 | Observability: dashboard, alerts, "what MT couldn't answer" learning loop |

Each slice updates this document with what it taught, in the same PR.

---

## 📖 Related Documentation

- **[MT 2.0 overview](README.md)**
- **[MT AI](ai.md)** — the agent that is mt-mcp's first client
- **[A2A](a2a.md)** — why external agents are better served by MCP first
- **[AI quality](ai-quality.md)** — tool test tiers
