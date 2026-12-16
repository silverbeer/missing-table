# Standings

`GET /api/table` serves three different questions, and only one of them
produces a league table.

| `match_type` | Question | Is it a standing? |
|---|---|---|
| a competition name (`League`, `Flex`, `Tournament`, …) | how does this competition stand | **yes** |
| `qualifying` | what is this team's record across the competitions that qualify it for the cup | no — a record |
| `all` | what is this team's record across everything, friendlies included | no — rarely what anyone wants |

## How the Table is organised

The official MLS NEXT standings (mls-assist.theintelligenceplatform.com,
embedded on mlssoccer.com/mlsnext/standings) are organised

    Division (Homegrown, Academy) → tab (League, MLS NEXT Flex) → Conference

per age group, and MT's Table follows it (SB-1039): **Division** chips,
**Competition** chips, then a **Conference** dropdown that follows the
competition. Pro Player Pathway tables are conferences inside the League tab
there ("Northeast (Pro Player Pathway) Conference"), which is how MT already
held them; Flex groups are conferences too.

MT's tables are still `leagues` and `divisions`. What changed is two columns
on `leagues`:

| column | meaning | values |
|---|---|---|
| `parent_league_id` | this league is one of its parent's competitions, not a division of its own | Flex → Homegrown |
| `match_type_id` | the competition whose tables this league's conferences are | Homegrown, Academy → League; Flex → Flex |

Flex stays a league row because the scraper names it as a competition and
ingest resolves competition names to leagues (SB-852). Nothing in ingest
changes. Three readers use the columns:

- `/api/leagues/available` returns every league; the Table offers only those
  without a parent. A row without the column reads as top-level.
- `/api/match-types/available?league_id=` answers across the league and its
  children — Homegrown plays League and Flex; U13 Homegrown plays League
  alone, so no control shows. `in_division` counts matches filed to the
  league's own conferences, which is what identifies the competition it opens
  on (`league_family_divisions`).
- `/api/divisions/available?league_id=&match_type=` offers the conferences of
  whichever league in the family is that competition's
  (`league_for_competition`): Homegrown + Flex → the 13 Flex conferences;
  League, the combined view, or an unknown name → the league's own.

`LeagueTable.vue` runs the cascade in one place (`refresh`): competitions for
the division, conferences for the competition, then the table. A league asked
for by id that turns out to be a child (a team card pointing at Flex) resolves
to its parent with the child's competition queued (`selectLeague`). Two guards
keep the watched cascade honest: an identical table request already in flight
is not repeated, and only the newest request's answer is shown.

Not changed here, tracked separately: Flex conference rosters built from
registration rather than from where fixtures were filed (SB-1038). Ranking is
under "Ranked by points per match" below.

The Matches tab speaks the same language (SB-1040): its chips are
**Conference** chips, grouped by competition when more than one is present
(the League conferences, then the Flex conferences — Florida, Frontier,
Northwest and Southeast exist in both, and two chips both saying "Florida"
under one heading told nobody which was which); its All Matches sections are
HOMEGROWN DIVISION / ACADEMY DIVISION / OTHER, bucketed by the *top-level*
division so a Flex fixture files under Homegrown; and its combined match-type
chip is labelled "League + Flex" by the same `combinedLabel` the Table uses
(`frontend/src/utils/competitions.js`). Unlike the Table it keeps every match
type and its multi-select conference chips: a schedule that hides friendlies
is the surprise.

## Why `qualifying` is not just "League + Flex"

It is the union of every match type flagged `match_types.counts_for_qualification`
(SB-849). Nothing in the standings code, the Matches tab or the CLI names the
competitions, so a new qualifying competition is one `UPDATE` on one row and
every surface agrees. Three bugs in two days came from the opposite shape — a
rule spelled out separately in the frontend, the CLI and the ingest path, and
updated in one of them.

`mt team matches -c qualifying` and the Matches tab's Qualifying chip read the
same flag. If they ever disagree with the table, one of them stopped reading it.

## Why a combined view is not a standing

