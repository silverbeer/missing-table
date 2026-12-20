# Featured matches: Match of the Week and Match of the Day

Two editorial picks, one table each. Both are admin-picked today; agent suggestions
(SB-1545 for MOTW, SB-1562 for Match of the Day) post to Slack for approval and then
call the same admin endpoints.

| | Match of the Week (SB-1010) | Tournament Match of the Day (SB-1559) |
|---|---|---|
| Table | `match_of_the_week` | `tournament_match_of_the_day` |
| One pick per | calendar week (Monday start), pool and age group (SB-1638) | tournament, day, age group **and** stage (SB-1750, SB-1927) |
| Uniqueness | `UNIQUE(week_start, pool, age_group_id)` | `UNIQUE(tournament_id, match_date, age_group_id, stage)` |
| Key derived from | the match's date → its Monday; its age group; its division → pool | the match's own date, age group and stage |
| Extra fields | `blurb`, `reasons` (SB-1552) | `blurb`, `reasons` |
| Read | `GET /api/motw?week_start=&age_group_id=&pool=` | `GET /api/tournaments/{id}/motd?date=&age_group_id=&stage=` |
| Write | `POST /api/admin/motw` | `POST /api/admin/tournaments/{id}/motd` |
| Clear | `DELETE /api/admin/motw/{week_start}?age_group_id=&pool=` | `DELETE /api/admin/tournaments/{id}/motd/{date}?age_group_id=&stage=` |

They are separate tables on purpose: MOTW's slot uniqueness and its pick ordinal
("Week 6") would both have to loosen to admit tournament rows.

## Rules both follow

- **No pick is `200` with `null`, never `404`.** Most weeks and days start unpicked.
- **The slot comes from the match, not from today.** Picking a future fixture fills its
  own week or day instead of overwriting the current one, and picking a U16 match never
  touches the U15 pick.
- **Re-picking is an upsert that replaces the whole pick.** Fields you omit on a re-pick
  are cleared, not kept — with one exception: MOTW `reasons` (below).
- **`reasons` is a list of `{text, kind}`, at most 6.** `null` = never provided, `[]` =
  provided and empty; the database keeps them distinct (MOTW enforces "array or null"
  with a CHECK). On screen both render no "Why" list.
- **A pick whose match the viewer cannot see reads as no pick** (a test match picked by
  an admin, read by a visitor).
- **`selected_by` is provenance, not a foreign key**, so deleting an admin does not erase
  editorial history.

## Match of the Week specifics

- **One pick per slot (SB-1638).** A slot is (week, pool, age group). Pool `main` is
  Homegrown Northeast League plus Flex Empire, New England and Turnpike, U15/U16/U17/U19;
  pool `pathway` is the Northeast Pro Player Pathway, U16/U17/U19. That makes 7 picks a
  week. SB-1010 started with one global pick; the product changed to one per age group.
  A match's pool comes from its division name (`pool_for_match`), as the migration's
  backfill does.
- **`GET /api/motw`** returns `picks` (every slot's pick, main pool first, then by age
  group) and `motw`: the slot named by `age_group_id` and `pool`, or with no age group
  the week's first pick, which is what apps released before SB-1638 show.
- **The pick ordinal counts within the slot**: U16's "Week 3" is the third U16 pick.

- **Omitted `reasons` on a re-pick of the same match keeps them** (SB-1552). The hero's
  blurb editor re-posts `{match_id, blurb}`, and must not wipe a "Why" list the agent
  or an admin wrote. Picking a *different* match for the week clears them: another
  match's reasons are wrong for this one. Send `reasons: null` to clear explicitly.
- `MotwHero` shows the reasons under the blurb as "Why this is the Match of the Week",
  only once the strip is opened. The same list (`MotwReasons.vue`) shows on the match
  detail page when that match is the pick, so "Preview" keeps it (SB-1577).
- **Kinds** (`utils/featuredReasons.js`): `standings` 📊, `form` 🔥, `stakes` 🏆,
  `rivalry` ⚔️, `storyline` 📖. `kind` is free text on the API, so an unknown kind
  gets the default ▸ marker rather than an error.
- **Admins edit reasons in place** (`MotwReasonsEditor.vue`): add, remove, reorder,
  max 6, 200 chars each. Save re-POSTs `{match_id, blurb, reasons}` — the blurb rides
  along, since omitting it would clear it. Removing every row saves `[]`, not `null`.

### Suggesting candidates (SB-1550)

`backend/mt_tools/motw_candidates.py` ranks a week's fixtures for the pick. Pure scoring
functions plus one gathering function, `suggest_motw_candidates(deps, week, picks=...)`,
over the MT AI `ToolDeps` protocols and public data only.

