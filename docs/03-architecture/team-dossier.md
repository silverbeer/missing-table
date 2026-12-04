# Team dossier (SB-1780)

A scouting summary for one team at one age group, this season: where it stands
**inside its own conferences**. Built for the Match of the Day agent and Fest
match previews, where the two teams usually come from different conferences.
Two conferences share no table, so the dossier describes each team in its own
tables and **never compares across them**: every position, percentile and "top
third" is measured in one table, and every fact names only that table.

| Surface | Call |
|---|---|
| API | `GET /api/teams/{team_id}/dossier?age_group_id=&for_match_id=` — logged-in users only (MT is invite-only) |
| mt-mcp | `get_team_dossier` (read tier) |
| CLI | `mt team dossier TEAM --age U15 [--match ID] [--json]` |
| Code | `backend/mt_tools/team_dossier.py` — pure fact helpers, plus `get_team_dossier(deps, team_id, age_group_id, *, for_match_id, viewer)` |

Give `age_group_id`, or `for_match_id` to take the age from that match. Neither
is 400.

## Conferences

One line per registration (`team_mappings` row) at the age group, kept separate:
`kind` is `league` (a Homegrown or Academy conference), `flex` or `pathway` (Pro
Player Pathway), from `qualification_rules.conference_kind`. A registration in
any other league is not a table the dossier can place a team in, and is skipped
(for the team's lines and for opponents).

- Position of N, W-D-L, GF/GA/GD come from `MatchDAO.get_standings` — the same
  table `/api/table` shows — never a re-tally of results.
- `ppg`, `gf_per_game`, `ga_per_game`, `clean_sheets` (from the team's own
  matches in that table).
- `strength_percentile` (0-100) is `team_strengths` from the Match of the Week
  scorer: points and goal difference per game, as a percentile inside that
  table, damped towards 50 under 3 games (`low_sample`).
- A registered team with no counted result there keeps its line with null
  position and stats and `no_results: true`. Absent is never 0.

`totals` counts the team's played League/Flex matches at the age (counts only:
a rate across two conferences would compare them). Null when there are none.

## Key wins

**League and Flex** wins at the age (never a Friendly, Tournament or Showcase:
SB-1887) over an opponent in the top third of its **own** table: position <=
ceil(N/3), N >= 3. `kind` is always `top_third`.

A pro academy is **not** a key win by itself (SB-1887): academies often field a
younger squad in Flex, so a scoreline against one overstates the win. It counts
when the academy is top third of its own table, like any opponent, and
`opponent_pro_academy` says so.

The opponent's table is, in order: the division the match counted in, if the
opponent is registered there; else its registration in the match's competition
(League or Flex); else its first registration, League before Pro Player Pathway
before Flex. Opponent tables are loaded lazily, cached, and capped at
`MAX_OPPONENT_TABLES` (10) distinct tables beyond the team's own;
`coverage.opponent_tables_skipped` counts the distinct tables not loaded. Sorted
strongest opponent first (its strength in its own table), then newest.

**Forfeits are never key wins.** They still count in records and form, where a
`FormEntry` carries `forfeit: true`.

## Form and streaks

The last 5 played League/Flex results at the age, newest first, with opponent
and score (the team's goals first). Friendlies and tournaments are not form. The
streak is `streak_text` from the Match of the Week scorer (3+ wins, unbeaten,
losses), over the whole season.

The API order stays newest first (MT AI facts read it that way), but every W/D/L
strip in the UI — the preview's scouting column included — renders oldest to
newest, latest on the right, matching the league table's Form column (SB-1869).
`frontend/src/utils/formStrip.js` holds the reversal and the strip's
`aria-label`.

## Playing up

With `for_match_id`, the match must be in the current season (else 400), and
the bracket age is the match's. A recorded side age (`home_age_group_id` /
`away_age_group_id`) is the team's age: younger than the bracket (by the number
in the name) is playing up; older is `playing_down`, and no playing-up claim is
made. Scraped tournament matches never record side ages, so a team with no
registration at the bracket age and **exactly one** registration at a lower age
is inferred to be playing up from it (`playing_up_inferred`). Two lower ages is
not guessed.

