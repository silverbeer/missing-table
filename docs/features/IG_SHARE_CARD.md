# Instagram Match Share Card

**Status:** v1 shipped (SB-32) · goal scorers (SB-33) | **Parent:** SB-19 | **Backend:** SB-31

A "Share to Instagram" flow on the match detail page that generates a
**1080×1080 PNG** suitable for an Instagram square post.

## What it does

From the match detail page, authorized users (admin, club manager, team
manager of either team) see an **Instagram** button next to the existing
"Copy Scoreboard" share. Clicking it opens a modal where they:

1. Pick a template (see below).
2. Optionally upload a JPEG/PNG photo (≤ 5 MB).
3. See a live preview of the 1080×1080 card.
4. **Download PNG** or **Copy to clipboard**.

### Getting the PNG off a phone (SB-1923)

`frontend/src/utils/saveImage.js` decides how the PNG leaves the page.

- **Desktop:** a download link. The blob URL is revoked a minute later, not
  straight after `click()`: WebKit starts the download asynchronously, so an
  immediate revoke cancelled it on iPhone Safari (WebKit bugs 185531, 211234).
- **Phones** (`pointer: coarse` and `navigator.canShare` accepts a PNG): the
  button reads **Save image** and opens the share sheet, which offers Save
  Image (to Photos) and Instagram. A download on an iPhone lands in the Files
  app instead.
- Safari only allows a share shortly after a tap, and drawing the card can
  take longer. When it refuses (`NotAllowedError`), the finished card is held
  and the button reads **Ready — tap to save**; the second tap shares it
  without redrawing. Changing the template, photo or team drops the held card.
  Closing the sheet (`AbortError`) is not an error.
- **Copy to clipboard** calls `clipboard.write()` inside the tap with a
  `ClipboardItem` whose PNG is still a promise, for the same reason.
- The held card is kept in a `shallowRef`: a reactive proxy around the `File`
  is not something `navigator.share` accepts.

The card is rendered client-side via `html2canvas`. The source photo is
uploaded to Cloudflare R2 (`POST /api/matches/{id}/photo`) so it's
persisted on the match for future reuse (e.g. SB-33 goal-scorers overlay).

### Templates

| Template | When to use | Default? |
|----------|-------------|----------|
| **Photo Overlay** | Hero action shots, photo-first storytelling | Default when no tournament round |
| **Brand Split** | Strong missingtable.com branding (panel + photo) | — |
| **Tournament Round** | Quarterfinal / Semifinal / Final matches — round name is the hero | Default when `match.tournament_round` is set |
| **Stadium** | No good photo available — full scoreboard-style card | — |
| **Fest Story** | MLS NEXT Fest matches only — 1080×1920 Instagram Story (see below) | Default for a Fest match (unless it is the MOTW pick) |
| **Fest Photo** | MLS NEXT Fest matches only — 1080×1920 Story built around the visitor's photo (SB-1893) | — |
| **Fest Post** | MLS NEXT Fest matches only — 1080×1080 feed post (SB-1893) | — |
| **Schedule Post** | MLS NEXT Fest matches only — one team's whole Fest, 1080×1350 (4:5) feed post (SB-1917) | — |
| **Schedule Story** | Same, 1080×1920 Story (SB-1917) | — |
| **Team's Path** | Tournament matches with a round (not the Fest) — one team's road through a knockout tournament, 1080×1350 (SB-1918) | — |
| **Path Story** | Same, 1080×1920 Story (SB-1918) | — |
| **Club Day** | One club's matches on one Fest day, every age and stage, 1080×1350 — from the Club Day view's "Share day", not this modal (SB-1953); two designs, Fest dusk and Fixtures (SB-2034) | — |
| **Match of the Day** | MLS NEXT Fest matches that are a tournament Match of the Day pick — 1080×1920 Story (SB-1930) | Default for the pick (unless it is the MOTW pick) |

**A Fest match is offered only the Fest family** (SB-1893): Fest Story, Fest
Photo, Fest Post — plus Match of the Week when the match is the pick. The
generic templates are for every other match and never show the Fest ones.
The Card colors picker is hidden on Fest cards: they keep the Fest palette.