- **Pools** (`POOLS`): `main` is Homegrown Northeast League and Flex Empire, New England
  and Turnpike, U15-U19 (SB-1635); `pathway` is Northeast (Pro Player Pathway) League,
  U16/U17/U19. `age_group` narrows a run to one slot; the slot's own pick is
  `current_pick`, and only that slot's earlier picks count as recently featured.
  Eligible: status scheduled/tbd, dated in the week and not before today (New York
  time). A pool name MT does not have is an error, never a smaller pool.
- **Score** = 0.40 quality + 0.25 closeness + 0.20 stakes + 0.15 form, ×0.5 when a team
  was in either of the last two picks. Strength is a team's percentile in the fixture's
  own table (PPG and GD per game), so tables of different ages compare; under 3 games it
  is damped towards 0.5 and flagged `low_sample`. Stakes: adjacent, top of table, or both
  in contention at a rank a **qualification rule** selects. Only a Flex conference table
  has such a line (conference winner); the Northeast table has none, because no source
  ties a league finish to a Cup place. Form: last five League/Flex results at that age.
- **History is per age group.** A team row is a club in a league and plays every age,
  so IFA U16's results must not leak into IFA U15's form.
- **Facts**: ids `<match_id>:<slug>` for position, points gap, streaks, scoring rate,
  last meeting, common opponents, games left and each applicable rule (unconfirmed
  rules are prefixed "Unconfirmed:"). Every reason the agent writes cites one. No player
  facts: goals are user data.
- **Coverage**: fixtures in the week, how many were eligible, and how many teams had too
  few games. An empty week is `candidates: []` with a `reason`; a failed read is an
  `error`, never an empty list. An existing pick is returned as `current_pick`.
- **Where to get them** (SB-1551): mt-mcp tool `suggest_motw_candidates(week, limit)`
  (read tier, so the sb-agents MOTW agent's public account can call it), the admin API
  `GET /api/admin/motw/candidates?week=&limit=`, and `mt motw suggest [--week] [--facts]
  [--json]`. All three return the same result.

## Match of the Day specifics

- **One pick per stage within an age group (SB-1927).** A Fest day plays several
  competitions inside one age group — on 2026-12-08 U16 has the Showcase, the AD Cup
  round of 16 and the GA Cup Qualifier — and each gets its own pick. The slot is
  (tournament, day, age group, stage).
- **The stage is the match's stage key**, from `match_stage_of` in
  `dao/tournament_filters.py`: the competition its `tournament_group` names, else its
  round. It is the same key the Stage chips filter on (`stage=`), so a pick and its
  chip always agree. Fest 2026 keys: `showcase` (U17/U19 Showcase), `fest_showcase`
  (U13–U16), `pro_player_pathway`, `ad_cup`, `ga_cup_qualifier` (group play, crossover
  and brackets alike). A match with no round has stage `''`: a tournament without
  stages keeps one pick per age group a day.
- The stage always comes from the match, never the caller. Optional `stage` in the
  POST body is a guard like `age_group_id`: a match in another stage is a **400**.
- Every pick carries `stage` and `stage_label` ("AD Cup"). `GET ?stage=` narrows `picks`
  and `motd` the way `age_group_id` does; a stage with no pick is `motd: null`, never
  another stage's. `DELETE ?stage=` clears only that stage.
- `mt tournament motd candidates -T <id> -d <day> [-a U16] [-s ad_cup] [-l Homegrown]`
  lists a day's matches grouped by slot, with what is already picked. It is read-only.
  Within a slot the deepest knockout round lists first, tagged FINAL / SF / 3RD / QF /
  R16 (SB-1989), and every pick in the slot is shown as `picked` or `auto: cup final`.
- **Cup finals feature themselves (SB-1989).** On its day, every match on round
  `final` is a Match of the Day for its bracket with nobody picking it: the `GET`
  reads add it as a pick with `auto: true`, no picker, and a blurb such as
  "U17 AD Cup final · Bracket A". Nothing is stored. Two brackets of one stage (AD Cup
  Bracket A and B) share a slot, so a final day shows both finals — the banner
  already stacks every pick of a slot. A stored pick stays first in its slot and is
  the slot's `motd`; a final someone also picked is listed once, as the stored pick.
  A failed read of the finals is logged and the stored picks still show.

- **One pick per slot (SB-1750).** A slot is (tournament, day, age group). MLS NEXT Fest
  plays six age groups at once, so a Fest day holds up to six picks. SB-1559 started
  with one pick per tournament per day; a single-age tournament still has exactly that,
  and its callers need not name an age group.
- The match must belong to the tournament (`matches.tournament_id`), else **400**. The
  day and the age group always come from the match. Optional `match_date` and
  `age_group_id` in the body are guards: a match on another day, or in another age
  group, is a **400**. A re-pick replaces only its own age group's pick for the day.
- A match with no age group cannot be picked: **400**, before anything is written. The
  age group is part of the slot key, and production allows a match without one.
- `GET` without `date` returns every pick as `picks`, oldest day first and then by age
  group, so the tournament page chooses "today" in the viewer's timezone. Tournaments
  have no timezone column, and Fest (Mesa, `America/Phoenix`) is 2–3 hours behind most
  viewers. `age_group_id` narrows the list to one age group.
- `GET ?date=` returns that day's `picks` (every age group's) and `motd`: the slot named
  by `age_group_id`, or with no age group the day's first pick by age group, which is
  the only one a single-age tournament has. An age group with no pick that day is
  `motd: null` with **200**, never another age group's pick.