**Pro academies play their league a year up (SB-1900, SB-1901).** Pro
academies (`clubs.pro_academy`) do not play the U15 league: their U15-age side
plays League (Pro Player Pathway) and Flex at U16. Many also carry a U15
registration, but it holds only Flex games of their younger squad playing up.
So when the match records no side age, **every** pro academy in a U15 bracket
that is registered at U16 reads its U16 tables, whether it has a U15
registration (Minnesota, CF Montreal, RBNY, …) or not (New England Revolution).
The bracket → league age map is `PRO_ACADEMY_LEAGUE_AGE` (`{15: 16}`). At other
brackets, an academy with **no registration at the bracket** uses its nearest
registration *above* it. This is `league_age_up`, not `playing_down` — the squad
is not an older one, the league just sits a year up. The Scouting tab labels it
"Pro academy · league at U16"; the fact id is
`…:context:m<match>:league_age_up`. These checks run before the lower-age
inference (academies are also registered at U13/U14). A club that is not an
academy is unchanged, as is an academy with nothing registered above the bracket.

**Unless the older table is empty (SB-1924).** Not every academy runs that way:
Real Salt Lake's U15 side plays Homegrown Frontier, and its U16 Pathway table
has one postponed match. An academy moved up with **no counted League/Flex
result at the older age, and some at the bracket**, reads the bracket instead
(`keep_bracket_age`). With results at both ages the move up stands (the U15
results are the younger squad's Flex games); with none at either it stands too,
and the empty table shows `no_results`. Of the 25 academies in Fest U15
brackets on 2026-11-30, only RSL changed.

An `age_group_id` given with the match only picks the tables. It must agree with
a recorded side age (else 400); where nothing is recorded, playing up derived
from it is `playing_up_inferred`. The dossier describes the team at its season
age, which is where its tables are. `context` carries `match_id`,
`bracket_age_group`, `season_age_group`, `playing_up`, `playing_up_inferred`,
`playing_down`.

## Facts

Every line is a fact with a stable id the agent must cite:

- `t<team>:a<age>:<kind>:<division_id>:pos|rate|strength|clean_sheets|no_results`
- `t<team>:a<age>:win:<match_id>`
- `t<team>:a<age>:form:last<N>` and `t<team>:a<age>:form:streak`
- `t<team>:a<age>:context:m<match_id>:playing_up` (only when playing up)

Ids do not depend on `for_match_id`, so the same fact has the same id in a
preview and in a plain dossier. Fact text names at most one conference.

## Flags and coverage

Flags: `no_results`, `low_sample` (fewer than 3 League/Flex games),
`no_conference` (no registration at the age), `playing_up`,
`playing_up_inferred`, `playing_down`. `coverage` gives `results_counted`, `tables_loaded`,
`opponent_tables_skipped`, `source` (scraper / user / mixed) and a note that
conferences are never compared.

## Errors

A team with no results is **200** with nulls. An unknown team (or a test team,
for a real viewer), unknown age group, unknown match, a match from another
season, a match the team is not in, an age that contradicts the match's
recorded side age, or neither an age nor a match is 400 (`invalid_args`). A
failed read — the match lookup included (`get_match_by_id(raise_on_error=True)`)
— is 503 with a generic message.

## Matchup: both sides of one match (SB-1782)

Fest matches pair teams from different conferences, so a match preview's Common
Opponents and Head-to-Head tabs are mostly empty. The matchup puts the two
dossiers side by side for the preview's **Scouting** tab.

| Surface | Call |
|---|---|
| API | `GET /api/matches/{match_id}/matchup` — logged-in users only |
| mt-mcp | `get_matchup` (read tier) |
| Code | `backend/mt_tools/matchup.py` — `get_matchup(deps, match_id, *, viewer)` |
| UI | `MatchPreview.vue` Scouting tab → `match/ScoutingHeadToHead.vue` (rows) + `match/ScoutingDossierColumn.vue` per side (details) |

- **Sides.** `home` and `away` are each `{dossier, badges, badges_note}`, the
  dossier being `get_team_dossier(..., for_match_id=match_id)`, so it carries
  the side's season age and playing up. One side's dossier error is that side's
  `dossier.error`: it never fails the call or blanks the other side.
- **Badges.** The stat boards ([leaderboards.md](leaderboards.md)) of each
  top-level league the team is registered in at its **season age** (Flex counts
  as Homegrown; test leagues are skipped), read once per (league, age) for the
  call. A badge is a board where the team ranks at or above
  `min(10, ranked_count // 3)` — the top 10 and the top third, so never "8th of
  8" — with `of` the board's `ranked_count`. A 0 on a count board (points,
  goals for, unbeaten) is no badge. Wins over pro academies is never a badge
  (SB-1887, see Key wins); it stays on the stat boards. At most 3, best rank
  first. Fact id `t<team>:a<age>:board:<league_id>:<key>`. Text reads "2nd in U15
  Homegrown goals for per game, of 134 teams" (the board title keeps its case but
  the first letter). `badges_note` is the boards' coverage note — a stat board,
  not a ranking. The Scouting tab shows it only as a tooltip on a one-line
  caption: nobody reads a paragraph there (SB-1887). `badges` null means the boards could not be read; [] means the
  team is on none, or its league has no boards (the boards refused it as
  invalid arguments).
