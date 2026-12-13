# Live Penalty Shootout (SB-2127)

A level match that is settled on penalties is scored live, kick by kick, from
the web scorer (Android: SB-2128).

## Who can go to pens

At full time the scorer taps **End Match**. If the score is level **and** the
match is shootout-eligible, the dialog offers **Go to Pens**, **End as a draw**
or **Cancel**. Otherwise End Match behaves as before.

Eligible (`dao/live_shootout.py: shootout_eligible`, exposed on the live state
as `shootout_eligible`):

| Competition | Pens? | Why |
|---|---|---|
| League | never | a draw is a result |
| Flex | yes | `match_types.shootout_points` |
| Tournament with `tournaments.shootout_points` (MLS NEXT Fest) | yes | the tournament's flag (SB-2122) |
| Any tournament knockout round (`tournament_round` set, not `group_stage`) | yes | a bracket tie needs a winner |
| Other tournament group games | no | |

The client never works this out itself; it reads `shootout_eligible`.

## Best of N

Formats differ by age group: at MLS NEXT Fest U15 shootouts were **best of 3**,
U16 **best of 5**. The Go to Pens dialog has a stepper (1–10, default 5); the
choice is sent as `best_of` on `start_shootout` and stored in
`matches.shootout_best_of`.

`shootout_winner` (`dao/live_shootout.py`, mirrored by `shootoutWinner` in
`frontend/src/utils/shootout.js` — change both together):

- Within the first N kicks each, decided as soon as one side cannot catch up
  with the kicks it has left. Best of 3, IFA ✓✓✓ vs NEFC ✓✕ → 3-1, decided
  after five kicks.
- After N kicks each and still level: **sudden death**, decided when both have
  taken the same number of kicks and the score is not level.

## Flow

```
2nd Half ──End Match (level, eligible)──▶ Go to Pens ──▶ Penalties ──End Match (not level)──▶ Full Time
                                     └──▶ End as a draw ─────────────────────────────────────▶ Full Time
```

- `POST /api/matches/{id}/live/clock {"action": "start_shootout"}` sets
  `matches.shootout_start` and the running score to 0-0. Refused (409) unless
  the score is level, the match is eligible and not ended.
- `POST /api/matches/{id}/live/penalty {"team_id", "scored", "player_id"?, "player_name"?, "client_event_id"?}`
  records a `penalty_kick` event (`penalty_scored` true/false). The running
  score is **re-derived from every kick** and written to
  `home/away_penalty_score`, so a retry or undo can never drift it.
- Undo a kick: `DELETE /api/matches/{id}/live/events/{event_id}` — the score is
  re-derived again.
- `cancel_shootout` backs out of a mistaken Go to Pens, only before the first kick.
- `end_match` during a shootout is refused until `shootout_winner` says it is
  decided ("The shootout is not decided yet (2-1)…"); then it writes the final
  pair and ends the match as usual. `reopen` returns to the shootout.

## Rules

- **A shootout kick is never a goal.** It does not touch `home/away_score`,
  player stats, the Golden Boot or `mt` stats.
- **The kicker is optional.** Absent stays absent: the event names the team
  ("PK: NEFC scored ✅"), never a guessed player.
- The result lives only in `home/away_penalty_score`, the same columns the
  scraper writes — standings (SB-2122), cards and ops events read them as before.
- Kicks carry no match minute.

## What viewers see

- Live page: a Penalties panel — "Best of 3" (then "Sudden death"), each
  side's ✓/✕ kicks, empty circles for kicks still to come, and the score,
  updated over Realtime (`ShootoutTally.vue`).
- Scorer: `ShootoutPanel.vue` — Scored / Missed per team, optional kicker,
  Undo last kick, End match (enabled only once decided), Back to full time.
- Instagram: nothing new. The result cards already show `3–1 PK` for a level
  match with both shootout scores (`useIgShareData.shootoutLabel`, SB-2126) and
  the caption adds `Penalties 3–1` (`ops_events`); a live shootout writes those
  same columns at End match.
- Push: no push per kick (a shootout would buzz 10+ times). The full-time push
  carries the result: `FT · IFA 1-1 NEFC (5-4 PK)`.

## Data

Migration `20261213120000_live_penalty_shootout.sql`: `matches.shootout_start`,
`matches.shootout_best_of`,
`match_events.penalty_scored`, `penalty_kick` added to the event-type check,
`matches_with_test` rebuilt. No new table, so no backup registry change.

## Tests

- `backend/tests/unit/test_live_shootout.py` — eligibility per competition,
  tally, refusals, clock guards, kick endpoint, undo, FT push text.
- `frontend/src/__tests__/components/live/Shootout.spec.js`,
  `frontend/src/__tests__/composables/useLiveMatch.spec.js` (Penalties period).