- Every pick carries `age_group_id` and `age_group` (the name).
- `DELETE` with `?age_group_id=` clears that one slot; without it, every pick that day.
  `cleared` is how many picks went away (0 when none was there).
- A pick the database refuses to store is a **500**, not the 404 that an unknown match
  id gets. A clear the database refuses is a **500** too, never `cleared: 0`: the pick
  is still there. The cause is in the backend log, not in the response.
- `reasons` is the "Why this is the Match of the Day" list: up to 6 items of
  `{text, kind}`. `null` means never provided; `[]` means provided and empty. The
  distinction is kept in the data; on screen both render no "Why" list.

### The strip

Match of the Week and Match of the Day are the same strip (`featured/FeaturedStrip.vue`,
SB-2248): one line with a gold edge, closed until asked. What a match says about itself
(state, score, winner, countdown) is in `utils/featuredMatch.js`.

### On the tournament page (SB-1560)

`useTournamentMotd` fetches `GET /api/tournaments/{id}/motd` alongside the
tournament, and again on each refresh. Picks are decoration: a failed fetch is
logged and the page renders as if there were none.

The banner follows the age group being viewed (SB-1750) and the Stage chip (SB-1927).
Changing either only changes which of the loaded picks is shown; it does not fetch them
again. With no Stage chip selected, an age group shows one banner per stage that has a
pick, each labelled with its stage ("U16 · AD Cup"). A chip shows only that stage's
pick, or no banner.

