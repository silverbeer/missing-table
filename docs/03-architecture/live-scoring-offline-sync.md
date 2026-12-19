# Live Scoring — Offline Sync & Assists (Android app support)

Backend contract added for the native Android live-scoring app (offline-first).
All fields below are **optional**, so the Vue PWA keeps working unchanged.

## Under way vs live-scored (`scoring_mode`)

A match being under way and a match being *live-scored* are different facts, and
`match_status` only carries the first.

| Column | Values | Means |
|--------|--------|-------|
| `match_status` | `scheduled` → `live` → `completed` (+ `postponed`, `cancelled`, `forfeit`, `tbd`) | what state the match is in |
| `scoring_mode` | `manual` (default) / `live` | how its score is being recorded |

`scoring_mode` flips to `live` when the clock starts (`start_first_half`), and
never on its own. It is **declared, not inferred from `kickoff_time`** — a
manager can start a clock and then abandon live scoring, and the LIVE tab has to
know the difference.

Consequences:

- `GET /api/matches/live` returns only `match_status='live' AND
  scoring_mode='live'`. Pass `?include_manual=true` for every match under way.
  A match nobody is scoring has no clock and no event feed; putting it on the
  LIVE tab promises both.
- The UI shows a pulsing **LIVE** badge only for a live-scored match, and a
  steady **In Progress** otherwise. The score shows either way.
- Nothing else changes. Stats (`PLAYED_STATUSES`), standings, the playoff
  advance guard and `idx_matches_live_status` all still key on `match_status`,
  which is why this is one status axis plus a mode rather than a second status
  value — a `live` / `in_progress` split would have to be remembered in every
  one of those places, and forgetting one silently drops a match from the
  table (SB-910).
- `scoring_mode` stays `live` after the whistle. It is provenance, not state:
  it records how that result was captured.

## Idempotency (`client_event_id`)

Every mutating live/post-match event call accepts a client-generated UUIDv4
`client_event_id`. A partial unique index on `match_events.client_event_id`
is the server-side gate:

1. The event row is inserted **first**, carrying `client_event_id`.
2. If an event with that ID already exists, the request is a **replay** —
   the server returns 200 with current state and performs **no side effects**
   (no score increment, no stats increment, no notification).
3. Score/stats updates run only after a fresh insert.

This makes offline sync exactly-once: a client that lost the response can
safely retry the same request.

Clock actions (`POST /live/clock`) are naturally idempotent instead: an action
whose timestamp column is already set (e.g. `start_first_half` when
`kickoff_time` exists) is a no-op returning current live state.

## Offline time correctness

- `GoalEvent`, `LiveCardEvent`, `LiveSubstitutionEvent` accept optional
  `match_minute` + `extra_time`. If present they are stored verbatim; otherwise
  the server derives the minute from the match clock (`calculate_match_minute`).
- `LiveMatchClock` accepts optional `occurred_at` (must be within the last 3
  hours and not in the future) so a kickoff synced late records the real time.

## Assists

- `POST /api/matches/{id}/live/goal` and `POST .../post-match/goal` accept
  `assist_player_id` (roster player, same team, not the scorer).
- Stored on the goal event (`assist_player_id`, denormalized
  `assist_player_name`) — not a separate event type.
- `player_match_stats.assists` is incremented on create, decremented on goal
  delete, and adjusted on `PATCH /api/admin/goals/{event_id}` scorer/assister
  corrections.

## Live substitutions

`POST /api/matches/{match_id}/live/substitution`

```json
{
  "team_id": 1,
  "player_in_id": 12,
  "player_out_id": 13,
  "match_minute": 55,        // optional
  "extra_time": 2,           // optional
  "client_event_id": "uuid"  // optional
}
```

Creates a `substitution` match event (`player_id` = on, `player_out_id` = off).
Auth: `require_match_management_permission` + `can_edit_match`, same as goals.

## Sendings-off and suspensions (SB-2116)