The Tournament Round option is only surfaced in the picker when the match has `tournament_round` populated (e.g. `"round_of_8"`, `"quarterfinal"`, `"final"`).

### Modes

- **Preview** — scheduled matches. Big "VS" + kickoff time.
- **Result** — completed matches. Final score, "FINAL" / "FULL TIME" badge. Modal
  defaults to this mode for completed matches; user can toggle.

Modes are independent of templates — every template supports both.

### Goal scorers (SB-33)

When a completed match was **live-scored** (it has goal events), the
**Result** card lists the scorers under the scoreboard — two columns
(home right-aligned, away left-aligned), **one line per goal in
chronological order**, mirroring the in-app match scoreboard. Each line
shows the scorer (player name or jersey number) and the minute
(`56'`, or `90+5'` for stoppage time).

Multi-goal games are highlighted:

- **Brace (2 goals):** the scorer's lines render in accent **gold**.
- **Hat-trick (3+ goals):** adds a gold **"⚽⚽⚽ HAT-TRICK · {name}"**
  banner above the columns (shows the tally, e.g. "4 GOALS", beyond 3).

Scorers appear on **all four templates** in Result mode only — never in
Preview, and never when the match has no goal events (e.g. a result
entered directly without live scoring). A scorer's goals are tallied by
`player_id` when present, otherwise by name **scoped to their team** (so
each side's `#9` stays distinct).

Events are fetched once by `MatchDetailView`
(`GET /api/matches/{id}/live/events`) and passed into the modal → card →
templates; the derivation lives in `useIgShareData`.

### Graceful degradation

If R2 is unavailable (503: not configured, or a transient error), the
card still downloads — only the persistence step fails. The UI surfaces
a clear message ("Card will download but the photo will not be saved").

### Fest Story (SB-1883)

A **1080×1920 (9:16)** Instagram Story card, offered only when
`tournament_name` matches `/mls next fest/i` (`isFestTournament`), and the
template the modal opens on for those matches. Palette "Mesa Dusk":
purple ground, sunset bands, mesas and a saguaro, gold bar along the
bottom ("TRACK EVERY FEST SCORE · MISSINGTABLE.COM" + MT logo). Fonts:
Anton (dates, URL), Barlow Condensed italic 900 (team names), Inter.

**Layout.** Top: reversed MLS NEXT Fest lockup, age-group pill.

- **No photo** — eyebrow, giant date (`DEC 10`), `THU · 8:00PM`, group ·
  field line, an optional headline banner, both crests in front of a desert
  sun, then a column per team: name, conference, and a stat panel —
  table place, W-D-L, goals, last five results.
- **With photo** — photo across the top 1160px under a skyline cut, then
  eyebrow, crests with conference under each, `IFA vs AC River`,
  `THU DEC 10 · 8:00PM`, group · field. No stat panel or banner.

Result mode renders the same preview layout: there is no Fest result design.

**Data.** Match detail (`tournament_group`, `location`, and
`tournament_location`, the tournament's venue such as "Mesa, Arizona",
added to `GET /api/matches/{id}` for this card) plus the matchup endpoint
`GET /api/matches/{id}/matchup`, fetched once when the modal opens for a
Fest match. Each side's dossier gives the **league** conference (not Flex):
name, table position, W-D-L, goals for; and `form`. Each side's `badges`
are its national stat boards.

**Absent data.** Every piece is optional. While the matchup is loading, or
when it fails, the stat panels and banner are simply not drawn — the card
is complete without them and no error is shown. A side with no league
results shows no table/record/goals cells, and a side with nothing at all
shows no panel. Nothing unknown is rendered as `0`.

**Headline banner** — at most one per card, by priority across both teams
(home wins a tie at the same level):

1. Unbeaten in the last 4+ results, counted back from the newest —
   "IFA · On form / Unbeaten in last 5 — 4 wins, 1 draw".
2. A national stat board ranked top 10 — "IFA · #5 nationally / Wins over
   pro academies".
3. Top three of their conference — "1st in Northeast / Top of the Northeast
   table", else "2nd of 20 in Northeast".

The **MT Power Rating is never used** on this card.

**Last five** reads **oldest → newest, left to right**: the API's `form` is
newest first and is reversed. The newest (rightmost) tile is outlined, and
the caption says so. W gold, D lilac, L maroon.

**Venue time.** Kickoff is shown in the venue's time zone
(`venueTimeZone({ location: tournament_location })`), not the viewer's —
an 8pm kickoff in Mesa reads `8:00PM` in Boston too. Viewer local only when
the venue is unknown. No space before AM/PM.

**Eyebrow.** "MLS NEXT Homegrown Matchup" / "MLS NEXT Academy Matchup"
when both teams are in that league, else "MLS NEXT Fest Matchup".

**Export.** Captured at 1080×1920; the preview is the same card scaled to
fit the modal. The other templates stay 1080×1080.

### Fest Photo and Fest Post (SB-1893)

Same Mesa Dusk palette, lockup, age pill and gold bar as the Fest Story.

- **Fest Photo** (1080×1920) — the photo fills the whole card under a top and
  a bottom scrim. Bottom block: "Matchday" / "Full time", crests with **VS**
  or the **final score**, both names, scorers when the match was live-scored,
  kickoff (preview only) and group · field. Without a photo it falls back to
  a dusk gradient, and the modal says "Fest Photo is built around your photo".
- **Fest Post** (1080×1080) — crests 240px with VS or the final score, names
  under each, kickoff (preview only) and group · field. Desert sun and
  skyline, or the photo darkened behind the match when one is added.

Unlike the Fest Story, both show the **score** in result mode.

Readability (SB-1916): the age group is a solid gold badge, the Fest Post's
**VS** is gold (it was near-black on the purple sky), its team names sit on a
dark plate, and the sun sits on the horizon clear of the kickoff line.

### Fest Team Schedule (SB-1917)

Schedule Post (4:5) and Schedule Story (9:16): one team's Fest matches at the
match's age group on one card. A **Team** toggle picks the home or away side
(opens on the viewer's own team when it is the away side). Data:
`GET /api/tournaments/{id}/matches?team_id=&age_group_id=` — no endpoint of
its own.

The card follows the Fest:

| Phase | When | Shows |
|---|---|---|
| Preview | no match final | date, opponent crest, VS/@, kickoff chip (venue time), field |
| In progress | some final | W/D/L chips with the score (the sub line says no "Final": the chip does, SB-1968), record so far, the next match highlighted with NEXT |
| Recap | every match final | final record and goals, **group finish** and **top scorers** |

A live match shows a LIVE chip and does not count toward the record.
Knockout rows carry their stage label; a shootout shows the penalties.

**Result cards show the shootout (SB-2126).** Every result card — Fest Story,
Photo and Post, Split, Stadium, Overlay, MOTW, Tournament Round — prints the
shootout under a level score: "2–2" then "3–1 PK", home first like the score.
`useIgShareData` builds it (`shootoutLabel`) only when the score is level and
both shootout scores exist; otherwise there is no line, never a "0–0 PK".

**Shootouts worth points (SB-2122).** At MLS NEXT Fest a level Showcase game
goes straight to PKs: winner 2 points, loser 1. Every tournament match row
from the API carries `tournament_shootout_points` (the tournament's flag;
`get_match_by_id` has it too). With it on, `teamResult` makes a level match
with both PK scores a W or an L in any round, and the chip reads "W 1–1" with
"5–4 PK" under the score (one line would squeeze the opponent's name), not on
the sub line. The record reads **W-L** ("2-0", captioned W · L) while the team
has no draw; one draw brings back W-D-L. A level match with no shootout
recorded is a draw ("D 0–0"), as the source reports it. The group finish
scores the shootout 2 / 1 as well. Without the flag every card is as before:
a group shootout is a draw (SB-1918), a knockout shootout reads "4–3 pens".
More than 4 matches tighten the rows (`rowDensity`).

Recap extras are fetched only for a recap and are absent, never zero:
- **Group finish** ("1st in Showcase G4"): computed from the group's matches
  (`?group=`) by points, goal difference, goals — only when every match in
  the group is final.
- **Top scorers**: goal events of the team's final matches
  (`/api/matches/{id}/live/events`). Most teams log none; the line is then
  left out.

Logic: `frontend/src/utils/festSchedule.js` (pure, unit-tested). Card:
`frontend/src/components/ig/IgFestSchedule.vue`. Knockout tournaments
(GA Cup) may want a bracket card instead: SB-1918.

**Club Day (SB-1953)** is this card given a club's day instead of a team's Fest:
- **Rows**: `utils/clubDay.js` builds `scheduleRows`-shaped rows. The age group
  stands where the date goes, the pill shows the day ("WED DEC 8"), and the
  stage is each row's sub line.
- **Which team** (SB-1968): a club can field several teams at one age (IFA,
  IFA Academy, IFA West at U17). Each row's sub line names the club's team
  and its league's stage — "IFA West · AD Showcase". The league is the
  team's conference placement at that age (`home_team_league` /
  `away_team_league` on the club-day matches); a team in no league, or both,
  keeps the plain stage.
- **Phases**: preview, then progress, then recap, as for a team. The record
  leaves out a match between two of the club's own teams; that row keeps its
  score with no W/D/L.
- **No carousel**: the most any club played in one day at Fest 2026 is 7
  (NEFC, Dec 8). The card holds 8 rows; past that it shows 7 and "+N more
  matches on missingtable.com".
- **Saving**: its own small modal, `IgClubDayModal.vue`, does the same
  share-sheet / download as the match modal.
- **Two designs** (SB-2034): the modal has a picker — **Fest dusk** (this
  card, the default) and **Fixtures** (`ig/IgClubDayFixtures.vue`), a light
  printed-fixture-list card on paper with an MT-blue band. Same `schedule`
  prop. Its title is **FIXTURES** while any match is still to play and
  **RESULTS** once every match is in; mid-day the kicker carries the record
  ("1 of 3 played · W1 D0 L0"). Kickoff (or the score, coloured by result)
  runs down the left. Post size only; the Story renderer still draws dusk.

### Team's Path (SB-1918)

Team's Path (4:5) and Path Story (9:16): one team's road through a knockout
tournament such as the GA Cup. Offered on any non-Fest tournament match with
a round; the same **Team** toggle as the Fest schedule. Built from the team's
own matches (`/api/tournaments/{id}/matches?team_id=&age_group_id=`), because
MT usually holds only the matches of the teams it follows, not the whole
bracket.

- **Header:** tournament, the knockout bracket's name (Championship or
  Premier Playoff, from the knockout matches' `tournament_group`), age group.
- **Group block:** group, W-D-L, each game. A group draw decided by a
  shootout (the GA Cup's bonus point) is still a draw: penalties decide only
  knockout rounds (`SHOOTOUT_ROUNDS`) — unless the tournament scores
  shootouts (`tournament_shootout_points`, SB-2122).
- **Ladder:** the team's first bracket round (R32 or R16) to the final, plus
  a third-place game when there was one. Played rounds show the opponent and
  score (and the shootout); the next scheduled round is highlighted with its
  kickoff; rounds not reached are empty; rounds after a loss are greyed.
- **Banner:** Out in the …, Into the …, Into the Final, Runners-up, Third
  place, Champions (gold, with a trophy; the Story leads with it), or Group
  stage when no knockout game exists yet.

Logic: `frontend/src/utils/teamPath.js` (pure, unit-tested). Card:
`frontend/src/components/ig/IgTeamPath.vue`, in the navy, white and red of
the Tournament Round card.

### Fest Match of the Day (SB-1930)

A 1080×1920 Story for the match picked as Match of the Day for its age group
and stage (`GET /api/tournaments/{id}/motd?date=`). Mesa Dusk, like the Fest
Story: lockup and the day ("WED DEC 2") at the top, the "Match of the Day"
heading and slot ("U17 · Pro Player Pathway"), both crests in a ring of the
club's colour (Fest gold when the colour is unset or too dark —
`isUsableAccent`), each team's conference and table place from the matchup
endpoint, kickoff in venue time and group · field, then the pick's blurb and
up to three reasons. A pick with no blurb and no reasons draws no panel; long
copy is cut at a word (`clampCopy`).

**When it is offered.** The modal reads the day's picks for a Fest match's
tournament and date when it opens, and offers the card only if this match is
one of them — opening on it, as MOTW does for its pick, unless a template has
already been chosen. A failed read just leaves the card out.

**Where from.** The match page's **Instagram** button, and **Share to
Instagram** on the tournament page's Match of the Day banner (Fest picks,
signed-in viewers), which opens the match with the share modal already up.

Result mode draws the same card: there is no Match of the Day result design.

Logic: `frontend/src/utils/festMotd.js`. Card:
`frontend/src/components/ig/IgFestMotd.vue`.

### Export: what the PNG gets that the preview doesn't (SB-1916)

The preview is the browser's render; the PNG is html2canvas's. Two html2canvas
bugs made them differ, both fixed in the capture step, not in the templates:

- **Text drawn ~15px low.** html2canvas measures each font's baseline with a
  1×1 `<img>` probe appended to the page body; Tailwind's preflight makes
  every `img` `display: block`, so the measurement is a line too low. Names
  overflowed their `max-height` and were cut in half. `withHtml2canvasBaselineFix`
  adds a rule putting the probe back inline for the length of a capture.
- **Inline SVG left out.** The Fest mesa silhouettes (and the Story's cactus)
  were missing from every export. For Fest templates, `onclone` swaps each
  `<svg>` for a div painting it as a background image (`inlineSvgsAsImages`).
  The SVG is serialised without its inline styles: html2canvas writes every
  computed style onto the clone, and that markup renders blank.
- **Safari refused to export (SB-2110).** The background image must be a
  PNG, not the SVG: WebKit (Safari, every iPhone browser) treats an SVG image
  drawn in the capture as cross-origin and taints the canvas, so `toBlob()`
  threw `SecurityError: The operation is insecure` and Download PNG / Copy
  failed on every Fest card. `svgToPng` rasterises each SVG on a scratch
  canvas first; one that cannot be rasterised is dropped, not the card.
  Chrome never showed it — test exports in Safari or Playwright WebKit.

Both live in `frontend/src/utils/igCapture.js`. Check an export, not the
preview, when changing a card.

Logic: `frontend/src/utils/festCard.js` (pure, unit-tested; also
`festVenueLine`, `festNameSize`). Templates:
`frontend/src/components/ig/IgFest.vue`, `IgFestPhoto.vue`, `IgFestPost.vue`.
Assets: `frontend/src/assets/ig/`.

## Files

- `frontend/src/components/IgShareCard.vue` — thin dispatcher; picks the
  right template component based on a `template` prop and re-exposes the
  inner `root` ref for html2canvas.
- `frontend/src/components/ig/IgOverlay.vue` — Photo Overlay template.
- `frontend/src/components/ig/IgSplit.vue` — Brand Split template.
- `frontend/src/components/ig/IgTournamentRound.vue` — Tournament Round template.
- `frontend/src/components/ig/IgStadium.vue` — Stadium Scoreboard template.
- `frontend/src/components/ig/IgScorers.vue` — presentational goal-scorers
  block (two columns + hat-trick banner). Shared by all four templates;
  `size` prop ('lg' | 'sm') scales it for the roomy vs. tighter cards.
- `frontend/src/composables/useIgShareData.js` — shared computed props
  (team data, score, dateLabel, tournament-name preference, "Unknown"
  filtering, round-name normalization) **plus scorer derivation**
  (`homeScorers`, `awayScorers`, `hasScorers`, `hatTricks`). Single
  source of truth across all four templates.
- `frontend/src/components/IgShareModal.vue` — file pick, template
  picker, upload, capture, download/clipboard flow.
- `frontend/src/components/MatchDetailView.vue` — entry-point button +
  permission gate (`canShareMatchPhoto`).

## Permission

Same as `auth_manager.can_edit_match`:

- `admin` → any match
- `club_manager` → matches involving any team in their club
- `team-manager` → matches involving their team

Reason: uncapped uploads = uncapped storage cost. Tighter than the
original "any logged-in user" scope from SB-19.

## Related

- [SB-19 — IG match share image umbrella](https://linear.app) (Linear)
- [SB-31 — R2 photo upload backend](https://github.com/silverbeer/missing-table/pull/360)
- SB-33 — goal scorers overlay (shipped: scorer list + brace/hat-trick highlight on result cards)