- **Banner** (`TournamentMotdBanner.vue`): today's pick only, where "today" is the
  viewer's local date (`localDateKey`), shown above the list and standings
  views. Not above Bracket or Conferences (SB-2000): on a large tournament the
  stack pushed them off screen, and a bracket card marks the pick itself. Which picks are shown is `picksForView` (`utils/tournamentMotd.js`):
  - **An age group is selected**: that age group's pick for today, or no banner. An
    age group with no pick never shows another age group's.
  - **All Ages** (a small multi-age tournament's list): one banner per pick for
    today, stacked, ordered by age group as the API returns them. A single-age
    tournament has one pick a day, so it shows one banner as before.
  - The age group being viewed is `viewedAgeGroupId`: the list's age chip, the
    bracket's or the standings' own age selection in those views, and the selected
    age group of a large (paged) tournament, where one is always selected.
  - A pick's age group is its `age_group_id`, or its match's for a pick loaded
    without one.

  No pick renders nothing — no placeholder. The score comes from the tournament's own
  copy of the match, which realtime keeps current; when the match is not on the loaded
  page (usual in a large tournament) the banner uses the match embedded in the pick.
  An unplayed match shows "vs", never 0–0.

  **Opened (SB-1943)**:
  - **Stats panel**: both teams side by side, with table place, short conference name,
    W-D-L, pts/game and the last 5 as `ScoutingFormStrip` chips. It reads
    `/api/matches/{id}/matchup`, the endpoint the Match Preview uses, on first open,
    so the form agrees with every other screen.
  - **Which table**: a Pro Player Pathway pick uses the pathway table, anything else the
    league table, falling back to whichever has results.
  - **No table**: a team without one shows "— not in a table", never 0.
  - **Headline**: "Both top 3 in their conference" (or "Both lead…") appears only when
    both places say so.
  - **Copy**:
    - The stage is named once, in the strip, by its full name, even on phones.
    - The blurb and reasons lose "(Pro Player Pathway)" tails and a "<Stage> MOTD:"
      prefix.
    - A reason that only names the slot ("U17 Pro Player Pathway") is dropped.
    - When the panel is drawn, table-place and "last N results" reasons are dropped
      too. The agent-side copy fix is SB-1944.
  - **Phones** (≤640px) show the first reason, with the rest behind "N more ▾".
- **List**: every picked match (any day) carries an amber `◆ Match of the Day` chip.
- **Bracket**: every picked match gets an amber ring.

## Picking by hand

```bash
mt tournament motd candidates -T 12 -d 2026-12-04 -a U16   # the day's matches, by slot
mt tournament motd show  -T 12                 # every pick in tournament 12
mt tournament motd show  -T 12 -d 2026-12-04   # one day, every age group
mt tournament motd show  -T 12 -d 2026-12-04 -a U16   # one slot
mt tournament motd set   -T 12 -m 501 -b "Northeast leaders meet in the desert" \
                         -r "Both unbeaten in league play" -r "First ever meeting"
mt tournament motd clear -T 12 -d 2026-12-04 -a U16 -s ad_cup   # one slot
mt tournament motd clear -T 12 -d 2026-12-04 -a U16   # every stage of one age group
mt tournament motd clear -T 12 -d 2026-12-04          # every pick that day
```

`set` takes the age group and stage from the match, so it needs neither `-a` nor `-s`.
`--date`, `--age` and `--stage` are guards: it refuses if the match is on a different
day, in a different age group or in a different stage.
`clear` says how many picks it removed.

### Deploying SB-1750

`20261122120000_motd_per_age_group.sql` adds `age_group_id` (filled in from each pick's
match) and moves the unique key to the triple. Run `./scripts/db_tools.sh migrate prod`
**immediately before merging** the backend change. Admin writes fail in the gap either
way round: the old backend upserts on a key that no longer has a constraint, and the
new backend writes a column that does not exist yet. Public reads do not: they never
name the new column, and a row without one takes its match's age group.

**Restoring a backup taken before the migration.** Its picks have no `age_group_id`,
which is now NOT NULL. `scripts/restore_database.py` fills each one from the backup's
own `matches` rows (`fill_age_group_from_matches`), as the migration did. A pick whose
match is not in the backup, or whose match has no age group, is not restored; the
restore prints how many and counts them among the skipped records.

### Deploying SB-1927

`20261201120000_motd_per_stage.sql` adds `stage` (`NOT NULL DEFAULT ''`) and
`selected_by_service`, and moves the unique key to the quadruple. As with SB-1750, run
`./scripts/db_tools.sh migrate prod` **immediately before merging**: the old backend
upserts on the triple, which no longer has a constraint. Production held no picks when
it was written. A row with `stage = ''` whose match does have a stage reads back as its
match's stage; the next pick for that slot writes the real key. A backup taken before
the migration restores with the column default.

## The motd-agent's account (SB-1925)

Same shape as MOTW's below, with its own permission, `manage_motd`:
`POST /api/admin/tournaments/{id}/motd` accepts admins and service accounts holding it
(`auth.require_motd_editor`). `manage_motw` does not grant it. `DELETE` stays
admin-only. A service pick records `selected_by_service` (e.g. `motd-agent`) with
`selected_by` null. Mint the token as below with `--service-name motd-agent
--permissions manage_motd`, and save it to 1Password `agents` as item `mt-motd-agent`
(field `token`).

## The MOTW agent's account (SB-1553)

The automated Match of the Week flow (sb-agents: motw-agent suggests, sb-support writes
the approved pick) authenticates as a **service account** with one permission,
`manage_motw`:

- `POST /api/admin/motw` accepts admins and service accounts holding `manage_motw`
  (`auth.require_motw_editor`). Everything else stays admin-only: `DELETE
  /api/admin/motw/{week}`, every other `/api/admin/*` route (they check
  `role == "admin"`, which a service account never has), and match management (which
  needs `manage_matches`).
- Provenance: a service account has no user row, so its pick records
  `selected_by_service` (e.g. `motw-agent`) with `selected_by` null. An admin pick sets
  `selected_by` and clears `selected_by_service`.
- The token is a service-account JWT, not revocable before it expires. Keep the expiry
  short and rotate by minting a new one. Mint it in a human terminal with prod's
  `SERVICE_ACCOUNT_SECRET` in the environment, save it to the 1Password `agents` vault
  as item `mt-motw-agent` (field `token`), then delete the file:

```bash
cd backend && umask 077 && uv run python scripts/utilities/create_service_account_token.py \
  --service-name motw-agent --permissions manage_motw --expires-days 180 \
  --output-file /tmp/mt-motw-agent.token
# copy into 1Password, then: rm /tmp/mt-motw-agent.token
```

  sb-agents reads it as `MT_MOTW_TOKEN` from `op://agents/mt-motw-agent/token`.

## Seeing the ranking

```bash
scripts/motw.sh test                    # scoring unit tests, no network
scripts/motw.sh rank                    # this checkout's ranking on prod data, read-only
scripts/motw.sh rank --week 2026-11-16 --top 10
scripts/motw.sh rank --rematches        # only fixtures flagged rematch
scripts/motw.sh live                    # the last ranking prod actually ran, from its logs
```

`rank` previews a scoring change before it deploys. It connects with the anon key, so
row-level security refuses any write. It needs `backend/.env.prod`, so run it from the
main checkout. `live` reads the `motw_candidates_scored` line, and pod logs reset on each
deploy.