Rules live in `backend/sending_off.py` (pure, unit-tested in `tests/unit/test_sending_off.py`).

- **Second yellow = red.** `POST /live/card` with a player's second yellow in the match also records a
  `red_card` ("RED CARD: <name> (2nd yellow)"), returned as `sending_off` on the yellow's response, and
  notified after the yellow. Its `client_event_id` is derived from the yellow's (uuid5), so a replayed yellow
  finds the same red. A player is matched by `player_id`, or by team plus the typed name when unrostered.
- **Shown as one sending-off (SB-2135).** The match page and live scoreboard list a second yellow as a
  single yellow-plus-red card and fold the red that follows it (auto-recorded, or added by hand before
  SB-2116) into it; a straight red stays red. Cards sort by minute, stoppage time, then order recorded.
  `frontend/src/utils/cardRows.js`; display only, the events are untouched.
- **A sent-off player's match is over.** A red posted for him returns the red already recorded (an app that
  still posts its own red after the second yellow gets the same event, not a second). Another yellow is
  `409`.
- **He stays off.** `POST /live/substitution` is `409` when the player coming on, or the one going off,
  was sent off: he can't come back (rolling subs included) and can't be replaced, so his team plays one
  short. The Android sync engine treats a 409 as a final answer and drops that one action.
- **`pitch_events` carries cards** (SB-2120): `GET /live` returns every sub, position change and card,
  unpaginated, so an early red in a chatty match still takes the player off in the app.
- **Minutes played** already end a player's minutes at a red (`match_minutes.py`).
- **Suspensions are the scorer's call.** `GET /api/matches/{match_id}/suspension-risk/{team_id}` returns
  `{previous_match: {id, match_date, opponent, opponent_id} | null, players: [{player_id, player_name,
  jersey_number}]}`: who was sent off in the team's last completed match at this age group. How many
  matches a red costs differs by competition (a league: the next one; Fest and other tournaments: their own
  rules), so clients ask "eligible to play?" when the lineup is set rather than MT deciding. Nobody to flag
  is `players: []`, never 404.

## Match checks: kick-off and full time (SB-2204)

`GET /api/matches/{match_id}/checks` returns `{stage, warnings: [{code, team_id, team_name, message, players}]}`
for whoever scores the match (a team manager sees their own team only). Checks warn; they never block.

| Stage | Code | Raised when |
|-------|------|-------------|
| `kickoff` | `no_lineup` | the team has a squad but no saved lineup |
| `kickoff` | `short_lineup` | fewer than 11 starters (5 at futsal) |
| `kickoff` | `no_keeper` | nobody is at GK |
| `kickoff` | `sent_off_last_match` | a starter had a red in the last match (same source as `suspension-risk`) |
| `full_time` | `no_minutes` | squad players have no minutes; an unused sub is listed too |
| `full_time` | `minutes_total` | team minutes are not team size x match length, less time lost to reds |

- **Rules live in `backend/match_checks.py`**: one pure function each, listed in `KICKOFF_RULES` or
  `FULL_TIME_RULES`. To add a check, write the rule and list it. Clients show the `message` as sent and need no
  change.
- **Absent is not wrong.** A team with no squad, or with no minutes at all, gets no warning. A finished match
  that was never live scored is not checked (`stage: null`). A failed read is a 500, never an empty list.
- **Web** shows them in the Start Match dialog ("Start anyway"), under the clock at full time, and above
  **Match Stats** on the match page, where they are re-checked after a save (`components/live/MatchChecks.vue`).
- The eligibility question when a lineup is saved stays: its "Not eligible" takes the player out, and
  `short_lineup` then catches the gap.

## Live position changes (SB-1351)

`POST /api/matches/{match_id}/live/position`

```json
{
  "team_id": 1,
  "player_id": 12,
  "position": "RW",          // formation position code, 1-10 chars (ST, RW, LCB…)
  "match_minute": 60,        // optional
  "extra_time": 0,           // optional
  "client_event_id": "uuid"  // optional
}
```