MLS NEXT Flex brackets cut across Homegrown divisions. 31 of 52 brackets still
mix regions after folding Pathway into its parent, and 580 Flex fixtures are
cross-region. So in a Northeast U15 qualifying table, a team's points include
matches against opponents **who are not in that table**.

That is a record of what a team has done, not a competition in which everyone
has played everyone. Per CLAUDE.md, *any cross-team statistic ships with its
coverage or it does not ship* — so the response carries one:

```json
{
  "standings": [ ... ],
  "coverage": {
    "match_type": "qualifying",
    "competitions": ["Flex", "League"],
    "matches_counted": 250,
    "fixtures": 1440,
    "counted_by_competition": {"Flex": 60, "League": 190},
    "matches_vs_outside_table": 31,
    "teams_outside_table": 12,
    "shootout_points": ["Flex"]
  }
}
```

`fixtures` is everything scheduled for the selection, played or not, so an
empty table can say "16 fixtures scheduled, none played yet" instead of
showing a bare header. `counted_by_competition` is how many *played* matches
each selected competition contributed, zero included — a combined view that
is silently all League because no Flex has been played yet looks like missing
data until the caption says "Flex 0 played" (SB-1043).

A client rendering `qualifying` or `all` with a non-zero
`matches_vs_outside_table` and no caption is presenting a record as a standing.
`competitions` is `null` for `all` — every competition, not a list.

## Points are a property of the competition

Not every competition scores a level match the same way, and the combined
views put two models in one table (SB-1027).

| competition | level after regulation | points |
|---|---|---|
| Homegrown League | it is a draw | 1 each |
| MLS NEXT Flex | penalty shootout | **winner 2, loser 1** |
| Tournament | penalty shootout | 1 each — the shootout is knockout progression, not points |
| Tournament with `tournaments.shootout_points` (MLS NEXT Fest) | penalty shootout | **winner 2, loser 1** (SB-2122) |

A regulation win is 3 everywhere. Sources: the 2026-27 Allstate Homegrown
Division Rules and Regulations (section k, Standings: Win 3 / Tie 1 / Loss 0)
for League, and the official 2026 MLS NEXT Flex group tables on mlssoccer.com
(the modular11 embed) for Flex — every group reconciles with its match list
only under the 3 / 2 / 1 model, e.g. U17 Group C: Orlando City 2W + 1 shootout
win = 8, NEFC 2W + 1 shootout loss = 7, and U17 Group H: LA Galaxy 0W 3T with
three shootout wins = 6. Production agrees on the League side: 216 level League
matches in 2025-26, none with a shootout recorded.

The rule lives on `match_types.shootout_points`, the same shape as
`counts_for_qualification`: one flag on one row, joined onto every match the
standings code reads. `calculate_standings` never looks at a competition's
name, and never infers the rule from a shootout being present — a Tournament
match records its shootout too. It reads the flag, and only then the
`home_penalty_score` / `away_penalty_score` columns.

**A tournament can carry the rule too (SB-2122).** Every MLS NEXT Fest match
is match type "Tournament", which the GA Cup shares, and only Fest settles a
level Showcase game on penalties for points. So `tournaments.shootout_points`
sits beside the match type's flag, joined as `tournament`, and
`awards_shootout_points` is true when either is. Fest 2026 (tournament 9) is
flagged by its migration; there is no admin control for it yet. A level Fest
match with no shootout recorded is a draw: the U17/U19 Showcase draws the
source reports without a shootout, and every Pro Player Pathway draw.
`coverage.shootout_points` names such a tournament rather than "Tournament",
which would claim the rule for every tournament.

Three consequences worth knowing:

- **A shootout is still a draw in W / D / L.** The official Flex table files
  it under T, and so does MT. The points column is where it shows, and the row
  carries `shootout_wins` and `shootout_losses` so 1W 2D = 7 is explicable.
  Shootout kicks are not goals; GF / GA are regulation only.
- **Absent is not a loss.** A Flex match level after regulation with no
  shootout recorded scores 1 each and charges nobody a shootout loss. Nobody
  measured who won; the table does not guess.
