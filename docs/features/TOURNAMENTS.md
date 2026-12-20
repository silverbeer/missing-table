# Tournaments Tab

**Status:** day-by-day + conference filter + card redesign (SB-1865, SB-1753), companion refactor shipped (SB-886), stale-status fix (SB-889), modal fix (SB-890), preview fixes (SB-892), season index + URL per tournament (SB-1767) | **Follow-ons:** weather (SB-887), tournament-level IG share (SB-888)

The Tournaments tab is a **companion**, not a schedule dump. It answers "what is
happening with my team this weekend" before it answers "what is in this
tournament".

Entry point: `TournamentMatchCenter.vue`, which owns the season index, the
filters and the three view modes (List / Bracket / Standings). How the matches
are fetched — and whether the tournament is too big to fetch at once — lives in
`composables/useTournamentMatches.js` (see [Large tournaments](#large-tournaments)).

## Components

| Component | Job |
|-----------|-----|
| `TournamentMatchCenter.vue` | Fetches seasons + tournaments, index vs detail, the URL, filters and view mode |
| `TournamentIndex.vue` | The season index: one card per tournament (SB-1767) |
| `utils/tournamentRoute.js` | Pure: reads and builds `/tournaments` and `/tournaments/<id>` |
| `composables/useTournamentMatches.js` | Fetches a tournament's matches; the scale switch, server-side filters and paging |
| `TournamentFilters.vue` | Age Group, Group, Stage and Conference controls of a large tournament, in that order; a bottom sheet on phones (SB-1865, SB-1870, SB-1880) |
| `TournamentDayStrip.vue` | The day strip of a large tournament: one chip per day, prev / next (SB-1865) |
| `TournamentLeagueToggle.vue` | All · Homegrown · Academy segmented control, always in the sticky bar (SB-1870) |
| `TournamentTeamSearch.vue` | "Find a club or team" combobox over `/teams`; full-screen on phones (SB-1870) |
| `TournamentLargeBracket.vue` | The Bracket view of a large tournament: lists `/brackets`, loads one bracket's matches, opens the viewer's team's bracket and tints its path (SB-1986) |
| `utils/tournamentBrackets.js` | Pure: which age and bracket a large tournament's Bracket view opens on |
| `TournamentConferenceStandings.vue` | The Conferences view of a large tournament: conference vs conference over `/conference-standings`, Homegrown · Academy · Pro Player Pathway (SB-1971) |
| `utils/conferenceStandings.js` | Pure: league options, PPP name shortening, the coverage sentence |
| `utils/tournamentDays.js` | Pure: default day, the view query, league / stage group narrowing, venue time zone, time slots |
| `TournamentHeroCard.vue` | Status ribbon, identity, "your next match", quick stats |
| `TournamentMatchRow.vue` | One match card — every list row on the page: crests, names, per-team score, status pill, pitch (`location`, when the feed sent one) |
| `ui/TournamentChip.vue` | Age / round / group chips |
| `ui/MatchStatusLabel.vue` | Scheduled / Live / Final / Cancelled |
| `TournamentBracket.vue` | Knockout bracket view |
| `TournamentStandings.vue` | Group-stage table view |
| `utils/tournamentStatus.js` | Pure date/status logic — all of it unit-tested |
| `utils/tournamentStages.js` | Showcase / placement finals / consolation sections and their titles |

`TournamentMatchRow` exists because the row template used to be **three
byte-identical copies** inside `TournamentMatchCenter` (group stage, knockout,
untagged), so every fix had to be written three times. If you are adding
something to a row, add it there once.

## Season index

The tab opens on an index of the selected season's active tournaments
(`TournamentIndex.vue`, SB-1767): one card each, in `compareByStatus` order,
with the logo, name, date range, location, a status chip and the match count.
The season selector stays above it, and an empty season keeps the existing
"No tournaments this season" state.

- **Status** comes from `tournamentStatus(t, [], now)` — the list rows carry no
  matches, so it is the dates alone, as for a paged tournament. `live` shows as
  **Happening today** (the hero card's words for a date-only live state),
  `soon` and `upcoming` as **Upcoming**, `completed` as **Completed**; no dates,
  no chip. The chip is words as well as colour.
- **Live cards stand out**: a red ring and a red dot. The dot is static on
  purpose — a pulse would claim a match in progress, and on a rest day of a
  tournament the dates say "live" when nothing is being played.
- **Long names wrap** (`break-words`) instead of overflowing the card.
- **No logo** is a neutral placeholder the size of a logo, so the names line up.
- **No count** — `match_count: null` — shows no number at all (see
  [Absent is not zero](#absent-is-not-zero)).
- Each card is a real `<button>` with a visible focus ring; cards stack on a
  phone and sit two across from `sm` up.

A card opens the tournament. Inside it, **"← All tournaments"** goes back to
the index, and when the season has more than one tournament the old chip row
remains as a compact, horizontally scrolling switcher. Going back clears the
selection and the Match of the Day picks and returns the view to List. Nothing
inside a tournament changed: small and large (paged) modes, the Match of the
Day banner and bracket follows work as before.

**A season with exactly one tournament opens it directly** — an index of one
card is a click for nothing. The URL is *replaced*, not pushed, so back does not
land on an index that would only reopen it. "All tournaments" still shows the
one card, and it is not reopened until the season changes or the tab is
entered again.

## URLs

The router (SB-2168) owns `/tournaments/:id?`; TournamentMatchCenter reads
`:id` (SB-2174) and `utils/tournamentRoute.js` (`tournamentPath`) builds the
links. Every route in the app: [navigation.md](../03-architecture/navigation.md).

| Path | Opens |
|------|-------|
| `/tournaments` | the Tournaments tab, on the season index |
| `/tournaments/<id>` | that tournament, from any season |
| `/tournaments/<not-a-number>` | the index |
| `/tournaments/<id>?day=&age=&conf=&group=` | that tournament on that day, age group, conference and group (large tournaments, SB-1865) |
| `…&league=homegrown\|academy&stage=<key>` | narrowed to one league and / or one stage (SB-1870) |
| `…&group=<group>&gstage=<stage key>` | a group that is an option of several stages, as that stage's option (SB-1875) |
| `/tournaments/<id>?age=&team=<id>` | one team's whole schedule, every day, at that age (SB-1870) |
| `…&view=bracket\|standings\|conferences` | that view instead of List (SB-2170); one the tournament does not offer opens List |

**The view is in the query** for a large tournament (`readTournamentQuery` /
`tournamentQueryString` in `utils/tournamentDays.js`). The view it actually
opened on is written back with `router.replace` — a link to a day or
conference the tournament does not have falls back quietly and the URL says
so. Each change of day, age group, conference, group or view mode is a
`router.push`, so back / forward step through them; a route change on the same
tournament puts that view back without reloading the tournament. A small
tournament's path carries only `?view=` (when not List).

**The last view is remembered (SB-1905).** A visitor who changes the age
group, league, conference, stage, group or team has that view saved in filter
memory (view `tournament`, see
[filter-memory-format.md](../03-architecture/filter-memory-format.md)): this
browser's copy and, signed in, the account's, exactly like Table and Matches.
Opening `/tournaments/<id>` with **no view in the query** restores it when it
was saved on the same tournament; it goes through `load` like a link, so
anything the tournament no longer offers falls back. A link that names a view
always wins, and only a visitor's own change is saved — opening a tournament
never overwrites what was picked on another. **The day is not remembered**: a
return visit opens on today (or the first day), not the day last looked at.
Saving a default age group in Profile clears it, as it does Table and Matches.

Each tournament's URL is shareable and survives a hard reload — production
nginx (`try_files … /index.html`), the service worker's navigation route and
Vite's dev server all serve `index.html` for it.

**Who does what (SB-2170).** The router decides the tab: `/tournaments…` is
the Tournaments tab. `TournamentMatchCenter` decides index vs detail and the
view, and writes them through the router, one navigation at a time (a router
navigation started while another is pending cancels it). It follows every
route change inside the tab that it did not make itself — Back / Forward, or a
link to another tournament or day — and ignores its own.

| Action | History |
|--------|---------|
| Tab entered from the tab bar | the router's `push('/tournaments')` |
| Card or switcher chip | `router.push('/tournaments/<id>')` |
| "All tournaments" after a card | `router.back()` |
| "All tournaments" after a direct link | `router.push('/tournaments')` |
| One-tournament season | `router.replace('/tournaments/<id>')` |
| Season changed | `router.replace('/tournaments')`, then that season's index |
| List / Bracket / Tables / Conferences | `router.push('…&view=<mode>')` |
| Leaving the tab | nothing: the next tab has its own address |

**Late answers do nothing.** A list or lookup that resolves after the visitor
has moved on is dropped: after the tab unmounts (another tab, sign-out, an
expired session) nothing writes the address bar or sends another request; and
every navigation — card, switcher, "All tournaments", back / forward, season
change — bumps a sequence number that each continuation re-checks after its
`await`, so pressing back during a link lookup cannot reopen the tournament
under an index URL.

**An id from a link is opened from its list row**, never from the detail
endpoint: the row's `match_count` is what chooses small or large mode. An id
that is not in the current season's list is looked up in the unfiltered
`GET /api/tournaments`; if found, the season switches to it. Unknown, inactive
or test-hidden ids all show the index with the same neutral notice — "That
tournament isn't available." — and the URL becomes `/tournaments`. The notice
never says which of those it was.

**Invite-only.** Missing Table shows no club or team details to anyone signed
out. A signed-out visitor at `/tournaments/<id>` gets the normal logged-out
landing with the login prompt open, and nothing else: the Tournaments
component is not mounted and no `/api/tournaments*` request is made. The path
is left in the address bar and kept in `sessionStorage['mt_return_path']`, so:

- signing in with a password opens the tab on that tournament;
- signing in with Google — which returns to `/auth/callback` — restores the
  path instead of landing on Profile. The stored value is used only if it is a
  page of the app (a same-site path the router knows), and is cleared after use.

This is the app-wide sign-in check (SB-2169), not a tournaments special case:
every page but the Table (`/`) needs a login and behaves the same way. See
`frontend/src/router/returnPath.js`.

**No title, no preview.** Nothing sets `document.title` or any meta / Open
Graph tag from tournament or team data: the title stays "Missing Table" and a
shared link previews as Missing Table, never as the tournament.

## Tournament status

`tournamentStatus(tournament, matches, now)` returns `{ state, label,
countdownTo }`, computed — never stored.

| State | When | Label examples |
|-------|------|----------------|
| `upcoming` | more than 7 days out | "In 3 weeks", "In 9 days" |
| `soon` | within 7 days | "Starts in 4 days", "Starts tomorrow", "Starts today" |
| `live` | today inside the date range, **or** any match `in_progress` | "Live now", "Happening today" |
| `completed` | past `end_date` | "Completed" |

Two rules worth knowing:

- **A match in progress beats the calendar.** A fixture running past midnight,
  or a stale `end_date`, still reads as live.
- **No dates means no ribbon.** `tournamentStatus` returns `null` rather than
  defaulting to `upcoming` — unknown is not a state, and it renders as absent.

`countdownTo` is deliberately `null` beyond 7 days. A ticking clock on something
three weeks away is decoration, not information.

`compareByStatus` sorts the season index and the switcher chips: live → soon → upcoming →
completed. Within a state, **anything still ahead sorts soonest-first and
anything finished sorts most-recent-first** — the tournament someone wants to
revisit is the one that just ended.

## Announcements

An admin can give a tournament up to five announcements — "Every MLS NEXT Fest
match scored live", "New: Conferences view…" — in the Announcements list of
the admin tournament form (SB-1797, SB-1973). Each page load shows **one** of
them, picked at random; it stays put for the visit.

- **Storage.** `tournaments.announcement`, nullable `TEXT`: one message per
  line, at most 5 lines, each at most 160 characters (CHECK
  `tournaments_announcement_check`, migrations
  `20261127120000_add_tournament_announcement.sql` and
  `20261203120000_tournament_announcement_lines.sql`). `NULL` means none. A
  single line is still valid. It is in `TOURNAMENT_SELECT`
  (`tournament_dao.py`), so `GET /api/tournaments`, `GET /api/tournaments/{id}`
  and `GET /api/admin/tournaments` all return it.
- **Writing it.** `POST` / `PUT /api/admin/tournaments[/{id}]` accept
  `announcement`; more than 5 non-blank lines, or any line over 160
  characters, is 422 (`dao/tournament_announcement.py`). Lines are trimmed and
  blank ones dropped. On `PUT`, omitting the field (or `null`) leaves it
  unchanged and an empty or whitespace-only string clears it to `NULL`. The
  admin form edits a list — one input per line, Add (up to 5) and Remove — and
  always sends the field, joined by newlines, so removing every line clears it.
- **Which line.** `announcementText` (`useTournamentAnnouncements.js`) picks
  with one random draw per page load shared by every announcement on the page.
- **Where it shows.** A one-line accent callout on the tournament's card in the
  season index (`tournament-card-announcement`), and a strip directly under
  the hero card's status ribbon (`tournament-announcement`). The strip is its
  own element, so it still shows when the ribbon is hidden for want of dates.
  Both wrap on a phone. No announcement renders no element — never placeholder
  text.
- **The tab dot.** `useTournamentAnnouncements` fetches `GET /api/tournaments`
  once per app load (signed in only — the tabs do not exist otherwise) and puts
  an accent dot on the Tournaments tab while any active tournament carries an
  announcement this browser has not seen. Opening the tab marks every current
  announcement seen in localStorage (`mt_seen_announcements`, a list of
  `<tournament_id>:<hash of text>`, the hash over every line, not just the
  one shown), so editing any line shows the dot again. A failed fetch shows no dot.

## Absent is not zero

This page is where the CLAUDE.md rule bit hardest, so it is worth restating.

The tournament match card (`TournamentMatchRow`, SB-1865) applies the same
guard itself: a per-team score shows only under a scored status, and an
unplayed fixture reads `vs` to screen readers, never `0 – 0`. The matches list
still uses `ScorePill`.

`ScorePill` renders `vs` unless there is a real result. It takes an optional
`status` prop, and with it a score only renders when `match_status` is one of
`completed`, `in_progress`, `forfeit` **and** both scores are non-null.

The `status` prop exists because of a production incident: `matches.home_score`
and `away_score` carried `DEFAULT 0` in prod (the tracked baseline had no
default, so **local never reproduced it**). Any insert that omitted a score
stored a nil-nil draw, and the Tournaments tab announced `0 – 0` on fixtures
kicking off the next morning. 46 rows across 5 tournaments and the league were
affected.

Migration `20260828000000_match_scores_no_zero_default.sql` drops the defaults
and nulls the placeholder rows. The backfill is scoped to `scheduled`, `tbd` and
`cancelled` — **`completed` is excluded because prod holds 42 genuine 0-0
draws**, and a broader predicate would erase them.

A live match at 0-0 is a real scoreline. That is why `in_progress` is in the
scorable set.

**A match count that could not be loaded is `null`, not `0`** (SB-1767).
`_attach_match_counts` in `tournament_dao.py` used to write `0` when a count
query failed or returned no count, so a tournament with hundreds of matches
could read "0 matches". It now writes `None`; a real empty tournament is still
`0`. Every consumer renders absent as absent: the index card shows no number,
the admin panel shows "— matches", and `isLargeTournament(null)` is false, so an
uncounted tournament opens in small mode (one detail call) rather than paged.

## A past match that never got a result

`Scheduled` is a claim about the future, so it is false on a fixture that
kicked off in June. `isMissingResult(match, now)` catches that case — status
`scheduled` or `tbd`, with a match date strictly before today — and the status
column reads **`Not reported`** instead.

The wording is deliberate. It states only that no score reached us. It does
**not** claim the match was unplayed (there is no evidence of that), and it does
**not** promise a result is coming (the oldest of these dates from December
2024). `cancelled` never flips: that is a real, known outcome.

**The boundary is the calendar day, not kickoff time.** A match that started two
hours ago and has not been updated is normal mid-tournament; flipping it during
the day would be wrong and would flicker while someone is live-scoring.

The tone stays the same muted grey as `Scheduled`, in italic. For most of the
archive this is an expected state, not a fault — painting 81 rows amber would
read as an outage.

At the time of writing prod holds 81 such matches: 45 league (oldest
2024-12-30) and 36 tournament, of which 29 are the 2026 National Academy
Championships. **This makes the gap legible; it does not fill it.** Those
matches are still absent from games-played and standings, since only
`live` / `completed` / `forfeit` count towards season stats.

### On the day itself (SB-1958)

Within the match day, a `scheduled` / `tbd` match is labelled from its kickoff
time and score by `unresolvedPhase(match, now)`. The stored status stays the
scraper's, so the raw `TBD` is never shown.

| When | Label |
|---|---|
| A score is posted (both sides), whatever the status | **Final** |
| Before kickoff, or no kickoff time | **Scheduled** (the match list shows the kickoff time instead) |
| From kickoff to 2 h after, no score | **In Progress** (amber) |
| More than 2 h after kickoff, still that day, no score | **Awaiting score** (muted) |
| The day has passed | **Not reported** (above) |

`MatchStatusLabel` takes `kickoff`, `homeScore` and `awayScore`, and re-reads
the time once a minute (`useMinuteClock`), so an open page moves from In
Progress to Awaiting score on its own. Matches being live-scored keep their
pulsing **Live**.

## Highlighting the viewer's club

`isMyMatch(match, { clubId, teamId })` drives the amber left rail on a row, the
bolder team name, the "Your next match" strip and the "Your matches" stat tile.

Club is checked first — a parent follows a club across age groups — with
`team_id` as the fallback for profiles that only carry that. **Signed out, both
are null and every highlight silently switches off.** There is no signed-out
branch to maintain; the feature just doesn't render.

The "Your matches" tile is omitted entirely when the viewer has no club in this
tournament, rather than rendering "0 Your matches" — that would be a claim about
a club that isn't here.

## Day grouping

Matches group into day bands inside each section, with a relative label (Today /
Tomorrow / Yesterday) beside the date rather than instead of it — a parent still
wants the date they can put in a calendar.

`groupMatchesByDay` preserves the order it is handed, so day order and
within-day order both come from the caller's sort (`byKickoffAsc`). Undated
matches collect under a `null` key so they still render instead of vanishing.

Kickoff time is the row's anchor, in `tabular-nums`, because it is what someone
at a tournament actually scans for. A match with no `scheduled_kickoff` shows
`—`, never a guessed midnight.

## Round keys

A match's `tournament_round` is one of a fixed set of keys, validated in
`backend/dao/tournament_dao.py` (`VALID_ROUNDS`) and mirrored in
`backend/mt_cli.py` and the `load-tournament-matches` skill. Labels live in
`utils/tournamentRounds.js`, which also exports the round sets every component
shares — do not redeclare them in a component.

| Set | Rounds | Used for |
|-----|--------|----------|
| `KNOCKOUT_ROUNDS` / `KNOCKOUT_ROUND_ORDER` | `round_of_32`, `round_of_16`, `quarterfinal`, `semifinal`, `third_place`, `final` | The Knockout section of the list, and its order |
| `BRACKET_ROUNDS` / `BRACKET_ROUND_ORDER` | the knockout rounds without `third_place` | Whether the Bracket view is offered, and its columns |
| `SHOOTOUT_ROUNDS` | the knockout rounds plus `consolation`, `placement_final` | Whether the inline score editor offers shootout inputs |

MLS NEXT Fest added three keys (SB-1752):

| Key | Short / long label | Knockout | Bracket | Shootout |
|-----|--------------------|----------|---------|----------|
| `showcase` | Showcase / Showcase | no | no | no |
| `consolation` | Consolation / Consolation | no | no | yes |
| `placement_final` | Placement / Placement Final | no | no | yes |
| `crossover` | Crossover / Crossover | no | no | no |

`crossover` (SB-1879) is the U15 GA Cup Qualifier's bracketless games between groups, filed with the group "GA Cup Qualifier", so they are a Crossover section of the GA Cup Qualifier stage, ordered right after its group stage.

None of the three is a knockout or bracket round. A tournament whose only
"finals" are `placement_final` therefore does **not** switch on the Bracket
view — there is no elimination tree to draw.

Each of the three renders as **its own section** of the list (SB-1749), in any
tournament, large or small.

**Competition stages come first in their own sections (SB-1875).** A match
whose group names a competition (see [Stages come from the group's
competition](#league-stage-and-team-search-sb-1870)) is drawn with its stage,
not with its round: `competitionSections` in `utils/tournamentStages.js` gives
each competition stage one section per round in `ROUND_SEQUENCE` order — the
group stage as one section with group chips, any other round one section per
bracket — and stages in the order of the earliest round they play, then by
label:

| Stage plays | Headings |
|-------------|----------|
| several rounds | "GA Cup Qualifier — Group Stage", "GA Cup Qualifier — Round of 16 · Bracket A", "GA Cup Qualifier — Placement Final" |
| one knockout round | "AD Cup — Round of 16 · Bracket A" |
| one other round | the stage alone: "Pro Player Pathway", "GA Cup Showcase · Bracket A" |

**The Showcase is one block once it is re-sent.** It is merged with the
`showcase` round (SB-1873). Before any re-sent group exists, its legacy rows
on the round (`HD · Showcase`, `AD · Showcase`, `Fest - Showcase`) keep their
own per-label sections, as before. From the first re-sent group
(`Showcase · Group N`) on, legacy and re-sent rows are **one "Showcase"
section** with group chips — prod's 2,081 re-sent rows and 3 cancelled
`Fest - Showcase` rows render as that one block. A round named like the stage
is not repeated. On phones the heading uses the
short round label ("GA Cup Qualifier — R16 · Bracket A", `ROUND_LABELS_SHORT`);
the full heading stays for screen readers.

What is left — matches in a stage that is just their round — fills the round
sections as before:

| Section | Matches | Title |
|---------|---------|-------|
| Group Stage | `group_stage` rows in no competition (pools of any shape: `HD · A`, `Bracket A`, `Pool A`) | "Group Stage" |
| Showcase | `showcase` rows in no competition (legacy `HD · Showcase`, `Fest - Showcase`) | the stage label |
| Knockout Rounds | `KNOCKOUT_ROUNDS` | "Knockout Rounds" |
| Placement Finals | `placement_final` | "Placement Finals — " + the stage label |
| Consolation | `consolation` | "Consolation — " + the stage label |
| Matches | no round, or a round with no section | "Matches" |

Each round section sits just after the competitions that start at its round,
so a tournament with no competition reads exactly as before. A competition
played first on the showcase round ("Pro Player Pathway") sits with the
Showcase sections, where its rows were drawn before SB-1875, ahead of the
knockouts; the Stage chips still order it by `ROUND_SEQUENCE`. A round section's
label (`HD · Showcase` and `AD · Showcase` are two sections) is titled by
`stageSectionTitle`: a label that already names the round stands alone,
otherwise the round leads. Empty sections drop out, as before.

Off the group stage the rule is general, so small tournaments change too: a
knockout tagged `Championship` is the "Championship" stage ("Championship —
Semifinal"). Group-stage pools never become stages, whatever their shape.

## Group format

`tournament_group` is one free-text field. Events that run several competitions
side by side reuse the same labels in each (both Fest divisions have a
"Group A"), so the stored value is namespaced by division:

| Stored value | Division | Label |
|--------------|----------|-------|
| `HD · A` | `HD` | `A` |
| `HD · Showcase` | `HD` | `Showcase` |
| `Bracket A` (legacy) | none | `Bracket A` — displayed unchanged |

The separator is exactly space, `·` (U+00B7 middle dot), space. Compose and
split with the helpers, never by hand: `compose_group` / `split_group` in
`backend/dao/tournament_groups.py`, mirrored by `composeGroup` / `splitGroup`
in `utils/tournamentGroups.js`. Both split on the first separator only, and a
value with no separator is a legacy group with a null division.

Two more rules are part of the format, because the Python and JavaScript
helpers must agree byte for byte on every input:

- **Trimming.** Each part is trimmed of an explicit character list
  (`GROUP_WHITESPACE`, the same literal in both files), not the language's own
  `strip()` / `trim()` — those disagree: JavaScript trims U+FEFF, Python trims
  U+001C–U+001F and U+0085. The list is the union: tab, LF, VT, FF, CR, space,
  U+001C–U+001F, U+0085, U+00A0, U+1680, U+2000–U+200A, U+2028, U+2029,
  U+202F, U+205F, U+3000, U+FEFF. Nothing else is trimmed (a zero-width space
  stays).
- **Compose rejects what would not split back.** `compose_group` raises
  `ValueError` (`composeGroup` throws `Error`, same message) for a division
  that contains the separator — or ends with ` ·`, which forms one with the
  separator that follows — and for a label that contains the separator when
  there is no division. A label containing the separator *with* a division is
  legal, since the split is on the first separator only. `split_group` /
  `splitGroup` never raise: a stored value always splits.

**The format is frozen.** Bracket follows store this string, so changing the
separator, the trimmed characters or the compose rule orphans every follow
already saved.

## Large tournaments

MLS NEXT Fest is about 2,400 matches. One API response is capped at 1,000 rows
(`supabase/config.toml`, `max_rows`), and `GET /api/tournaments/{id}` is one
unpaged query — so a tournament that size loses most of its matches silently.
The largest tournament before the Fest was 186.

### The scale switch

`GET /api/tournaments` returns an exact `match_count` per tournament. A
tournament with **more than 300 matches** (`LARGE_TOURNAMENT_MATCH_THRESHOLD`
in `useTournamentMatches.js` — the one place the number lives) is *large*.

| | Small (≤ 300) | Large (> 300) |
|---|---|---|
| Matches come from | one `GET /api/tournaments/{id}` | `GET /api/tournaments/{id}/matches`, 200 at a time (`TOURNAMENT_PAGE_SIZE`) |
| Age filter | "All Ages" + age chips, applied in the browser | **Age Group** select, applied by the server; one is always selected |
| Group filter | none | **Group** select, when the age group has groups |
| Team filter | past 8 matches | not offered — it would search only the loaded rows |
| Bracket / Standings tabs | by round shape | hidden; both need every match at once (scoped versions deferred) |
| Hero card stats | Played / Matches / Days / Your matches | **Matches** only, from `match_count` — the rest would be counts of a page |
| Hero card ribbon | status, stage in play, countdown to next kickoff | status from `start_date` / `end_date` alone ("Happening today", "Completed"); never "Live now", no stage, no countdown — each would describe one age group's page |
| "Your next match" | shown when the viewer's club has one | not shown — the next one may be on a page that is not loaded |
| More rows | — | **Load more**, with "Showing 200 of 412 matches" |

A small tournament behaves exactly as it did: one call, the same list, bracket
and standings. A large tournament never calls the detail endpoint and never
asks for more than one page per request.

A large tournament opens on the first age group with a match **today**, else
the first with any matches. Changing the age group clears the group.

**"Today" is the venue's day, from the server.** The filters response carries
`today` (the venue-local date, see below), and the page uses it to mark the
Today chip and to choose the opening day: today when the tournament plays
today, else its first day (`pickDefaultDay`). The very first filters request —
the one that picks the opening age group — is still sent with the browser's
date as `on_date`, because `today` is not known until it answers; that only
affects which age group opens when the visitor is on a different calendar day
from the venue.

### Day by day (SB-1865)

When the filters response lists `days`, a large tournament is read **one day
at a time**: a sticky strip of day chips (weekday, date, match count; Today
marked; prev / next stop at the ends) sits above the list with the filters,
and every page request carries `on_date`. The day's matches are grouped under
kickoff **time-slot headers in venue time** — the zone is the tournament's
own `timezone` field if the API ever sends one, else read off the state in
`location` ("Mesa, Arizona" → `America/Phoenix`), else the viewer's clock.
Without `days` (an older API) there is no strip, no `on_date`, and the list is
the sectioned one below.

**Conference.** The Conference select lists `conferences` grouped Homegrown,
then Academy, with team counts; "All conferences" clears it. A name shared by
both leagues ("Northeast") carries its league in chips and empty states.
Choosing a conference narrows the Group control to that conference's side —
Homegrown → `HD ·` groups, Academy → `AD ·` groups — when the groups carry a
division, and drops a selected group from the other side. Under a selected
conference, `unplaced` is said in words ("26 of 298 teams have no known
conference; they appear under All conferences"); it is hidden at 0 and hidden
entirely when `unplaced` is `null`.

**An empty day is said in words** — "No U15 Northeast (Academy) matches on
Tuesday, December 8." — with a button to drop the conference or group. The
loading skeleton shows only while a request is in flight.

**Control order (SB-1880):** Age Group and Group share the first row, Stage
chips follow, and Conference comes last with the hint "Search matches for
teams in your conference." (tied to the select by `aria-describedby`); the
unplaced-teams note sits under it.

**On a phone** (under `sm`) the filters fold into a "Filters" button plus the
active choices as chips (tap a conference or group chip to clear it); the
button opens the same controls as a bottom sheet.

**Selecting a Group also selects the group-stage round.** A group is a
group-stage pool and its count in the control is a count of `group_stage`
matches, but `tournament_group` is also carried by other rounds. So the page
sends `round=group_stage` with every `group=` (`GROUP_FILTER_ROUND` in
`useTournamentMatches.js`) — the option says "(16)" and the list shows 16.
Clearing the group drops both. The API itself keeps `group` and `round`
independent.

A background refresh (the tab coming back) refetches what is on screen and
nothing else: it does not start while a tournament is still loading, and its
answer is dropped unless the tournament it fetched is still the selected one.

`viewedAgeGroupId` in `TournamentMatchCenter` is the age group on screen in
either mode (null in small mode means "All Ages"). Anything that needs to know
which age group the visitor is looking at reads that one computed.

### League, stage and team search (SB-1870)

The sticky bar holds the day strip, the **league toggle** (All · Homegrown ·
Academy, with the `leagues` facet's match counts; All shows the age's count
for the day) and, on phones, a Filters button and a search button. Choosing a
league narrows the Conference list to that league, drops a conference of the
other league, and narrows Group to its side (HD / AD). Unplaced teams appear
only under All, and the unplaced note says so.

**Stage** is a chip row in the filter panel from the `stages` facet, plus "All
stages". Matches with no stage are never a chip: `unstaged_count > 0` shows
"N matches don't have a stage yet".

**Stages come from the group's competition (SB-1873, SB-1875).** A match whose
stored `tournament_group` names a competition is in *that competition's*
stage; otherwise it is in its round's stage. One pure function,
`match_stage_of` in `tournament_filters.py`, decides it for the `stages`
facet, the `stage=` filter, the Group control and every match the tournament
endpoints return (`stage_key`, `stage_label`, `stage_group`,
`stage_competition`); `stageOf` / `matchStage` in `utils/tournamentStages.js`
mirror it for a row without those fields — change one and change the other.
There are no age-independent stage descriptions: "GA Cup Qualifier" is
whatever the feed sends at that age.

The stored group means different things by round, because the ingest writer
(`stored_group` in `celery_tasks/tournament_filing.py`) builds it differently:
on the group stage it is `<competition or side> · <group>`; on any other round
it is the feed's competition (`HD Group Play` stored as `HD · Group Play`,
`GA Cup Qualifier Bracket A`), or with none the raw group (`Bracket A`). So:

**On the group stage** (SB-1873, unchanged): a group is a competition only when
it is namespaced by one — `X · …` where X is not an HD / AD side and makes a
key. Every other group-stage group is a **pool** of `group_stage`, whatever its
shape (`HD · A`, `Bracket A`, `Pool A`, `Group A1`, `Flight 1`, `group a`,
`BU13 AD - A`, `MLS Next`), and is offered as a pool in the Group control.

**On any other round** (SB-1875):

- an **un-namespaced name** is a competition — unless it is just a pool or
  bracket (`A`, `Bracket A`, `Group 3`), or the round's own label (`Final` on
  `final`, `Fest - Showcase` on `showcase`: the name, or the part after an
  event's ` - `, is the round). A trailing `Group X` or `Bracket X` (that word,
  capitalised, then one letter or a 1–3 digit number) is the bracket inside
  the stage, not part of its name;
- an **HD / AD side** is a competition of that side when the remainder starts
  with a word other than the legacy ones (`LEGACY_SIDE_WORDS`: `Showcase`,
  `Group`, `Bracket`): `AD · Cup Bracket A` is "AD Cup", `AD · Cup Showcase`
  "AD Cup Showcase". A remainder starting with a legacy word, or a bare pool
  label, keeps the round's stage: the SB-1749 side labels `HD · Showcase`,
  `AD · Showcase`, `HD · Group Play`, `AD · Group Play` stay in their round,
  and a side's bracket (`HD · Bracket A`, `AD · A`) is a bracket of the round
  that keeps its side as its Group label;
- any other namespace (the writer stores none off the group stage) keeps the
  round's stage.

| Group (round) | Stage | Group / bracket inside it |
|---------------|-------|---------------------------|
| `GA Cup Qualifier · Group A` (group_stage) | `ga_cup_qualifier` "GA Cup Qualifier" | Group A |
| `GA Cup Qualifier Bracket A` (round_of_16 …) | `ga_cup_qualifier` | Bracket A |
| `GA Cup Qualifier` (placement_final) | `ga_cup_qualifier` | — |
| `AD · Cup Bracket A` (round_of_16 …) | `ad_cup` "AD Cup" | Bracket A |
| `AD · Cup Showcase` (showcase) | `ad_cup_showcase` "AD Cup Showcase" | — |
| `GA Cup Showcase Bracket A` (showcase) | `ga_cup_showcase` | Bracket A |
| `Best of East/West`, `Pro Player Pathway`, `Showcase H2H` (showcase) | `best_of_east_west`, `pro_player_pathway`, `showcase_h2h` | — |
| `Showcase Consolation` (consolation) | `showcase_consolation` | — |
| `Championship` (semifinal) | `championship` | — |
| `Showcase · Group 17` (group_stage) | `showcase` "Showcase" | Group 17 |
| `Fest - Showcase`, `HD · Showcase`, `AD · Showcase` (showcase) | `showcase` (the round's own / legacy label) | — |
| `HD · Group Play` (placement_final, consolation) | the round (legacy side label) | — |
| `HD · Bracket A` (round_of_16) | `round_of_16` | HD · Bracket A |
| `HD · A`, `Bracket A`, `Pool A`, `BU13 AD - A` (group_stage) | `group_stage` (a pool) | A, Bracket A, Pool A, BU13 AD - A |
| no group | the round | — |

**Only the Showcase merges with a round of its name** (`_COMPETITION_MERGES`):
`Showcase · Group 17` on the group stage joins the `showcase` stage. Any other
competition whose key would be a round key, or `none`, gets `_groups` ("Final ·
Group A" on the group stage is `final_groups`, "Final" on a semifinal too);
`Showcase H2H` and `Showcase Consolation` are their own stages. The key is the
name casefolded, each run of other characters one `_`, held to
`STAGE_KEY_PATTERN`; a name that makes no key (one starting with a digit) is
the round's stage. Only leading whitespace is trimmed before the ` · ` split,
so a blank label (`Showcase · `) is still Showcase, as the filter's LIKE says,
and is still offered in the Group control, by its stored key.
The round is used **exactly as stored** (not trimmed), because `stage=`
compares it with `eq`; a match whose round is null or blank (empty or
whitespace only, `_blank`) has no stage.

**Chip order (SB-1875).** The `stages` facet lists stages by the earliest
round they play (`ROUND_SEQUENCE`): competitions with a group stage first
(GA Cup Qualifier, Showcase), then a knockout competition at its first round
(AD Cup at the round of 16), then the competitions played on the showcase
round, then consolation and placement. A stage that is just a round keeps its
round's place; at the same round a competition comes before a bare round,
then by label.

Accepted consequences:

- **The filter can lag new values by up to 60 seconds.** It is built from the
  cached side rows and cached itself per scope (`TOURNAMENT_PAGE_CACHE_TTL`). A
  new pool, and a new group under a group-stage namespace already seen
  (`Showcase · Group 76`), are covered at once; a new competition value off the
  group stage (a new bracket) shows under its round's stage until the cache
  turns over. The two caches stack: the filter is cached from side rows that
  are themselves cached, so it can be up to about 120 seconds old while the
  `stages` facet (60 s) already shows the new competition — briefly listing
  its matches under both the round and the competition. Accepted.
- **An old `stage=group_stage` link for GA Cup now selects only pools.** GA
  Cup Qualifier is its own stage, `ga_cup_qualifier`; the old link still
  opens, with the GA Cup matches under that chip instead.

**Groups belong to their stage.** Each option in `groups` carries the `stage`
it is in and the `round` its matches are on. Choosing a stage offers only its
groups, pools **and brackets** — Showcase offers Group 1 … 75 in natural order,
GA Cup Qualifier its Group A … and Bracket A … D, AD Cup its Bracket A, B, the
round of 16 a side's `HD · Bracket A` — and a stage with none clears the group
and hides the Group control. Inside its own stage an option is shown by its
`label` (`groupDisplayLabel`: "Group 17", "Bracket A"; a side's bracket keeps
its side, "HD · Bracket A"); in the group stage, and with no stage chosen, the
stored key is shown, which keeps `HD · A` and `AD · A` apart.

**An option is one (stage, group).** One stored group can be an option of two
stages (`Final · Group A` on the group stage and on the final), so the select's
value is the group, or `stage|group` (`groupOptionId`) when two options share
it, and the picked option travels with the change (`setGroup(key, option)`,
`selectedGroupStage`). A group is sent with **its option's round**
(`round=round_of_16` for an AD Cup bracket), or none when its matches span
several rounds — so stage, group and round never contradict. A group from a
link, whose options are not known yet, is sent with `round=group_stage` (the
SB-1873 behaviour), and once the options arrive a different round asks for the
page again. An option with no `round` field (an older API) is sent with
`round=group_stage`; groups with no `stage` are offered only under
`group_stage`.

The option's stage is dropped whenever the Stage changes or the group is
dropped, and whether a group is still offered is checked by (stage, group),
so a group picked under one stage is never sent with another stage's round.
A link keeps it: when the group is an option of more than one stage and the
picked one is not the selected stage's, the URL carries **`gstage=<stage
key>`** (`readTournamentQuery` / `tournamentQueryString`); otherwise the
selected stage's own option is used. In the dropdown, a group that is an
option of two stages says which: "Final · Group A — Final (2)".

A league or conference narrows **sided** groups — any whose division is HD or
AD: pools, a side's brackets, a side's competition — to its side; a group
namespaced by a competition (`Showcase · Group 17`) is played by both leagues'
teams and stays offered, so picking a league does not clear a selected
Showcase group. The empty-list message names the group the same way as the
control.

**Team search** debounces 250 ms, asks `/teams?q=` from 2 characters, and is
an ARIA combobox (↑ ↓ Enter Esc). Picking a team opens *team mode*: `team_id`
on `/matches`, no day or other filter, at the age on screen when the team
plays it else its first age, grouped under day headers. The chip "Showing
<team> · <side> · <age> ✕" puts the replaced view back; a team opened from a
link is named from its matches. The side (`HG` / `AD`, SB-2054) comes from the
search result's `league`, else from the team's own `home_team_league` /
`away_team_league` on its matches, and is left out when neither knows it: a
club can bring a Homegrown and two Academy teams named alike ("NEFC", "NEFC
Academy", "NEFC South"). A team with several ages (SB-1892) gets age buttons
beside the chip, youngest first, that switch the team's age (`age=` in the URL)
without leaving team mode; in the search results each of its age chips opens
the team straight at that age. A one-age team shows neither. Any facet the API
does not send hides its control.

**Club Day (SB-1953)**: every match one club plays on one day, across all its
ages and stages — the "IFA today" / "IFA results" view.
- **Opening it**: in team mode, "All <club> teams by day" beside the chip; or a
  link, `?day=2026-12-08&club=13`.
- **Data**: it asks `/matches?club_id=&on_date=` (every team whose
  `teams.club_id` is the club, either side, no age) with its own fetch, so the
  list's filters and paging are untouched. Closing the chip puts the list back.
- **Layout**: rows in kickoff order with age, the club's team, opponent and
  kickoff or result. Stage headers (`stage_label`, the Stage chips' rule) only
  when the day has more than one stage.
- **Empty day**: "No matches for <club> on <day>", with no share button.
- **Share day**: opens the Club Day card (IG_SHARE_CARD.md).
- **Not remembered**: a club's day is a link to share, not a view the page
  reopens on (SB-1905).

`club_id` on `/matches`:
- Not an id: 200 with no matches. A club with no teams: an empty page.
- With `league` too, only sides placed in that league count.
- Uncached: a club's matches are a few dozen per event.
- Each match carries `home_team_league` / `away_team_league` ("Homegrown",
  "Academy" or None) so the view and card can say which of the club's teams
  played (SB-1968). A placement lookup failure leaves them None, not a 500.

### Endpoints

All four — `/matches`, `/filters`, `/teams` and the detail endpoint
`/api/tournaments/{id}` — require login (SB-1768), and all four hide test
fixtures from anyone who is not an admin or test user. An unknown tournament is
`404`; a tournament with no matches is `200` with empty lists.

**`GET /api/tournaments/{id}/matches`** — one page, in day → kickoff → id
order, so pages neither overlap nor skip.

| Parameter | Meaning |
|-----------|---------|
| `age_group_id` | only this age group |
| `group` | only this stored `tournament_group`, e.g. `HD · A` — exact match |
| `round` | only this round key |
| `on_date` | `YYYY-MM-DD`; only matches whose `match_date` is that day (SB-1865) |
| `conference_id` | a conference's division id; only matches where **either** team is in it (SB-1753) |
| `league` | `Homegrown` or `Academy`, any case; only matches where **either** team is in any of that league's conferences (SB-1870) |
| `team_id` | only this team's matches, home or away, on every day unless `on_date` is given (SB-1870) |
| `stage` | only this stage (SB-1870): the competition a match's group names on any round, else its round key (SB-1873, SB-1875, see [League, stage and team search](#league-stage-and-team-search-sb-1870)); `none` for the matches with no round yet |
| `limit` | page size, default 200, capped at 500 |
| `offset` | rows to skip, default 0 |

```json
{ "matches": [ ... ], "total": 412, "limit": 200, "offset": 0 }
```

Each match has the same shape as in the detail endpoint's `matches`. `total`
is the exact number of matches the filters select, not the page length. An
offset past the end is an empty page with the real `total`.

Only **canonical** pages are cached: `limit` equal to the default (200 —
`DEFAULT_LIMIT` in `backend/dao/tournament_filters.py`, which
`TOURNAMENT_PAGE_SIZE` in the page must equal) and `offset` a multiple of it,
which is every request the page makes. They live for 60 seconds
(`TOURNAMENT_PAGE_CACHE_TTL`, the same value as `TOURNAMENT_SCORE_CACHE_TTL`).
Any other `limit` or `offset` is answered
straight from the database, so sweeping them creates no cache keys. Every
filter and the test partition are part of the key.

**A filter that cannot match returns nothing, never everything.** An
`age_group_id` that is not an id, a `round` that is not a round key, an
`on_date` that is not a real day, a `conference_id` or `team_id` that is not
an id, a `league` other than Homegrown or Academy, or a `stage` that is not a
round key's shape (`ROUND_KEY_PATTERN`, mirrored as `STAGE_KEY_PATTERN`) is
`200` with no matches — the caller asked for something specific. So is a
`conference_id` that is not a conference (a Flex division, say), a
conference with no teams, a `conference_id` of the other league than
`league`, and a league no team here is placed in.

**Conference membership** comes from `team_mappings`: a team is in a
conference at an age group when a row ties it to that division at that age.
There is no conference column on `teams`. A match's side is checked at its own
age group (`home_age_group_id` / `away_age_group_id`, SB-1444) when set, else
the match's. The DAO reads the conference's `team_mappings` once (cached 60s)
and filters the paged query with
`or(home_team_id.in.(…), away_team_id.in.(…))` per age group, so `total` is
still the database's count. A team with no conference is in no conference's
list, and still in every list without `conference_id`.

**League membership** (SB-1870) is the same rule over every conference of the
league: a side is in Homegrown when `team_mappings` places it, at its age
group, in any Homegrown conference. A team in no conference — and a team mapped
only to Flex — is in neither league and shows only with no `league`. A
`conference_id` of the same league is simply the conference filter. Unlike the
conference filter, the league is **not** sent as an `or=` list: across a whole
event that names a thousand team ids and PostgREST answers `414 URI too long`.
Instead the DAO reads the ids, day, kickoff and both sides of the matches the
other filters select (past the row cap), keeps those with a side in the league
(`league_match_ids`), slices the page in day → kickoff → id order, and fetches
only that page's ids. `total` is the length of that list. The ordered id list
is cached for 60s per filter set (`tournaments:league_ids:…`, no limit or offset
in the key), so "load more" slices it instead of re-reading the event, and the
league's placed sides are worked out once per list.

`team_id` is a plain column filter: `or(home_team_id.eq.N,
away_team_id.eq.N)` (a second `or=` is ANDed with a conference's by PostgREST). A team's page also carries
`home_team_league` / `away_team_league`, as a club day does (SB-2054).
`stage` is built by `stage_query_filter` once per request and passed to every
query of it (page, head count, league ids). It is cached per scope and stage
(`tournaments:stage_filter:…`, 60 s), so a cached page does not cost a read of
the scope's groups; on a miss it reads the cached side rows the `stages` facet
counts, for the same age group (every stage but `none`, `stage_needs_groups`).

The filter is one `or=` that **names competitions only, never pools**, so its
length is bounded by the competitions in scope, not by the event's size (a
whole-Fest scope of ~2,200 rows stays under 600 characters, pinned in a test):

| Clause | When | Example |
|--------|------|---------|
| the stage's own round, less the competitions on it | always | `and(tournament_round.eq.round_of_16,or(tournament_group.is.null,tournament_group.not.in.("AD · Cup Bracket A",…)))`; for `group_stage`, `not.like."GA Cup Qualifier · %"` per namespace; with no competition on the round, `tournament_round.eq.<key>` |
| a group-stage namespace of the stage | a competition with group-stage groups | `and(tournament_round.eq.group_stage,tournament_group.like."Showcase · %")` |
| exact groups, per round | the stage's competition groups off the group stage | `and(tournament_round.eq."round_of_16",tournament_group.in.("GA Cup Qualifier Bracket A",…))` |

`stage=none` is `tournament_round.is.null,tournament_round.match."^[[:space:]]*$"`
— null or blank, the rows `unstaged_count` counts.

A namespace LIKE is restricted to the group stage, where every value under it
is the same stage, so it holds for any stored round — including one outside
`ROUND_SEQUENCE` (`playoff`), where a namespace whose event suffix is that round
would otherwise be another stage. Every value in the filter except the key is a
**stored** one — never the request's text: the request only picks a key,
written as a round of the validated shape; a key no stored group makes is its
round alone. Values are double-quoted for PostgREST (`\ "` escaped); a LIKE
prefix is also LIKE-escaped (`\ % _`); a namespace containing `*`, which
PostgREST reads as `%` with no escape, is matched exactly instead. The stage
`or=` is its own parameter, ANDed with a conference's or a team's. A stage is
validated for shape, not membership, so a round the feed grows can be picked;
a real round key of `none` would be shadowed, and none exists.

**`GET /api/tournaments/{id}/filters`** — what the matches can be filtered by.

| Parameter | Meaning |
|-----------|---------|
| `age_group_id` | list the groups of this age group (omit for every age group's) |
| `on_date` | `YYYY-MM-DD`; also count each age group's matches that day, and count `conferences` / `unplaced` / `leagues` / `stages` over that day |

```json
{
  "facets_available": true,
  "age_groups": [
    { "id": 5, "name": "U13", "matches": 412, "matches_on_date": 36 }
  ],
  "groups": [
    { "key": "AD · A", "division": "AD", "label": "A", "matches": 6 },
    { "key": "HD · A", "division": "HD", "label": "A", "matches": 6 }
  ],
  "days": [
    { "date": "2026-12-10", "count": 150 },
    { "date": "2026-12-11", "count": 135 }
  ],
  "conferences": [
    { "id": 1, "name": "Northeast", "league": "Homegrown", "team_count": 17 },
    { "id": 420, "name": "Northeast", "league": "Academy", "team_count": 5 }
  ],
  "unplaced": { "count": 27, "total": 306 },
  "leagues": [
    { "league": "Homegrown", "match_count": 189, "team_count": 111 },
    { "league": "Academy", "match_count": 221, "team_count": 168 }
  ],
  "stages": [{ "key": "showcase", "label": "Showcase", "count": 361 }],
  "unstaged_count": 72,
  "today": "2026-12-10"
}
```

The day and conference facets (SB-1753, SB-1865) are scoped to `age_group_id`
(every age group when omitted):

- **`days`** — every day with matches, ascending, with its match count. It
  **ignores `on_date`**, so the day strip does not shrink to the day picked.
  `count` counts `match_date`, the column `on_date` filters on, so a day's count
  and that day's list agree.
- **`conferences`** — every Homegrown and Academy conference, Homegrown first,
  then by name; the Pro Player Pathway conferences are Homegrown divisions and
  come with it. Flex, futsal and test leagues are not conferences. Every
  conference is listed whether or not it has teams here; `team_count` is how
  many of the tournament's teams at this age group (that day, with `on_date`)
  `team_mappings` places in it.
- **`unplaced`** — of `total` such teams, `count` are in no conference (a team
  mapped only to Flex is unplaced). They appear under "All conferences".
- **`leagues`** (SB-1870) — Homegrown then Academy, each only when at least one
  side here is placed in it: a tournament with no conference teams lists `[]`
  and the page shows no toggle.
  `match_count` is the matches where either side is in that league, the rule
  `league=` filters by, so a count and its list agree; a Homegrown v Academy
  match counts in both. `team_count` is the sides placed in it. When any lookup
  they need failed, both leagues are listed with `null` counts.
- **`stages`** (SB-1870, SB-1873, SB-1875) — one per distinct
  `match_stage_key` present, in the chip order above. `tournament_round_order`
  is a position within a round, so it does not order stages. `key` is what
  `stage=` takes, `count` its matches. `label` is the competition as stored
  ("GA Cup Qualifier"; names differing only in case share a key and the first
  in natural order is shown), else the key humanized (`round_of_16` → "Round
  of 16"); `HD` / `AD` are divisions, not competitions. A
  match with no round is **never** a stage: it is counted in
  **`unstaged_count`** and reached with `stage=none`. `0` there is a real count
  of rows held. Both `null` when the match lookup failed.
- **`today`** — the venue's date, for opening on today during the event.
  Tournaments carry no timezone column; it is `America/Phoenix`
  (`VENUE_TIMEZONE` in `tournament_filters.py`, Mesa AZ, no DST) until they do.

Each degrades on its own, to unknown rather than zero: if the match lookup
fails, `days`, `unplaced`, `stages` and `unstaged_count` are `null` and every
`team_count` and league count is `null`; if
the conference lookup fails, `conferences` and `unplaced` are `null`; if the
`team_mappings` lookup fails, `team_count`, `unplaced` and the league counts are
`null`. A failure
is logged and the rest of the response still answers `200`. These fields are
computed in the DAO from the matches and `team_mappings` (read past the row
cap in pages), not by `tournament_filter_facets`, so they need no migration and
are present when `facets_available` is `false`.

**`GET /api/tournaments/{id}/brackets?age_group_id=<id>`** (SB-1986) — a large
tournament's knockout brackets. One entry per age group and
`tournament_group` with matches on knockout rounds (`round_of_32` …
`final`, `third_place`); a showcase or group stage is not a bracket, nor is a
knockout match with no group.

```json
{"brackets": [
  {"age_group_id": 5, "group": "AD · Cup Bracket A",
   "rounds": ["round_of_16", "quarterfinal", "semifinal", "final"],
   "first_round": "round_of_16", "matches": 15, "team_ids": [11, 12, …]}
]}
```

Built from the same cached side rows as `/filters`. The page then loads one
bracket with `/matches?age_group_id=&group=<group>&limit=200` (a bracket is at
most 31 matches) and draws it with `TournamentBracket.vue`. Bracket is
therefore offered on a large tournament, unlike Standings: it opens on the
viewer's team's bracket (`team_ids`), else the list view's age group, else the
first, and tints the team's rows in every round (`highlightTeamId`). A slot
whose round is not drawn yet reads **TBD**.

**`GET /api/tournaments/{id}/conference-standings?league=<l>&age_group_id=<id>&team_id=<id>&through=<YYYY-MM-DD>`**
(SB-1971) — conference vs conference. Each row is a conference, treated like
a team, counting only finished (`completed`, `forfeit`) matches between two
**different** conferences of `league`. Rows are ranked by `ppg`, then `pts`,
`gd`, `gf`. `through` (SB-2112) gives the table as it stood after that day:
later matches leave the table and its coverage, and `through_day` is its
number for the age group: Day 1 is the age group's first day with a match
outside the GA Cup qualifier (SB-2115), since Fest staggers its ages and
plays the qualifier first. Qualifier days, and every-age-group tables, have
no number (`day: null`) and show as dates. `result_days` lists
every day with a result as `{date, day}`, whatever `through` is. A `through` that is not a date is 400.

| `league` | Conferences |
|---|---|
| `homegrown` | Homegrown divisions, **without** the Pro Player Pathway ones |
| `academy` | Academy divisions |
| `ppp` | The four "(… Pro Player Pathway)" Homegrown divisions |

A side plays for the one conference `team_mappings` place it in at its own age
group (a team playing up: its own, not the match's). Placed in both an
ordinary Homegrown and a PPP conference, it plays for the PPP one; in two
of any other kind, it is ambiguous and treated as unplaced, never guessed.

```json
{
  "league": "homegrown", "label": "Homegrown",
  "conferences": [
    {"id": 1, "name": "Northeast", "mp": 16, "w": 8, "d": 3, "l": 5, "sw": 2, "sl": 1,
     "gf": 25, "ga": 20, "gd": 5, "pts": 29, "ppg": 1.81}
  ],
  "shootout_points": true,
  "coverage": {"counted": 55, "total": 62, "same_conference": 0, "other_league": 6,
               "unplaced": 1, "to_play": 107},
  "team_conference_id": 1,
  "through": null,
  "through_day": null,
  "result_days": [{"date": "2026-12-05", "day": 1}, {"date": "2026-12-06", "day": 2}]
}
```

- **Shootouts (SB-2122).** `shootout_points` is the tournament's flag
  (`tournaments.shootout_points`, on for MLS NEXT Fest 2026). With it, a
  level match with both penalty scores is worth 2 to the shootout's winner and
  1 to its loser; it stays in `d`, and `sw` / `sl` say which way it went, as
  the Flex standings do (SB-1027). A level match with no shootout recorded is
  a draw, 1 each. The Conferences view adds PKW / PKL columns and a note only
  when the flag is on. Without it `sw` / `sl` are 0 and points are 3 / 1.
  The flag (or a knockout round) is also what lets a live scorer take a level
  match to penalties, kick by kick: [LIVE_PENALTY_SHOOTOUT](LIVE_PENALTY_SHOOTOUT.md) (SB-2127).
- Sorted by **`ppg`**, not points: conferences send different numbers of teams.
  A conference with teams here but no counted match has `mp: 0` and
  `ppg: null` — no rate, not a rate of zero.
- `coverage` is the denominator: of the finished matches with a side in the
  league, how many are counted and why the rest are not — the opponent plays
  for another league (`other_league`), is in no conference (`unplaced`), or
  is in the same conference. `to_play` counts countable matches not finished
  yet.
- **GA Cup qualifier** matches (`tournament_group` starting with "GA Cup
  Qualifier") count like any other (SB-1988). The U16 qualifier's elite
  academies play for their own conferences. The U15 qualifier is pro
  academies, which have no conference at U15: in a qualifier match, a team
  placed in a Pro Player Pathway conference at **any** age plays for that one
  (one in two different Pathway conferences is not guessed), so those matches
  count in the PPP table. A club with no Pathway placement (the MLS NEXT Pro
  clubs, which are not flagged `pro_academy`) keeps its own conference.
- `team_conference_id` names the conference `team_id` plays for at
  `age_group_id`, so the page can highlight it; `null` without an age group.
- An unknown `league` is 400. An `age_group_id` that is not an id is an empty
  table; a `team_id` that is not one is ignored. Hidden tournaments are 404 as
  everywhere (SB-1768).
- Pure rules in `backend/dao/conference_standings.py`; the results read is
  cached for `TOURNAMENT_SCORE_CACHE_TTL` (60 s).

**`GET /api/tournaments/{id}/teams?q=<text>&limit=20`** (SB-1870) — the team
search behind the page's typeahead. Teams that appear in this tournament's
matches whose team **or club** name contains `q`, ignoring case, ordered by
name. `q` shorter than two characters (after trimming) is `[]`; `limit` is
capped at 50.

```json
[
  {
    "team_id": 12, "name": "IFA", "club_id": 7,
    "club_name": "Intercontinental Football Academy",
    "logo_url": "https://…/ifa.png",
    "age_groups": [{ "id": 3, "name": "U15" }],
    "league": "Homegrown",
    "league_known": true
  }
]
```

`age_groups` are the match age groups the team's matches are listed under in
this tournament — for a team playing up, the match's age, not its own, because
that is what `age_group_id` filters on. `league` is the one league its
`team_mappings` place it in at those ages; `null` when it is in no conference
or in both leagues. `league_known` is `false` when the placements could not be
read (logged — the teams still answer): `league: null` then means unknown, not
"no conference". `logo_url` is
the club crest as stored; the `_sm` variant is derived on the client like
every other crest. The match is a literal substring test in Python, so `%` and
`_` match themselves. The index — every team in the tournament with its club
and ages — is built from the matches once per tournament and cached 60s; the
query is not part of the key, so typing creates no cache keys. Client:
`MissingTableClient.search_tournament_teams`.

`groups` (SB-1875) are the groups, pools and brackets inside each stage, on
every round, built in Python from the same side rows as `stages`
(`build_stage_group_options`) — no migration: the `tournament_filter_facets`
function still counts group-stage groups only, and its groups stand only when
the side rows could not be read. When the facets are unavailable
(`facets_available` false), `groups` stays `null` with the counts. One option
per (stage, stored group) whose group names a group, pool or bracket inside
its stage; a group that is the whole stage ("Pro Player Pathway", "GA Cup
Qualifier" on the placement final, a legacy `HD · Group Play`) is not an
option. `{key, division, label, stage, round, matches}`: `key` is the stored
value and is what `group=` takes; `label` the name inside the stage ("Group A",
"Bracket A", "A", a side's "HD · Bracket A"); `division` the `split_group`
division (the HD / AD side); `stage` its stage; `round` the one round its
matches are on, or `null` when they span several. Ordered by round, then
division, then label naturally, so Group 2 comes before Group 10. Counts are of
every day, like the function's.

Three states, and they are not interchangeable:

| `groups` | Means | The page |
|----------|-------|----------|
| a list | this age group has these groups | shows the Group control |
| `[]` | counted, and it has none (a showcase-only age group) | hides the control |
| `null` | not known | hides the control, and claims nothing |

The same goes for counts: `matches: null` is "not counted" and renders no
number — never `(0)`. `matches_on_date` is `null` whenever `on_date` was not
given.

The filters are decoration on the list. If that request fails, the matches
still load, the Age Group control is built from the tournament's own age
groups with no counts, and there is no Group control.

A failed or uncounted answer on a **refresh** keeps the groups already on
screen: a group may be selected, and removing the control would leave the list
narrowed with nothing to clear it. After an age-group change the old groups
are dropped — they belong to another age — and no group is selected.

### The migration, and the page without it

The counts come from one SQL function, `tournament_filter_facets`
(`supabase/migrations/20261123120000_tournament_filter_facets.sql`), because an
aggregate is the only way to count past the row cap. The same migration adds
the index `idx_matches_tournament_age_date` on
`matches (tournament_id, age_group_id, match_date)`. It creates no table, so
the backup and restore registries are untouched.

**Apply it with `./scripts/db_tools.sh migrate prod`.** The code deploys
separately, so until then:

- `/filters` answers `200` with `facets_available: false`, `groups: null`, and
  every `matches: null`; the age groups listed are the tournament's own.
- The page pages and filters by age group normally. The Age Group control
  shows no counts, there is no Group control, and it opens on the first age
  group rather than the one playing today.
- `/matches` does not depend on the function at all.

The "unavailable" answer is never cached, so the first request after the
migration is applied gets real counts.

**Only the missing function degrades.** PostgREST's `PGRST202` ("could not
find the function") is the one error answered with `facets_available: false`.
Anything else — a statement timeout, a revoked grant, a changed signature — is
a `500` with a generic message and the specifics in the server log, so a broken
function is seen rather than passing for "not migrated yet". The page treats
that `500` like any failed filters request: the list still renders.

### The admin panel

`AdminTournaments.vue` still loads a tournament through the detail endpoint,
so for a large tournament its match table is cut short. It no longer passes
the cut-off length off as the tournament's size: it asks
`/matches?limit=1` for the exact `total`, keeps that as the count, and shows
"Showing the first 1000 of 2400 matches." above the table. Moving the admin
panel to the paged endpoint is a separate piece of work.

## Matches ingested from the scraper

**Editing a match (admin, SB-2273).** `PUT /api/admin/tournaments/{id}/matches/{match_id}` leaves out what the request leaves out, and empties what it sends as `null`: the score, penalties, group, round, round order and kick-off time (`CLEARABLE_MATCH_FIELDS` in `dao/tournament_dao.py`). Date, status and teams are never emptied. The admin dialog sends every field, so emptying one clears it; the `mt` CLI and API client send only what they set, so they clear nothing. Clearing a score sends no full-time alert.

Tournament matches can arrive from match-scraper as well as from the admin
tools (SB-1747). A queue message carrying `tournament_id` is filed on the
tournament with a null division and the sender's `source` (`match-scraper` or
`match-scraper-agent`); the feed's raw
`competition` and `tournament_group` are composed into the stored
`tournament_group` with `compose_group`, never by hand, so `HD · A` and
`AD · A` stay two groups.

A scraped match is upserted on its source match id: a rescrape fills in the
score and shootout on the same row, an unchanged rescrape writes nothing, and
a hand-entered match on the same tournament is adopted rather than duplicated
— its typed group or round kept, its empty columns filled. A match is never
moved onto a tournament from a league or from another tournament, and a
rescrape missing part of the group never re-files a stored `HD · A`. Ingest only writes
`matches` — logged goals are never touched, and a scraped score that disagrees
with them stays the result while the goals stay the attribution.

A scraped team name is resolved **on the message's side** (SB-1748). Homegrown
and Academy share an event and team names, so a message's `league` decides
which of two same-named teams it means, read from where each team is
registered at that age group (Flex counts as Homegrown). A name that exists
only on the other side, or matches more than one team, drops the match as a
`team` ingest failure (`wrong side: …` / `ambiguous: …`) instead of landing on
the wrong team's history; nothing is created or guessed. A team registered as
both Academy and Homegrown at the message's age group answers neither hint:
it is `ambiguous` unless another team with the name is cleanly on that side.
A `league` that is not a league MT has (`HD`, a typo) is one `league` ingest
failure for the string itself, with no team looked up — not a `wrong side`
failure for every team in the event. Each side's failure
row closes on its own, which needs the
`20261124120000_ingest_failures_resolve_by_league.sql` migration
(`./scripts/db_tools.sh migrate prod`) — until it is applied those rows are
simply not auto-closed, and a worker asks for the missing function once every
ten minutes rather than on every message. Details:
[Which team a name means](../08-integrations/match-scraper.md#which-team-a-name-means).

Most scraped tournament teams have no manager, so no roster and no events:
that is the default the tab renders, and a match without a score is `null`,
not `0–0` (see [Absent is not zero](#absent-is-not-zero)).

**A scraped score reaches the Tournaments page within about a minute.** The
ingest write clears the API's cache only when the worker shares it
(`CACHE_ENABLED=true` and the same `REDIS_URL`), which the production worker
does not — it runs in a different cluster from the API's Redis. So the
tournament reads that carry scores or match counts are bounded by a 60-second
TTL instead (`TOURNAMENT_SCORE_CACHE_TTL` in `backend/dao/tournament_dao.py`,
SB-1756): the tournament list with its `match_count`, the admin list, the
detail call, and the match pages and facets. The list matters most —
`match_count` decides whether the page uses the paged endpoints or the single
detail call, which is capped at 1,000 rows. A tournament's age groups do not
depend on matches and keep the 24-hour default.

This covers tournament pages only. League standings and single-match detail
are still cached for 24 hours, and still stale after a worker write until an
API-side write or a deploy clears them.

**Where a match is played is stored on the match** (SB-1874). The Fest feed
sends a `location` per match — venue and pitch, e.g. `Arizona Athletic Grounds
- Field 20` — and the worker writes it to `matches.location` (trimmed, capped
at 200 characters) on create, and on a rescrape whenever it differs. A message
with no location, or a blank one, never clears a stored value; a locked score
does not hold it, since the pitch is not part of the result. It is returned on
every row of `GET /api/tournaments/{id}` and `/matches`, and on
`GET /api/matches/{id}`, as a string or `null`. The match card shows it as a
muted map-pin line under the teams, truncated with the full text as a title;
`null` renders nothing — no placeholder, no "TBD". This is the match's pitch;
`tournaments.location` is still the event's city, used for its time zone.

A location is cleaned before it is stored: non-printable characters (a NUL,
which Postgres rejects, or a zero-width space) are dropped, whitespace is
collapsed, and a string with nothing printable, a lone surrogate, or a
placeholder (`TBD`, `TBA`, `bye`) counts as no location, so it never replaces
a real pitch. A rescrape writes a score only as a full pair; half a score
next to a new location leaves the result alone.

**Rollout, in this order:**

1. `20261129120000_match_location.sql` ships in its own PR first. After that
   PR merges, run `./scripts/db_tools.sh migrate prod` from main. The
   migration also rebuilds `matches_with_test`, because its `m.*` was frozen
   when the view was created.
2. Merge the code, then **rebuild the k3s ingest worker by hand**: run
   `./k3s/worker/rebuild-and-deploy.sh` from main. CI builds only the backend
   and frontend images, and the worker runs a local image
   (`imagePullPolicy: Never`). Until it is rebuilt, the old worker keeps
   ignoring `location`, every match stays `null`, and nothing errors to say
   why.

Each half survives the other being missing. The tournament match reads catch
Postgres `42703` on `location`, retry once without the column, and return
`location: null`. The worker treats a row with no `location` key as "not
migrated here" and writes none. `create_match` retries an insert without the
column when PostgREST reports it missing (`PGRST204`).

The message fields, the stored-group rule and what drops a match are in
[match-scraper.md](../08-integrations/match-scraper.md#tournament-matches).

## Things that are deliberately not there

- **"Preview" as a row action.** The whole row is clickable. The old "Preview"
  link sat in the status column, so it read as a fourth match status.
- **The team filter on a short list.** It renders past 8 matches
  (`TEAM_FILTER_THRESHOLD`), or whenever a filter is already active. Below that
  the input was larger than the thing it filtered.
- **Weather.** Out of scope until SB-887 — `tournaments.location` is free text,
  so it needs geocoding first. When it lands, an absent forecast must render
  nothing rather than a placeholder temperature.

## Chips and dark mode

`TournamentChip` has three variants (`age`, `round`, `group`), each with a light
and a dark treatment. They replaced three unrelated hardcoded palettes
(`bg-indigo-100`, `bg-purple-100`, `bg-brand-100`) that had **no dark variant**
and rendered as pale blocks on a navy card.

Adding a chip? Add a variant there. Do not inline a colour.

## The match preview modal

A row click opens `MatchDetailView` inside `ui/ModalOverlay.vue`. (The Matches
tab renders the same view *inline* instead — hence `MatchDetailView`'s
`backLabel` prop, since "Back to Matches" is wrong when you arrived from
Tournaments.)

`ModalOverlay` exists because the previous inline wrapper could trap the user
(SB-890). Its close button was `absolute` on the card, so on a short window,
scrolling to read the content carried the only visible exit off the screen —
measured at `top: -70px`. Escape was unhandled and the page scrolled freely
behind it, so every way out failed at once.

The rule now: **three independent ways out**, so no single failure traps
anyone.

| Exit | How |
|------|-----|
| Close button | `fixed` to the **overlay**, not the card — reachable at any scroll offset |
| `Escape` | handled on the overlay |
| Backdrop | `@click.self` |

It sits at **z-index 1200**. `nav.auth-nav` is `position: relative; z-index:
1000` — page chrome in the same band the app uses for modals (`App.vue`,
`ConfirmModal`, every admin modal are all 1000, and only win by appearing later
in the DOM). At the original z-50 the nav painted over the top strip of the
viewport and swallowed clicks on the close button, so a user at the top of the
page could not close the modal at all (SB-896).

That bug hid from local verification because `auth-nav` scrolls with the page:
scrolled down, the nav is not in the top strip and the button works. It only
appears at `scrollTop = 0` — where a user opening the first match of a
tournament always is. **Verify modal changes at the top of the page.**

Since SB-2171 there is one match modal: `App.vue` draws it for the
`/matches/<id>` route, whether opened from a tournament row, Fixtures, a push
notification or an old `?matchId=` link (which redirects there). Back closes it.

It also teleports to `<body>`, so no ancestor `transform` / `filter` / `contain`
can ever turn `position: fixed` into a clipped box; locks body scroll with
`overflow: hidden` (which preserves scroll position, so closing does not jump
the reader to the top) plus scrollbar-width padding to stop the layout shifting
sideways; and carries `role="dialog"`, `aria-modal`, an accessible name,
focus-on-open, focus-restore-to-opener, and a Tab trap.

## The preview itself

`MatchPreview.vue` renders the scouting panel for an unplayed match: recent
form per team, common opponents, head-to-head.

**Form scorelines lead with the subject team's goals** and carry an `H`/`A`
marker (`teamScoreline` / `venueFor`). They used to print raw
`home_score–away_score` while the W/L letter beside them swapped on `isHome` —
so IFA's form read `W 1–3 FC Delco`, a win whose first number is lower, with
nothing on the row to say which number was IFA's. The opponent-name span
deliberately hides who was home, so there was no way to read it correctly.
Four call sites, all fixed; `teamScoreline` returns `null` for a missing score
so a `Not reported` match renders an em dash rather than a bare separator.

**A League or Flex match shows League and Flex form only** (SB-1346).
`MatchDetailView` passes the match's `match_type_id`; when that type is flagged
`counts_for_qualification`, `get_match_preview` narrows recent form to the
flagged types (`form_match_type_ids`). A tournament or friendly preview keeps
every competition. Each form row names its competition — League neutral,
anything else amber.

**Common opponents are League and Flex only, for every preview** (SB-1347,
`qualifying_match_type_ids`). A tournament or friendly result is not like-for-like
evidence, and a tournament draw must not surface as a "shared" opponent.
Head-to-head still spans every competition. If no type is flagged (failed
lookup), both fall back to every competition rather than blanking the panel.

**A tab with no rows does not render.** `Common Opponents` and `Head-to-Head`
used to show a literal `0` badge, so two of three tabs advertised their
emptiness and invited a click that led nowhere. If the active tab disappears on
a reload, the panel falls back to Recent Form.

**Recent Form rows are two lines** (SB-1881): the opponent's full name, then
score, H/A, competition and date. A single line truncated every name to
"Metropolit…". The two teams stack on a phone and sit side by side from `sm`.
The match modal is `max-w-6xl` on desktop (tournament page and deep links), so
the preview gets the screen instead of a 896px box; hero team names are never
clamped (SB-1906).

**Each team's form is read at its own season age** (SB-1908). Recent Form
used to filter both teams to the match's age group, so a pro academy — whose
U15 side plays its league at U16 (SB-1900) — showed one U15 friendly. On a
tournament match, once the Scouting matchup arrives, `MatchPreview` rereads the
preview with `home_age_group_id` / `away_age_group_id` for any side whose
dossier is at another age, and labels that column "U16 results". Recent form
and common opponents use each team's own age; head-to-head keeps the match's
birth-year cohort.

**Each team gets its own empty state** — "No matches on record", with the
reason — sized to its column. Most clubs have no tracked results; that is the
default state, not an error.

In `MatchDetailView`, the **centre slot holds the score when there is one and
the kickoff when there is not**. It used to render `-` `-` `-` at 48px
unconditionally, which read as a broken component and occupied the position
where the answer belongs, while the kickoff sat in a six-cell grid with the
same weight as `Season`. `hasResult` requires a scorable status *and* non-null
scores, so stored zeros on a scheduled match (SB-886) cannot resurrect the
scoreboard. Date and Kickoff drop out of the grid whenever the hero is already
showing them.

### Layout and theme (SB-1906)

The match page is laid out for the width it gets, and in theme tokens
(`bg-card`, `bg-surface-alt`, `text-fg`, `text-fg-muted`, `border-line`), so
light mode is one surface system instead of navy blocks inside a white modal.

- **Top bar**: back on the left; Instagram and Copy Scoreboard on the right
  (plus the SB-1800 live-scoring hint). Right padding keeps them clear of the
  modal's pinned close button until the card is narrower than the window.
- **Hero**, full width (`scoreboard`, what Copy Scoreboard captures, now with
  its own background, light or dark): crest and full name per side, crest
  beside the name from `sm`, above it on a phone. The centre holds status, then
  score or kickoff. **A tournament kickoff is in venue time**, as the schedule
  lists it (`utils/matchHero.js` → `heroKickoff`), with the zone ("MST") and
  the viewer's own clock ("5:15 PM your time") when it reads differently: the
  list said 3:15 PM and the page said 5:15 PM for the same match. Countdown is
  one pill under it.
- **Meta line** (`match-meta`): only what tells this match apart, as one
  wrapping row of label/value pairs — Venue (`matches.location`), then Group and
  Round on a tournament match or Type on any other, Age Group, League,
  Division. Tournament, "Type: Tournament" and Season were dropped (SB-1908):
  the page around the match already says them. It replaced the "Match Details"
  box. A fact the match does not have is left out, never blank or "Unknown".
- **Body**: the Match of the Week note, then the preview at full width.
  Starting lineups are a **Lineups** tab in it (SB-1915), shown to managers
  always and to everyone else once a lineup is set; see
  [PRE_MATCH_LINEUP.md](PRE_MATCH_LINEUP.md). The lineup pitch stays dark in
  both themes, as in live scoring.

## Tests

| File | Covers |
|------|--------|
| `__tests__/utils/tournamentStatus.spec.js` | Every status/date/grouping rule, clock pinned explicitly |
| `__tests__/utils/tournamentRounds.spec.js` | Round labels and the shared knockout / bracket / shootout sets |
| `__tests__/utils/tournamentGroups.spec.js` | Group format: namespaced, legacy, absent |
| `__tests__/components/ScorePill.spec.js` | The absent-is-not-zero guard, including the 42 real draws |
| `__tests__/components/TournamentMatchRow.spec.js` | Row states, club highlight, chips, location line present / absent / blank (SB-1874) |
| `backend/tests/unit/dao/test_match_location.py` | `location` on create (and the unmigrated retry), on the ingest lookups, match detail, and the tournament reads' retry without the column (SB-1874) |
| `backend/tests/integration/test_tournament_ingest.py` | Ingest through real DAOs: filing, rescrape, cache catch-up, and `location` stored, filled, kept, and read back through `matches_with_test` (SB-1874; skips if the column is not migrated locally) |
| `__tests__/components/TournamentHeroCard.spec.js` | Ribbon, announcement strip, schedule link, next-match strip, stats |
| `__tests__/components/TournamentMatchCenter.spec.js` | Wiring and filters |
| `__tests__/utils/tournamentRoute.spec.js` | `/tournaments` and `/tournaments/<id>` parsing and building |
| `__tests__/components/TournamentIndex.spec.js` | Index cards: order, status words, logo vs placeholder, no number for a `null` count, live styling, dates and location, announcement callout |
| `__tests__/components/TournamentMatchCenterIndex.spec.js` | Index vs detail and history: card push, direct link, another season's link (large still pages), unknown id, back / Forward and links within the tab, one-tournament season, empty season, unchanged `document.title`; late answers after unmount and after back during a lookup |
| `__tests__/components/TournamentDeepLink.spec.js` | App level: signed in lands on the tournament; signed out (on load or by back / forward) shows only the login prompt and makes no `/api/tournaments` request; sign-in (password and Google) returns to it; leaving the tab or signing out resets the URL and stops requests; the return path is cleared by a normal load and a failed Google sign-in |
| `backend/tests/unit/test_tournament_match_counts.py` | Exact per-tournament counts; a failed or missing count is `None`, a real empty tournament `0` |
| `__tests__/components/TournamentMatchCenterFestScale.spec.js` | Large tournaments: showcase-only and groups-plus-finals age groups, request parameters, degraded filters, small tournament unchanged |
| `__tests__/components/TournamentFilters.spec.js` | Age Group / Group controls; the three states of `groups`; control order and Conference hint (SB-1880) |
| `__tests__/components/AdminTournaments.truncation.spec.js` | Exact count and the truncation note in the admin panel |
| `__tests__/components/AdminTournaments.announcement.spec.js` | The announcement field: counter, sent trimmed on create and update, empty clears |
| `__tests__/composables/useTournamentAnnouncements.spec.js` | Tab dot: unseen, seen, changed text, inactive tournament, failed fetch, one fetch per load |
| `backend/tests/unit/test_tournament_announcement.py` | Announcement passes through create/update, blank clears to `NULL`, over 160 is 422 |
| `__tests__/composables/useTournamentMatches.spec.js` | The scale switch, default age group, filter changes, paging, stale answers |
| `__tests__/utils/tournamentStages.spec.js` | Stage sections and their titles |
| `backend/tests/unit/test_tournament_filters.py` | Query parsing and facet shaping (pure) |
| `backend/tests/unit/test_tournament_matches_paging.py` | Paged DAO query, degraded facets, both endpoints' status codes |
| `backend/tests/integration/test_tournament_matches_paging.py` | 1,030 real matches: exact totals, pages that neither overlap nor skip, `HD · A` vs `AD · A`, the test partition. Facet tests skip until the migration is applied locally |
| `backend/tests/integration/test_tournament_conference_day.py` | Day and conference filters (SB-1753, SB-1865): either-team membership per age group, empty conference and Flex are zero, an unplaced team counted and still listed, day counts agree with day lists |
| `backend/tests/unit/test_tournament_league_stage_team.py` | League, team and stage filters and the team search (SB-1870): parsing, league membership and page order, league/stage facets incl. unknown-not-zero, team index and literal wildcards, DAO query chain incl. the stage `or=` built once per request, endpoints |
| `backend/tests/unit/test_tournament_fest_stages.py` | Stages from the group's competition on every round (SB-1873, SB-1875), with the exact match-scraper strings: derivation (group-stage pools of any shape, the pinned SB-1749 legacy side labels), slugs and the round-name rule, chip order, every facet stage's filter selecting exactly its count incl. a round outside `ROUND_SEQUENCE`, the filter's length bounded for a ~2,200-row Fest scope, escaping, the Group control's groups and brackets one per (stage, group) |
| `backend/tests/integration/test_tournament_league_stage_team.py` | The same against a real database: either-team league, an unplaced team only without a league, league/conference mismatch is zero, a team across days, `stage` incl. `none`, a competition stage merging legacy and re-sent Showcase rows (SB-1873) and a competition across rounds plus a bracket picked with its round (SB-1875), per-match `stage_key`, stages and `unstaged_count` agree with their lists, team search by team and club name, short query, wildcards |

The default fixture is a **signed-out viewer looking at a scheduled fixture with
no user data**, per CLAUDE.md. The "my club" cases are the special case, because
they are the special case in production.