- **`shares_conference`** — whether the dossiers share a division id; null when
  either dossier failed. **`scouting_relevant`** — a tournament match, or two
  teams known not to share a conference — for the Match of the Day agent. The UI
  reads the matchup **only for a tournament match**, and then leads with
  Scouting and opens on it; a league match keeps the old tabs and makes no
  matchup call.
- **`match.stakes`** — null outside a tournament (or for an unknown round);
  `group` for `group_stage`; `none` for `showcase`, `consolation`,
  `third_place`, `placement_final`; `elimination` for every other knockout round.
- **`tournament_form`** (SB-1997) — on each side, for a tournament match: the
  team's record at **this** tournament, at the age it fields in this match,
  from its finished (completed, forfeit) matches played **before** this one —
  an earlier day, or earlier the same day when both kickoffs are known — so
  reopening an old match never counts what came after.
  `{tournament_id, mp, w, d, l, gf, ga, gd, pts, ppg, unbeaten, clean_sheets,
  last}`, `last` the results oldest first (`"W"`/`"D"`/`"L"`). **Null** when
  the team has no such match yet (unknown, never 0-0-0), for a match outside a
  tournament, and when the read failed. This is the one place the matchup
  counts tournament results: the dossier stays a season view. The motd-agent
  ranks Fest Match of the Day candidates on both sides' form (SB-1998).
- **`previous_meetings`** — played matches between the two teams at the
  match's age group, every season, newest first, this match's home team's goals
  first. Null when the read failed.

An unknown match, or one from another season, is 400; a failed match read is
503 with `Retry-After: 5` (SB-1999): it is transient, so a caller retries. The Scouting tab has its own loading, error and empty ("No results tracked
for either team this season") states, so a failed matchup never blanks Recent
Form, Common Opponents or Head-to-Head. A 5xx or network failure offers a retry;
a 4xx (a past-season match, say) drops the Scouting tab and the usual tab choice
applies. Each read carries a sequence number, so a late answer for a previous
match is dropped, and a new match clears the last one's preview and matchup.

**The tab reads as a tale of the tape (SB-1906), League and Flex alike
(SB-1914).** `ScoutingHeadToHead` puts both teams side by side — name, crest,
pro-academy tag — then two equal blocks: **League** (`leagueLine`: Homegrown,
Academy or Pro Player Pathway) and **Flex** (`flexLine`: the Flex conference the
team has played most in, the first listed on a tie). Flex is not secondary: a
Flex conference winner goes to MLS NEXT Cup. Each block names each team's table
and has one row each for position, W-D-L, goals for and goals against per game;
a block shows when at least one team has that table, the other reading "No Flex
table" and "—". Then the Last 5 strip (`ScoutingFormStrip`, oldest to newest).
Rows come from `utils/scoutingCompare.js` (`scoutingSections`, `compareRows`),
which marks the better side only when both have a value and they differ (more
goals for, fewer against), with bars scaled to the larger of the two; an absent
value is "—" and is never compared. A line under the rows says each team is
measured in its own conference. Below, `ScoutingDossierColumn` holds each
team's details: context labels, empty states, its other Flex conferences ("Also
in Flex"), key wins and stat-board badges; it renders nothing when a team has
none of those. A conference name drops a league suffix its label already says
(`conferenceName`: "Northeast", not "Northeast (Pro Player Pathway)").