- **The combined `qualifying` view scores each match under its own rule** in
  a single pass — a League 1-1 at 1 each beside a Flex 1-1 (4-2) at 2 and 1.
  `coverage.shootout_points` lists which counted competitions score a
  shootout, and `LeagueTable.vue` captions the table with it whenever the list
  is non-empty. `mt competitions` shows the same flag.

## A shootout across MT

The same shootout is scored differently on different screens, on purpose. The
table follows the competition's rules for points. Everything that measures
strength treats the shootout as what it is on the pitch: a draw.

| Where | Flex | Fest (`shootout_points`) | Other tournaments (GA Cup, MLS NEXT Cup) | League |
|---|---|---|---|---|
| Standings, points | winner 2, loser 1 | winner 2, loser 1 | 1 each | no shootouts |
| Standings, W / D / L | D | D | D | — |
| GF / GA, goal difference | regulation only | regulation only | regulation only | — |
| Stat boards (`/api/leaderboards`) | draw, 1 point | draw | draw | — |
| Power Rating | draw, S = 0.5 | draw | draw (rated tournaments only) | — |
| Live scoring offers *Go to Pens* | yes | yes, every stage | knockout rounds only | no |
| Shown on a match | "1–1 (4–3 pens)" | same | same | — |

Docs per row: this page; [leaderboards.md](leaderboards.md#counted);
[power-rating.md](power-rating.md) and [power-rating-engine.md](power-rating-engine.md);
[LIVE_PENALTY_SHOOTOUT](../features/LIVE_PENALTY_SHOOTOUT.md).

**Why the rating does not reward a shootout win.** At Fest 2026 the higher-rated
team won 56 of 125 rated HG shootouts (45%), with a median rating gap of about
70 points: a coin flip. Crediting it would move points between conferences on
a coin flip, in exactly the cross-conference matches that put conferences on
one scale. Revisit only if a later season shows the stronger side winning
clearly more than half (around 60% over 200+ shootouts).

**Which Fest stages go to penalties** (checked against the source feed, SB-2146):

| Age | Stage | Level after regulation |
|---|---|---|
| U15, U16 | Group play, GA Cup Qualifier | penalties (HG and AD) |
| U17, U19 | Showcase Group Play | **stands as a draw**: 0 of 134 had a shootout in 2026 |
| all | Pro Player Pathway | stands as a draw |
| all | Knockouts (AD Cup, GA Cup) | penalties |

So a U17 or U19 HG Fest draw with no penalty score is complete, not missing
data. The feed writes `0`/`0` for "no shootout"; the scraper reads that as
absent. A handful of level knockout rows carry no shootout in the feed itself
(8 in 2026, none a rated HG match at U17/U19); MT shows them as draws.

`tournaments.shootout_points` is per tournament, not per stage, so live
scoring offers *Go to Pens* at a U17/U19 Showcase draw too. The scorer picks
*End as a draw* there; the flag does not know the stage's rules.

## Ranked by points per match (SB-1623, SB-1028)

MLS NEXT ranks a table by **points per match**, not total points. Teams play
different numbers of games, more so once Flex fixtures sit beside League ones,
so a total rewards the busier team. The U15 New England Flex table on
mlssoccer.com shows it: IFA 9 from 4 (2.25) sits above NEFC 11 from 5 (2.20).

Order, from the 2026-27 Allstate Homegrown Division Rules and Regulations,
XIII.k-l ([PDF](https://images.mlssoccer.com/image/upload/v1783990779/assets/MLS_NEXT_HD_Rules_and_Regulations_2026-27_Final_Web_Version_hwmkha.pdf);
the Academy Division rules read the same):

1. Points per match.
2. Head-to-head, **only for a tie of exactly two clubs**. In a tie of three or
   more it is skipped and never comes back.
3. Wins per match. Regulation wins only: a Flex shootout win is a draw.
4. Goal difference per match.
5. Goals for per match.
6. Away goal difference per match, then away goals for per match.
7. Home goal difference per match, then home goals for per match.
8. Fewest disciplinary points, then a coin toss. MT records neither, so a tie
   that survives step 7 falls back to team name, which keeps the order stable.

`rank_table` in `backend/dao/standings.py` does this. Ranking compares exact
fractions; the rows carry `points_per_match`, `gd_per_match`, `gf_per_match`
and `ga_per_match` rounded to 2 decimals for display, and `null` for a team
that has not played (a missing rate is not a rate of zero). Head-to-head
points are scored the same way as the table, so a Flex shootout between the
two counts 2 and 1.

The same order applies to every table MT builds: League, Flex and the combined
views. Every client numbers rows by array order and none re-sorts, so the
order, `position_change`, MOTW's positions and mt-mcp's `position` all follow
from this one function.

## What "in this division" means

**A match belongs to the division its own `division_id` names.** One rule, used
everywhere.

That was not always so, and the old rule was wrong twice (SB-835). It asked
whether *both teams* carried the division as their `teams.division_id`:

- **Flex tables were always empty.** A Flex bracket's participants are Homegrown
  teams, every one of them carrying a Homegrown `division_id`. The teams test
  kept 0 of 68 Flex matches, so picking Flex in the league table produced a
  blank screen in production.
- **A team row holds one division for every age group.** A club playing U14 in
  New England and U15 in Northeast has a single `teams.division_id`. That
  dropped 88 New England U14 League matches from the 2025-2026 table. It is
  also a *current* value applied to *historical* matches, so a team changing
  division silently rewrites old seasons.

Fixing it moved 2025-2026 League from 1177 counted matches to 1265, and left
2026-2027 Northeast League at 190 — unchanged, because there every match's
teams were already recorded under the division they played in.

## Guests: in the fixtures, not in the table

Pro Academy teams can play a Flex conference's fixtures without being members of
it (SB-1598). The official U15 New England Flex table has no CF Montreal row, but
every other team's line includes its match against them. So a guest loses its
row and its opponents keep the result.

`division_guests` holds one row per team, division, age group and season. It is
the only lever that does this:

- `team_mappings` does not decide who gets a row, and ingest writes it (SB-852).
- Deleting or re-filing the matches takes the opponents' results with them.

Set it with `mt team guest add "CF Montreal" -a U15 -d "New England" -r "why"`.
`--league` defaults to Flex because division names repeat across leagues: "New
England" is also an Academy conference. A guest still appears on schedules and
in every other table it plays in.

## How the combined table is built

The obvious implementation still does not work: a team's Flex matches carry the
**Flex bracket's** `division_id`, so filtering a Homegrown table by division
drops them. That applies one layer down too — the database query filters on
`division_id`, so a combined view must not pass one, or it discards exactly the
matches it is combining.

So:

1. Fetch the season + age group **without** a division filter.
2. Keep the selected competitions (`filter_by_match_types`).
3. Keep completed matches.
4. **The table is the division's teams** — those appearing in matches filed to
   division X (`teams_in_division`). In practice, its League matches.
5. **The matches counted are those teams' matches in any selected competition**
   (`filter_matches_involving`), including ones where the opponent is outside.
6. Standings are calculated with `only_team_ids` set to that roster, so an
   outside opponent's result counts for the team in the table and does not earn
   the outsider a row of its own.

A single competition skips all of this: the division filter runs in the query
as before, and `matches_vs_outside_table` is 0 by construction.

## Which competitions exist here

```
GET /api/match-types/available?season_id=&age_group_id=&division_id=
```

```json
[
  {"id": 1, "name": "League", "counts_for_qualification": true, "has_standings": true, "display_order": 1, "matches": 190, "played": 42, "in_division": 190},
  {"id": 5, "name": "Flex",   "counts_for_qualification": true, "has_standings": true, "display_order": 2, "matches": 68,  "played": 6,  "in_division": 0}
]
```

U13 and U14 play no Flex; U13/U14/U15 have no Pro Player Pathway divisions. A
client must ask rather than hardcode age-group ids, which rot the first time
MLS Next moves the boundary — and a competition tab that always yields an empty
table is the loading skeleton CLAUDE.md warns about.

Two things to note:

- With `division_id`, the answer is scoped to that division's **teams**, not to
  matches carrying its `division_id`. A Homegrown team's Flex matches sit under
  a Flex bracket id, and they are precisely what a Flex tab would show.
- `matches` and `played` are both returned because *"no results yet"* and
  *"not played here"* are different answers, and only one of them means the tab
  should be hidden.
- `in_division` counts how many of those matches actually carry this
  `division_id`, which identifies the division's **own** competition — League
  for Northeast, Flex for Turnpike. That is what a standings screen should open
  on, and reading it here is what keeps a league-name → competition map out of
  the frontend.

## Which leagues are worth offering

```
GET /api/leagues/available?season_id=
```

A league is offered when it is **active**, or when the selected season actually
has matches in it. Both halves are load-bearing (SB-851):

- **Presence alone empties a filter before a season starts.** Only U15 is
  loaded for 2026-2027, so presence would drop Academy — and with it three
  legitimate IFA teams — from a club's team picker.
- **`is_active` alone hides real history.** Kick Futsal is inactive and its 24
  matches are all 2025-2026; hiding it outright makes that season unreachable
  through the filter.

So `is_active` is the pre-season safety net, and presence is what re-admits a
dormant league to the seasons it actually played. Each row carries
`matches_this_season`.

Two implementation notes worth keeping:

- **Never key this on `teams.league_id`.** Flex has *zero* teams by that column
  — its participants are Homegrown teams — so any rule using it hides the
  newest competition in the product. Matches resolve to a league through
  `divisions`.
- `get_leagues_present` returns a **list** of `{league_id, matches}`, not a map
  keyed by league id. It is cached, JSON has no integer keys, and a
  `dict[int, int]` comes back from Redis with string keys — every lookup would
  then miss and every league would read as zero matches.

Both `LeagueTable.vue` (the League row) and `MatchesView.vue` (the My Club team
picker) read this list; the picker hides a team whose league is not offered.
A team whose division cannot be identified is kept — missing metadata is not
evidence that a team is defunct, and hiding a real team is the worse error.

The list comes back in `leagues.display_order` — Homegrown, Flex, Academy,
then anything unordered by name (SB-1035). Same shape as
`match_types.display_order`: the order is one column on one row, and no
frontend carries a list of league names to sort by.

## Which divisions are worth offering

```
GET /api/divisions/available?league_id=&season_id=&age_group_id=
```

```json
[
  {"id": 1, "name": "Northeast", "league_id": 1, "matches": 190, "played": 42}
]
```

The league's divisions that have fixtures for that season and age group,
with their counts. `/api/divisions?league_id=` lists every division a league
has ever had, and at U15 / Homegrown / 2026-2027 that offered twelve of which
one has a fixture: Pathway does not exist at U15, and Florida U15-U19 has
sent nothing (SB-1021). Eleven entries that each yield a blank table is a
control promising data that is not coming (SB-1035).

There is no `is_active` safety net here, unlike leagues. A division's whole
reason to be in a filter is the table behind it, so presence is the rule.
`matches` and `played` are both returned for the same reason as above — a
scheduled-but-unplayed division is offered, its table is just empty for now.

`LeagueTable.vue` re-reads this whenever the league, season or age group
changes and reconciles the selection: keep the current division if it is still
offered, else Northeast, else the first. A division requested explicitly — a
team card, a viewer's own team — that has no fixtures at this age group falls
through the same way; there is nothing to show there.

## The league table's competition control

`LeagueTable.vue` builds its Competition row from this endpoint. It offers
only the competitions flagged `match_types.has_standings` (League and Flex;
SB-1037) — Tournament and Friendly are played here too and the Matches tab
shows them, but a *table* of them is not a standing, and tournaments have
their own group tables and brackets under the Tournaments tab. It opens on the
competition with `in_division > 0`, offers a combined chip only when more than
one qualifying competition is present (with one it would restate the chip
beside it), and hides the control entirely when there is only one.

The combined chip is labelled with what it combines — **League + Flex** — read
from the flagged competitions the API returned, never from a name list in the
frontend. It used to say "Qualifying", which read as a round. Its `match_type`
value is still `qualifying`; only the label changed. Its title says what it
is: a combined record across the competitions that qualify for MLS NEXT Cup,
not a standing.

`has_standings` is hidden only when the API says `false`. An API that predates
the column sends `null`, and hiding every competition on that would be the
worse failure.

Changing division re-reads the endpoint and reconciles the selection: a
division that does not play the current competition falls back to its own,
rather than leaving the filter pointed at something with no matches. That is
the shape of the bug this replaced — `/api/table` was called with no
`match_type` at all, so it defaulted to League, and a Flex bracket has none.

Whenever `coverage.matches_vs_outside_table` is non-zero the table renders a
caption saying so. A combined view without one is a record presented as a
standing.

## Caching

`get_standings` is cached under `matches:standings:{season}:{age_group}:{division}:{match_type}:{include_test}`
and `get_competitions_present` under `matches:competitions:…`. Both fall under
`mt:dao:matches:*`, which every match write already invalidates, so no new
invalidation is needed.

`include_test` is part of the key on purpose: a test match must not move a real
team's points, so the two audiences never share a computed table (SB-591).

By default a failed computation returns an empty table — and `dao_cache` stores
that like any other result. `raise_on_error=True` re-raises instead, so nothing is
cached; MT AI's `get_standings` tool passes it so "could not read" is never
answered as "no matches played" (SB-1496, [mt2/ai.md](mt2/ai.md#standings-sb-1496)).
It cannot see past an empty table already cached by a default caller.

## What MT is supposed to be tracking

Everything above answers *what is here*. `get_competitions_present`,
`get_leagues_present` and `/api/match-types/available` are all derived from
fixtures that arrived, which makes them structurally incapable of reporting a
conference that arrived nothing — absence produces no row to count.

That blind spot cost a season. On 2026-09-06 MT held fixtures for 13 of 13 Flex
conferences and 4 of 4 Pro Player Pathway divisions, and **8 of the 48
Homegrown League brackets** the competition actually runs. Six conferences and
four Homegrown Florida age groups had sent nothing at all, and no view in the
product could say so.

`division_age_groups` is the other half: one row per (conference, age group,
season) the league is expected to run, seeded from the published competition
structure rather than inferred from what MT holds. `competition_coverage()`
FULL OUTER JOINs it against arriving fixtures, and `CoverageDAO` labels each
bracket:

| status | meaning |
|---|---|
| `covered` | expected, and fixtures arrived |
| `empty` | expected, and nothing arrived — the finding |
| `unexpected` | fixtures for a bracket nobody declared, in a league that *has* expectations — the feed changed shape |
| `undeclared` | fixtures in a league with no expectations on file at all |

The last two are kept apart deliberately. MT holds real Academy Division
fixtures and no statement of what that division runs, so calling them
`unexpected` would raise an alarm about correct data. A league reports
`declared: false` rather than being counted as fully covered — that distinction
is the report refusing to lie by omission.

The unit is a **bracket**, not a conference. Homegrown Florida has fixtures at
U13/U14 and none at U15-U19; counting by conference would call it covered and
hide four missing brackets.

Read it with `mt coverage`, or `GET /api/admin/coverage`.

Note the word "coverage" now means two different things, and they do not
overlap: the `coverage` block on `/api/table` is about *one table* mixing
matches against teams outside it, while this is about *whole competitions*
sending nothing.

## Team click and browser Back (SB-2154, SB-2172)

Clicking a team in the Table (or in the Rating tab) opens that team's fixtures
on the Fixtures tab: `App.vue` (`handleNavigateToTeam`) pushes
`/fixtures?team=…&club=…&age=…&season=…&type=…`. Team, club, age group,
season and, from the Table, the competition on screen (SB-2187): League + Flex
opens as `type=qualifying`, one competition as its match-type id. Fixtures shows
All when the team has no chip for it, so nothing hides behind an unlit filter
(SB-849). The Table's conference never carries; it would hide fixtures (SB-1116).

| Step | What happens |
|------|---------|
| Team clicked | `router.push('/fixtures?team=…')`; the router saves the scroll position |
| Back | The Table's own address (`/?age=…&league=…`, written as its filters changed) comes back, and `scrollBehavior` restores the position once the page is tall enough (up to 2 s) |
| Forward | Back to the team's fixtures |

The filters' address format: [filter-memory-format.md](filter-memory-format.md#on-the-web-the-address-comes-first-sb-2172).