Creates a `position_change` match event: `player_id` now plays `position`
(stored in the `match_events.position` column, exposed as `position` on every
event — `null` for other types). Message is `POS: {display_name} → {position}`.
Same auth, team/player validation, idempotency and minute override as
substitutions; player stats are untouched. Deletable through
`DELETE /api/matches/{match_id}/live/events/{event_id}`.

Clients rebuild the current XI from the saved starting lineup plus
`substitution` and `position_change` events replayed oldest-first. A swap
(Josh RW → ST, Sebby ST → RW) is two `position_change` events.

Migration: `supabase/migrations/20261018120000_match_events_position_change.sql`
adds `position_change` to `match_events_event_type_check` and the nullable
`position text` column.

## Web live scorer: subs and positions (SB-2119)

The web scorer makes subs and position changes the way the Android scorer
does, with the same rules:

- **One model, two ports.** `frontend/src/utils/onPitch.js` mirrors
  `OnPitch.kt` in missing-table-android (`replay`, `current`, `changesOf`,
  `stageSub`, `unstageSub`, `stageSwap`, `net`, `assistCandidates`), and
  `onPitch.spec.js` ports `OnPitchTest.kt` case for case. Change one and
  change the other. Ahead of Android until SB-2202: `keepOn` and `replay`'s
  `gaps`.
- **Current XI.** The saved lineup, in formation slot order, with the
  team's events replayed oldest-first: `pitch_events` from
  `GET /api/matches/{id}/live`, plus any cards in `recent_events` it lacks;
  `recent_events` alone when `pitch_events` is absent. A red or second
  yellow empties the slot for the rest of the match.
- **Subs panel** (`components/live/SubsPanel.vue`, the **Subs** button beside
  + Goal / + Card, also at halftime): tap a slot, then a bench player (not on
  the pitch, not sent off) or a position to move to: a teammate's (they
  swap) or one a sending-off emptied. Sent-off slots are drawn red and can't
  be tapped. Once a sub is picked, the panel asks whether the player who made
  way goes off (the default, nothing to tap) or **stays on at** another
  position, in which case that position's player goes off instead (SB-2201).
  Gabe on at RCB, Lucas to RWB, Declan off is: RCB, Gabe, RWB. It is recorded
  as one sub (Gabe for Declan) and two moves, so Lucas never reads as having
  gone off. Confirm posts `net(...)` per team — subs
  first, then the moves — to `/live/substitution` and `/live/position`, one
  at a time, the minute derived from the clock. The first refusal stops it
  and its `detail` (a 409 for a sent-off player) is shown; if anything was
  already recorded, the staged changes are dropped.
- **Switch** (SB-2208), the button beside **Subs**, opens the same panel in
  `switch` mode for position changes alone: tap two players and they trade
  positions. It posts only `/live/position`, so nobody goes off and minutes
  don't change.
- **The kickoff XI shows first.** Once `kickoff_time` is set the Lineup panel
  shows the saved lineup read-only ("Kickoff XI — use Subs for changes during
  the match"). **Edit kickoff XI** opens the editor with Android's Starting XI
  warning, "Changes here rewrite the kickoff lineup. For a sub, use Subs.",
  for correcting a wrong kickoff XI. A team with no lineup saved can still set
  one, because subs need it.
- **Assists** come from the current XI when a lineup exists; the whole roster
  minus the scorer otherwise.

## Migration

`supabase/migrations/20260719000000_android_live_scoring.sql` — adds
`assist_player_id`, `assist_player_name`, `client_event_id` to `match_events`
plus the partial unique index `uq_match_events_client_event_id`.

## Tests

`backend/tests/unit/test_live_scoring_idempotency.py` — replay/race behavior,
assist validation and stats, live subs, clock no-op and `occurred_at` window.
